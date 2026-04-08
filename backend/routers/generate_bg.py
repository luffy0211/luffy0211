import os
import uuid

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


class GenerateBgRequest(BaseModel):
    prompt: str
    width: int = 800
    height: int = 800
    steps: int = 25


@router.post("/generate-bg")
async def generate_background(req: GenerateBgRequest, request: Request):
    """Generate a background image using Flux (local GPU)."""
    from services.flux_service import FluxService

    # Lazy load flux model
    if request.app.state.flux is None:
        request.app.state.flux = FluxService()

    result_bytes = request.app.state.flux.generate_background(
        prompt=req.prompt,
        width=req.width,
        height=req.height,
        num_inference_steps=req.steps,
    )

    output_id = str(uuid.uuid4())
    output_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "outputs", f"{output_id}_bg.png"
    )
    with open(output_path, "wb") as f:
        f.write(result_bytes)

    return {
        "id": output_id,
        "url": f"/outputs/{output_id}_bg.png",
    }
