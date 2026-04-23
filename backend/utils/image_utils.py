import os
import base64
import io
import logging
from typing import Optional

import httpx
from PIL import Image

logger = logging.getLogger(__name__)

MAX_IMAGE_SIZE = 3072
MAX_FILE_BYTES = 10 * 1024 * 1024

_BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))
_LOCAL_PREFIXES = ("/uploads/", "/outputs/", "/assets/")


def _try_resolve_local(url: str) -> Optional[str]:
    """Try to resolve a URL to a local file path.

    Handles: relative paths (/uploads/...), localhost URLs, cpolar URLs,
    custom domain URLs - any URL whose path starts with known local prefixes.
    """
    path = url
    if url.startswith(("http://", "https://")):
        from urllib.parse import urlparse
        path = urlparse(url).path

    if path.startswith("/"):
        # Check if it's a known local path
        if any(path.startswith(p) for p in _LOCAL_PREFIXES):
            return os.path.join(_BACKEND_DIR, path.lstrip("/"))

    return None


def normalize_image(image_bytes: bytes) -> bytes:
    """Preserve original bytes when possible; only recompress if oversized."""
    if len(image_bytes) <= MAX_FILE_BYTES:
        return image_bytes

    img = Image.open(io.BytesIO(image_bytes))
    has_alpha = "A" in img.getbands()

    if has_alpha:
        img = _resize_image(img.convert("RGBA"), MAX_IMAGE_SIZE)
        for compress_level in (1, 3, 6, 9):
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True, compress_level=compress_level)
            if buf.tell() <= MAX_FILE_BYTES:
                return buf.getvalue()
    else:
        img = _resize_image(img.convert("RGB"), MAX_IMAGE_SIZE)
        for quality in (96, 94, 92, 90, 88, 85):
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            if buf.tell() <= MAX_FILE_BYTES:
                return buf.getvalue()

    buf = io.BytesIO()
    if has_alpha:
        img.save(buf, format="PNG", optimize=True, compress_level=9)
    else:
        img.save(buf, format="JPEG", quality=85, optimize=True)
    return buf.getvalue()


def _resize_image(img: Image.Image, max_size: int) -> Image.Image:
    w, h = img.size
    if max(w, h) <= max_size:
        return img
    ratio = max_size / max(w, h)
    return img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)


async def url_to_base64(url: str, max_retries: int = 3) -> str:
    """Fetch image from URL and return base64 string with retry logic."""
    # Handle any URL pointing to our own server (localhost, cpolar, custom domain, etc.)
    local_path = _try_resolve_local(url)
    if local_path and os.path.exists(local_path):
        with open(local_path, "rb") as f:
            raw = f.read()
        normalized = normalize_image(raw)
        return base64.b64encode(normalized).decode()

    # Fetch remote URL with retry
    last_error = None
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                raw = resp.content
                normalized = normalize_image(raw)
                return base64.b64encode(normalized).decode()
        except Exception as e:
            last_error = e
            logger.warning(f"url_to_base64 attempt {attempt + 1}/{max_retries} failed: {e}")
            if attempt < max_retries - 1:
                import asyncio
                await asyncio.sleep(2 ** attempt)  # Exponential backoff

    raise RuntimeError(f"Failed to fetch image from {url} after {max_retries} attempts: {last_error}")


def ensure_square_and_compress(image_bytes: bytes, max_bytes: int = 3 * 1024 * 1024, use_webp: bool = True) -> bytes:
    """Post-process: center-crop to 1:1 square and compress to target size using WebP for better quality."""
    img = Image.open(io.BytesIO(image_bytes))
    w, h = img.size

    # Center-crop to square
    if w != h:
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        img = img.crop((left, top, left + side, top + side))

    has_alpha = "A" in img.getbands()

    # Try WebP first (better compression)
    if use_webp:
        try:
            buf = io.BytesIO()
            img.save(buf, format="WEBP", quality=95, method=6)
            if buf.tell() <= max_bytes:
                return buf.getvalue()

            # Progressive quality reduction for WebP
            for quality in (90, 85, 80, 75):
                buf = io.BytesIO()
                img.save(buf, format="WEBP", quality=quality, method=6)
                if buf.tell() <= max_bytes:
                    return buf.getvalue()
        except Exception as e:
            logger.warning(f"WebP compression failed: {e}, falling back to JPEG/PNG")

    # Fallback to JPEG/PNG
    if has_alpha:
        # PNG: reduce resolution if needed
        for max_dim in (2048, 1600, 1200, 1024):
            if img.size[0] > max_dim:
                img = img.resize((max_dim, max_dim), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True, compress_level=9)
            if buf.tell() <= max_bytes:
                return buf.getvalue()
    else:
        img = img.convert("RGB")
        # JPEG: reduce quality, then resolution
        for quality in (95, 92, 88, 85, 80, 75):
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            if buf.tell() <= max_bytes:
                return buf.getvalue()

        for max_dim in (2048, 1600, 1200, 1024):
            if img.size[0] > max_dim:
                img = img.resize((max_dim, max_dim), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85, optimize=True)
            if buf.tell() <= max_bytes:
                return buf.getvalue()

    # Final fallback
    buf = io.BytesIO()
    if has_alpha:
        img.save(buf, format="PNG", optimize=True, compress_level=9)
    else:
        img.save(buf, format="JPEG", quality=75, optimize=True)
    return buf.getvalue()
