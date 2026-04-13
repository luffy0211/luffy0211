"""
测试：取一张 SKU 场景图，裁剪到膝盖以上（约上 60%），
然后放到 1600x1600 画布的左侧或右侧，人物占满半边。
"""
import os
import io
from PIL import Image

SCENE_DIR = r"C:\Users\Administrator\Pictures\主图"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

SIZE = (1600, 1600)
W, H = SIZE

# 取第一张场景图
scene_files = sorted([
    os.path.join(SCENE_DIR, f) for f in os.listdir(SCENE_DIR) if f.endswith(".png")
])
print(f"Using: {scene_files[0]}")

img = Image.open(scene_files[0]).convert("RGB")
iw, ih = img.size
print(f"Original size: {iw}x{ih}")

# ── 裁剪：保留上方约 60%（膝盖以上） ──
crop_ratio = 0.60
crop_h = int(ih * crop_ratio)
cropped = img.crop((0, 0, iw, crop_h))
print(f"Cropped size: {cropped.size}")

# ── 将裁剪后的图放到 1600x1600 画布的左半边 ──
# 左半边宽度：画布的 55%
hero_w = int(W * 0.55)

# 等比缩放裁剪图，使其高度填满画布，宽度至少覆盖 hero_w
scale = max(hero_w / cropped.width, H / cropped.height)
new_w = int(cropped.width * scale)
new_h = int(cropped.height * scale)
resized = cropped.resize((new_w, new_h), Image.LANCZOS)

# 从 resized 中裁出 hero_w x H 的区域（居中裁切）
left = max(0, (resized.width - hero_w) // 2)
top = max(0, (resized.height - H) // 2)
hero_part = resized.crop((left, top, left + hero_w, top + H))

# ── 画布 ──
canvas = Image.new("RGB", SIZE, (255, 255, 255))
# 人物放左边
canvas.paste(hero_part, (0, 0))

# ── 保存 ──
out_path = os.path.join(OUTPUT_DIR, "review_hero_crop.jpg")
canvas.save(out_path, format="JPEG", quality=96, optimize=True)
print(f"Saved: {out_path}")
print("Done!")
