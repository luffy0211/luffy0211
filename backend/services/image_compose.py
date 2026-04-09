import io
import random
from PIL import Image, ImageFilter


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
