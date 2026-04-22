import os
import uuid
import io
import random
import zipfile
import base64
import logging

from fastapi import APIRouter, Request, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from services.image_compose import (
    create_white_bg_image,
    compose_product_on_background,
    create_gradient_background,
    compose_collage,
    compose_main_layout,
    compose_hero_side_layout,
    compose_scene_hero,
    resize_for_platform,
    overlay_hero_text,
)

router = APIRouter()
logger = logging.getLogger(__name__)

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")
BASE_DIR = os.path.dirname(os.path.dirname(__file__))
DEFAULT_OUTPUT_SIZE = 1600
ALLOWED_ROOTS = (
    os.path.realpath(os.path.join(BASE_DIR, "uploads")),
    os.path.realpath(os.path.join(BASE_DIR, "outputs")),
)


def _resolve_path(url: str) -> str:
    """Convert a URL (relative or absolute) to a safe local file path."""
    # Strip any host prefix (localhost, cpolar, custom domain, etc.)
    if url.startswith(("http://", "https://")):
        from urllib.parse import urlparse
        parsed = urlparse(url)
        url = parsed.path

    normalized = os.path.normpath(url.lstrip("/\\"))
    path = os.path.realpath(os.path.join(BASE_DIR, normalized))
    if not any(path == root or path.startswith(f"{root}{os.sep}") for root in ALLOWED_ROOTS):
        raise ValueError("invalid file path")
    return path


def _read_file(url: str) -> bytes:
    """Read a file from a URL path."""
    with open(_resolve_path(url), "rb") as f:
        return f.read()


def _save_output(data: bytes, name: str) -> str:
    """Save bytes to outputs dir, return URL path."""
    path = os.path.join(OUTPUT_DIR, name)
    with open(path, "wb") as f:
        f.write(data)
    return f"/outputs/{name}"


# ---------- Legacy single-SKU compose (kept for compatibility) ----------

class ComposeRequest(BaseModel):
    transparent_image_url: str
    background_urls: list[str] = []
    tryon_image_url: str = ""
    size_w: int = DEFAULT_OUTPUT_SIZE
    size_h: int = DEFAULT_OUTPUT_SIZE
    sku_name: str = "sku"


@router.post("/compose")
async def compose_images(req: ComposeRequest):
    """Compose a full set of images for one SKU."""
    transparent_bytes = _read_file(req.transparent_image_url)
    size = (req.size_w, req.size_h)
    results = []
    sku_id = str(uuid.uuid4())[:8]

    # White background
    white_bg = create_white_bg_image(transparent_bytes, size=size)
    url = _save_output(white_bg, f"{sku_id}_{req.sku_name}_white.jpg")
    results.append({"type": "white_bg", "url": url})

    # Gradient background
    gradient = create_gradient_background(size=size)
    composed = compose_product_on_background(transparent_bytes, gradient, size=size)
    url = _save_output(composed, f"{sku_id}_{req.sku_name}_gradient.jpg")
    results.append({"type": "gradient_bg", "url": url})

    # Custom backgrounds
    for i, bg_url in enumerate(req.background_urls):
        bg_path = _resolve_path(bg_url)
        if os.path.exists(bg_path):
            bg_bytes = _read_file(bg_url)
            composed = compose_product_on_background(transparent_bytes, bg_bytes, size=size)
            url = _save_output(composed, f"{sku_id}_{req.sku_name}_main{i+1}.jpg")
            results.append({"type": f"main_{i+1}", "url": url})

    if req.tryon_image_url:
        results.append({"type": "tryon", "url": req.tryon_image_url})

    return {"sku_id": sku_id, "images": results}


# ---------- Batch compose (new workflow) ----------

class BatchComposeRequest(BaseModel):
    tryon_image_urls: list[str]       # N 张试穿结果图 URL（去背景的模特穿衣图）
    transparent_image_urls: list[str]  # N 张去背景透明 SKU 图 URL
    background_url: str               # 统一背景图 URL
    size_w: int = DEFAULT_OUTPUT_SIZE
    size_h: int = DEFAULT_OUTPUT_SIZE


@router.post("/compose-batch")
async def compose_batch(req: BatchComposeRequest):
    """
    一次性批量生成：
    - 4 张主图：每张随机选 3 个试穿图，拼贴到背景上
    - 1 张白底图：随机取一个透明 SKU 图
    - N 张 SKU 展示图：每个透明 SKU 图合成到背景上
    """
    size = (req.size_w, req.size_h)
    batch_id = str(uuid.uuid4())[:8]

    # Read background image
    bg_bytes = _read_file(req.background_url)

    # Read all try-on images
    tryon_images_bytes = [_read_file(url) for url in req.tryon_image_urls]

    # Read all transparent SKU images
    transparent_images_bytes = [_read_file(url) for url in req.transparent_image_urls]

    results = {
        "batch_id": batch_id,
        "main_images": [],
        "white_bg": None,
        "sku_images": [],
    }

    # --- 4 main images (collage of 3 try-on images each) ---
    for i in range(4):
        if len(tryon_images_bytes) <= 3:
            selected = tryon_images_bytes[:]
        else:
            selected = random.sample(tryon_images_bytes, 3)

        collage = compose_collage(selected, bg_bytes, size=size)
        url = _save_output(collage, f"{batch_id}_main_{i+1}.jpg")
        results["main_images"].append(url)

    # --- 1 white background image (random SKU) ---
    if transparent_images_bytes:
        pick = random.choice(transparent_images_bytes)
        white = create_white_bg_image(pick, size=size)
        url = _save_output(white, f"{batch_id}_white.jpg")
        results["white_bg"] = url

    # --- N SKU display images (each transparent SKU on background) ---
    for i, transparent_bytes in enumerate(transparent_images_bytes):
        composed = compose_product_on_background(transparent_bytes, bg_bytes, size=size)
        url = _save_output(composed, f"{batch_id}_sku_{i+1}.jpg")
        results["sku_images"].append(url)

    return results


# ---------- Main images: extract people from try-on, collage onto background ----------

class MainImagesRequest(BaseModel):
    tryon_image_urls: list[str]  # N 张试穿结果图 URL
    background_url: str          # 背景图 URL
    count: int = 4               # 生成几张主图
    size_w: int = DEFAULT_OUTPUT_SIZE
    size_h: int = DEFAULT_OUTPUT_SIZE


@router.post("/compose-main")
async def compose_main_images(req: MainImagesRequest, request: Request):
    """
    从试穿结果图中抠出人物（rembg），随机选取并拼贴到背景上，生成 N 张主图。
    """
    rembg_service = request.app.state.rembg
    size = (req.size_w, req.size_h)
    batch_id = str(uuid.uuid4())[:8]

    bg_bytes = _read_file(req.background_url)

    # 抠出每张试穿图的人物（去背景）
    person_images = []
    for url in req.tryon_image_urls:
        tryon_bytes = _read_file(url)
        transparent_bytes = await rembg_service.async_remove_background(tryon_bytes)
        person_images.append(transparent_bytes)

    # 生成 N 张主图，每张随机选 3 个人物拼贴
    main_urls = []
    for i in range(req.count):
        if len(person_images) <= 3:
            selected = person_images[:]
        else:
            selected = random.sample(person_images, 3)

        collage = compose_collage(selected, bg_bytes, size=size)
        url = _save_output(collage, f"{batch_id}_main_{i+1}.jpg")
        main_urls.append(url)

    return {"batch_id": batch_id, "main_images": main_urls}


# ---------- Main layout: 左大右二小电商主图 ----------

class MainLayoutRequest(BaseModel):
    scene_image_urls: list[str]  # 即梦场景图 URL（带背景的模特图）
    count: int = 4               # 生成几张主图
    size_w: int = DEFAULT_OUTPUT_SIZE
    size_h: int = DEFAULT_OUTPUT_SIZE


@router.post("/compose-main-layout")
async def compose_main_layout_endpoint(req: MainLayoutRequest, request: Request):
    """
    从场景图中抠出人物，按电商主图排版：
    左侧放大展示服装主体 + 右侧两张缩小全身图（带白边）+ 浅米色底。
    通过轮换 hero 位置 + 镜像生成多张变体。
    """
    rembg_service = request.app.state.rembg
    size = (req.size_w, req.size_h)
    batch_id = str(uuid.uuid4())[:8]

    # 抠图：从场景图中提取透明人物
    person_images = []
    for url in req.scene_image_urls:
        scene_bytes = _read_file(url)
        transparent_bytes = await rembg_service.async_remove_background(scene_bytes)
        person_images.append(transparent_bytes)

    if not person_images:
        return {"batch_id": batch_id, "main_images": []}

    # 生成 count 张主图变体
    main_urls = []
    n_persons = len(person_images)
    for i in range(req.count):
        hero_index = i % n_persons
        mirror = (i // n_persons) % 2 == 1  # 交替镜像
        layout_img = compose_main_layout(
            person_images, size=size, hero_index=hero_index, mirror=mirror
        )
        url = _save_output(layout_img, f"{batch_id}_main_{i+1}.jpg")
        main_urls.append(url)

    return {"batch_id": batch_id, "main_images": main_urls}


# ---------- Hero-side layout: 场景半身 + 抠图全身 ----------

class HeroSideLayoutRequest(BaseModel):
    scene_image_urls: list[str]  # 即梦场景图 URL（带背景的模特图）
    count: int = 4               # 生成几张主图
    size_w: int = DEFAULT_OUTPUT_SIZE
    size_h: int = DEFAULT_OUTPUT_SIZE
    use_ai_rembg: bool = True    # 是否用 AI 抠图（默认 True）


@router.post("/compose-hero-side")
async def compose_hero_side_endpoint(req: HeroSideLayoutRequest, request: Request):
    """
    新版主图排版：
    - 一侧放一张场景图裁到半身，填满画布
    - 另一侧放 2 张抠图人物全身（带白边）
    - 每张主图随机 mirror 方向
    - use_ai_rembg=True 时用即梦 AI 抠图，否则用 rembg
    """
    size = (req.size_w, req.size_h)
    batch_id = str(uuid.uuid4())[:8]

    # 读取所有场景图
    scene_bytes_list = [_read_file(url) for url in req.scene_image_urls]

    if not scene_bytes_list:
        return {"batch_id": batch_id, "main_images": []}

    # 抠图：从场景图中提取透明人物
    person_images = []
    if req.use_ai_rembg:
        # 用即梦 AI 抠图
        import httpx
        from routers.jimeng import _url_to_base64, _download_and_save, AI_REMBG_PROMPT, VOLC_ACCESS_KEY, VOLC_SECRET_KEY, MAX_RETRIES
        from services.jimeng_service import JimengService
        from PIL import Image as PILImage

        service = JimengService(access_key=VOLC_ACCESS_KEY, secret_key=VOLC_SECRET_KEY)
        try:
            white_bg = PILImage.new("RGB", (512, 512), (255, 255, 255))
            buf = io.BytesIO()
            white_bg.save(buf, format="JPEG", quality=95)
            ref_b64 = base64.b64encode(buf.getvalue()).decode()

            for i, url in enumerate(req.scene_image_urls):
                logger.info(f"AI rembg for hero-side: {i+1}/{len(req.scene_image_urls)}")
                image_b64 = await _url_to_base64(url)
                for attempt in range(MAX_RETRIES + 1):
                    try:
                        result_url = await service.compose_scene(
                            tryon_b64=image_b64,
                            ref_b64=ref_b64,
                            prompt=AI_REMBG_PROMPT,
                            width=2048,
                            height=2048,
                        )
                        local_url = await _download_and_save(result_url, f"ai_rembg_{i}")
                        person_bytes = _read_file(local_url)
                        person_images.append(person_bytes)
                        break
                    except Exception as e:
                        if attempt < MAX_RETRIES:
                            logger.warning(f"AI rembg attempt {attempt+1} for image {i+1} failed: {e}")
                            import asyncio
                            await asyncio.sleep(3)
                        else:
                            # fallback to rembg
                            logger.warning(f"AI rembg failed for image {i+1}, falling back to rembg")
                            rembg_service = request.app.state.rembg
                            transparent_bytes = await rembg_service.async_remove_background(scene_bytes_list[i])
                            person_images.append(transparent_bytes)
        finally:
            await service.close()
    else:
        rembg_service = request.app.state.rembg
        for scene_bytes in scene_bytes_list:
            transparent_bytes = await rembg_service.async_remove_background(scene_bytes)
            person_images.append(transparent_bytes)

    # 生成 count 张主图变体
    main_urls = []
    n_scenes = len(scene_bytes_list)
    for i in range(req.count):
        hero_index = i % n_scenes
        mirror = random.random() > 0.5  # 随机左右方向
        layout_img = compose_hero_side_layout(
            scene_images=scene_bytes_list,
            person_images=person_images,
            size=size,
            hero_index=hero_index,
            mirror=mirror,
        )
        url = _save_output(layout_img, f"{batch_id}_hero_{i+1}.jpg")
        main_urls.append(url)

    return {"batch_id": batch_id, "main_images": main_urls}


# ---------- Scene hero: 场景图直拼主图（不抠图、不调 AI）----------

class SceneHeroRequest(BaseModel):
    scene_image_urls: list[str]  # 完整场景图 URL 列表
    count: int = 4
    size_w: int = DEFAULT_OUTPUT_SIZE
    size_h: int = DEFAULT_OUTPUT_SIZE


@router.post("/compose-scene-hero")
async def compose_scene_hero_endpoint(req: SceneHeroRequest):
    """
    用已确认的场景图直接拼版生成主图。
    不抠图、不调 AI，零人物漂移。
    """
    size = (req.size_w, req.size_h)
    batch_id = str(uuid.uuid4())[:8]

    scene_bytes_list = [_read_file(url) for url in req.scene_image_urls]

    if not scene_bytes_list:
        return {"batch_id": batch_id, "main_images": []}

    main_urls = []
    n_scenes = len(scene_bytes_list)
    for i in range(req.count):
        hero_index = i % n_scenes
        mirror = (i // n_scenes) % 2 == 1
        layout_img = compose_scene_hero(
            scene_bytes_list, size=size, hero_index=hero_index, mirror=mirror
        )
        url = _save_output(layout_img, f"{batch_id}_hero_{i+1}.jpg")
        main_urls.append(url)

    return {"batch_id": batch_id, "main_images": main_urls}


# ---------- Download ----------

class DownloadZipRequest(BaseModel):
    image_urls: list[str]
    labels: list[str] = []  # optional: meaningful names for each file


@router.post("/download-zip")
async def download_zip(req: DownloadZipRequest):
    """Package multiple images into a ZIP file for download.

    If labels are provided, uses them as filenames (e.g. "主图1.jpg").
    Otherwise falls back to original filenames.
    """
    buf = io.BytesIO()
    used_names: set[str] = set()

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, url in enumerate(req.image_urls):
            file_path = _resolve_path(url)
            if not os.path.exists(file_path):
                continue

            # Determine archive filename
            ext = os.path.splitext(file_path)[1] or ".jpg"
            if req.labels and i < len(req.labels):
                arc_name = f"{req.labels[i]}{ext}"
            else:
                arc_name = os.path.basename(file_path)

            # Deduplicate names
            base_name = arc_name
            counter = 1
            while arc_name in used_names:
                name_part = os.path.splitext(base_name)[0]
                arc_name = f"{name_part}_{counter}{ext}"
                counter += 1
            used_names.add(arc_name)

            zf.write(file_path, arc_name)

    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=sku_images.zip"},
    )


# ---------- Text overlay (post-processing) ----------

class OverlayTextRequest(BaseModel):
    image_url: str               # 要叠加文字的图片 URL
    texts: list[str]             # 要叠加的文字列表，如 ["春季新款", "舒适透气"]
    position: str = "top-right"  # top-right | top-left | bottom-right | bottom-left
    font_size: int = 0           # 字号，0=自动
    offset_x: int = 0            # X 方向偏移像素
    offset_y: int = 0            # Y 方向偏移像素
    abs_x: float = -1            # 文字块左上角 X 比例 (0~1)，-1=不使用
    abs_y: float = -1            # 文字块左上角 Y 比例 (0~1)，-1=不使用


@router.post("/overlay-text")
async def overlay_text(req: OverlayTextRequest):
    """
    在已有图片上叠加文字，生成新图（不修改原图）。
    返回新图的 URL。
    """
    if not req.texts:
        return {"url": req.image_url}

    logger.info(
        f"overlay-text: texts={req.texts}, abs_x={req.abs_x}, abs_y={req.abs_y}, "
        f"font_size={req.font_size}, image_url={req.image_url}"
    )

    # Read the original image
    src_bytes = _read_file(req.image_url)

    # Apply text overlay
    result_bytes = overlay_hero_text(
        src_bytes,
        req.texts,
        position=req.position,
        font_size=req.font_size,
        offset_x=req.offset_x,
        offset_y=req.offset_y,
        abs_x=req.abs_x,
        abs_y=req.abs_y,
    )

    # Save as new file (never overwrite original)
    output_id = str(uuid.uuid4())[:8]
    filename = f"{output_id}_text.jpg"
    url = _save_output(result_bytes, filename)

    return {"url": url}
