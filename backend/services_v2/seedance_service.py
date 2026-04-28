"""Seedance 2.0 (火山引擎 Ark) async service — Image-to-Video generation.

Official API docs: https://www.volcengine.com/docs/82379/1520757
Create task:  POST {endpoint}
Query task:   GET  {endpoint}/{task_id}
Auth:         Authorization: Bearer <VOLC_API_KEY>
"""

import asyncio
import os
import logging

import httpx

logger = logging.getLogger(__name__)

# 模块级复用连接池，避免每次轮询都创建新的 AsyncClient
_client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=30.0))

_SUBMIT_RETRIES = 3  # 提交失败最多重试 3 次
_RETRY_DELAYS = [1.0, 2.0, 4.0]  # 指数退避（秒）


def _api_key() -> str:
    return os.environ.get("VOLC_API_KEY", "")


def _endpoint() -> str:
    return os.environ.get(
        "VOLC_API_ENDPOINT",
        "https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks",
    )


def _model() -> str:
    return os.environ.get("VOLC_MODEL", "doubao-seedance-2-0-260128")


def is_configured() -> bool:
    return bool(_api_key())


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
    }


async def submit_image_to_video(
    image_url: str,
    prompt: str,
    ratio: str = "9:16",
    duration: int = 5,
    resolution: str = "720p",
) -> dict:
    """Submit an I2V (first-frame) task to Seedance 2.0 via Volcengine Ark.

    Returns the raw JSON response which includes ``id`` (task id).
    5xx 和网络超时会自动重试最多 3 次；4xx 直接失败。
    """
    if not is_configured():
        raise RuntimeError("VOLC_API_KEY 未配置")

    payload: dict = {
        "model": _model(),
        "content": [
            {"type": "image_url", "image_url": {"url": image_url}, "role": "first_frame"},
        ],
        "ratio": ratio,
        "duration": duration,
        "resolution": resolution,
        "watermark": False,
        "generate_audio": False,
    }
    if prompt and prompt.strip():
        payload["content"].insert(0, {"type": "text", "text": prompt})

    last_err: Exception = RuntimeError("未知错误")
    for attempt in range(_SUBMIT_RETRIES):
        try:
            r = await _client.post(_endpoint(), json=payload, headers=_headers())
            if r.status_code >= 500:
                raise httpx.HTTPStatusError(
                    f"Seedance 服务端错误 {r.status_code}", request=r.request, response=r
                )
            r.raise_for_status()
            data = r.json()
            logger.info("[seedance] submitted I2V, task_id=%s (attempt %d)", data.get("id"), attempt + 1)
            return data
        except (httpx.TimeoutException, httpx.HTTPStatusError) as e:
            last_err = e
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code < 500:
                raise  # 4xx 不重试
            if attempt < _SUBMIT_RETRIES - 1:
                delay = _RETRY_DELAYS[attempt]
                logger.warning("[seedance] 提交失败 (attempt %d/%d): %s，%.0fs 后重试", attempt + 1, _SUBMIT_RETRIES, e, delay)
                await asyncio.sleep(delay)

    raise last_err


async def get_status(task_id: str) -> dict:
    """Poll a Seedance task status.

    Returns dict with ``status`` (queued / running / succeeded / failed),
    and on success ``content.video_url``.
    """
    if not is_configured():
        raise RuntimeError("VOLC_API_KEY 未配置")

    url = f"{_endpoint()}/{task_id}"
    r = await _client.get(url, headers=_headers())
    r.raise_for_status()
    return r.json()


async def close() -> None:
    """应用关闭时释放连接池。"""
    await _client.aclose()
