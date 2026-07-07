"""仅在脸部叠细密白色网格, 干扰 Seedance 真人检测器, 同时保留五官特征.

跟 add_grid.py 区别:
  - add_grid.py:      整图盖网格, 服装/背景被穿透, AI 易误判颜色版型
  - add_face_grid.py: 只在 OpenCV 检测到的脸框内 (含 padding) 盖细网格
                      服装/背景保持干净, AI 输出商品更准

跟 mask_face.py 区别:
  - mask_face.py: 给视频每帧叠网格 + pixelate + 模糊 (视频每帧都过检测器, 重防御)
  - add_face_grid.py: 只叠细网格, 不模糊不像素化 (图片只过一次检测器, 但 AI 要从这张
    图学整个动画的脸, 必须保留高频信息: 眉眼/鼻翼/嘴角)

参数策略 (默认 12x12 / 2px / pad 30%):
  - 12x12 网格: 200px 脸 → 每格 ~16px, 皮肤连续区从 4 万像素降到 256 像素
  - 2px 细线: 切碎皮肤, 但不挡眼/嘴
  - pad 30%: 覆盖下巴 / 额头 / 耳朵, 不漏检测器需要的连片皮肤
  - 检测失败 → 自动回退整图 6x6 模式 + warning, 保证总是有可用输出

依赖: opencv-python, Pillow
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
from PIL import Image, ImageDraw


def detect_face_box(img_bgr) -> tuple[int, int, int, int] | None:
    """OpenCV Haar Cascade 检测人脸, 返回最大脸的 (x, y, w, h), 失败返回 None."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    faces = list(cascade.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)))
    if not faces:
        profile = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_profileface.xml"
        )
        faces = list(profile.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)))
    if not faces:
        return None
    box = max(faces, key=lambda f: f[2] * f[3])
    return int(box[0]), int(box[1]), int(box[2]), int(box[3])


def expand_box(box: tuple[int, int, int, int], pad: float,
               max_w: int, max_h: int) -> tuple[int, int, int, int]:
    x, y, w, h = box
    dx, dy = int(w * pad), int(h * pad)
    nx = max(0, x - dx)
    ny = max(0, y - dy)
    nw = min(max_w - nx, w + 2 * dx)
    nh = min(max_h - ny, h + 2 * dy)
    return nx, ny, nw, nh


def draw_face_grid(src: Path, dst: Path, grid: int, line_width: int,
                   pad: float) -> bool:
    """脸部叠网格. 检测成功返回 True, 失败回退整图模式返回 False."""
    img_bgr = cv2.imread(str(src))
    if img_bgr is None:
        raise RuntimeError(f"cannot read {src}")
    h, w = img_bgr.shape[:2]

    box = detect_face_box(img_bgr)
    img = Image.open(src).convert("RGB")
    draw = ImageDraw.Draw(img)
    color = (255, 255, 255)

    if box is None:
        print(f"  WARN: 未检测到人脸, 回退整图 6x6 网格", file=sys.stderr)
        rows = cols = 6
        for i in range(1, rows):
            yy = int(h * i / rows)
            draw.line([(0, yy), (w, yy)], fill=color, width=12)
        for j in range(1, cols):
            xx = int(w * j / cols)
            draw.line([(xx, 0), (xx, h)], fill=color, width=12)
        img.save(dst, quality=95)
        print(f"saved {dst} (full-image fallback, 6x6 / 12px)")
        return False

    box = expand_box(box, pad, w, h)
    fx, fy, fw, fh = box
    print(f"  脸框: ({fx},{fy}) {fw}x{fh}, 网格 {grid}x{grid} / {line_width}px")

    for i in range(1, grid):
        yy = fy + int(fh * i / grid)
        draw.line([(fx, yy), (fx + fw, yy)], fill=color, width=line_width)
    for j in range(1, grid):
        xx = fx + int(fw * j / grid)
        draw.line([(xx, fy), (xx, fy + fh)], fill=color, width=line_width)

    img.save(dst, quality=95)
    print(f"saved {dst} (face-only, {grid}x{grid} / {line_width}px / pad {pad})")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--grid", type=int, default=12,
                    help="脸框内网格密度 N×N (默认 12)")
    ap.add_argument("--line-width", type=int, default=2,
                    help="网格线宽 (默认 2px, 大脸可调到 3px)")
    ap.add_argument("--pad", type=float, default=0.30,
                    help="脸框扩张比例 (默认 0.30, 覆盖下巴/额头/耳朵)")
    args = ap.parse_args()

    if not args.src.exists():
        print(f"ERROR: {args.src} not found", file=sys.stderr)
        return 1
    draw_face_grid(args.src, args.dst, args.grid, args.line_width, args.pad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
