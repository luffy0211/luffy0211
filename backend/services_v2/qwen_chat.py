"""硅基流动 Qwen 对话服务 (OpenAI 兼容)。"""
from __future__ import annotations

import json
import os
from typing import AsyncIterator, Optional

import httpx

_BASE_URL = (
    os.environ.get("QWEN_BASE_URL")
    or os.environ.get("DASHSCOPE_BASE_URL")
    or "https://api.siliconflow.cn/v1"
).rstrip("/")
_API_KEY = os.environ.get("QWEN_API_KEY") or os.environ.get("DASHSCOPE_API_KEY", "")
_MODEL = os.environ.get("QWEN_CHAT_MODEL", "Qwen/Qwen3-30B-A3B-Instruct-2507")


def is_configured() -> bool:
    return bool(_API_KEY)


async def chat(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 2000,
    response_format: Optional[dict] = None,
    timeout: int = 120,
) -> str:
    """非流式对话,返回完整文本。"""
    url = f"{_BASE_URL}/chat/completions"
    payload = {
        "model": model or _MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if response_format:
        payload["response_format"] = response_format
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            url,
            headers={"Authorization": f"Bearer {_API_KEY}", "Content-Type": "application/json"},
            json=payload,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


async def chat_stream(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 2000,
    timeout: int = 180,
) -> AsyncIterator[str]:
    """流式对话,逐 token yield。"""
    url = f"{_BASE_URL}/chat/completions"
    payload = {
        "model": model or _MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream(
            "POST",
            url,
            headers={"Authorization": f"Bearer {_API_KEY}", "Content-Type": "application/json"},
            json=payload,
        ) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                    delta = obj["choices"][0].get("delta", {}).get("content")
                    if delta:
                        yield delta
                except Exception:
                    continue


async def chat_json(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.3,
    max_tokens: int = 2000,
) -> dict:
    """要求返回 JSON,自动解析。"""
    text = await chat(
        messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    return json.loads(text)
