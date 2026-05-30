"""主图感知哈希工具（去重用）"""
import hashlib
import io
import logging

logger = logging.getLogger(__name__)

try:
    from PIL import Image
    import imagehash
    HAS_IMAGEHASH = True
except ImportError:
    HAS_IMAGEHASH = False


def compute_phash_from_url(image_url: str) -> str:
    """从 URL 下载图片并计算 phash。不支持时返回 MD5 作为 fallback。"""
    if not HAS_IMAGEHASH:
        return _md5_fallback(image_url)
    try:
        import requests
        resp = requests.get(image_url, timeout=10)
        resp.raise_for_status()
        img = Image.open(io.BytesIO(resp.content))
        return str(imagehash.phash(img))
    except Exception as e:
        logger.warning(f"phash failed for {image_url[:80]}: {e}")
        return _md5_fallback(image_url)


def _md5_fallback(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()[:16]
