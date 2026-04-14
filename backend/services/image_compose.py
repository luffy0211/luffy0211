import io
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

DEFAULT_COMPOSE_SIZE = (1600, 1600)
FINAL_JPEG_QUALITY = 96

# ---------- Font paths ----------
_ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "fonts")
_FONT_CUTE = os.path.join(_ASSETS_DIR, "zcool_kuaile.ttf")   # 站酷快乐体（圆润可爱）
_FONT_BOLD = os.path.join(_ASSETS_DIR, "msyhbd.ttc")          # 微软雅黑 Bold（大气简约）
_FONT_NORMAL = os.path.join(_ASSETS_DIR, "simhei.ttf")        # 黑体（备选）


def _encode_final_image(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=FINAL_JPEG_QUALITY, optimize=True)
    return buf.getvalue()


def _resize_to_cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    target_w, target_h = size
    scale = max(target_w / img.width, target_h / img.height)
    resized = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    left = max(0, (resized.width - target_w) // 2)
    top = max(0, (resized.height - target_h) // 2)
    return resized.crop((left, top, left + target_w, top + target_h))


def create_white_bg_image(
    transparent_png_bytes: bytes,
    size: tuple[int, int] = DEFAULT_COMPOSE_SIZE,
    padding: float = 0.1,
) -> bytes:
    """
    Place a transparent-background product image on a white background.
    Centers the product with padding.
    """
    product = Image.open(io.BytesIO(transparent_png_bytes)).convert("RGBA")

    # Calculate padded area
    pad_px = int(min(size) * padding)
    target_w = size[0] - 2 * pad_px
    target_h = size[1] - 2 * pad_px

    # Resize product to fit within padded area, maintaining aspect ratio
    product.thumbnail((target_w, target_h), Image.LANCZOS)

    # Create white background
    bg = Image.new("RGBA", size, (255, 255, 255, 255))

    # Center the product
    x = (size[0] - product.width) // 2
    y = (size[1] - product.height) // 2
    bg.paste(product, (x, y), product)

    return _encode_final_image(bg)


def compose_product_on_background(
    transparent_png_bytes: bytes,
    background_bytes: bytes,
    size: tuple[int, int] = DEFAULT_COMPOSE_SIZE,
    padding: float = 0.08,
) -> bytes:
    """
    Composite a transparent product image onto a background.
    """
    product = Image.open(io.BytesIO(transparent_png_bytes)).convert("RGBA")
    bg = Image.open(io.BytesIO(background_bytes)).convert("RGBA")

    bg = _resize_to_cover(bg, size)

    # Resize product
    pad_px = int(min(size) * padding)
    target_w = size[0] - 2 * pad_px
    target_h = size[1] - 2 * pad_px
    product.thumbnail((target_w, target_h), Image.LANCZOS)

    # Center product on background
    x = (size[0] - product.width) // 2
    y = (size[1] - product.height) // 2
    bg.paste(product, (x, y), product)

    return _encode_final_image(bg)


def create_gradient_background(
    size: tuple[int, int] = DEFAULT_COMPOSE_SIZE,
    color_top: tuple[int, int, int] = (240, 240, 245),
    color_bottom: tuple[int, int, int] = (200, 200, 210),
) -> bytes:
    """Create a gradient background image using numpy for performance."""
    w, h = size
    # Create vertical gradient ratios (h,) -> (h, 1, 1) for broadcasting
    ratios = np.linspace(0, 1, h, dtype=np.float32).reshape(h, 1, 1)
    top = np.array(color_top, dtype=np.float32).reshape(1, 1, 3)
    bottom = np.array(color_bottom, dtype=np.float32).reshape(1, 1, 3)
    # Broadcast: (h, 1, 3) * (h, w, 3)
    gradient = (top * (1 - ratios) + bottom * ratios)
    # Expand to full width
    arr = np.broadcast_to(gradient, (h, w, 3)).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def resize_for_platform(
    image_bytes: bytes,
    platform: str = "taobao",
) -> bytes:
    """Resize image for specific e-commerce platform."""
    sizes = {
        "taobao": (800, 800),
        "jd": (800, 800),
        "pinduoduo": (750, 750),
        "douyin": (800, 800),
    }
    size = sizes.get(platform, (800, 800))

    img = Image.open(io.BytesIO(image_bytes))
    img = img.resize(size, Image.LANCZOS)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def compose_collage(
    tryon_images: list[bytes],
    background_bytes: bytes,
    size: tuple[int, int] = DEFAULT_COMPOSE_SIZE,
) -> bytes:
    """
    Place transparent person images onto a background in a natural layout.
    Supports 1-5 people with pre-designed layouts for each count.
    People are placed feet-aligned to bottom, evenly spaced horizontally.
    """
    bg = Image.open(io.BytesIO(background_bytes)).convert("RGBA")
    bg = _resize_to_cover(bg, size)

    count = len(tryon_images)
    if count == 0:
        buf = io.BytesIO()
        bg.convert("RGB").save(buf, format="JPEG", quality=95)
        return buf.getvalue()

    # Layout configs per person count
    # Each person: (scale, x_center_ratio, y_bottom_ratio)
    # scale = person height relative to canvas height
    # x_center_ratio = horizontal center position (0-1)
    # y_bottom_ratio = how far from bottom (0 = feet at very bottom)
    layout_options = {
        1: [
            [(0.75, 0.50, 0.02)],
        ],
        2: [
            [(0.70, 0.30, 0.02), (0.65, 0.70, 0.02)],
            [(0.65, 0.28, 0.02), (0.70, 0.72, 0.02)],
        ],
        3: [
            # 三人横排，中间稍大
            [(0.60, 0.18, 0.02), (0.68, 0.50, 0.00), (0.60, 0.82, 0.02)],
            # 三人错落，前一后二
            [(0.55, 0.25, 0.02), (0.55, 0.75, 0.02), (0.65, 0.50, 0.08)],
            # 三人自然站位
            [(0.62, 0.20, 0.03), (0.66, 0.52, 0.00), (0.58, 0.80, 0.05)],
        ],
        4: [
            [(0.55, 0.15, 0.02), (0.60, 0.38, 0.00), (0.58, 0.62, 0.01), (0.55, 0.85, 0.03)],
            [(0.52, 0.18, 0.04), (0.58, 0.42, 0.00), (0.56, 0.65, 0.02), (0.52, 0.88, 0.04)],
        ],
        5: [
            [(0.48, 0.12, 0.02), (0.52, 0.30, 0.00), (0.55, 0.50, 0.01),
             (0.52, 0.70, 0.00), (0.48, 0.88, 0.02)],
        ],
    }

    n = min(count, 5)
    options = layout_options.get(n, layout_options[3])
    layout = random.choice(options)

    imgs = tryon_images[:n]
    # Shuffle to vary which person goes where
    indices = list(range(len(imgs)))
    random.shuffle(indices)

    for slot_idx, (scale, x_center, y_bottom_offset) in enumerate(layout):
        img_idx = indices[slot_idx % len(indices)]
        person = Image.open(io.BytesIO(imgs[img_idx])).convert("RGBA")

        # Scale person
        target_h = int(size[1] * scale)
        aspect = person.width / person.height
        target_w = int(target_h * aspect)
        person = person.resize((target_w, target_h), Image.LANCZOS)

        # Position: center horizontally, align feet to bottom
        x = int(size[0] * x_center - target_w / 2)
        y = int(size[1] * (1.0 - y_bottom_offset) - target_h)

        # Clamp
        x = max(0, min(x, size[0] - target_w))
        y = max(0, min(y, size[1] - target_h))

        bg.paste(person, (x, y), person)

    return _encode_final_image(bg)


# ── 电商主图排版：左大右二小 ────────────────────────────────────────────────────

BG_COLOR = (245, 240, 232)  # 浅米色 #F5F0E8
STROKE_PX = 4               # 白色描边像素
PADDING = 16                 # 元素间距
RIGHT_GAP = 12               # 右侧两张图之间的间距


def _add_white_stroke(img: Image.Image, stroke: int = STROKE_PX) -> Image.Image:
    """给 RGBA 图片的可见区域添加白色描边。"""
    alpha = img.split()[3]
    # 扩展 alpha 通道作为描边蒙版
    expanded = alpha.filter(ImageFilter.MaxFilter(stroke * 2 + 1))
    # 创建白底 + 描边
    stroke_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    white = Image.new("RGBA", img.size, (255, 255, 255, 255))
    stroke_layer.paste(white, mask=expanded)
    stroke_layer.paste(img, mask=alpha)
    return stroke_layer


def _crop_upper_body(img: Image.Image, ratio: float = 0.82) -> Image.Image:
    """裁切上半身特写：取顶部 ratio 比例的区域。"""
    w, h = img.size
    crop_h = int(h * ratio)
    return img.crop((0, 0, w, crop_h))


def _fit_in_box(img: Image.Image, box_w: int, box_h: int) -> Image.Image:
    """等比缩放，使图片适应 box 尺寸，不超出。"""
    w, h = img.size
    scale = min(box_w / w, box_h / h)
    new_w = int(w * scale)
    new_h = int(h * scale)
    return img.resize((new_w, new_h), Image.LANCZOS)


def _crop_to_content(img: Image.Image) -> Image.Image:
    """裁切到非透明区域的 bounding box，去掉多余透明空间。"""
    bbox = img.getbbox()
    if bbox:
        return img.crop(bbox)
    return img


def compose_main_layout(
    person_images: list[bytes],
    size: tuple[int, int] = DEFAULT_COMPOSE_SIZE,
    hero_index: int = 0,
    mirror: bool = False,
) -> bytes:
    """
    电商主图排版：左侧大图特写 + 右侧两张小全身图。

    - person_images: 已抠图的透明 PNG 人物（至��� 1 张，最多取前 3 张）
    - hero_index: 哪张图放左侧大位
    - mirror: True 时左右镜像（大图在右）
    """
    canvas = Image.new("RGBA", size, (*BG_COLOR, 255))
    W, H = size

    n = len(person_images)
    if n == 0:
        buf = io.BytesIO()
        canvas.convert("RGB").save(buf, format="JPEG", quality=95)
        return buf.getvalue()

    # 打开所有人物图并裁切到内容区域（去掉多余透明空间）
    persons = [_crop_to_content(Image.open(io.BytesIO(b)).convert("RGBA")) for b in person_images[:3]]

    # 选 hero
    hero_idx = hero_index % len(persons)
    hero_img = persons[hero_idx]
    side_imgs = [p for i, p in enumerate(persons) if i != hero_idx]

    # 如果只有 1 张图，也用它当 hero 和右侧
    if not side_imgs:
        side_imgs = [hero_img]
    # 如果只有 2 张图（1 hero + 1 side），右侧重复使用
    if len(side_imgs) == 1:
        side_imgs = [side_imgs[0], side_imgs[0]]

    # ── 区域划分 ──
    left_w = int(W * 0.63)
    right_w = W - left_w - PADDING
    right_x = left_w + PADDING

    # ── 左侧大图：保留更多服装主体，避免过度裁到只剩上半身 ──
    hero_cropped = _crop_upper_body(hero_img, ratio=0.88)
    hero_fitted = _fit_in_box(hero_cropped, left_w - PADDING, H - PADDING * 2)
    hx = PADDING + (left_w - PADDING - hero_fitted.width) // 2
    hy = PADDING + max(0, (H - PADDING * 2 - hero_fitted.height) // 5)
    canvas.paste(hero_fitted, (hx, hy), hero_fitted)

    # ── 右侧两张小全身图（带白色描边）──
    slot_h = (H - PADDING * 2 - RIGHT_GAP) // 2

    for i, side in enumerate(side_imgs[:2]):
        stroked = _add_white_stroke(side, STROKE_PX)
        fitted = _fit_in_box(stroked, right_w - PADDING, slot_h)
        sx = right_x + (right_w - PADDING - fitted.width) // 2
        sy = PADDING + i * (slot_h + RIGHT_GAP) + (slot_h - fitted.height) // 2
        canvas.paste(fitted, (sx, sy), fitted)

    # ── 镜像 ──
    if mirror:
        canvas = canvas.transpose(Image.FLIP_LEFT_RIGHT)

    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


# ── 新版主图排版：场景半身 + 抠图全身 ─────────────────────────────────────────

def compose_hero_side_layout(
    scene_images: list[bytes],
    person_images: list[bytes],
    size: tuple[int, int] = DEFAULT_COMPOSE_SIZE,
    hero_index: int = 0,
    mirror: bool = False,
) -> bytes:
    """
    电商主图排版（参考抖音童装主图风格）：
    - 整张画布底层铺一张场景图（不模糊）作为统一背景
    - 一侧放一张场景图裁切到近景/半身，填满画布约 55% 宽度
    - 另一侧放 2 张抠图全身人物（带 4px 白边），叠在场景背景上
    - mirror 随机控制左右方向
    """
    W, H = size
    canvas = Image.new("RGBA", size, (255, 255, 255, 255))

    n_scenes = len(scene_images)
    n_persons = len(person_images)

    if n_scenes == 0 and n_persons == 0:
        return _encode_final_image(canvas)

    # ── 选择 hero 场景图 ──
    hero_idx = hero_index % max(n_scenes, 1)
    if n_scenes > 0:
        hero_scene = Image.open(io.BytesIO(scene_images[hero_idx])).convert("RGBA")
    else:
        hero_scene = Image.open(io.BytesIO(person_images[0])).convert("RGBA")

    # ── 底层：场景图铺满整个画布（不模糊，保留原始场景感） ──
    bg_full = _resize_to_cover(hero_scene.copy(), size)
    canvas = bg_full.convert("RGBA")

    # ── 选择 side 人物图 ──
    side_persons = []
    if n_persons > 0:
        indices = [i for i in range(n_persons) if i != hero_idx]
        if not indices:
            indices = list(range(n_persons))
        for i in range(2):
            idx = indices[i % len(indices)]
            person = Image.open(io.BytesIO(person_images[idx])).convert("RGBA")
            side_persons.append(_crop_to_content(person))
    elif n_scenes > 1:
        for i in range(2):
            idx = (hero_idx + 1 + i) % n_scenes
            person = Image.open(io.BytesIO(scene_images[idx])).convert("RGBA")
            side_persons.append(person)

    # ── 区域划分 ──
    hero_w = int(W * 0.55)
    side_w = W - hero_w

    # ── Hero 侧：场景原图裁切填满 ──
    hero_cropped = _resize_to_cover(hero_scene, (hero_w, H))
    hero_x = 0 if not mirror else side_w
    canvas.paste(hero_cropped, (hero_x, 0), hero_cropped)

    # ── Side 侧：2 张全身抠图 + 白边 ──
    side_x_start = hero_w if not mirror else 0

    if side_persons:
        gap = 12
        slot_h = (H - PADDING * 2 - gap) // 2
        side_area_w = side_w - PADDING * 2

        for i, person in enumerate(side_persons[:2]):
            stroked = _add_white_stroke(person, STROKE_PX)
            fitted = _fit_in_box(stroked, side_area_w, slot_h)
            sx = side_x_start + PADDING + (side_area_w - fitted.width) // 2
            sy = PADDING + i * (slot_h + gap) + (slot_h - fitted.height) // 2
            canvas.paste(fitted, (sx, sy), fitted)

    return _encode_final_image(canvas)


# ── 新版主图：直接用完整场景图拼版（不抠图、不调 AI）──────────────────────────

HERO_STROKE = 6             # 右侧小图白色描边


def _add_border(img: Image.Image, border: int, color=(255, 255, 255)) -> Image.Image:
    """给图片加纯色外边框。"""
    w, h = img.size
    new = Image.new("RGB", (w + border * 2, h + border * 2), color)
    new.paste(img.convert("RGB"), (border, border))
    return new


def compose_scene_hero(
    scene_images: list[bytes],
    size: tuple[int, int] = DEFAULT_COMPOSE_SIZE,
    hero_index: int = 0,
    mirror: bool = False,
) -> bytes:
    """
    电商主图拼版：直接使用完整场景图（不抠图、不调 AI）。

    - hero 场景图：裁切填满左侧 ~58% 宽度
    - 右侧放 2 张其它场景图缩略图（带白色描边），垂直排列
    - 完全保留场景图的人物和背景，零漂移

    Args:
        scene_images: 完整场景图 bytes 列表（至少 1 张）
        size: 输出尺寸 (w, h)
        hero_index: 哪张做 hero 大图
        mirror: True 时大图在右、小图在左
    """
    W, H = size
    canvas = Image.new("RGB", size, (255, 255, 255))

    n = len(scene_images)
    if n == 0:
        return _encode_final_image(canvas)

    # 打开所有场景图
    scenes = [Image.open(io.BytesIO(b)).convert("RGB") for b in scene_images]

    hero_idx = hero_index % n
    hero = scenes[hero_idx]
    sides = [s for i, s in enumerate(scenes) if i != hero_idx]

    # 如果只有 1 张图，hero 铺满整个画布
    if not sides:
        full = _resize_to_cover(hero, size)
        return _encode_final_image(full)

    # 保证右侧至少 2 张
    while len(sides) < 2:
        sides.append(sides[0])

    # ── 区域划分 ──
    hero_ratio = 0.58
    gap = 10  # hero 和右侧之间的间距

    hero_w = int(W * hero_ratio)
    side_total_w = W - hero_w - gap
    side_gap = 10  # 右侧两张图之间的间距
    side_h_each = (H - side_gap) // 2

    # ── Hero 大图：cover 裁切填满 ──
    hero_cropped = _resize_to_cover(hero, (hero_w, H))

    # ── 右侧小图：cover 裁切 + 白边 ──
    side_slots = []
    for i in range(2):
        side_img = sides[i % len(sides)]
        # 先算去掉描边后的可用空间
        inner_w = side_total_w - HERO_STROKE * 2
        inner_h = side_h_each - HERO_STROKE * 2
        fitted = _resize_to_cover(side_img, (inner_w, inner_h))
        bordered = _add_border(fitted, HERO_STROKE)
        side_slots.append(bordered)

    # ── 摆放 ──
    if not mirror:
        # hero 在左
        canvas.paste(hero_cropped, (0, 0))
        side_x = hero_w + gap
    else:
        # hero 在右
        canvas.paste(hero_cropped, (W - hero_w, 0))
        side_x = 0

    for i, slot in enumerate(side_slots):
        sy = i * (side_h_each + side_gap)
        # 居中放置
        sx = side_x + (side_total_w - slot.width) // 2
        sy_centered = sy + (side_h_each - slot.height) // 2
        canvas.paste(slot, (max(0, sx), max(0, sy_centered)))

    return _encode_final_image(canvas)


# =====================================================
# 主图文字叠加
# =====================================================

def _get_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Load Chinese font at given size. Default to cute round font."""
    # Priority: cute round font > bold > normal > system default
    for path in (_FONT_CUTE, _FONT_BOLD, _FONT_NORMAL):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                # Some fonts fail with path but work with BytesIO
                try:
                    with open(path, "rb") as f:
                        return ImageFont.truetype(io.BytesIO(f.read()), size)
                except Exception:
                    continue
    return ImageFont.load_default()


def overlay_hero_text(
    image_bytes: bytes,
    lines: list[str],
    position: str = "top-right",
    font_size: int = 0,
    offset_x: int = 0,
    offset_y: int = 0,
    abs_x: float = -1,
    abs_y: float = -1,
    text_color: tuple = (255, 255, 255),
    stroke_color: tuple = (0, 0, 0),
    stroke_width: int = 0,
    shadow: bool = True,
    line_spacing: float = 1.5,
) -> bytes:
    """
    在主图上叠加多行中文文字。

    支持两种定位模式：
    1. 象限模式（旧）：position + offset_x/y
    2. 绝对比例模式（新）：abs_x / abs_y 为 0~1 的比例值，
       表示文字块左上角在图片中的位置百分比。
       当 abs_x >= 0 且 abs_y >= 0 时优先使用此模式。

    Args:
        image_bytes: 原图 JPEG bytes
        lines: 文字行列表，如 ["春季新款", "舒适透气"]
        position: 文字位置 "top-right" | "top-left" | "bottom-right" | "bottom-left"
        font_size: 字号，0=自动(图宽的6%)
        offset_x: X 方向偏移像素（正=右移，负=左移）
        offset_y: Y 方向偏移像素（正=下移，负=上移）
        abs_x: 文字块左上角 X 比例 (0~1)，-1 表示不使用
        abs_y: 文字块左上角 Y 比例 (0~1)，-1 表示不使用
        text_color: 文字颜色 RGB
        stroke_color: 描边颜色 RGB
        stroke_width: 描边宽度，0=自动(字号的8%)
        shadow: 是否加投影
        line_spacing: 行距倍数
    """
    if not lines:
        return image_bytes

    import logging
    _logger = logging.getLogger(__name__)

    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    W, H = img.size

    _logger.info(f"overlay_hero_text: image={W}x{H}, abs_x={abs_x}, abs_y={abs_y}, font_size={font_size}")

    # Auto font size: ~6% of image width
    if font_size <= 0:
        font_size = max(36, int(W * 0.06))

    # Auto stroke width
    if stroke_width <= 0:
        stroke_width = max(2, int(font_size * 0.08))

    font = _get_font(font_size)

    # Create text overlay layer
    txt_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(txt_layer)

    # Measure text block
    line_height = int(font_size * line_spacing)

    use_absolute = abs_x >= 0 and abs_y >= 0
    _logger.info(f"overlay_hero_text: use_absolute={use_absolute}, font={_get_font(font_size).getname()}")

    if use_absolute:
        # Absolute positioning mode: abs_x/abs_y are 0~1 ratios
        start_x = int(W * abs_x)
        start_y = int(H * abs_y)
        align = "left"

        for i, line in enumerate(lines):
            y = start_y + i * line_height
            x = start_x

            if shadow:
                shadow_offset = max(2, font_size // 20)
                draw.text(
                    (x + shadow_offset, y + shadow_offset),
                    line, font=font, fill=(0, 0, 0, 120),
                )
            draw.text(
                (x, y), line, font=font,
                fill=text_color + (255,),
                stroke_width=stroke_width,
                stroke_fill=stroke_color + (255,),
            )
    else:
        # Legacy quadrant + offset mode
        total_text_h = line_height * len(lines)
        margin_x = int(W * 0.04)
        margin_y = int(H * 0.05)

        if "right" in position:
            anchor_x = W - margin_x
            align = "right"
        else:
            anchor_x = margin_x
            align = "left"

        if "top" in position:
            start_y = margin_y
        else:
            start_y = H - margin_y - total_text_h

        anchor_x += offset_x
        start_y += offset_y

        for i, line in enumerate(lines):
            y = start_y + i * line_height
            bbox = draw.textbbox((0, 0), line, font=font)
            text_w = bbox[2] - bbox[0]

            if align == "right":
                x = anchor_x - text_w
            else:
                x = anchor_x

            if shadow:
                shadow_offset = max(2, font_size // 20)
                draw.text(
                    (x + shadow_offset, y + shadow_offset),
                    line, font=font, fill=(0, 0, 0, 120),
                )
            draw.text(
                (x, y), line, font=font,
                fill=text_color + (255,),
                stroke_width=stroke_width,
                stroke_fill=stroke_color + (255,),
            )

    # Composite text onto image
    result = Image.alpha_composite(img, txt_layer)

    return _encode_final_image(result)
