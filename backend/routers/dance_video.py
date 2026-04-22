"""
跳舞视频生成 API 路由
"""
import os
import uuid
import logging

from fastapi import APIRouter, UploadFile, File, Form, HTTPException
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

# 提示词模板
PROMPT_TEMPLATES = [
    {
        "id": "lively_dance",
        "name": "活泼跳舞",
        "prompt": "一个可爱的小女孩穿着图片中展示的服装，在明亮的室内开心地跳舞。她的动作轻快活泼，笑容灿烂。背景简洁干净，光线柔和自然。高清画质，专业摄影。"
    },
    {
        "id": "fashion_show",
        "name": "时尚走秀",
        "prompt": "一个小男孩穿着图片中的服装，自信地在T台上走秀。他步伐稳健，面带微笑，展示服装的各个角度。背景是简约的灰色背景墙，灯光明亮均匀。高清画质，专业摄影。"
    },
    {
        "id": "happy_jump",
        "name": "欢快蹦跳",
        "prompt": "一个小女孩穿着图片中的服装，在户外草地上欢快地蹦跳玩耍。她笑容灿烂，动作自然流畅。阳光明媚，背景是绿色草坪和蓝天。高清画质，自然光线。"
    },
    {
        "id": "elegant_spin",
        "name": "优雅旋转",
        "prompt": "一个小女孩穿着图片中的裙子，在镜头前优雅地旋转。裙摆随着旋转展开，形成美丽的弧线。背景是柔和的粉色墙壁，灯光温暖柔和。高清画质，梦幻氛围。"
    },
    {
        "id": "playful_run",
        "name": "活力奔跑",
        "prompt": "一个小孩穿着图片中的运动装，在操场上活力奔跑。动作充满活力，表情开心自然。背景是明亮的运动场，阳光充足。高清画质，运动风格。"
    }
]

_service: SeedanceService | None = None


def _get_service() -> SeedanceService:
    global _service
    if _service is None:
        _service = SeedanceService()
    return _service


@router.get("/dance/prompts")
async def list_prompt_templates():
    """获取提示词模板列表"""
    return {"templates": PROMPT_TEMPLATES}


@router.post("/dance/generate", response_model=DanceTaskResponse)
async def generate_dance_video(req: DanceGenerateRequest):
    """提交跳舞视频生成任务（纯服装图模式）"""
    service = _get_service()
    try:
        result = await service.submit_generate(
            image_url=req.clothing_image_url,
            dance_template_id=req.dance_template_id,
            dance_video_url=req.dance_video_url,
            music_id=req.music_id,
            music_url=req.music_url,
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
        raise HTTPException(status_code=500, detail=f"任务提交失败: {str(e)}")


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
    if not file.filename or not file.filename.lower().endswith((".mp4", ".mov", ".avi")):
        raise HTTPException(status_code=400, detail="仅支持 MP4/MOV/AVI 格式")

    os.makedirs(DANCES_DIR, exist_ok=True)
    template_id = name.strip().replace(" ", "_").lower() if name.strip() else str(uuid.uuid4())[:8]
    save_path = os.path.join(DANCES_DIR, f"{template_id}.mp4")

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    logger.info(f"[Dance] Template uploaded: {template_id} ({len(content)} bytes)")
    
    # Return both local path and public URL
    return {
        "id": template_id,
        "name": template_id.replace("_", " ").title(),
        "preview_url": f"/assets/dances/{template_id}.mp4",
        "video_url": f"/assets/dances/{template_id}.mp4",
        "local_path": save_path,
        "message": "模板上传成功",
    }


@router.post("/dance/upload-music")
async def upload_music(
    file: UploadFile = File(...),
    name: str = Form(""),
):
    """上传自定义配乐"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".mp3", ".wav"):
        raise HTTPException(status_code=400, detail="仅支持 MP3/WAV 格式")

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
