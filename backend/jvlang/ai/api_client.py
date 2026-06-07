"""
AI API 客户端 — OpenAI 兼容接口。

支持 SiliconFlow / Banana Pro / DeepSeek 等兼容 OpenAI 格式的 API。
零外部依赖（仅用 httpx 或 urllib）。
"""

import json
import logging
import os
import re

logger = logging.getLogger("ai.api_client")

# 从环境变量加载 — 不再为 BASE_URL 提供默认值，必须显式配置目标 endpoint。
# SILICONFLOW_* 是历史命名，实际表示 OpenAI 兼容接口；ZHIPU_* 是 GLM 官方接口。
API_KEY = os.environ.get("SILICONFLOW_API_KEY") or os.environ.get("ZHIPU_API_KEY", "")
BASE_URL = (os.environ.get("SILICONFLOW_BASE_URL") or os.environ.get("ZHIPU_BASE_URL", "")).rstrip("/")
CHAT_MODEL = (
    os.environ.get("DEEPSEEK_MODEL")
    or os.environ.get("ZHIPU_CHAT_MODEL")
    or os.environ.get("ZHIPU_VISION_MODEL", "")
)
VISION_MODEL = os.environ.get("VISION_MODEL") or os.environ.get("ZHIPU_VISION_MODEL", "")
GLM_THINKING_MODE = os.environ.get("GLM_THINKING_MODE") or os.environ.get("ZHIPU_THINKING_MODE", "disabled")


def _check_config():
    if not BASE_URL:
        raise RuntimeError("SILICONFLOW_BASE_URL 未设置 — 请在环境变量中配置 AI endpoint")


def _apply_provider_options(body: dict, model: str | None):
    model_name = (model or "").lower()
    if model_name.startswith("glm-") and GLM_THINKING_MODE:
        body["thinking"] = {"type": GLM_THINKING_MODE}


def _message_text(data: dict) -> str:
    message = data["choices"][0]["message"]
    content = message.get("content") or message.get("reasoning_content") or ""
    if isinstance(content, list):
        return "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content).strip()
    return str(content).strip()


async def chat(
    messages,
    model: str = None,
    temperature: float = 0.7,
    max_tokens: int = 2048,
) -> str:
    """调用 AI 完成对话。

    Args:
        messages: 字符串（user 消息）或完整 messages 列表
        model: 模型名，不传则使用默认
        temperature: 0.0-2.0
        max_tokens: 最大 token 数
    Returns:
        模型回复文本
    """
    _check_config()

    import urllib.request

    if isinstance(messages, str):
        msgs = [{"role": "user", "content": messages}]
    else:
        msgs = messages

    model_name = model or CHAT_MODEL
    body_obj = {
        "model": model or CHAT_MODEL,
        "messages": msgs,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    _apply_provider_options(body_obj, model_name)
    body = json.dumps(body_obj).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return _message_text(data)
    except Exception as e:
        logger.error(f"AI API 错误: {e}")
        raise


async def chat_vision(
    prompt: str,
    images_base64: list,
    model: str = None,
    temperature: float = 0.3,
    max_tokens: int = 1024,
) -> str:
    """调用 AI 视觉模型分析图片。

    Args:
        prompt: 文本提示词
        images_base64: base64 编码的图片列表（dict: {base64, mimeType}）
        model: 模型名
        temperature: 0.0-2.0
        max_tokens: 最大 token 数
    Returns:
        模型回复文本
    """
    _check_config()

    import urllib.request

    content = [{"type": "text", "text": prompt}]
    for img in images_base64:
        mime = img.get("mimeType", "image/jpeg")
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:{mime};base64,{img['base64']}"},
        })

    model_name = model or VISION_MODEL
    body_obj = {
        "model": model_name,
        "messages": [{"role": "user", "content": content}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    _apply_provider_options(body_obj, model_name)
    body = json.dumps(body_obj).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return _message_text(data)
    except Exception as e:
        logger.error(f"AI Vision API 错误: {e}")
        raise


def parse_json(text: str):
    """解析 AI 回复中的 JSON（自动去除 markdown 代码块和零宽字符）。"""
    cleaned = text.strip()
    cleaned = re.sub(r'^```(?:json)?\s*\n?', '', cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r'\n?```\s*$', '', cleaned, flags=re.MULTILINE)
    cleaned = cleaned.strip()
    # 清除零宽字符
    cleaned = re.sub(r'[​-‍﻿ ⁠‎‏]', '', cleaned)
    return json.loads(cleaned)
