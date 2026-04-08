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
    Place 3 try-on images (with transparent bg) onto a background
    in a staggered free-form collage layout.
    """
    bg = Image.open(io.BytesIO(background_bytes)).convert("RGBA")
    bg = bg.resize(size, Image.LANCZOS)

    count = len(tryon_images)
    if count == 0:
        buf = io.BytesIO()
        bg.convert("RGB").save(buf, format="JPEG", quality=95)
        return buf.getvalue()

    # Define staggered positions for up to 3 images
    # Each slot: (scale_factor, x_ratio, y_ratio) — relative to canvas size
    layouts = [
        # Layout for 3 images: left-top, center-right, bottom-left
        [
            (0.50, 0.03, 0.02),
            (0.45, 0.50, 0.08),
            (0.48, 0.25, 0.45),
        ],
        # Alt layout: right-top, left-middle, center-bottom
        [
            (0.48, 0.48, 0.00),
            (0.45, 0.02, 0.20),
            (0.50, 0.30, 0.42),
        ],
        # Alt layout: center-top, left-bottom, right-bottom
        [
            (0.46, 0.25, 0.00),
            (0.44, 0.00, 0.40),
            (0.44, 0.50, 0.38),
        ],
        # Alt layout: diagonal
        [
            (0.48, 0.00, 0.00),
            (0.46, 0.28, 0.22),
            (0.48, 0.48, 0.42),
        ],
    ]

    layout = random.choice(layouts)

    for i, img_bytes in enumerate(tryon_images[:3]):
        person = Image.open(io.BytesIO(img_bytes)).convert("RGBA")

        slot = layout[i % len(layout)]
        scale, x_ratio, y_ratio = slot

        # Scale person image
        target_h = int(size[1] * scale)
        aspect = person.width / person.height
        target_w = int(target_h * aspect)
        person = person.resize((target_w, target_h), Image.LANCZOS)

        # Position
        x = int(size[0] * x_ratio)
        y = int(size[1] * y_ratio)

        # Clamp to canvas bounds
        x = min(x, size[0] - target_w)
        y = min(y, size[1] - target_h)
        x = max(0, x)
        y = max(0, y)

        bg.paste(person, (x, y), person)

    buf = io.BytesIO()
    bg.convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()
