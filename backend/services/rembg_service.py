import io
from rembg import remove, new_session
from PIL import Image


class RembgService:
    def __init__(self, model_name: str = "isnet-general-use"):
        self.session = new_session(model_name)
        print(f"[rembg] loaded model: {model_name}")

    def remove_background(self, image_bytes: bytes) -> bytes:
        """Remove background from image, return PNG with transparency."""
        input_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        output_image = remove(
            input_image,
            session=self.session,
            alpha_matting=True,
            alpha_matting_foreground_threshold=240,
            alpha_matting_background_threshold=10,
            alpha_matting_erode_size=10,
            post_process_mask=True,
        )
        buf = io.BytesIO()
        output_image.save(buf, format="PNG")
        return buf.getvalue()
