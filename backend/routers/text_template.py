import os
import uuid
import base64
import asyncio
from pathlib import Path
from PIL import Image
import io
import httpx

from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field

from services.gemini_service import GeminiImageService

router = APIRouter(prefix="/text-template")

# Gemini 配置
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://new.apipudding.com")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "")

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")
TEMPLATE_DIR = os.path.join(OUTPUT_DIR, "template_library")
os.makedirs(TEMPLATE_DIR, exist_ok=True)

# 参考设计图路径
REFERENCE_IMAGE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "reference", "export.png")
os.makedirs(os.path.dirname(REFERENCE_IMAGE_PATH), exist_ok=True)


def build_template_prompt(text_lines: list[str], has_template: bool = False) -> str:
    """生成文字模板的提示词，参考 Image 1 的设计风格。"""
    text_content = "\n".join(f"- {line}" for line in text_lines)

    if has_template:
        return (
            f"You are a professional graphic designer. Your task is to recreate the EXACT design style "
            f"from the reference image (Image 1), but replace ONLY the text content.\n\n"
            f"NEW TEXT CONTENT:\n{text_content}\n\n"
            f"CRITICAL REQUIREMENTS:\n"
            f"1. COPY the exact design style from Image 1:\n"
            f"   - Same color palette and tones\n"
            f"   - Same typography hierarchy and font styles\n"
            f"   - Same decorative elements and layout\n"
            f"   - Same spacing and alignment\n"
            f"2. REPLACE only the text with the new content above\n"
            f"3. KEEP everything else identical to Image 1\n"
            f"4. Output: 1600x1600px PNG\n"
            f"5. Background: Any background is fine, it will be removed automatically\n\n"
            f"DO NOT:\n"
            f"- Change colors or design style\n"
            f"- Add new decorative elements\n"
            f"- Change the layout structure"
        )
    else:
        return (
            f"Create a premium promotional text design, "
            f"using the elegant design style from Image 1 as reference.\n\n"
            f"USER TEXT CONTENT:\n{text_content}\n\n"
            f"DESIGN STYLE (from Image 1):\n"
            f"- Elegant, sophisticated typography with perfect hierarchy\n"
            f"- Warm, sophisticated color palette (cream, soft tan, warm neutrals)\n"
            f"- Refined decorative elements: thin elegant lines and geometric accents\n"
            f"- Premium brand aesthetic\n"
            f"- Clear visual separation between text lines\n"
            f"- Professional spacing and alignment\n\n"
            f"INSTRUCTIONS:\n"
            f"- Match the visual style, color tone, and design sophistication of Image 1\n"
            f"- Replace only the TEXT with the user content above\n"
            f"- Keep the same elegant decorative approach and design language\n"
            f"- Maintain the same premium feel and color palette\n\n"
            f"STRICT REQUIREMENTS:\n"
            f"- Professional luxury brand quality\n"
            f"- Canvas: 1600x1600px\n"
            f"- DO NOT add cheap decorations, badges, or graphics\n"
            f"- Background will be removed automatically, so any background is fine"
        )


class GenerateTemplateRequest(BaseModel):
    text_lines: list[str] = Field(..., min_length=1, max_length=10)
    template_id: str = None  # Optional: reference template ID


@router.post("/generate")
async def generate_template(req: GenerateTemplateRequest, request: Request):
    """生成用户自定义文字的模板。"""

    # 加载参考图
    ref_images_b64 = []
    has_template = False

    # 如果提供了 template_id，加载对应模板作为参考
    if req.template_id:
        safe_id = os.path.basename(req.template_id)
        template_path = os.path.join(TEMPLATE_DIR, f"variant_{safe_id}.png")
        if os.path.exists(template_path):
            with open(template_path, "rb") as f:
                ref_images_b64.append(base64.b64encode(f.read()).decode())
            has_template = True

    # 如果没有模板或模板不存在，使用默认参考图
    if not ref_images_b64 and os.path.exists(REFERENCE_IMAGE_PATH):
        with open(REFERENCE_IMAGE_PATH, "rb") as f:
            ref_images_b64.append(base64.b64encode(f.read()).decode())

    if not ref_images_b64:
        raise HTTPException(status_code=404, detail="参考图不存在")

    service = GeminiImageService(
        api_key=GEMINI_API_KEY,
        base_url=GEMINI_BASE_URL,
        model=GEMINI_MODEL,
    )

    try:
        # 生成图片
        prompt = build_template_prompt(req.text_lines, has_template=has_template)
        result_b64 = await service.generate_image(
            prompt=prompt,
            ref_images_b64=ref_images_b64,
            max_retries=2,
            temperature=0.3,  # 降低随机性，提高一致性
        )

        result_bytes = base64.b64decode(result_b64)

        # 使用 BRIA RMBG 2.0 去除背景
        rembg_service = request.app.state.rembg
        transparent_bytes = await rembg_service.async_remove_background_bria(result_bytes)

        # 保存透明 PNG
        template_id = str(uuid.uuid4())[:8]
        filename = f"template_{template_id}.png"
        output_path = os.path.join(TEMPLATE_DIR, filename)

        with open(output_path, "wb") as f:
            f.write(transparent_bytes)

        # 验证 alpha 通道
        img = Image.open(output_path)
        has_alpha = "A" in img.getbands()

        return {
            "id": template_id,
            "url": f"/outputs/template_library/{filename}",
            "text": "\n".join(req.text_lines),
            "has_alpha": has_alpha
        }
    finally:
        await service.close()


@router.get("/list")
async def list_templates():
    """列出所有已生成的模板。"""
    templates = []

    if os.path.exists(TEMPLATE_DIR):
        for filename in sorted(os.listdir(TEMPLATE_DIR)):
            if filename.startswith("variant_") and filename.endswith(".png"):
                template_id = filename.replace("variant_", "").replace(".png", "")
                templates.append({
                    "id": template_id,
                    "url": f"/outputs/template_library/{filename}",
                    "preview": f"/outputs/template_library/{filename}"
                })

    return {"templates": templates}


class ApplyTemplateRequest(BaseModel):
    main_image_url: str
    template_url: str
    position_x: float = Field(default=0.5, ge=0, le=1)  # 0-1, center of template
    position_y: float = Field(default=0.15, ge=0, le=1)  # 0-1, near top
    scale: float = Field(default=0.4, ge=0.05, le=1.0)  # relative to main image width


@router.post("/apply")
async def apply_template(req: ApplyTemplateRequest):
    """将模板图片合成到主图上。"""
    try:
        # Helper function to load image from URL or local path
        def load_image(url: str) -> Image.Image:
            # Remove query parameters (e.g., ?t=123456)
            original_url = url
            url = url.split('?')[0]
            print(f"[DEBUG] load_image: {original_url} -> {url}")

            backend_dir = os.path.dirname(os.path.dirname(__file__))

            # Handle relative paths like "/outputs/..."
            if url.startswith("/"):
                local_path = os.path.normpath(os.path.join(backend_dir, url.lstrip("/")))
                if not local_path.startswith(os.path.normpath(backend_dir)):
                    raise ValueError(f"非法路径: {url}")
                return Image.open(local_path).convert("RGBA")
            elif url.startswith("http://localhost") or url.startswith("http://127.0.0.1"):
                # Local file - convert URL to file path
                path = url.split("://")[1].split("/", 1)[1] if "/" in url.split("://")[1] else ""
                local_path = os.path.normpath(os.path.join(backend_dir, path))
                if not local_path.startswith(os.path.normpath(backend_dir)):
                    raise ValueError(f"非法路径: {url}")
                return Image.open(local_path).convert("RGBA")
            else:
                # Remote file - download
                resp = httpx.get(url, timeout=10.0)
                resp.raise_for_status()
                return Image.open(io.BytesIO(resp.content)).convert("RGBA")

        # Load images
        main_img = load_image(req.main_image_url)
        template_img = load_image(req.template_url)

        # Calculate template size based on scale (scale is relative to main image width)
        main_w, main_h = main_img.size
        template_w = int(main_w * req.scale)
        template_h = int(template_img.height * (template_w / template_img.width))
        template_resized = template_img.resize((template_w, template_h), Image.Resampling.LANCZOS)

        # Calculate position (position_x/y is center of template, 0-1 range)
        paste_x = int(req.position_x * main_w - template_w / 2)
        paste_y = int(req.position_y * main_h - template_h / 2)
        
        print(f"[DEBUG] Main image size: {main_w}x{main_h}")
        print(f"[DEBUG] Template size: {template_w}x{template_h}")
        print(f"[DEBUG] Position: ({req.position_x}, {req.position_y}) -> paste at ({paste_x}, {paste_y})")

        # Composite
        result = main_img.copy()
        result.paste(template_resized, (paste_x, paste_y), template_resized)

        # Convert to RGB and save
        result_rgb = result.convert("RGB")
        result_id = str(uuid.uuid4())[:8]
        filename = f"{result_id}_with_template.jpg"
        output_path = os.path.join(OUTPUT_DIR, filename)
        result_rgb.save(output_path, "JPEG", quality=95)

        return {
            "success": True,
            "url": f"/outputs/{filename}"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
