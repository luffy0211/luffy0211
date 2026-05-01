"""
图片工具 — 裁切、列表、随机选取。

使用 Pillow 进行图片处理。裁切到 3:4（1080×1440）用于小红书笔记发布。
移植自 xhs-automation/note/pipeline/note-pipeline.js。
"""

import logging
import os
import random

logger = logging.getLogger("ai.image_utils")

IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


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
        base, ext = os.path.splitext(src_path)
        dst_path = f"{base}_3x4.jpg"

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
    img.save(dst_path, "JPEG", quality=92)

    logger.info(f"图片已裁切 3:4: {dst_path} ({w}x{h} → 1080×1440)")
    return dst_path
