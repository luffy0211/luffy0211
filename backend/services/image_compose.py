import io
import random
from PIL import Image, ImageDraw, ImageFilter


def create_white_bg_image(
    transparent_png_bytes: bytes,
    size: tuple[int, int] = (800, 800),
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

    buf = io.BytesIO()
    bg.convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def compose_product_on_background(
    transparent_png_bytes: bytes,
    background_bytes: bytes,
    size: tuple[int, int] = (800, 800),
    padding: float = 0.08,
) -> bytes:
    """
    Composite a transparent product image onto a background.
    """
    product = Image.open(io.BytesIO(transparent_png_bytes)).convert("RGBA")
    bg = Image.open(io.BytesIO(background_bytes)).convert("RGBA")

    # Resize background to target size
    bg = bg.resize(size, Image.LANCZOS)

    # Resize product
    pad_px = int(min(size) * padding)
    target_w = size[0] - 2 * pad_px
    target_h = size[1] - 2 * pad_px
    product.thumbnail((target_w, target_h), Image.LANCZOS)

    # Center product on background
    x = (size[0] - product.width) // 2
    y = (size[1] - product.height) // 2
    bg.paste(product, (x, y), product)

    buf = io.BytesIO()
    bg.convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def create_gradient_background(
    size: tuple[int, int] = (800, 800),
    color_top: tuple[int, int, int] = (240, 240, 245),
    color_bottom: tuple[int, int, int] = (200, 200, 210),
) -> bytes:
    """Create a gradient background image."""
    img = Image.new("RGB", size)
    pixels = img.load()
    for y in range(size[1]):
        ratio = y / size[1]
        r = int(color_top[0] * (1 - ratio) + color_bottom[0] * ratio)
        g = int(color_top[1] * (1 - ratio) + color_bottom[1] * ratio)
        b = int(color_top[2] * (1 - ratio) + color_bottom[2] * ratio)
        for x in range(size[0]):
            pixels[x, y] = (r, g, b)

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
    size: tuple[int, int] = (800, 800),
) -> bytes:
    """
    Place transparent person images onto a background in a natural layout.
    Supports 1-5 people with pre-designed layouts for each count.
    People are placed feet-aligned to bottom, evenly spaced horizontally.
    """
    bg = Image.open(io.BytesIO(background_bytes)).convert("RGBA")
    bg = bg.resize(size, Image.LANCZOS)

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

    buf = io.BytesIO()
    bg.convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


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


def _crop_upper_body(img: Image.Image, ratio: float = 0.65) -> Image.Image:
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
    size: tuple[int, int] = (800, 800),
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

    # ── 左侧大图：上半身特写 ──
    hero_cropped = _crop_upper_body(hero_img, ratio=0.7)
    hero_fitted = _fit_in_box(hero_cropped, left_w - PADDING, H - PADDING * 2)
    # 垂直居中偏上
    hx = PADDING + (left_w - PADDING - hero_fitted.width) // 2
    hy = PADDING + (H - PADDING * 2 - hero_fitted.height) // 3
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
