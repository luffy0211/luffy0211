"""
测试：每张 SKU 场景图 → 裁剪到半身 → 人物在左/右侧 → 整个画布铺满背景（无白边）
"""
import os
import io
from PIL import Image

SCENE_DIR = r"C:\Users\Administrator\Pictures\主图"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

SIZE = (1600, 1600)
W, H = SIZE


def _resize_to_cover(img, size):
    """等比缩放并居中裁切，使图片完全覆盖 size"""
    tw, th = size
    scale = max(tw / img.width, th / img.height)
    resized = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    left = max(0, (resized.width - tw) // 2)
    top = max(0, (resized.height - th) // 2)
    return resized.crop((left, top, left + tw, top + th))


def make_hero_image(img, side="left"):
    """
    把一张竖版场景图做成主图：
    - 整个画布铺满这张图的背景（模糊或原图）
    - 人物半身在左侧或右侧

    做法：
    1. 原图裁剪上半部分（约 65%）得到半身
    2. 半身图等比缩放填满画布一侧（约 60% 宽度）
    3. 整张画布先用原图铺满背景
    4. 把半身图覆盖到对应一侧
    """
    iw, ih = img.size

    # ── 1. 裁剪半身：取上方约 65% ──
    crop_ratio = 0.65
    crop_h = int(ih * crop_ratio)
    half_body = img.crop((0, 0, iw, crop_h))

    # ── 2. 整张画布铺满原图背景 ──
    canvas = _resize_to_cover(img.copy(), SIZE)

    # ── 3. 半身图占画布约 60% 宽度，高度填满 ──
    hero_w = int(W * 0.58)
    # 等比缩放半身图，高度填满画布
    scale = H / half_body.height
    new_w = int(half_body.width * scale)
    new_h = H
    resized_half = half_body.resize((new_w, new_h), Image.LANCZOS)

    # 从 resized_half 中裁出 hero_w x H（居中裁切）
    left_crop = max(0, (resized_half.width - hero_w) // 2)
    hero_part = resized_half.crop((left_crop, 0, left_crop + hero_w, H))

    # ── 4. 粘贴到画布 ──
    if side == "left":
        canvas.paste(hero_part, (0, 0))
    else:
        canvas.paste(hero_part, (W - hero_w, 0))

    return canvas


# ── 读取场景图 ──
scene_files = sorted([
    os.path.join(SCENE_DIR, f) for f in os.listdir(SCENE_DIR) if f.endswith(".png")
])
print(f"Found {len(scene_files)} scene images")

sides = ["left", "right", "left"]

for i, f in enumerate(scene_files):
    img = Image.open(f).convert("RGB")
    side = sides[i % len(sides)]
    result = make_hero_image(img, side=side)

    out_path = os.path.join(OUTPUT_DIR, f"review_hero_v2_{i+1}.jpg")
    result.save(out_path, format="JPEG", quality=96, optimize=True)
    print(f"Saved: {out_path} (side={side}, original={os.path.basename(f)})")

print("Done! Please review all images.")
