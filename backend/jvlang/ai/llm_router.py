"""统一多模型 LLM 路由层 — DeepSeek-V4 文案 + Doubao 主 + Qwen-VL 视觉"""
import os
import time
import json
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Optional
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

DOUBAO_API_KEY = os.getenv("DOUBAO_API_KEY", "")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")


@dataclass
class LLMUsage:
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cost_rmb: float = 0.0
    latency_ms: int = 0


@dataclass
class LLMCall:
    role: str = "primary"
    system: str = ""
    user: str = ""
    schema: Optional[dict] = None
    cache_key: Optional[str] = None
    images: list[str] = field(default_factory=list)


class LLMRouter:
    PRIMARY = "doubao-1-5-pro-32k-250115"
    VERIFIER = "deepseek-chat"
    COPYWRITER = "deepseek-chat"  # DeepSeek-V4 — 笔记文案主力
    VISION = "qwen3-vl-plus"

    PRICING = {
        PRIMARY:    {"input": 0.8,  "output": 2.0,  "cached": 0.16},
        VERIFIER:   {"input": 2.0,  "output": 8.0,  "cached": 0.5},
        COPYWRITER: {"input": 2.0,  "output": 8.0,  "cached": 0.5},
        VISION:     {"input": 8.0,  "output": 24.0, "cached": 1.6},
    }

    def __init__(self):
        self.doubao = AsyncOpenAI(api_key=DOUBAO_API_KEY, base_url="https://ark.cn-beijing.volces.com/api/v3") if DOUBAO_API_KEY else None
        self.deepseek = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com") if DEEPSEEK_API_KEY else None
        self.dashscope = AsyncOpenAI(api_key=DASHSCOPE_API_KEY, base_url="https://dashscope.aliyuncs.com/compatible-mode/v1") if DASHSCOPE_API_KEY else None
        self._volc_cache_ids: dict[str, str] = {}

    def _get_client_for_role(self, role: str):
        if role == "vision":
            return self.dashscope, self.VISION
        if role == "verifier":
            return self.deepseek, self.VERIFIER
        if role == "copywriter":
            return self.deepseek, self.COPYWRITER
        return self.doubao, self.PRIMARY

    def _get_fallback(self, role: str):
        if role == "verifier":
            return self.doubao, self.PRIMARY
        return self.deepseek, self.VERIFIER

    async def call(self, c: LLMCall, max_retries: int = 2) -> tuple[dict, LLMUsage]:
        if c.role == "vision":
            return await self._call_vision(c)

        client, model = self._get_client_for_role(c.role)
        if client is None:
            return {"text": "", "_error": "no_api_key"}, LLMUsage(model=model)

        for attempt in range(max_retries + 1):
            try:
                return await self._call_one(client, model, c)
            except Exception as e:
                logger.warning(f"[llm] {model} attempt {attempt} failed: {e}")
                if attempt == max_retries:
                    fallback_client, fallback_model = self._get_fallback(c.role)
                    if fallback_client is None:
                        return {"text": "", "_error": str(e)}, LLMUsage(model=model)
                    logger.warning(f"[llm] falling back to {fallback_model}")
                    try:
                        return await self._call_one(fallback_client, fallback_model, c)
                    except Exception as e2:
                        logger.error(f"[llm] fallback also failed: {e2}")
                        return {"text": "", "_error": str(e2)}, LLMUsage(model=fallback_model)
                await asyncio.sleep(1.5 ** attempt)

        return {"text": "", "_error": "max_retries"}, LLMUsage()

    async def _call_one(self, client, model: str, c: LLMCall) -> tuple[dict, LLMUsage]:
        t0 = time.time()
        messages = [{"role": "system", "content": c.system}, {"role": "user", "content": c.user}]

        kwargs = {"model": model, "messages": messages, "temperature": 0.2}
        if c.schema:
            kwargs["response_format"] = {"type": "json_object"}

        resp = await client.chat.completions.create(**kwargs)
        latency = int((time.time() - t0) * 1000)
        content = resp.choices[0].message.content
        try:
            parsed = json.loads(content) if c.schema else {"text": content}
        except json.JSONDecodeError:
            parsed = {"text": content, "_parse_error": True}

        u = resp.usage
        cached = getattr(u, "prompt_cache_hit_tokens", 0) or 0
        pricing = self.PRICING.get(model, {"input": 5.0, "output": 15.0, "cached": 1.0})
        cost = ((u.prompt_tokens - cached) * pricing["input"] / 1_000_000 +
                cached * pricing["cached"] / 1_000_000 +
                u.completion_tokens * pricing["output"] / 1_000_000)

        return parsed, LLMUsage(
            model=model, input_tokens=u.prompt_tokens, output_tokens=u.completion_tokens,
            cached_tokens=cached, cost_rmb=round(cost, 6), latency_ms=latency,
        )

    async def _call_vision(self, c: LLMCall) -> tuple[dict, LLMUsage]:
        if self.dashscope is None:
            return {"text": "", "_error": "no_dashscope_key"}, LLMUsage(model=self.VISION)
        content_parts = [{"type": "text", "text": c.user}]
        for url in c.images[:5]:
            content_parts.append({"type": "image_url", "image_url": {"url": url}})
        messages = [{"role": "system", "content": c.system}, {"role": "user", "content": content_parts}]
        t0 = time.time()
        resp = await self.dashscope.chat.completions.create(model=self.VISION, messages=messages, temperature=0.2)
        latency = int((time.time() - t0) * 1000)
        text = resp.choices[0].message.content
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = {"text": text}
        u = resp.usage
        pricing = self.PRICING[self.VISION]
        cost = (u.prompt_tokens * pricing["input"] + u.completion_tokens * pricing["output"]) / 1_000_000
        return parsed, LLMUsage(
            model=self.VISION, input_tokens=u.prompt_tokens, output_tokens=u.completion_tokens,
            cost_rmb=round(cost, 6), latency_ms=latency,
        )


_router: LLMRouter | None = None


def get_router() -> LLMRouter:
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router
