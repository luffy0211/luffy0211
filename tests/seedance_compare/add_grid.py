"""给童模图叠白色实心网格, 绕过 Seedance 真人脸检测.

社区实测 (Medium @Mchfollow / Stensyl):
  - 6x6 白色实心 (100% 不透明) 网格 = 折中默认
  - 4x4 = 输出更干净, 过审率 ~70%
  - 10x10 = 过审率高但痕迹明显
  - 必须实心, 半透明无效 (检测器能看穿)
  - prompt 必须配套加 "no grid lines, no overlay, no mesh, clean skin, smooth image"

用法:
    python add_grid.py inputs/model.png inputs/model_grid.png
    python add_grid.py inputs/model.png inputs/model_grid.png --rows 4 --cols 4 --line-width 10
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def add_grid(src: Path, dst: Path, rows: int = 6, cols: int = 6,
             line_width: int = 12, color: tuple[int, int, int] = (255, 255, 255)) -> None:
    img = Image.open(src).convert("RGB")
    w, h = img.size
    draw = ImageDraw.Draw(img)

    # 横向线
    for i in range(1, rows):
        y = int(h * i / rows)
        draw.line([(0, y), (w, y)], fill=color, width=line_width)
    # 纵向线
    for j in range(1, cols):
        x = int(w * j / cols)
        draw.line([(x, 0), (x, h)], fill=color, width=line_width)

    img.save(dst, quality=95)
    print(f"saved {dst} ({rows}x{cols} grid, line_width={line_width})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--rows", type=int, default=6)
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--line-width", type=int, default=12)
    args = ap.parse_args()

    if not args.src.exists():
        print(f"ERROR: {args.src} not found", file=sys.stderr)
        return 1
    add_grid(args.src, args.dst, args.rows, args.cols, args.line_width)
    return 0


if __name__ == "__main__":
    sys.exit(main())
