"""
图片工具 — 裁切、resize、列表、随机选取。

使用 Pillow 进行图片处理。
- crop_to_3x4: 裁切到 3:4（1080×1440）用于小红书笔记发布
- resize_for_xhs: 确保最短边 ≥ 800px，用于小红书上架
移植自 xhs-automation。
"""

import logging
import os
import random

logger = logging.getLogger("ai.image_utils")

IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
XHS_MIN_PX = 800  # 小红书上架图片最短边要求


def list_images(directory: str) -> list[str]:
    """列出目录中所有图片文件的完整路径。"""
    if not os.path.isdir(directory):
        return []
    files = []
    for f in sorted(os.listdir(directory)):
        ext = os.path.splitext(f)[1].lower()
        if ext in IMG_EXTS:
            files.append(os.path.join(directory, f))
    return files


def pick_random_image(directory: str, label: str = "图片") -> str:
    """从目录中随机选一张图片。"""
    if not os.path.isdir(directory):
        raise FileNotFoundError(f"{label}目录不存在: {directory}")
    files = list_images(directory)
    if not files:
        raise FileNotFoundError(f"{label}目录为空，请放入图片: {directory}")
    return random.choice(files)


def crop_to_3x4(src_path: str, dst_path: str = None) -> str:
    """裁切图片到 3:4 比例（1080×1440）。

    保持居中裁切，不拉伸变形。
    """
    try:
        from PIL import Image
    except ImportError:
        logger.warning("Pillow 未安装，跳过裁切")
        return src_path

    if not os.path.exists(src_path):
        raise FileNotFoundError(f"图片不存在: {src_path}")

    if dst_path is None:
        # 输出到同目录下的 xhs/ 子目录，避免和原图混在一起
        src_dir = os.path.dirname(src_path)
        xhs_dir = os.path.join(src_dir, "xhs")
        os.makedirs(xhs_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(src_path))[0]
        dst_path = os.path.join(xhs_dir, f"{base}.jpg")

    img = Image.open(src_path)
    w, h = img.size

    # 先确保短边至少 960px
    short_side = min(w, h)
    if short_side < 960:
        scale = 960 / short_side
        new_w = int(w * scale)
        new_h = int(h * scale)
        img = img.resize((new_w, new_h), Image.LANCZOS)
        w, h = img.size

    # 居中裁切 3:4
    target_ratio = 3 / 4
    src_ratio = w / h

    if src_ratio > target_ratio:
        # 图片太宽，裁左右
        crop_w = int(h * target_ratio)
        crop_h = h
        left = (w - crop_w) // 2
        top = 0
    else:
        # 图片太高，裁上下
        crop_w = w
        crop_h = int(w / target_ratio)
        left = 0
        top = (h - crop_h) // 2

    # 确保不越界
    crop_w = min(crop_w, w)
    crop_h = min(crop_h, h)

    img = img.crop((left, top, left + crop_w, top + crop_h))
    img = img.resize((1080, 1440), Image.LANCZOS)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    img.save(dst_path, "JPEG", quality=92)

    logger.info(f"图片已裁切 3:4: {dst_path} ({w}x{h} → 1080×1440)")
    return dst_path


def resize_for_xhs(image_path: str, target_px: int = XHS_MIN_PX) -> str:
    """确保图片最短边 ≥ target_px，不足则等比放大。
    使用 LANCZOS 插值，另存为 JPEG quality 90。
    返回处理后的路径（原图不满足时生成 .jpg 副本，否则返回原路径）。
    """
    try:
        from PIL import Image
    except ImportError:
        logger.warning("Pillow 未安装，跳过 resize")
        return image_path

    if not os.path.exists(image_path):
        return image_path

    img = Image.open(image_path)
    w, h = img.size
    min_side = min(w, h)

    if min_side >= target_px:
        img.close()
        return image_path  # 已满足，无需处理

    scale = target_px / min_side
    new_w = int(w * scale + 0.9999)  # Ceiling
    new_h = int(h * scale + 0.9999)

    img = img.resize((new_w, new_h), Image.LANCZOS)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")

    out_path = os.path.splitext(image_path)[0] + "_xhs.jpg"
    img.save(out_path, "JPEG", quality=90)
    img.close()

    logger.info(f"[resize] {os.path.basename(image_path)}: {w}x{h} → {new_w}x{new_h}")
    return out_path


def resize_images_batch(image_paths: list[str], target_px: int = XHS_MIN_PX) -> list[str]:
    """批量 resize，返回处理后的路径列表。"""
    return [resize_for_xhs(p, target_px) for p in image_paths]
