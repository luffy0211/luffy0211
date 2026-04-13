"""
测试：用单张 SKU 场景图做 hero 底图。
- hero 侧：直接用原始场景图裁切填满（不模糊，保留场景背景）
- side 侧：从其余场景图抠人，带白边，叠在画布上
- 不做底层全图铺满，只做左右分割
"""
import os
import sys
import io
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(__file__))

from services.rembg_service import RembgService

SCENE_DIR = r"C:\Users\Administrator\Pictures\主图"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

STROKE_PX = 4
PADDING = 16
RIGHT_GAP = 12
SIZE = (1600, 1600)


def _resize_to_cover(img, size):
    tw, th = size
    scale = max(tw / img.width, th / img.height)
    resized = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    left = max(0, (resized.width - tw) // 2)
    top = max(0, (resized.height - th) // 2)
    return resized.crop((left, top, left + tw, top + th))


def _crop_to_content(img):
    bbox = img.getbbox()
    return img.crop(bbox) if bbox else img


def _add_white_stroke(img, stroke=STROKE_PX):
    alpha = img.split()[3]
    expanded = alpha.filter(ImageFilter.MaxFilter(stroke * 2 + 1))
    stroke_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    white = Image.new("RGBA", img.size, (255, 255, 255, 255))
    stroke_layer.paste(white, mask=expanded)
    stroke_layer.paste(img, mask=alpha)
    return stroke_layer


def _fit_in_box(img, box_w, box_h):
    w, h = img.size
    scale = min(box_w / w, box_h / h)
    return img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)


# ── 读取场景图 ──
scene_files = sorted([
    os.path.join(SCENE_DIR, f) for f in os.listdir(SCENE_DIR) if f.endswith(".png")
])
print(f"Found {len(scene_files)} scene images")

scene_bytes_list = []
for f in scene_files:
    with open(f, "rb") as fp:
        scene_bytes_list.append(fp.read())

# ── rembg 抠人 ──
print("Running rembg...")
rembg_svc = RembgService()
person_images = []
for i, sb in enumerate(scene_bytes_list):
    print(f"  rembg {i+1}/{len(scene_bytes_list)}...")
    person_images.append(rembg_svc.remove_background(sb))

# ── 生成主图 ──
# hero = 第 0 张场景图（原图，不抠人）
# side = 第 1、2 张场景图的抠图人物

W, H = SIZE
hero_idx = 0

# hero 原始场景图
hero_scene = Image.open(io.BytesIO(scene_bytes_list[hero_idx])).convert("RGBA")

# side 人物
side_indices = [i for i in range(len(person_images)) if i != hero_idx]
side_persons = []
for idx in side_indices[:2]:
    p = Image.open(io.BytesIO(person_images[idx])).convert("RGBA")
    side_persons.append(_crop_to_content(p))

# ── 画布：纯白底 ──
canvas = Image.new("RGBA", SIZE, (255, 255, 255, 255))

# ── 区域划分：左 55% hero，右 45% side ──
hero_w = int(W * 0.55)
side_w = W - hero_w

# ── 左侧：场景原图裁切填满 ──
hero_cropped = _resize_to_cover(hero_scene, (hero_w, H))
canvas.paste(hero_cropped, (0, 0))

# ── 右侧：2 张全身抠图 + 白边 ──
side_x_start = hero_w
gap = 12
slot_h = (H - PADDING * 2 - gap) // 2
side_area_w = side_w - PADDING * 2

for i, person in enumerate(side_persons[:2]):
    stroked = _add_white_stroke(person, STROKE_PX)
    fitted = _fit_in_box(stroked, side_area_w, slot_h)
    sx = side_x_start + PADDING + (side_area_w - fitted.width) // 2
    sy = PADDING + i * (slot_h + gap) + (slot_h - fitted.height) // 2
    canvas.paste(fitted, (sx, sy), fitted)

# ── 保存 ──
out_path = os.path.join(OUTPUT_DIR, "review_hero_single_sku.jpg")
buf = io.BytesIO()
canvas.convert("RGB").save(buf, format="JPEG", quality=96, optimize=True)
with open(out_path, "wb") as fp:
    fp.write(buf.getvalue())
print(f"Saved: {out_path}")
print("Done! Please review.")
