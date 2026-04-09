import os
import uuid
import base64
import io
import asyncio
import logging

from fastapi import APIRouter, Request
from pydantic import BaseModel
from PIL import Image

import httpx

from services.jimeng_service import (
    JimengService,
    POSE_LIBRARY,
    pick_random_pose,
    build_prompt,
    build_main_prompt,
    pick_random_arrangement,
)

router = APIRouter()
logger = logging.getLogger(__name__)

VOLC_ACCESS_KEY = os.environ.get("VOLC_ACCESS_KEY", "")
VOLC_SECRET_KEY = os.environ.get("VOLC_SECRET_KEY", "")

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")

MAX_IMAGE_SIZE = 2048  # 最长边不超过 2048px（匹配 API 输出分辨率）
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10MB（API 上限 15MB，留余量）


def _compress_image(image_bytes: bytes) -> bytes:
    """Compress image: resize if too large, convert to JPEG with high quality."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    # Strip EXIF to save bytes for actual pixel data
    clean_img = Image.new("RGB", img.size)
    clean_img.putdata(list(img.getdata()))
    img = clean_img

    # Resize if any dimension exceeds MAX_IMAGE_SIZE
    w, h = img.size
    if max(w, h) > MAX_IMAGE_SIZE:
        ratio = MAX_IMAGE_SIZE / max(w, h)
        img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

    # Save as JPEG with high quality — preserve detail for AI reference
    for quality in (95, 92, 88, 85):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        if buf.tell() <= MAX_FILE_BYTES:
            return buf.getvalue()

    return buf.getvalue()


async def _url_to_base64(url: str) -> str:
    """Fetch image from URL, compress, and return base64 string."""
    if url.startswith("/"):
        local_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), url.lstrip("/"))
        with open(local_path, "rb") as f:
            raw = f.read()
    else:
        for prefix in ("http://localhost:8000", "http://127.0.0.1:8000"):
            if url.startswith(prefix):
                local_path = os.path.join(
                    os.path.dirname(os.path.dirname(__file__)),
                    url[len(prefix):].lstrip("/"),
                )
                with open(local_path, "rb") as f:
                    raw = f.read()
                break
        else:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                raw = resp.content

    compressed = _compress_image(raw)
    return base64.b64encode(compressed).decode()


MAX_RETRIES = 2  # 最多重试次数


async def _download_and_save(result_url: str, suffix: str) -> str:
    """Download API result and save to outputs/. Returns local URL path."""
    if result_url.startswith("http"):
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(result_url)
            resp.raise_for_status()
            result_bytes = resp.content
    else:
        result_bytes = base64.b64decode(result_url)

    output_id = str(uuid.uuid4())[:8]
    output_path = os.path.join(OUTPUT_DIR, f"{output_id}_{suffix}.jpg")
    with open(output_path, "wb") as f:
        f.write(result_bytes)
    return f"/outputs/{output_id}_{suffix}.jpg"


class JimengComposeRequest(BaseModel):
    tryon_image_url: str
    ref_image_url: str
    clothing_desc: str = "衣服"
    pose: str = ""  # empty = random


@router.post("/jimeng/compose")
async def jimeng_compose(req: JimengComposeRequest):
    """Scene composition: try-on result + reference background → AI scene image."""
    tryon_b64 = await _url_to_base64(req.tryon_image_url)
    ref_b64 = await _url_to_base64(req.ref_image_url)

    pose = req.pose or pick_random_pose()
    prompt = build_prompt(req.clothing_desc, pose)

    service = JimengService(access_key=VOLC_ACCESS_KEY, secret_key=VOLC_SECRET_KEY)
    try:
        for attempt in range(MAX_RETRIES + 1):
            try:
                result_url = await service.compose_scene(
                    tryon_b64=tryon_b64,
                    ref_b64=ref_b64,
                    prompt=prompt,
                )
                local_url = await _download_and_save(result_url, "scene")
                return {"url": local_url, "pose": pose}
            except Exception as e:
                if attempt < MAX_RETRIES:
                    logger.warning(f"jimeng compose attempt {attempt+1} failed: {e}, retrying...")
                    await asyncio.sleep(2)
                else:
                    raise
    finally:
        await service.close()


@router.get("/jimeng/poses")
async def get_poses():
    """Return the full pose library."""
    return {"poses": POSE_LIBRARY}


class JimengMainRequest(BaseModel):
    tryon_image_url: str       # 任意一张试穿图（作为衣服参考）
    ref_image_url: str         # 背景场景图
    clothing_desc: str = "衣服"
    num_people: int = 3        # 主图中放几个人
    count: int = 4             # 生成几张主图


@router.post("/jimeng/main")
async def jimeng_main(req: JimengMainRequest):
    """Generate main images sequentially to respect API concurrency limits."""
    tryon_b64 = await _url_to_base64(req.tryon_image_url)
    ref_b64 = await _url_to_base64(req.ref_image_url)

    service = JimengService(access_key=VOLC_ACCESS_KEY, secret_key=VOLC_SECRET_KEY)

    try:
        main_urls = []
        for i in range(req.count):
            arrangement = pick_random_arrangement()
            prompt = build_main_prompt(req.clothing_desc, req.num_people, arrangement)

            for attempt in range(MAX_RETRIES + 1):
                try:
                    result_url = await service.compose_scene(
                        tryon_b64=tryon_b64,
                        ref_b64=ref_b64,
                        prompt=prompt,
                        width=2048,
                        height=2048,
                    )
                    local_url = await _download_and_save(result_url, f"main_{i+1}")
                    main_urls.append(local_url)
                    break
                except Exception as e:
                    if attempt < MAX_RETRIES:
                        logger.warning(f"main image {i+1} attempt {attempt+1} failed: {e}, retrying...")
                        await asyncio.sleep(3)
                    else:
                        raise

            # 请求间隔，避免触发 API 并发限制
            if i < req.count - 1:
                await asyncio.sleep(2)

        return {"main_images": main_urls}
    finally:
        await service.close()
