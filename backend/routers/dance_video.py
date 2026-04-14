"""
跳舞视频生成 API 路由
"""
import os
import uuid
import logging

from fastapi import APIRouter, UploadFile, File, Form
from pydantic import BaseModel

from models.dance_schemas import (
    DanceGenerateRequest,
    DanceTaskResponse,
    DanceTaskStatus,
    DanceTemplate,
    MusicItem,
)
from services.seedance_service import SeedanceService

logger = logging.getLogger(__name__)

router = APIRouter()

ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
DANCES_DIR = os.path.join(ASSETS_DIR, "dances")
MUSIC_DIR = os.path.join(ASSETS_DIR, "music")

_service: SeedanceService | None = None


def _get_service() -> SeedanceService:
    global _service
    if _service is None:
        _service = SeedanceService()
    return _service


@router.post("/dance/generate", response_model=DanceTaskResponse)
async def generate_dance_video(req: DanceGenerateRequest):
    """提交跳舞视频生成任务"""
    service = _get_service()
    try:
        result = await service.submit_generate(
            image_url=req.image_url,
            dance_template_id=req.dance_template_id,
            music_id=req.music_id,
            duration=req.duration,
            aspect_ratio=req.aspect_ratio,
            quality=req.quality,
            prompt=req.prompt,
        )
        return DanceTaskResponse(
            task_id=result["request_id"],
            status=result.get("status", "pending"),
            message="视频生成任务已提交，请轮询状态接口获取结果",
        )
    except Exception as e:
        logger.error(f"[Dance] Generate failed: {e}")
        return DanceTaskResponse(
            task_id="",
            status="failed",
            message=f"任务提交失败: {str(e)}",
        )


@router.get("/dance/status/{task_id}", response_model=DanceTaskStatus)
async def get_task_status(task_id: str):
    """查询跳舞视频生成任务状态"""
    service = _get_service()
    status = await service.get_status(task_id)
    return DanceTaskStatus(**status)


@router.get("/dance/templates", response_model=list[DanceTemplate])
async def list_templates():
    """获取可用的舞蹈模板列表"""
    service = _get_service()
    templates = service.list_templates()
    return [DanceTemplate(**t) for t in templates]


@router.get("/dance/music", response_model=list[MusicItem])
async def list_music():
    """获取可用的配乐列表"""
    service = _get_service()
    items = service.list_music()
    return [MusicItem(**m) for m in items]


@router.post("/dance/upload-template")
async def upload_dance_template(
    file: UploadFile = File(...),
    name: str = Form(""),
):
    """上传自定义舞蹈模板视频"""
    if not file.filename or not file.filename.lower().endswith(".mp4"):
        return {"error": "仅支持 MP4 格式"}

    os.makedirs(DANCES_DIR, exist_ok=True)
    template_id = name.strip().replace(" ", "_").lower() if name.strip() else str(uuid.uuid4())[:8]
    save_path = os.path.join(DANCES_DIR, f"{template_id}.mp4")

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    logger.info(f"[Dance] Template uploaded: {template_id} ({len(content)} bytes)")
    return {
        "id": template_id,
        "name": template_id.replace("_", " ").title(),
        "preview_url": f"/assets/dances/{template_id}.mp4",
        "video_url": f"/assets/dances/{template_id}.mp4",
        "message": "模板上传成功",
    }


@router.post("/dance/upload-music")
async def upload_music(
    file: UploadFile = File(...),
    name: str = Form(""),
):
    """上传自定义配乐"""
    if not file.filename:
        return {"error": "文件名不能为空"}
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".mp3", ".wav"):
        return {"error": "仅支持 MP3/WAV 格式"}

    os.makedirs(MUSIC_DIR, exist_ok=True)
    music_id = name.strip().replace(" ", "_").lower() if name.strip() else str(uuid.uuid4())[:8]
    save_path = os.path.join(MUSIC_DIR, f"{music_id}{ext}")

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    logger.info(f"[Dance] Music uploaded: {music_id} ({len(content)} bytes)")
    return {
        "id": music_id,
        "name": music_id.replace("_", " ").title(),
        "url": f"/assets/music/{music_id}{ext}",
        "message": "配乐上传成功",
    }
