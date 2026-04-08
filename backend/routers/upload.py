import os
import uuid

from fastapi import APIRouter, UploadFile, File

router = APIRouter()

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")


@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """Upload an image and return its serveable URL path."""
    ext = os.path.splitext(file.filename or "image.jpg")[1] or ".jpg"
    file_id = str(uuid.uuid4())
    filename = f"{file_id}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)

    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    return {
        "id": file_id,
        "url": f"/uploads/{filename}",
        "filename": file.filename,
    }
