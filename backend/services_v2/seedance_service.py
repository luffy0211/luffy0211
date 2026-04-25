"""Seedance 2.0 (火山引擎 Ark) async service — Image-to-Video generation.

Official API docs: https://www.volcengine.com/docs/82379/1520757
Create task:  POST {endpoint}
Query task:   GET  {endpoint}/{task_id}
Auth:         Authorization: Bearer <VOLC_API_KEY>
"""

import os
import logging

import httpx

logger = logging.getLogger(__name__)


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

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(_endpoint(), json=payload, headers=_headers())
        r.raise_for_status()
        data = r.json()
        logger.info("[seedance] submitted I2V, task_id=%s", data.get("id"))
        return data


async def get_status(task_id: str) -> dict:
    """Poll a Seedance task status.

    Returns dict with ``status`` (queued / running / succeeded / failed),
    and on success ``content.video_url``.
    """
    if not is_configured():
        raise RuntimeError("VOLC_API_KEY 未配置")

    url = f"{_endpoint()}/{task_id}"

    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(url, headers=_headers())
        r.raise_for_status()
        data = r.json()
        return data
