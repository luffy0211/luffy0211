import os
import uuid
import base64

from fastapi import APIRouter, Request
from pydantic import BaseModel

import httpx

router = APIRouter()

KLING_ACCESS_KEY = os.environ.get("KLING_ACCESS_KEY", "")
KLING_SECRET_KEY = os.environ.get("KLING_SECRET_KEY", "")

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")


class TryOnRequest(BaseModel):
    model_image_url: str   # 模特图 URL（后端可访问的 URL 或本地路径）
    garment_image_url: str  # 衣服图 URL
    category: str = "tops"


async def _url_to_base64(url: str) -> str:
    """Fetch image from URL and return base64 string."""
    # 本地路径（/uploads/xxx 或 /outputs/xxx）
    if url.startswith("/"):
        local_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), url.lstrip("/"))
        with open(local_path, "rb") as f:
            return base64.b64encode(f.read()).decode()

    # 带域名的本地路径
    for prefix in ("http://localhost:8000", "http://127.0.0.1:8000"):
        if url.startswith(prefix):
            local_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                url[len(prefix):].lstrip("/"),
            )
            with open(local_path, "rb") as f:
                return base64.b64encode(f.read()).decode()

    # 远程 URL
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return base64.b64encode(resp.content).decode()


@router.post("/try-on")
async def virtual_try_on(req: TryOnRequest, request: Request):
    """虚拟试穿：Kling Kolors API."""
    from services.kling_service import KlingService

    # 将图片转为 base64（Kling API 需要 base64）
    garment_b64 = await _url_to_base64(req.garment_image_url)
    model_b64 = await _url_to_base64(req.model_image_url)

    service = KlingService(access_key=KLING_ACCESS_KEY, secret_key=KLING_SECRET_KEY)
    try:
        result_url = await service.try_on_and_wait(
            garment_base64=garment_b64,
            model_base64=model_b64,
        )

        # 下载结果图到本地
        async with httpx.AsyncClient() as client:
            resp = await client.get(result_url)
            resp.raise_for_status()
            result_bytes = resp.content

        output_id = str(uuid.uuid4())
        output_path = os.path.join(OUTPUT_DIR, f"{output_id}_tryon.jpg")
        with open(output_path, "wb") as f:
            f.write(result_bytes)

        return {
            "id": output_id,
            "url": f"/outputs/{output_id}_tryon.jpg",
            "source_url": result_url,
        }
    finally:
        await service.close()
