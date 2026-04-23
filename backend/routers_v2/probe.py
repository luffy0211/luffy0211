"""探针端点:验证 DMX 生图 + Qwen 对话/视觉三条链路。"""
from __future__ import annotations

import os
import time
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services_v2 import image_service, qwen_chat, qwen_vision

router = APIRouter(prefix="/api/probe", tags=["probe"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")


class ImageProbeReq(BaseModel):
    prompt: str = "一个亚洲婴儿穿着粉色连体哈衣,摄影棚白底,柔光,高清,电商主图"
    size: str = "1024x1024"
    model: Optional[str] = None  # 默认 gpt-image-2,可指定 dall-e-3 快速验证


class ChatProbeReq(BaseModel):
    prompt: str = "用一句话介绍 3-6 岁女童春季卫衣的三个电商卖点"
    stream: bool = False


class VisionProbeReq(BaseModel):
    image_ids: list[str]  # 相对 uploads/ 的路径,如 "skus/xxx.jpg"


@router.get("/status")
async def status():
    return {
        "image": image_service.is_configured(),
        "chat": qwen_chat.is_configured(),
        "image_base": os.environ.get("OPENAI_BASE_URL"),
        "image_model": os.environ.get("OPENAI_IMAGE_MODEL"),
        "chat_model": os.environ.get("QWEN_CHAT_MODEL"),
        "vision_model": os.environ.get("QWEN_VISION_MODEL"),
    }


@router.post("/image")
async def probe_image(req: ImageProbeReq):
    if not image_service.is_configured():
        raise HTTPException(500, "OPENAI_API_KEY 未配置")
    t0 = time.time()
    try:
        urls = await image_service.generate(req.prompt, size=req.size, n=1, model=req.model)
        return {"ok": True, "urls": urls, "elapsed": round(time.time() - t0, 1), "model": req.model or os.environ.get("OPENAI_IMAGE_MODEL")}
    except Exception as e:
        raise HTTPException(500, f"生图失败: {e}")


@router.post("/chat")
async def probe_chat(req: ChatProbeReq):
    if not qwen_chat.is_configured():
        raise HTTPException(500, "DASHSCOPE_API_KEY 未配置")
    t0 = time.time()
    try:
        text = await qwen_chat.chat([{"role": "user", "content": req.prompt}])
        return {"ok": True, "text": text, "elapsed": round(time.time() - t0, 1)}
    except Exception as e:
        raise HTTPException(500, f"对话失败: {e}")


@router.post("/vision")
async def probe_vision(req: VisionProbeReq):
    paths = []
    for iid in req.image_ids:
        p = os.path.join(UPLOAD_DIR, iid)
        if not os.path.isfile(p):
            raise HTTPException(404, f"文件不存在: {iid}")
        paths.append(p)
    t0 = time.time()
    try:
        info = await qwen_vision.describe_product(paths)
        return {"ok": True, "info": info, "elapsed": round(time.time() - t0, 1)}
    except Exception as e:
        raise HTTPException(500, f"反推失败: {e}")


@router.post("/pipeline")
async def probe_pipeline(req: VisionProbeReq):
    """完整链路:反推→生图→质检。"""
    paths = []
    for iid in req.image_ids:
        p = os.path.join(UPLOAD_DIR, iid)
        if not os.path.isfile(p):
            raise HTTPException(404, f"文件不存在: {iid}")
        paths.append(p)
    result = {"steps": []}
    t0 = time.time()
    # 1. 反推
    info = await qwen_vision.describe_product(paths)
    result["steps"].append({"step": "describe", "elapsed": round(time.time() - t0, 1), "info": info})
    # 2. 生图 (用 dall-e-3 快速, 不追求极致质量)
    t1 = time.time()
    en = info.get("prompt_en") or "cute asian baby in studio, ecommerce main image"
    prompt = f"{en}, studio lighting, white background, high quality e-commerce product photo"
    urls = await image_service.generate(prompt, size="1024x1024", n=1, model="dall-e-3")
    result["steps"].append({"step": "generate", "elapsed": round(time.time() - t1, 1), "urls": urls, "prompt": prompt})
    # 3. 质检
    t2 = time.time()
    gen_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), urls[0].lstrip("/"))
    qc = await qwen_vision.check_quality(gen_path, reference_paths=paths[:1])
    result["steps"].append({"step": "quality", "elapsed": round(time.time() - t2, 1), "qc": qc})
    result["total_elapsed"] = round(time.time() - t0, 1)
    return result
