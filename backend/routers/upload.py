import os
import uuid

from fastapi import APIRouter, UploadFile, File, Query

router = APIRouter()

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    category: str = Query("skus", pattern="^(skus|models|backgrounds)$"),
):
    """Upload an image and return its serveable URL path."""
    ext = os.path.splitext(file.filename or "image.jpg")[1] or ".jpg"
    file_id = str(uuid.uuid4())
    filename = f"{file_id}{ext}"

    target_dir = os.path.join(UPLOAD_DIR, category)
    os.makedirs(target_dir, exist_ok=True)
    filepath = os.path.join(target_dir, filename)

    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    return {
        "id": file_id,
        "url": f"/uploads/{category}/{filename}",
        "filename": file.filename,
    }
