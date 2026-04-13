import os
import uuid
import base64

from fastapi import APIRouter, Request
from pydantic import BaseModel

import httpx

from services.gemini_service import GeminiImageService

router = APIRouter()

KLING_ACCESS_KEY = os.environ.get("KLING_ACCESS_KEY", "")
KLING_SECRET_KEY = os.environ.get("KLING_SECRET_KEY", "")

# Nano Banana Pro 配置（复用 jimeng.py 中的环境变量）
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "sk-yn3wTAHzJ1vlAMG2L1ofhMkRtsVWr9jAiKeo06R5ua3zdcPJ")
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://new.apipudding.com")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "[官逆C]Nano banana pro(大香蕉)")

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")

TRYON_PROMPT = (
    "Using the two provided images, create a photorealistic virtual try-on result.\n\n"

    "Task: Take the exact garment from Image 2 and dress the model from Image 1 in it, "
    "generating a natural, believable photograph as if the model was actually wearing this outfit "
    "during a professional photoshoot.\n\n"

    "Model preservation (from Image 1): "
    "The model's face, facial features, hairstyle, skin tone, and body proportions "
    "must remain completely identical. Do not alter the model's appearance in any way.\n\n"

    "Garment preservation (from Image 2): "
    "The clothing's design, silhouette, color, pattern/print, fabric texture, collar style, "
    "sleeve length, buttons, zipper, pockets, embroidery, and every decorative detail "
    "must be an exact match to Image 2. Treat this as a product photograph — "
    "the garment is the hero and must be reproduced with pixel-level accuracy.\n\n"

    "Fit and drape: The garment should look naturally worn — "
    "realistic wrinkles at the elbows and waist, proper fabric draping and gravity, "
    "no stiffness or floating fabric. The fit should match the garment's intended sizing.\n\n"

    "Composition: Full-body shot from head to toe, captured with an 85mm lens. "
    "Clean, simple background. Soft, even studio lighting. "
    "Professional children's fashion e-commerce photography quality."
)


class TryOnRequest(BaseModel):
    model_image_url: str   # 模特图 URL
    garment_image_url: str  # 衣服图 URL
    category: str = "tops"


async def _url_to_base64(url: str) -> str:
    """Fetch image from URL and return base64 string."""
    if url.startswith("/"):
        local_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), url.lstrip("/"))
        with open(local_path, "rb") as f:
            return base64.b64encode(f.read()).decode()

    for prefix in ("http://localhost:8000", "http://127.0.0.1:8000"):
        if url.startswith(prefix):
            local_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                url[len(prefix):].lstrip("/"),
            )
            with open(local_path, "rb") as f:
                return base64.b64encode(f.read()).decode()

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return base64.b64encode(resp.content).decode()


@router.post("/try-on")
async def virtual_try_on(req: TryOnRequest, request: Request):
    """虚拟试穿：使用 Nano Banana Pro 替代 Kling。"""
    model_b64 = await _url_to_base64(req.model_image_url)
    garment_b64 = await _url_to_base64(req.garment_image_url)

    service = GeminiImageService(
        api_key=GEMINI_API_KEY,
        base_url=GEMINI_BASE_URL,
        model=GEMINI_MODEL,
    )
    try:
        result_b64 = await service.generate_image(
            prompt=TRYON_PROMPT,
            ref_images_b64=[model_b64, garment_b64],
            max_retries=2,
        )

        result_bytes = base64.b64decode(result_b64)
        output_id = str(uuid.uuid4())
        output_path = os.path.join(OUTPUT_DIR, f"{output_id}_tryon.jpg")
        with open(output_path, "wb") as f:
            f.write(result_bytes)

        return {
            "id": output_id,
            "url": f"/outputs/{output_id}_tryon.jpg",
        }
    finally:
        await service.close()
