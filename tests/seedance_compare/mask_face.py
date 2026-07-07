"""自动给视频中真人脸叠网格, 干扰 Seedance 人脸检测器, 保留身体动作不变.

依赖: opencv-python, ffmpeg (PATH 中)

逻辑:
1. ffmpeg 抽帧到临时目录
2. 每帧用 Haar Cascade 检测人脸框
3. 漏检的帧沿用上一帧的脸框 (帧间平滑)
4. 在脸框内叠 4x4 白色实心网格
5. ffmpeg 合成回 mp4

用法:
    python mask_face.py inputs/dance_noaudio.mp4 inputs/dance_masked.mp4
    python mask_face.py inputs/dance_noaudio.mp4 inputs/dance_masked.mp4 --grid 5 --pad 0.20
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2


def detect_faces(gray, cascade) -> list[tuple[int, int, int, int]]:
    return cascade.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5,
        minSize=(40, 40),
    ).tolist() if hasattr(cascade.detectMultiScale(gray), "tolist") else [
        tuple(map(int, f)) for f in cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
    ]


def draw_grid_in_box(frame, box: tuple[int, int, int, int],
                     grid: int, line_width: int,
                     pixelate: int = 0, blur: int = 0) -> None:
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return
    color = (255, 255, 255)

    # Step 1: 脸区域先做像素化 + 强模糊, 破坏皮肤纹理 / 五官生物特征
    if pixelate > 0 or blur > 0:
        roi = frame[y:y + h, x:x + w].copy()
        if roi.size == 0:
            return
        if pixelate > 0:
            small = cv2.resize(roi, (max(1, w // pixelate), max(1, h // pixelate)),
                               interpolation=cv2.INTER_LINEAR)
            roi = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
        if blur > 0:
            k = blur if blur % 2 == 1 else blur + 1
            roi = cv2.GaussianBlur(roi, (k, k), 0)
        frame[y:y + h, x:x + w] = roi

    # Step 2: 在已破坏的脸区上叠白色网格
    for i in range(1, grid):
        ny = y + int(h * i / grid)
        cv2.line(frame, (x, ny), (x + w, ny), color, line_width)
    for j in range(1, grid):
        nx = x + int(w * j / grid)
        cv2.line(frame, (nx, y), (nx, y + h), color, line_width)


def expand_box(box: tuple[int, int, int, int], pad: float,
               max_w: int, max_h: int) -> tuple[int, int, int, int]:
    x, y, w, h = box
    dx, dy = int(w * pad), int(h * pad)
    nx = max(0, x - dx)
    ny = max(0, y - dy)
    nw = min(max_w - nx, w + 2 * dx)
    nh = min(max_h - ny, h + 2 * dy)
    return nx, ny, nw, nh


def process(src: Path, dst: Path, grid: int, pad: float,
            line_width: int, pixelate: int, blur: int,
            insurance: bool = True,
            insurance_rect: tuple[float, float, float, float] = (0.25, 0.05, 0.50, 0.50),
            fallback_pad: float = 0.80) -> None:
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open {src}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"input: {src.name}, {total} frames @ {fps:.1f} fps")

    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    profile_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_profileface.xml"
    )

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    tmp_out = dst.with_suffix(".tmp.mp4")
    writer = cv2.VideoWriter(str(tmp_out), fourcc, fps, (width, height))

    insurance_box: tuple[int, int, int, int] | None = None
    if insurance:
        rx, ry, rw, rh = insurance_rect
        insurance_box = (int(width * rx), int(height * ry),
                         int(width * rw), int(height * rh))
        print(f"insurance ON: rect={insurance_box} (always covered)")

    last_box: tuple[int, int, int, int] | None = None
    detected_frames = 0
    fallback_frames = 0
    miss_frames = 0
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # 灵敏度调高: scaleFactor 1.1->1.05, minNeighbors 5->3, minSize 40->30
        faces = list(cascade.detectMultiScale(
            gray, scaleFactor=1.05, minNeighbors=3, minSize=(30, 30)))
        if not faces:
            faces = list(profile_cascade.detectMultiScale(
                gray, scaleFactor=1.05, minNeighbors=3, minSize=(30, 30)))

        box: tuple[int, int, int, int] | None = None
        if faces:
            box = max(faces, key=lambda f: f[2] * f[3])
            box = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
            box = expand_box(box, pad, width, height)
            last_box = box
            detected_frames += 1
        elif last_box is not None:
            # fallback 把上一帧框再扩一圈, 兜跳舞导致的位移
            box = expand_box(last_box, fallback_pad, width, height)
            fallback_frames += 1
        else:
            miss_frames += 1

        if box is not None:
            draw_grid_in_box(frame, box, grid, line_width,
                             pixelate=pixelate, blur=blur)

        # 保险丝: 不管检测/fallback 有没有覆盖, 中心常驻区每帧都盖
        if insurance_box is not None:
            draw_grid_in_box(frame, insurance_box, grid, line_width,
                             pixelate=pixelate, blur=blur)

        writer.write(frame)
        idx += 1
        if idx % 30 == 0:
            print(f"  frame {idx}/{total}", flush=True)

    cap.release()
    writer.release()

    print(f"detected on {detected_frames}/{total} frames "
          f"(fallback used on {fallback_frames}, total miss {miss_frames})")

    # 用 ffmpeg 重新封装保证浏览器/Seedance 兼容
    print("re-encoding with ffmpeg ...")
    subprocess.run([
        "ffmpeg", "-y", "-i", str(tmp_out),
        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
        "-an", str(dst)
    ], check=True, capture_output=True)
    tmp_out.unlink(missing_ok=True)
    print(f"saved {dst} ({dst.stat().st_size / 1024:.0f} KB)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--grid", type=int, default=6,
                    help="脸框内网格数 N×N (默认 6)")
    ap.add_argument("--pad", type=float, default=0.30,
                    help="脸框扩张比例, 0.30 = 上下左右各扩 30%% (默认 0.30, 含耳朵脖子)")
    ap.add_argument("--line-width", type=int, default=5,
                    help="网格线宽 (默认 5px)")
    ap.add_argument("--pixelate", type=int, default=12,
                    help="脸区像素化粒度, 越大越糊, 0 关闭 (默认 12)")
    ap.add_argument("--blur", type=int, default=21,
                    help="脸区高斯模糊核大小, 0 关闭 (默认 21)")
    ap.add_argument("--no-insurance", action="store_true",
                    help="关闭中心保险丝 (默认开启, 兜检测+fallback 都漏的情况)")
    ap.add_argument("--fallback-pad", type=float, default=0.80,
                    help="检测漏帧时, 用上一帧框扩张比例 (默认 0.80, 兜跳舞位移)")
    args = ap.parse_args()

    if not args.src.exists():
        print(f"ERROR: {args.src} not found", file=sys.stderr)
        return 1
    if not shutil.which("ffmpeg"):
        print("ERROR: ffmpeg not in PATH", file=sys.stderr)
        return 1
    process(args.src, args.dst, args.grid, args.pad, args.line_width,
            args.pixelate, args.blur,
            insurance=not args.no_insurance,
            fallback_pad=args.fallback_pad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
