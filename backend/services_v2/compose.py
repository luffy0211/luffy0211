"""楼层图垂直拼接成详情页长图。"""
from __future__ import annotations

import io
import os
from PIL import Image


def compose_long_image(image_paths: list[str], target_width: int = 1200, padding: int = 0, bg_color: str = "#ffffff") -> bytes:
    """把多张楼层图垂直拼成一张长图 JPEG,返回 bytes。
    - 所有图片等比缩放到 target_width
    - padding 是楼层之间的像素间距
    """
    imgs = []
    for p in image_paths:
        if not os.path.isfile(p):
            continue
        try:
            img = Image.open(p).convert("RGB")
            # 等比缩放
            ratio = target_width / img.width
            new_h = int(img.height * ratio)
            img = img.resize((target_width, new_h), Image.LANCZOS)
            imgs.append(img)
        except Exception as e:
            print(f"[compose] 跳过 {p}: {e}")
            continue

    if not imgs:
        raise RuntimeError("无有效图片可拼接")

    total_h = sum(im.height for im in imgs) + padding * (len(imgs) - 1)
    canvas = Image.new("RGB", (target_width, total_h), bg_color)
    y = 0
    for im in imgs:
        canvas.paste(im, (0, y))
        y += im.height + padding

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=92, optimize=True)
    return buf.getvalue()
