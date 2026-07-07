"""Product 工厂 — 从采集数据构造 Product + OSS 首图上传"""
import base64
import logging
import os
import tempfile
from datetime import datetime
from typing import Optional

import httpx

from jvlang.models import Product

logger = logging.getLogger(__name__)


def build_product_from_crawl(
    data: dict,
    user_id: int,
    source: str,
    *,
    normalize: bool = False,
) -> Product:
    """从爬虫返回的 dict 构造 Product 对象。

    当 normalize=True 时，会调用 normalizer 清洗价格/季节/安全等级/年龄段。
    """
    title = data.get("title", "")
    price = data.get("price", "")
    season = data.get("season", "")
    safety_level = data.get("safety_level", "")
    height = data.get("height", "")

    if normalize:
        from jvlang.services.selection.normalizer import (
            normalize_price,
            extract_season,
            extract_safety_class,
            extract_age_range,
        )
        cleaned = normalize_price(price)
        price = str(cleaned) if cleaned else str(price)
        season = season or extract_season(title)
        safety_class, _ = extract_safety_class(title)
        safety_level = safety_class or safety_level
        height = extract_age_range(title) or height

    return Product(
        user_id=user_id,
        title=title,
        price=price,
        url=data.get("url", ""),
        style=data.get("style", ""),
        color=data.get("color", ""),
        season=season,
        material=data.get("material", ""),
        fabric=data.get("fabric", ""),
        safety_level=safety_level,
        height=height,
        gender=data.get("gender", ""),
        main_images=data.get("main_images", ""),
        sku_images=data.get("sku_images", ""),
        source=source,
        status="crawled",
        crawled_at=datetime.now(),
    )


async def upload_first_image_oss(
    product: Product,
    oss_b64: str = "",
    image_urls: Optional[list[str]] = None,
) -> Optional[str]:
    """将首图上传到 OSS，更新 product.oss_image_urls。返回 OSS URL 或 None。"""
    from jvlang.utils.oss_upload import upload_first_image as _oss_upload

    tmp_path = ""

    if oss_b64:
        try:
            img_data = base64.b64decode(oss_b64)
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                tmp.write(img_data)
                tmp_path = tmp.name
        except Exception:
            logger.exception("base64 解码失败 product=%s", product.id)
            return None
    elif image_urls:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(image_urls[0])
                resp.raise_for_status()
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                tmp.write(resp.content)
                tmp_path = tmp.name
        except Exception:
            logger.exception("首图下载失败 product=%s", product.id)
            return None
    else:
        return None

    try:
        oss_url = _oss_upload(tmp_path, product.id)
        if oss_url:
            product.oss_image_urls = oss_url
            logger.info("OSS ok: product=%s", product.id)
            return oss_url
    except Exception:
        logger.exception("OSS 上传失败 product=%s", product.id)
    finally:
        if tmp_path and os.path.isfile(tmp_path):
            os.unlink(tmp_path)

    return None


async def upload_bg_image_oss(
    product: Product,
    oss_b64: str = "",
    image_urls: Optional[list[str]] = None,
) -> Optional[str]:
    """将白底图（第6张）上传到 OSS，更新 product.bg_image_url。"""
    from jvlang.utils.oss_upload import upload_bg_image as _oss_upload

    tmp_path = ""

    if oss_b64:
        try:
            img_data = base64.b64decode(oss_b64)
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                tmp.write(img_data)
                tmp_path = tmp.name
        except Exception:
            logger.exception("白底图 base64 解码失败 product=%s", product.id)
            return None
    elif image_urls and len(image_urls) > 5:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(image_urls[5])
                resp.raise_for_status()
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                tmp.write(resp.content)
                tmp_path = tmp.name
        except Exception:
            logger.exception("白底图下载失败 product=%s", product.id)
            return None
    else:
        return None

    try:
        oss_url = _oss_upload(tmp_path, product.id)
        if oss_url:
            product.bg_image_url = oss_url
            logger.info("OSS bg ok: product=%s", product.id)
            return oss_url
    except Exception:
        logger.exception("OSS 白底图上传失败 product=%s", product.id)
    finally:
        if tmp_path and os.path.isfile(tmp_path):
            os.unlink(tmp_path)

    return None
