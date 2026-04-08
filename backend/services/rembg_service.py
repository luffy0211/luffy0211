import io
from rembg import remove, new_session
from PIL import Image


class RembgService:
    def __init__(self, model_name: str = "u2net"):
        self.session = new_session(model_name)
        print(f"[rembg] loaded model: {model_name}")

    def remove_background(self, image_bytes: bytes) -> bytes:
        """Remove background from image, return PNG with transparency."""
        input_image = Image.open(io.BytesIO(image_bytes))
        output_image = remove(input_image, session=self.session)
        buf = io.BytesIO()
        output_image.save(buf, format="PNG")
        return buf.getvalue()
