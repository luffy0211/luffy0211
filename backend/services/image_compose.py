import io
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
