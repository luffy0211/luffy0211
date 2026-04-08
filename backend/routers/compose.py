import os
import uuid
import io
import zipfile

from fastapi import APIRouter, Request, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from services.image_compose import (
    create_white_bg_image,
    compose_product_on_background,
    create_gradient_background,
    resize_for_platform,
)

router = APIRouter()

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")


class ComposeRequest(BaseModel):
    transparent_image_url: str  # URL path like /outputs/xxx_nobg.png
    background_urls: list[str] = []  # URLs of background images
    tryon_image_url: str = ""  # URL of try-on result
    size_w: int = 800
    size_h: int = 800
    sku_name: str = "sku"


@router.post("/compose")
async def compose_images(req: ComposeRequest):
    """
    Compose a full set of images for one SKU:
    - White background SKU image
    - Main images with various backgrounds
    """
    # Read the transparent product image
    transparent_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        req.transparent_image_url.lstrip("/"),
    )
    with open(transparent_path, "rb") as f:
        transparent_bytes = f.read()

    size = (req.size_w, req.size_h)
    results = []
    sku_id = str(uuid.uuid4())[:8]

    # 1. White background SKU image
    white_bg = create_white_bg_image(transparent_bytes, size=size)
    white_bg_name = f"{sku_id}_{req.sku_name}_white.jpg"
    white_bg_path = os.path.join(OUTPUT_DIR, white_bg_name)
    with open(white_bg_path, "wb") as f:
        f.write(white_bg)
    results.append({"type": "white_bg", "url": f"/outputs/{white_bg_name}"})

    # 2. Gradient background
    gradient = create_gradient_background(size=size)
    gradient_composed = compose_product_on_background(transparent_bytes, gradient, size=size)
    gradient_name = f"{sku_id}_{req.sku_name}_gradient.jpg"
    with open(os.path.join(OUTPUT_DIR, gradient_name), "wb") as f:
        f.write(gradient_composed)
    results.append({"type": "gradient_bg", "url": f"/outputs/{gradient_name}"})

    # 3. Compose with provided backgrounds
    for i, bg_url in enumerate(req.background_urls):
        bg_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            bg_url.lstrip("/"),
        )
        if os.path.exists(bg_path):
            with open(bg_path, "rb") as f:
                bg_bytes = f.read()
            composed = compose_product_on_background(transparent_bytes, bg_bytes, size=size)
            name = f"{sku_id}_{req.sku_name}_main{i+1}.jpg"
            with open(os.path.join(OUTPUT_DIR, name), "wb") as f:
                f.write(composed)
            results.append({"type": f"main_{i+1}", "url": f"/outputs/{name}"})

    # 4. Include try-on image if provided
    if req.tryon_image_url:
        results.append({"type": "tryon", "url": req.tryon_image_url})

    return {"sku_id": sku_id, "images": results}


def _to_local_path(url: str) -> str:
    """Strip domain prefix from URL to get a relative path."""
    for prefix in ("http://localhost:8000", "http://127.0.0.1:8000"):
        if url.startswith(prefix):
            return url[len(prefix):]
    return url


@router.post("/download-zip")
async def download_zip(image_urls: list[str]):
    """Package multiple images into a ZIP file for download."""
    buf = io.BytesIO()
    base_dir = os.path.dirname(os.path.dirname(__file__))

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for url in image_urls:
            relative = _to_local_path(url)
            file_path = os.path.join(base_dir, relative.lstrip("/"))
            if os.path.exists(file_path):
                zf.write(file_path, os.path.basename(file_path))

    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=sku_images.zip"},
    )
