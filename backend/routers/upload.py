import os
import uuid

from fastapi import APIRouter, UploadFile, File, Query, HTTPException
from pydantic import BaseModel

from services.scene_splitter import split_scene

router = APIRouter()

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
BASE_DIR = os.path.dirname(os.path.dirname(__file__))
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
ALLOWED_MIME_PREFIXES = ("image/",)


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    category: str = Query("skus", pattern="^(skus|models|backgrounds|dance)$"),
):
    """Upload an image and return its serveable URL path."""
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="文件大小超过 10MB 限制")

    ext = os.path.splitext(file.filename or "image.jpg")[1].lower() or ".jpg"
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型: {ext}，允许: {', '.join(ALLOWED_EXTENSIONS)}")

    if file.content_type and not file.content_type.startswith(ALLOWED_MIME_PREFIXES):
        raise HTTPException(status_code=400, detail=f"不支持的 MIME 类型: {file.content_type}")

    file_id = str(uuid.uuid4())
    filename = f"{file_id}{ext}"

    target_dir = os.path.join(UPLOAD_DIR, category)
    os.makedirs(target_dir, exist_ok=True)
    filepath = os.path.join(target_dir, filename)

    with open(filepath, "wb") as f:
        f.write(content)

    return {
        "id": file_id,
        "url": f"/uploads/{category}/{filename}",
        "filename": file.filename,
    }


class SplitSceneRequest(BaseModel):
    image_url: str
    parent_id: str
    parent_label: str


@router.post("/upload/split-scene")
async def split_scene_endpoint(req: SplitSceneRequest):
    """Split a large scene image into sub-scene crops."""
    # Resolve URL to local path (support localhost, cpolar, custom domain, etc.)
    url = req.image_url
    if url.startswith(("http://", "https://")):
        from urllib.parse import urlparse
        url = urlparse(url).path
    local_path = os.path.normpath(os.path.join(BASE_DIR, url.lstrip("/")))

    if not local_path.startswith(os.path.normpath(BASE_DIR)):
        raise HTTPException(status_code=400, detail="非法路径")

    if not os.path.exists(local_path):
        raise HTTPException(status_code=404, detail="图片不存在")

    with open(local_path, "rb") as f:
        image_bytes = f.read()

    bg_dir = os.path.join(UPLOAD_DIR, "backgrounds")
    crops, grid = split_scene(image_bytes, req.parent_label, bg_dir)

    return {"crops": crops, "grid": grid}
