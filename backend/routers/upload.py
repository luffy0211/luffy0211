import os
import uuid

from fastapi import APIRouter, UploadFile, File, Query, HTTPException

router = APIRouter()

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    category: str = Query("skus", pattern="^(skus|models|backgrounds)$"),
):
    """Upload an image and return its serveable URL path."""
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="文件大小超过 10MB 限制")

    ext = os.path.splitext(file.filename or "image.jpg")[1] or ".jpg"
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
