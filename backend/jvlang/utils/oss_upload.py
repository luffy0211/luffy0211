"""OSS 图片上传 — 仅上传第一张主图到 OSS CDN，7天自动清理。"""
import logging
import os
import oss2
from datetime import datetime, timedelta

logger = logging.getLogger("oss_upload")

OSS_BUCKET_NAME = os.getenv("OSS_BUCKET", "jvlangai-downloads")
OSS_ENDPOINT = os.getenv("OSS_ENDPOINT", "https://oss-cn-hangzhou.aliyuncs.com")
OSS_PREFIX = "products"


def _get_credentials():
    return os.getenv("OSS_ACCESS_KEY_ID", ""), os.getenv("OSS_ACCESS_KEY_SECRET", "")


def _bucket():
    key, secret = _get_credentials()
    auth = oss2.Auth(key, secret)
    return oss2.Bucket(auth, OSS_ENDPOINT, OSS_BUCKET_NAME)


def _upload_image(local_path: str, product_id: int, suffix: str) -> str | None:
    """上传单张图片到 OSS。返回公网 URL。"""
    key, secret = _get_credentials()
    if not key or not secret:
        logger.warning("OSS credentials not configured, skipping upload")
        return None
    if not local_path or not os.path.isfile(local_path):
        return None
    try:
        ext = os.path.splitext(local_path)[1] or ".jpg"
        oss_key = f"{OSS_PREFIX}/{product_id}/{suffix}{ext}"
        _bucket().put_object_from_file(oss_key, local_path)
        url = f"https://{OSS_BUCKET_NAME}.oss-cn-hangzhou.aliyuncs.com/{oss_key}"
        logger.info(f"OSS upload ok: product={product_id} suffix={suffix}")
        return url
    except Exception as e:
        logger.error(f"OSS upload failed: product={product_id}, {e}")
        return None


def upload_first_image(local_path: str, product_id: int) -> str | None:
    """上传第一张主图到 OSS。返回公网 URL。"""
    return _upload_image(local_path, product_id, "main")


def upload_bg_image(local_path: str, product_id: int) -> str | None:
    """上传白底图到 OSS。返回公网 URL。"""
    return _upload_image(local_path, product_id, "bg")


def cleanup_old_images(before_days: int = 7) -> int:
    """清理 OSS 中超过 N 天的商品图片目录。返回删除的目录数。"""
    key, secret = _get_credentials()
    if not key or not secret:
        return 0
    cutoff = datetime.now() - timedelta(days=before_days)
    deleted = 0
    try:
        bucket = _bucket()
        # 列出 products/ 下所有文件，按日期分组删除
        objects = list(bucket.list_objects(prefix=f"{OSS_PREFIX}/", delimiter="/"))
        for obj in objects.object_list:
            # 跳过非产品目录的文件
            if not obj.key.startswith(f"{OSS_PREFIX}/"):
                continue
            try:
                last_modified_str = obj.last_modified
                # oss2 returns last_modified as int timestamp
                if isinstance(last_modified_str, int):
                    last_mod = datetime.fromtimestamp(last_modified_str)
                else:
                    last_mod = datetime.fromtimestamp(float(str(last_modified_str)))
                if last_mod < cutoff:
                    bucket.delete_object(obj.key)
                    deleted += 1
            except Exception:
                continue
    except Exception:
        return 0
    return deleted
