"""阿里云百炼 AnimateAnyone 服务 — 动作驱动视频生成。

Pipeline（两步异步任务）：
  Step 1: extract_template — 从舞蹈视频提取骨架动作模板，返回 template_id
  Step 2: create_video    — 用人物图 + template_id 生成跳舞视频

API 文档：
  模板生成：POST https://dashscope.aliyuncs.com/api/v1/services/aigc/image2video/aa-template-generation/
  视频合成：POST https://dashscope.aliyuncs.com/api/v1/services/aigc/image2video/video-synthesis/
  任务查询：GET  https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}

鉴权：Authorization: Bearer <DASHSCOPE_API_KEY>
注意：视频 URL 24 小时后过期，生成后需立即下载到本地。
"""
from __future__ import annotations

import asyncio
import logging
import os

import httpx

logger = logging.getLogger(__name__)

_DASHSCOPE_BASE = "https://dashscope.aliyuncs.com/api/v1"
_TEMPLATE_URL = f"{_DASHSCOPE_BASE}/services/aigc/image2video/aa-template-generation/"
_VIDEO_URL = f"{_DASHSCOPE_BASE}/services/aigc/image2video/video-synthesis/"
_TASK_URL = f"{_DASHSCOPE_BASE}/tasks/{{task_id}}"

_TEMPLATE_MODEL = "animate-anyone-template-gen2"
_VIDEO_MODEL = "animate-anyone-gen2"

POLL_INTERVAL = 10.0  # 秒，DashScope 任务处理较慢，10s 轮询即可
TEMPLATE_TIMEOUT = 600.0  # 模板提取最多 10 分钟
VIDEO_TIMEOUT = 1200.0    # 视频合成最多 20 分钟

# 模块级复用连接池
_client = httpx.AsyncClient(timeout=httpx.Timeout(30.0))


def _api_key() -> str:
    return os.environ.get("DASHSCOPE_API_KEY") or os.environ.get("QWEN_API_KEY", "")


def is_configured() -> bool:
    return bool(_api_key())


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
        "X-DashScope-Async": "enable",
    }


def _poll_headers() -> dict:
    return {"Authorization": f"Bearer {_api_key()}"}


async def _poll_task(task_id: str, timeout: float) -> dict:
    """轮询任务直到 SUCCEEDED / FAILED，超时抛 TimeoutError。"""
    url = _TASK_URL.format(task_id=task_id)
    deadline = asyncio.get_event_loop().time() + timeout
    while True:
        await asyncio.sleep(POLL_INTERVAL)
        if asyncio.get_event_loop().time() > deadline:
            raise asyncio.TimeoutError(f"任务 {task_id} 超时")
        r = await _client.get(url, headers=_poll_headers())
        r.raise_for_status()
        data = r.json()
        output = data.get("output", {})
        status = output.get("task_status", "")
        if status == "SUCCEEDED":
            return output
        if status == "FAILED":
            err = output.get("message") or output.get("code") or "未知错误"
            raise RuntimeError(f"AnimateAnyone 任务失败: {err}")
        # PENDING / RUNNING 继续等


async def extract_template(video_url: str) -> str:
    """从舞蹈参考视频提取骨架动作模板，返回 template_id（可长期复用）。

    视频要求：MP4/AVI/MOV，≤200MB，2-60s，24fps+，H.264/H.265，人物完整可见。
    """
    payload = {
        "model": _TEMPLATE_MODEL,
        "input": {"video_url": video_url},
        "parameters": {},
    }
    r = await _client.post(_TEMPLATE_URL, json=payload, headers=_headers())
    r.raise_for_status()
    task_id = r.json()["output"]["task_id"]
    logger.info("[animate_anyone] 模板提取任务已提交: %s", task_id)

    output = await _poll_task(task_id, timeout=TEMPLATE_TIMEOUT)
    template_id = output.get("template_id", "")
    if not template_id:
        raise RuntimeError("AnimateAnyone 未返回 template_id")
    logger.info("[animate_anyone] 模板提取完成: %s", template_id)
    return template_id


async def create_video(image_url: str, template_id: str, video_ratio: str = "9:16") -> str:
    """提交视频合成任务，返回 DashScope task_id（由调用方轮询）。"""
    payload = {
        "model": _VIDEO_MODEL,
        "input": {
            "image_url": image_url,
            "template_id": template_id,
        },
        "parameters": {
            "use_ref_img_bg": False,
            "video_ratio": video_ratio,
        },
    }
    r = await _client.post(_VIDEO_URL, json=payload, headers=_headers())
    r.raise_for_status()
    task_id = r.json()["output"]["task_id"]
    logger.info("[animate_anyone] 视频合成任务已提交: %s", task_id)
    return task_id


async def poll_video(task_id: str) -> str:
    """轮询视频合成任务，返回临时 video_url（24h 有效）。"""
    output = await _poll_task(task_id, timeout=VIDEO_TIMEOUT)
    video_url = output.get("video_url", "")
    if not video_url:
        raise RuntimeError("AnimateAnyone 未返回 video_url")
    return video_url


async def close() -> None:
    await _client.aclose()
