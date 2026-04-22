import os
import uuid

from fastapi import APIRouter, UploadFile, File, Request

router = APIRouter()


@router.post("/remove-bg")
async def remove_background(request: Request, file: UploadFile = File(...)):
    """Remove background from uploaded image, return transparent PNG."""
    image_bytes = await file.read()
    rembg_service = request.app.state.rembg
    result_bytes = await rembg_service.async_remove_background(image_bytes)

    # Save result
    output_id = str(uuid.uuid4())
    output_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "outputs", f"{output_id}_nobg.png"
    )
    with open(output_path, "wb") as f:
        f.write(result_bytes)

    return {
        "id": output_id,
        "url": f"/outputs/{output_id}_nobg.png",
    }
