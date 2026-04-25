"""Video generation routes — Seedance 2.0 via Volcengine Ark."""

import os
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services_v2 import seedance_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/video", tags=["video"])

ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
DANCES_DIR = os.path.join(ASSETS_DIR, "dances")


# ── Request / Response schemas ──────────────────────────────────────

class VideoGenerateRequest(BaseModel):
    image_url: str
    prompt: str = "图中人物开始跳舞，动作流畅自然，表情愉悦。背景简洁干净，光线柔和。高清画质。"
    ratio: str = "9:16"
    duration: int = 5
    resolution: str = "720p"


class VideoGenerateResponse(BaseModel):
    task_id: str
    status: str


class VideoStatusResponse(BaseModel):
    status: str
    video_url: Optional[str] = None
    error: Optional[str] = None


class DanceTemplate(BaseModel):
    id: str
    name: str
    preview_url: str


# ── Endpoints ───────────────────────────────────────────────────────

@router.post("/generate", response_model=VideoGenerateResponse)
async def generate_video(req: VideoGenerateRequest):
    if not seedance_service.is_configured():
        raise HTTPException(status_code=503, detail="视频生成服务未配置 (VOLC_API_KEY)")

    try:
        data = await seedance_service.submit_image_to_video(
            image_url=req.image_url,
            prompt=req.prompt,
            ratio=req.ratio,
            duration=req.duration,
            resolution=req.resolution,
        )
        task_id = data.get("id", "")
        return VideoGenerateResponse(
            task_id=task_id,
            status="queued",
        )
    except Exception as e:
        logger.error("[video] generate failed: %s", e)
        raise HTTPException(status_code=502, detail=f"视频生成提交失败: {e}")


@router.get("/status/{task_id}", response_model=VideoStatusResponse)
async def video_status(task_id: str):
    if not seedance_service.is_configured():
        raise HTTPException(status_code=503, detail="视频生成服务未配置")

    try:
        data = await seedance_service.get_status(task_id)
        status = data.get("status", "unknown")

        video_url = None
        if status == "succeeded":
            content = data.get("content") or {}
            video_url = content.get("video_url")

        error_obj = data.get("error")
        error_msg = None
        if status == "failed" and error_obj:
            if isinstance(error_obj, dict):
                error_msg = error_obj.get("message") or str(error_obj)
            else:
                error_msg = str(error_obj)

        return VideoStatusResponse(
            status=status,
            video_url=video_url,
            error=error_msg,
        )
    except Exception as e:
        logger.error("[video] status check failed: %s", e)
        raise HTTPException(status_code=502, detail=f"查询视频状态失败: {e}")


@router.get("/templates", response_model=list[DanceTemplate])
async def list_templates():
    """List available dance template videos from backend/assets/dances/."""
    templates: list[DanceTemplate] = []
    if not os.path.isdir(DANCES_DIR):
        return templates
    for fname in sorted(os.listdir(DANCES_DIR)):
        if fname.startswith(".") or not fname.endswith(".mp4"):
            continue
        tid = os.path.splitext(fname)[0]
        templates.append(DanceTemplate(
            id=tid,
            name=tid,
            preview_url=f"/assets/dances/{fname}",
        ))
    return templates
