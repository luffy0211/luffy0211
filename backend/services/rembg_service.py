import io
from rembg import remove, new_session
from PIL import Image
import torch
from torchvision import transforms
from transformers import AutoModelForImageSegmentation


class RembgService:
    def __init__(self, model_name: str = "isnet-general-use"):
        self.session = new_session(model_name)
        print(f"[rembg] loaded model: {model_name}")

        # BiRefNet model (lazy loading) - fully open-source alternative
        self._birefnet_model = None
        # PyTorch 2.11.0+cu130 fully supports RTX 5090D (sm_120)
        self._device = 'cuda' if torch.cuda.is_available() else 'cpu'
        if torch.cuda.is_available():
            gpu_name = torch.cuda.get_device_name(0)
            gpu_cap = torch.cuda.get_device_capability(0)
            print(f"[BiRefNet] Using GPU: {gpu_name} (sm_{gpu_cap[0]}{gpu_cap[1]})")
        else:
            print(f"[BiRefNet] Using CPU mode (~15-30s per image)")

    def _load_birefnet_model(self):
        """Lazy load BiRefNet model"""
        if self._birefnet_model is None:
            print(f"[BiRefNet] Loading model on {self._device}...")
            self._birefnet_model = AutoModelForImageSegmentation.from_pretrained(
                'zhengpeng7/BiRefNet',
                trust_remote_code=True
            )
            # Convert to float32 to avoid dtype issues
            self._birefnet_model = self._birefnet_model.float()
            self._birefnet_model.to(self._device)
            self._birefnet_model.eval()
            print(f"[BiRefNet] Model loaded successfully")
        return self._birefnet_model

    def remove_background(self, image_bytes: bytes) -> bytes:
        """Remove background from image, return PNG with transparency."""
        input_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        output_image = remove(
            input_image,
            session=self.session,
            alpha_matting=True,
            alpha_matting_foreground_threshold=235,
            alpha_matting_background_threshold=12,
            alpha_matting_erode_size=4,
            post_process_mask=True,
        )
        buf = io.BytesIO()
        output_image.save(buf, format="PNG")
        return buf.getvalue()

    def remove_background_bria(self, image_bytes: bytes) -> bytes:
        """Remove background using BiRefNet (open-source), return transparent PNG"""
        try:
            # Load model
            model = self._load_birefnet_model()

            # Load and preprocess image
            image = Image.open(io.BytesIO(image_bytes)).convert('RGB')
            original_size = image.size

            image_size = (1024, 1024)
            transform_image = transforms.Compose([
                transforms.Resize(image_size),
                transforms.ToTensor(),
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
            ])

            # Inference
            input_images = transform_image(image).unsqueeze(0).to(self._device)

            # Convert to float32 to avoid dtype issues
            input_images = input_images.float()

            with torch.no_grad():
                preds = model(input_images)[-1].sigmoid().cpu()

            # Post-process
            pred = preds[0].squeeze()
            pred_pil = transforms.ToPILImage()(pred)
            mask = pred_pil.resize(original_size)

            # Apply transparent background
            image = Image.open(io.BytesIO(image_bytes)).convert('RGBA')
            image.putalpha(mask)

            # Convert to bytes
            buf = io.BytesIO()
            image.save(buf, format='PNG')
            return buf.getvalue()

        except Exception as e:
            print(f"[BiRefNet] Error: {e}, falling back to rembg")
            import traceback
            traceback.print_exc()
            return self.remove_background(image_bytes)
