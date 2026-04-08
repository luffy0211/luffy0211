import io
import torch
from PIL import Image


class FluxService:
    def __init__(self):
        self.pipe = None
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

    def _load_model(self):
        if self.pipe is not None:
            return
        from diffusers import FluxPipeline

        print("[flux] loading Flux.1-dev model (this may take a few minutes)...")
        self.pipe = FluxPipeline.from_pretrained(
            "black-forest-labs/FLUX.1-dev",
            torch_dtype=torch.bfloat16,
        )
        self.pipe.to(self.device)
        # Enable memory optimizations
        self.pipe.enable_attention_slicing()
        print("[flux] model loaded successfully")

    def generate_background(
        self,
        prompt: str,
        width: int = 800,
        height: int = 800,
        num_inference_steps: int = 25,
        guidance_scale: float = 3.5,
    ) -> bytes:
        """Generate a background image from text prompt."""
        self._load_model()

        image = self.pipe(
            prompt=prompt,
            width=width,
            height=height,
            num_inference_steps=num_inference_steps,
            guidance_scale=guidance_scale,
        ).images[0]

        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return buf.getvalue()

    def unload(self):
        """Free GPU VRAM."""
        if self.pipe is not None:
            del self.pipe
            self.pipe = None
            torch.cuda.empty_cache()
            print("[flux] model unloaded, VRAM freed")
