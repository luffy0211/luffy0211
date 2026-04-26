"""Video generation routes — Seedance 2.0 via Volcengine Ark.

- POST /generate: 单片段视频 (video_mode='simple')
- POST /storyboard: 分镜脚本视频 (video_mode='storyboard')，含 LLM+TTS+FFmpeg 合成
- GET /status/{task_id}: 查项目 Task 状态
- /templates: 保留(Phase 3 的多模态参考视频用)
"""

import os
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import select

from services_v2 import seedance_service, video_service
from services_v2.auth_service import get_current_user
from services_v2.db import Floor, Task, UserAccount, Variant, get_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/video", tags=["video"])

ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
DANCES_DIR = os.path.join(ASSETS_DIR, "dances")


# ── Request / Response schemas ──────────────────────────────────────

class VideoGenerateRequest(BaseModel):
    """字段名与前端一致(aspect_ratio/quality),内部映射到 Seedance(ratio/resolution)。"""
    image_url: str
    prompt: str = "图中人物开始跳舞，动作流畅自然，表情愉悦。背景简洁干净，光线柔和。高清画质。"
    aspect_ratio: str = "9:16"
    duration: int = 5
    quality: str = "basic"  # basic=720p / high=1080p
    title: Optional[str] = None

    # 兼容旧 ratio/resolution 命名,前端老调用方仍可继续工作
    ratio: Optional[str] = None
    resolution: Optional[str] = None


class VideoGenerateResponse(BaseModel):
    task_id: int
    status: str  # generating | done | failed


class VideoStatusResponse(BaseModel):
    status: str  # generating | done | failed
    video_url: Optional[str] = None
    duration_sec: Optional[float] = None
    error: Optional[str] = None


class StoryboardRequest(BaseModel):
    image_url: str
    product_info: str
    selling_points: str
    n_scenes: int = 3
    total_duration: int = 15
    title: Optional[str] = None


class DanceTemplate(BaseModel):
    id: str
    name: str
    preview_url: str


# ── Endpoints ───────────────────────────────────────────────────────

@router.post("/generate", response_model=VideoGenerateResponse)
async def generate_video(req: VideoGenerateRequest, user: UserAccount = Depends(get_current_user)):
    if not seedance_service.is_configured():
        raise HTTPException(status_code=503, detail="视频生成服务未配置 (VOLC_API_KEY)")

    # 兼容旧字段:如果传了 ratio/resolution 就用,否则走 aspect_ratio/quality
    aspect_ratio = req.ratio or req.aspect_ratio
    if req.resolution in ("720p", "1080p"):
        # 旧 client 直接传了 resolution
        quality = "high" if req.resolution == "1080p" else "basic"
    else:
        quality = req.quality

    try:
        task = await video_service.create_video_task(
            owner_user_id=user.id,
            image_url=req.image_url,
            prompt=req.prompt,
            aspect_ratio=aspect_ratio,
            duration=req.duration,
            quality=quality,
            title=req.title,
        )
        return VideoGenerateResponse(task_id=task.id, status=task.status)
    except Exception as e:
        logger.exception("[video] create_video_task failed: %s", e)
        raise HTTPException(status_code=502, detail=f"视频任务创建失败: {e}")


@router.get("/status/{task_id}", response_model=VideoStatusResponse)
async def video_status(task_id: int, user: UserAccount = Depends(get_current_user)):
    """查询项目 Task 状态,返回当前 Variant 的 video_url(成功时)。"""
    with get_session() as s:
        task = s.get(Task, task_id)
        if not task or task.owner_user_id != user.id:
            raise HTTPException(404, "任务不存在")
        if task.type != "video":
            raise HTTPException(400, "非视频任务")

        floor = s.exec(
            select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)
        ).first()

        settings = {}
        try:
            settings = json.loads(task.settings or "{}")
        except Exception:
            pass

        video_url: Optional[str] = None
        duration_sec: Optional[float] = None
        error: Optional[str] = None

        # 分镜模式：最终合成视频在 settings.final_video_url
        if settings.get("video_mode") == "storyboard":
            video_url = settings.get("final_video_url")
            if task.status == "failed":
                error = settings.get("error")
        else:
            # 单片段模式：从 Floor[0] 的 Variant 读
            if floor:
                variants = s.exec(
                    select(Variant).where(Variant.floor_id == floor.id).order_by(Variant.id.desc())
                ).all()
                current = next((v for v in variants if v.is_current), None)
                if current and current.video_url:
                    video_url = current.video_url
                    duration_sec = current.duration_sec
                else:
                    for v in variants:
                        if v.quality_json:
                            try:
                                qj = json.loads(v.quality_json)
                                if qj.get("error"):
                                    error = qj.get("error")
                                    break
                            except Exception:
                                pass

    return VideoStatusResponse(
        status=task.status,
        video_url=video_url,
        duration_sec=duration_sec,
        error=error,
    )


@router.post("/storyboard", response_model=VideoGenerateResponse)
async def create_storyboard(req: StoryboardRequest, user: UserAccount = Depends(get_current_user)):
    """分镜脚本视频：LLM 生成脚本 → TTS 配音 → Seedance 视频 → FFmpeg 合成。"""
    if not seedance_service.is_configured():
        raise HTTPException(status_code=503, detail="视频生成服务未配置 (VOLC_API_KEY)")
    try:
        task = await video_service.create_storyboard_task(
            owner_user_id=user.id,
            image_url=req.image_url,
            product_info=req.product_info,
            selling_points=req.selling_points,
            n_scenes=req.n_scenes,
            total_duration=req.total_duration,
            title=req.title,
        )
        return VideoGenerateResponse(task_id=task.id, status=task.status)
    except Exception as e:
        logger.exception("[video] create_storyboard failed: %s", e)
        raise HTTPException(status_code=502, detail=f"分镜任务创建失败: {e}")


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
