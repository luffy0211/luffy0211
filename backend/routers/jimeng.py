import os
import uuid
import base64
import io
import asyncio
import logging

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from PIL import Image

import httpx

from services.gemini_service import GeminiImageService
from utils.image_utils import url_to_base64, ensure_square_and_compress
from services.jimeng_service import (
    UNIVERSAL_POSES,
    DRESS_EXCLUSIVE_POSES,
    pick_random_style,
    build_prompt,
    build_main_prompt,
    build_white_bg_prompt,
    pick_random_arrangement,
)

router = APIRouter()
logger = logging.getLogger(__name__)

# ── Nano Banana Pro (Gemini) 配置（从 .env 读取）──
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://new.apipudding.com")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "")

# 保留旧的即梦配置作为兜底
VOLC_ACCESS_KEY = os.environ.get("VOLC_ACCESS_KEY", "")
VOLC_SECRET_KEY = os.environ.get("VOLC_SECRET_KEY", "")

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")

MAX_IMAGE_SIZE = 3072
MAX_FILE_BYTES = 10 * 1024 * 1024

# ── Prompts ──
AI_REMBG_PROMPT = (
    "Remove the background from this image completely, isolating only the person. "
    "Output the person on a fully transparent background (PNG with alpha channel). "
    "Preserve every detail of the subject: facial features, individual hair strands, "
    "clothing patterns, texture, shoes, and accessories must remain crisp and intact. "
    "The edges around the person should be clean and natural — "
    "no jagged artifacts, no color fringing, no remnant background colors bleeding in. "
    "Do not crop or resize the person. Maintain the complete full-body figure."
)

AI_SKU_WHITE_BG_PROMPT = (
    "Extract the garment from this image and create a clean e-commerce product flat-lay photograph. "
    "OUTPUT MUST BE SQUARE 1:1 ASPECT RATIO. "
    "Place the garment on a pure white background (RGB 255,255,255). "
    "Preserve every detail of the clothing exactly as it appears: "
    "the silhouette, color, pattern/print, fabric texture, collar, sleeves, buttons, "
    "pockets, stitching, embroidery, and all decorative elements must be pixel-accurate. "
    "The garment should be neatly laid out showing its natural shape and drape, "
    "as if photographed from above on a white seamless paper. "
    "Even, diffused studio lighting with no harsh shadows. "
    "Professional e-commerce catalog quality, sharp focus throughout."
)


def _detect_image_format(image_bytes: bytes) -> str:
    """Detect image format using PIL instead of deprecated imghdr."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        fmt = (img.format or "PNG").lower()
        return "jpg" if fmt == "jpeg" else fmt
    except Exception:
        return "png"


def _get_gemini_service() -> GeminiImageService:
    return GeminiImageService(
        api_key=GEMINI_API_KEY,
        base_url=GEMINI_BASE_URL,
        model=GEMINI_MODEL,
    )


def _resize_image(img: Image.Image, max_size: int) -> Image.Image:
    w, h = img.size
    if max(w, h) <= max_size:
        return img
    ratio = max_size / max(w, h)
    return img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)


MAX_RETRIES = 2
MAX_OUTPUT_BYTES = 3 * 1024 * 1024  # 3MB


async def _save_b64_image(image_b64: str, suffix: str) -> str:
    """Save base64 image data to outputs/. Center-crops to 1:1 and compresses < 3MB. Returns local URL path."""
    result_bytes = base64.b64decode(image_b64)

    # Post-process: square crop + size limit
    result_bytes = ensure_square_and_compress(result_bytes)

    ext = _detect_image_format(result_bytes)

    output_id = str(uuid.uuid4())[:8]
    filename = f"{output_id}_{suffix}.{ext}"
    output_path = os.path.join(OUTPUT_DIR, filename)
    with open(output_path, "wb") as f:
        f.write(result_bytes)
    return f"/outputs/{filename}"


async def _download_and_save(result_url: str, suffix: str) -> str:
    """Download API result, square-crop, compress < 3MB, save to outputs/. Returns local URL path."""
    if result_url.startswith("http"):
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(result_url)
            resp.raise_for_status()
            result_bytes = resp.content
    else:
        result_bytes = base64.b64decode(result_url)

    # Post-process: square crop + size limit
    result_bytes = ensure_square_and_compress(result_bytes)

    ext = _detect_image_format(result_bytes)

    output_id = str(uuid.uuid4())[:8]
    filename = f"{output_id}_{suffix}.{ext}"
    output_path = os.path.join(OUTPUT_DIR, filename)
    with open(output_path, "wb") as f:
        f.write(result_bytes)
    return f"/outputs/{filename}"


# =====================================================
# 所有接口都使用 Nano Banana Pro (Gemini)
# =====================================================

class JimengComposeRequest(BaseModel):
    tryon_image_url: str
    ref_image_url: str
    model_image_url: str = ""      # 原始模特照片，用于面部锚定
    clothing_desc: str = "衣服"
    category: str = "tops"         # 服装类别
    style: str = ""


@router.post("/jimeng/compose")
async def jimeng_compose(req: JimengComposeRequest):
    """Scene composition: try-on result + reference background (+ model face anchor) → AI scene image."""
    tryon_b64 = await url_to_base64(req.tryon_image_url)
    ref_b64 = await url_to_base64(req.ref_image_url)

    style = req.style or pick_random_style(req.category)
    prompt = build_prompt(req.clothing_desc, style)

    # Build reference image list: model face anchor (if provided) + try-on + background
    ref_images = []
    if req.model_image_url:
        model_b64 = await url_to_base64(req.model_image_url)
        ref_images.append(model_b64)
    ref_images.append(tryon_b64)
    ref_images.append(ref_b64)

    service = _get_gemini_service()
    try:
        result_b64 = await service.generate_image(
            prompt=prompt,
            ref_images_b64=ref_images,
            max_retries=MAX_RETRIES,
        )
        local_url = await _save_b64_image(result_b64, "scene")
        return {"url": local_url, "style": style}
    finally:
        await service.close()


@router.get("/jimeng/poses")
async def get_poses():
    """Return the interaction styles library."""
    return {"poses": UNIVERSAL_POSES + DRESS_EXCLUSIVE_POSES}


class JimengWhiteRequest(BaseModel):
    tryon_image_url: str
    clothing_desc: str = "衣服"


@router.post("/jimeng/white")
async def jimeng_white(req: JimengWhiteRequest):
    """Generate AI white-background ecommerce image from try-on result."""
    tryon_b64 = await url_to_base64(req.tryon_image_url)

    prompt = build_white_bg_prompt(req.clothing_desc)

    service = _get_gemini_service()
    try:
        result_b64 = await service.generate_image(
            prompt=prompt,
            ref_images_b64=[tryon_b64],
            max_retries=MAX_RETRIES,
        )
        local_url = await _save_b64_image(result_b64, "white")
        return {"url": local_url}
    finally:
        await service.close()


class JimengMainRequest(BaseModel):
    tryon_image_url: str
    ref_image_url: str
    clothing_desc: str = "衣服"
    category: str = "tops"  # tops, bottoms, suits, loungewear, dresses
    num_people: int = Field(default=3, ge=1, le=5)
    count: int = Field(default=4, ge=1, le=8)


@router.post("/jimeng/main")
async def jimeng_main(req: JimengMainRequest):
    """Generate main hero images using Nano Banana Pro."""
    tryon_b64 = await url_to_base64(req.tryon_image_url)
    ref_b64 = await url_to_base64(req.ref_image_url)

    service = _get_gemini_service()

    try:
        main_urls = []
        for i in range(req.count):
            arrangement = pick_random_arrangement()
            # 为每个人根据服装类别随机选择不同的动作
            poses = [pick_random_style(req.category) for _ in range(req.num_people)]
            prompt = build_main_prompt(req.clothing_desc, req.num_people, arrangement, poses)

            result_b64 = await service.generate_image(
                prompt=prompt,
                ref_images_b64=[tryon_b64, ref_b64],
                max_retries=MAX_RETRIES,
            )
            local_url = await _save_b64_image(result_b64, f"main_{i+1}")
            main_urls.append(local_url)

            if i < req.count - 1:
                await asyncio.sleep(2)

        return {"main_images": main_urls}
    finally:
        await service.close()


# ---------- 主图：多场景合并为一张 Hero ----------

# 主图 prompt 模板：只保留最稳定的"左大右2小"布局，4 张主图全用同一布局避免漂移
HERO_PROMPT_VARIANTS = [
    # 唯一变体: 经典左大右小
    (
        "Create a professional children's fashion e-commerce hero image. "
        "OUTPUT MUST BE SQUARE 1:1 ASPECT RATIO. ONE single cohesive photo, NOT a collage or split panels.\n\n"

        "REFERENCE IMAGES:\n"
        "- Image 1: FACE ANCHOR — the model's original face photo. ALL girls must have THIS EXACT face.\n"
        "- Image 2: HERO girl's scene (she wears the HERO outfit and stands in this background).\n"
        "- Image 3+: SUPPORTING girls' scenes (each wears her own outfit).\n\n"

        "LAYOUT:\n"
        "The HERO girl (from Image 2) is on the LEFT, taking ~60% of the frame width, "
        "shown from upper thighs up (large three-quarter shot), VERY LARGE and close to the camera — "
        "she should DOMINATE the image and her outfit details must be clearly visible. "
        "Her head should be near the TOP EDGE and her body fills most of the left half.\n\n"

        "EXACTLY 2 supporting girls are on the RIGHT as full-body shots. "
        "BOTH supporting girls must be the SAME HEIGHT — approximately 70% of the hero's height. "
        "Each supporting girl has a thin white outline border around her figure. "
        "CRITICAL: ALL supporting girls' feet MUST touch the VERY BOTTOM EDGE of the canvas — "
        "absolutely NO gap or empty space below their feet. Their shoe soles sit exactly on the bottom border.\n\n"

        "ABSOLUTE RULES:\n"
        "1. PEOPLE COUNT: EXACTLY 3 people total. 1 hero + 2 supporting = 3. Count before generating.\n"
        "2. FACE: Every girl = SAME Chinese little girl from Image 1. Same face shape, eyes, nose, lips. "
        "Only expression may differ. Must look authentically Chinese.\n"
        "3. CLOTHING: Each girl's outfit is COPIED exactly from her scene image — same color, pattern, "
        "collar, sleeves, buttons, pockets, hemline, decorations. Do NOT redesign or simplify.\n"
        "4. POSE: All girls STANDING UPRIGHT only. No spinning, sitting, crouching, or extreme bending. "
        "Clothing must hang naturally as in the scene images.\n"
        "5. SHOES: Every girl wears white sneakers or white canvas shoes. Never barefoot. "
        "All shoes must be the SAME style and color (white) for consistency.\n"
        "6. SIZE CONSISTENCY: The 2 supporting girls on the right must be the SAME SIZE as each other. "
        "Both should be 70% of the hero's height. No size variation between supporting girls.\n"
        "7. BACKGROUND: Use Image 2's scene background for the entire image. "
        "Do NOT add ANY objects, props, furniture, toys, plants, flowers, balloons, bags, "
        "or decorations that are NOT visible in Image 2. "
        "The background must be a FAITHFUL reproduction of Image 2's environment — "
        "NEVER hallucinate or invent background elements.\n"
        "8. HANDS: All girls' hands must be EMPTY. Do NOT add any props, accessories, bags, "
        "flowers, toys, or objects in their hands unless those items appear in the reference images.\n\n"

        "NEGATIVE PROMPT (things you must NEVER generate):\n"
        "- More than 3 people in the image\n"
        "- Fewer than 3 people in the image\n"
        "- Supporting girls of different heights/sizes\n"
        "- Bare feet or socks without shoes\n"
        "- Different shoe styles or colors between girls\n"
        "- Props or objects in hands (bags, toys, flowers, etc.)\n"
        "- Background objects not in Image 2 (furniture, plants, decorations)\n"
        "- Sitting, crouching, or non-standing poses\n"
        "- Gaps between feet and bottom edge\n\n"

        "Photography: 35mm wide-angle, children's fashion campaign, natural lighting, "
        "suitable for Douyin/Taobao main product listing."
    ),
]


class HeroMainRequest(BaseModel):
    scene_image_urls: list[str] = Field(..., min_length=1, max_length=10)  # SKU scene images (each has one girl in a scene)
    model_image_url: str = ""     # 模特原始照片，面部锚定
    clothing_desc: str = "衣服"   # 服装描述
    category: str = "tops"        # 服装类别
    count: int = Field(default=4, ge=1, le=8)  # how many hero images to generate


class HeroRegenerateRequest(BaseModel):
    """Regenerate a single hero image."""
    scene_image_urls: list[str] = Field(..., min_length=1, max_length=10)
    model_image_url: str = ""
    clothing_desc: str = "衣服"
    category: str = "tops"
    index: int = Field(default=0, ge=0, le=7)  # which hero (0-7) to regenerate


# ── Hero 生成核心函数 ──
async def _build_hero_ref_images(
    scene_b64_list: list[str],
    model_b64: str | None,
    index: int,
) -> list[str]:
    """
    Build reference image list for hero generation.

    Strategy to minimize drift (especially for image 4):
    - Image 1: face anchor (always the same)
    - Image 2: hero scene (always scene[0] for consistency)
    - Image 3+: FIXED 2 supporting scenes (always scene[1] and scene[2] if available)
    
    By using the SAME reference images for all 4 hero generations,
    we minimize drift and ensure consistency.

    Total ref images: 2-4 (face + hero + 0-2 support)
    """
    hero_scene = scene_b64_list[0]

    # Supporting scenes: ALWAYS use the first 2 available (no rotation)
    # This ensures all 4 hero images see the exact same reference images
    support_pool = scene_b64_list[1:] if len(scene_b64_list) > 1 else []
    support = support_pool[:2]  # Take first 2 only, no rotation

    ref_images = []
    if model_b64:
        ref_images.append(model_b64)
    ref_images.append(hero_scene)
    ref_images.extend(support)
    
    logger.info(f"Hero {index+1}: using {len(ref_images)} ref images (face={bool(model_b64)}, hero=1, support={len(support)})")
    return ref_images


async def _generate_single_hero(
    service,
    ref_images: list[str],
    index: int,
    max_attempts: int = 3,  # 增加到3次尝试
) -> str:
    """
    Generate one hero image with retry on failure.
    Each attempt uses the same prompt and refs for consistency.
    Includes validation to detect quality issues.
    
    Special handling for index 3 (4th image): extra validation and retries.
    """
    from utils.image_validator import ImageValidator
    
    # 第4张图使用增强的 prompt
    is_fourth_image = (index == 3)
    if is_fourth_image:
        # 为第4张图添加额外的约束
        prompt = HERO_PROMPT_VARIANTS[0] + (
            "\n\nEXTRA CRITICAL FOR THIS IMAGE:\n"
            "This is the 4th image in a series. You MUST maintain PERFECT consistency with the previous 3 images.\n"
            "COUNT CAREFULLY: Generate EXACTLY 3 people. Not 2, not 4, not 5. EXACTLY 3.\n"
            "If you are unsure, COUNT AGAIN before generating.\n"
            "1 HERO girl on the left + 2 SUPPORTING girls on the right = 3 TOTAL.\n"
            "Do NOT add any extra people, even partially visible in the background.\n"
            "Do NOT add the original model photo as a 4th person.\n"
            "The reference images are for COPYING clothing and face, NOT for adding extra people."
        )
    else:
        prompt = HERO_PROMPT_VARIANTS[0]
    
    validator = ImageValidator()
    
    # 第4张图使用更严格的验证
    min_confidence = 0.7 if is_fourth_image else 0.6

    last_err = None
    for attempt in range(max_attempts):
        try:
            logger.info(f"hero [{index+1}] attempt {attempt+1}/{max_attempts}, "
                        f"ref_count={len(ref_images)}, is_fourth={is_fourth_image}")
            result_b64 = await service.generate_image(
                prompt=prompt,
                ref_images_b64=ref_images,
                max_retries=MAX_RETRIES,
            )
            
            # 验证生成结果
            validation = validator.validate_hero_image(result_b64)
            logger.info(f"hero [{index+1}] validation: valid={validation['valid']}, "
                       f"confidence={validation['confidence']:.2f}, "
                       f"issues={validation['issues']}")
            
            # 如果验证通过或置信度足够高，接受结果
            if validation['valid'] or validation['confidence'] >= min_confidence:
                local_url = await _save_b64_image(result_b64, f"hero_{index+1}")
                logger.info(f"hero [{index+1}] attempt {attempt+1} succeeded: {local_url}")
                return local_url
            else:
                # 验证失败，记录并重试
                logger.warning(f"hero [{index+1}] attempt {attempt+1} validation failed: {validation['issues']}")
                if attempt < max_attempts - 1:
                    # 第4张图失败时等待更长时间再重试
                    wait_time = 8 if is_fourth_image else 5
                    await asyncio.sleep(wait_time)
                    continue
                else:
                    # 最后一次尝试，即使验证失败也保存
                    local_url = await _save_b64_image(result_b64, f"hero_{index+1}")
                    logger.warning(f"hero [{index+1}] final attempt with issues: {local_url}")
                    return local_url
                    
        except Exception as e:
            last_err = e
            logger.warning(f"hero [{index+1}] attempt {attempt+1} failed: {e}")
            if attempt < max_attempts - 1:
                wait_time = 8 if is_fourth_image else 5
                await asyncio.sleep(wait_time)

    raise RuntimeError(f"Hero {index+1} 生成失败 ({max_attempts} 次): {last_err}")


@router.post("/jimeng/hero-main")
async def jimeng_hero_main(req: HeroMainRequest):
    """Generate hero images by compositing all girls from scene images into one cohesive photo."""
    if len(req.scene_image_urls) < 1:
        return {"error": "At least 1 scene image required", "main_images": []}

    model_b64 = None
    if req.model_image_url:
        model_b64 = await url_to_base64(req.model_image_url)

    scene_b64_list = []
    for url in req.scene_image_urls:
        b64 = await url_to_base64(url)
        scene_b64_list.append(b64)

    service = _get_gemini_service()
    try:
        main_urls = []
        for i in range(req.count):
            ref_images = await _build_hero_ref_images(scene_b64_list, model_b64, i)
            url = await _generate_single_hero(service, ref_images, i)
            main_urls.append(url)
            if i < req.count - 1:
                await asyncio.sleep(3)
        return {"main_images": main_urls}
    finally:
        await service.close()


@router.post("/jimeng/hero-regenerate")
async def jimeng_hero_regenerate(req: HeroRegenerateRequest):
    """Regenerate a single hero image (for when one drifts)."""
    if len(req.scene_image_urls) < 1:
        return {"error": "At least 1 scene image required"}

    model_b64 = None
    if req.model_image_url:
        model_b64 = await url_to_base64(req.model_image_url)

    scene_b64_list = []
    for url in req.scene_image_urls:
        b64 = await url_to_base64(url)
        scene_b64_list.append(b64)

    service = _get_gemini_service()
    try:
        ref_images = await _build_hero_ref_images(scene_b64_list, model_b64, req.index)
        url = await _generate_single_hero(service, ref_images, req.index, max_attempts=3)
        return {"url": url, "index": req.index}
    finally:
        await service.close()


# ---------- AI 抠图 ----------

class JimengRembgRequest(BaseModel):
    image_url: str


@router.post("/jimeng/rembg")
async def jimeng_rembg(req: JimengRembgRequest):
    """Use Nano Banana Pro to remove background from an image."""
    image_b64 = await url_to_base64(req.image_url)

    service = _get_gemini_service()
    try:
        result_b64 = await service.generate_image(
            prompt=AI_REMBG_PROMPT,
            ref_images_b64=[image_b64],
            max_retries=MAX_RETRIES,
        )
        local_url = await _save_b64_image(result_b64, "ai_rembg")
        return {"url": local_url}
    finally:
        await service.close()


# ---------- SKU 衣服白底图 ----------

class JimengSkuWhiteRequest(BaseModel):
    image_url: str


@router.post("/jimeng/sku-white")
async def jimeng_sku_white(req: JimengSkuWhiteRequest):
    """Generate a clean white-background garment image using Nano Banana Pro."""
    image_b64 = await url_to_base64(req.image_url)

    service = _get_gemini_service()
    try:
        result_b64 = await service.generate_image(
            prompt=AI_SKU_WHITE_BG_PROMPT,
            ref_images_b64=[image_b64],
            max_retries=MAX_RETRIES,
        )
        local_url = await _save_b64_image(result_b64, "sku_white")
        return {"url": local_url}
    finally:
        await service.close()
