import io
import asyncio
from rembg import remove, new_session
from PIL import Image
import torch
from torchvision import transforms
from transformers import AutoModelForImageSegmentation

# GPU 推理并发控制：同一时间只允许 1 个推理任务使用 GPU，防止 OOM
_gpu_semaphore = asyncio.Semaphore(1)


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

    async def async_remove_background(self, image_bytes: bytes) -> bytes:
        """Async version with GPU concurrency control."""
        async with _gpu_semaphore:
            return await asyncio.to_thread(self.remove_background, image_bytes)

    async def async_remove_background_bria(self, image_bytes: bytes, high_quality: bool = True) -> bytes:
        """Async version of BiRefNet removal with GPU concurrency control."""
        async with _gpu_semaphore:
            return await asyncio.to_thread(self.remove_background_bria, image_bytes, high_quality)

    def remove_background_bria(self, image_bytes: bytes, high_quality: bool = True) -> bytes:
        """
        Remove background using BiRefNet (open-source), return transparent PNG
        
        Args:
            image_bytes: Input image bytes
            high_quality: If True, use higher resolution and post-processing for better quality
        """
        try:
            # Load model
            model = self._load_birefnet_model()

            # Load and preprocess image
            image = Image.open(io.BytesIO(image_bytes)).convert('RGB')
            original_size = image.size

            # Use higher resolution for better quality
            image_size = (1024, 1024) if not high_quality else (2048, 2048)
            
            transform_image = transforms.Compose([
                transforms.Resize(image_size),
                transforms.ToTensor(),
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
            ])

            # Inference
            input_images = transform_image(image).unsqueeze(0).to(self._device)
            input_images = input_images.float()

            with torch.no_grad():
                preds = model(input_images)[-1].sigmoid().cpu()

            # Post-process mask
            pred = preds[0].squeeze()
            pred_pil = transforms.ToPILImage()(pred)
            
            # Resize mask back to original size with high-quality resampling
            mask = pred_pil.resize(original_size, Image.Resampling.LANCZOS)
            
            if high_quality:
                # Apply advanced post-processing for better edges
                import numpy as np
                from scipy import ndimage
                
                mask_array = np.array(mask).astype(np.float32) / 255.0
                
                # 1. Smooth edges slightly to reduce jaggedness
                mask_array = ndimage.gaussian_filter(mask_array, sigma=0.5)
                
                # 2. Apply adaptive thresholding to preserve fine details
                # Keep strong foreground (>0.8) and strong background (<0.2) as-is
                # Smooth the transition zone (0.2-0.8)
                mask_array = np.where(mask_array > 0.8, 1.0, mask_array)
                mask_array = np.where(mask_array < 0.2, 0.0, mask_array)
                
                # 3. Enhance edge contrast
                mask_array = np.clip(mask_array * 1.1, 0, 1)
                
                # Convert back to PIL
                mask = Image.fromarray((mask_array * 255).astype(np.uint8))

            # Apply transparent background
            image = Image.open(io.BytesIO(image_bytes)).convert('RGBA')
            image.putalpha(mask)

            # Convert to bytes
            buf = io.BytesIO()
            image.save(buf, format='PNG')
            
            # Clear GPU cache to prevent memory leak
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            
            return buf.getvalue()

        except Exception as e:
            print(f"[BiRefNet] Error: {e}, falling back to rembg")
            import traceback
            traceback.print_exc()
            
            # Clear GPU cache on error
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            
            return self.remove_background(image_bytes)
