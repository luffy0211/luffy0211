"""Seedance 视频生成预处理 — 绕过真人脸检测

图片: OpenCV 检测人脸 + PIL 叠细网格（add_face_grid 策略）
视频: 逐帧人脸检测 + 网格 + 像素化 + 模糊 + ffmpeg 重封装（mask_face 策略）
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import cv2
from PIL import Image, ImageDraw


def _detect_face_box(img_bgr) -> tuple[int, int, int, int] | None:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = list(cascade.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=3, minSize=(30, 30)))
    if not faces:
        profile = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
        faces = list(profile.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=3, minSize=(30, 30)))
    if not faces:
        return None
    box = max(faces, key=lambda f: f[2] * f[3])
    return int(box[0]), int(box[1]), int(box[2]), int(box[3])


def _expand_box(box: tuple[int, int, int, int], pad: float,
                max_w: int, max_h: int) -> tuple[int, int, int, int]:
    x, y, w, h = box
    dx, dy = int(w * pad), int(h * pad)
    nx = max(0, x - dx)
    ny = max(0, y - dy)
    nw = min(max_w - nx, w + 2 * dx)
    nh = min(max_h - ny, h + 2 * dy)
    return nx, ny, nw, nh


def add_face_grid(src: Path, dst: Path, grid: int = 12, line_width: int = 2,
                  pad: float = 0.30) -> bool:
    """图片脸部叠网格。检测成功返回 True，失败回退整图 6x6 返回 False。"""
    img_bgr = cv2.imread(str(src))
    if img_bgr is None:
        raise RuntimeError(f"cannot read {src}")
    h, w = img_bgr.shape[:2]

    box = _detect_face_box(img_bgr)
    img = Image.open(src).convert("RGB")
    draw = ImageDraw.Draw(img)
    color = (255, 255, 255)

    if box is None:
        rows = cols = 6
        for i in range(1, rows):
            yy = int(h * i / rows)
            draw.line([(0, yy), (w, yy)], fill=color, width=12)
        for j in range(1, cols):
            xx = int(w * j / cols)
            draw.line([(xx, 0), (xx, h)], fill=color, width=12)
        img.save(dst, quality=95)
        return False

    box = _expand_box(box, pad, w, h)
    fx, fy, fw, fh = box

    for i in range(1, grid):
        yy = fy + int(fh * i / grid)
        draw.line([(fx, yy), (fx + fw, yy)], fill=color, width=line_width)
    for j in range(1, grid):
        xx = fx + int(fw * j / grid)
        draw.line([(xx, fy), (xx, fy + fh)], fill=color, width=line_width)

    img.save(dst, quality=95)
    return True


def _draw_grid_in_box(frame, box: tuple[int, int, int, int],
                      grid: int, line_width: int,
                      pixelate: int = 0, blur: int = 0) -> None:
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return
    color = (255, 255, 255)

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

    for i in range(1, grid):
        ny = y + int(h * i / grid)
        cv2.line(frame, (x, ny), (x + w, ny), color, line_width)
    for j in range(1, grid):
        nx = x + int(w * j / grid)
        cv2.line(frame, (nx, y), (nx, y + h), color, line_width)


def mask_video_face(src: Path, dst: Path, grid: int = 6, pad: float = 0.30,
                    line_width: int = 5, pixelate: int = 12, blur: int = 21) -> None:
    """视频逐帧人脸检测 + 网格 + 像素化 + 模糊 + ffmpeg 重封装。"""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not in PATH")

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open {src}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    profile_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    tmp_out = dst.with_suffix(".tmp.mp4")
    writer = cv2.VideoWriter(str(tmp_out), fourcc, fps, (width, height))

    # 中心保险丝 — 常驻覆盖区
    insurance_box = (int(width * 0.25), int(height * 0.05),
                     int(width * 0.50), int(height * 0.50))

    last_box: tuple[int, int, int, int] | None = None
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = list(cascade.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=3, minSize=(30, 30)))
        if not faces:
            faces = list(profile_cascade.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=3, minSize=(30, 30)))

        if faces:
            box = max(faces, key=lambda f: f[2] * f[3])
            box = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
            box = _expand_box(box, pad, width, height)
            last_box = box
        elif last_box is not None:
            box = _expand_box(last_box, 0.80, width, height)
        else:
            box = None

        if box is not None:
            _draw_grid_in_box(frame, box, grid, line_width, pixelate=pixelate, blur=blur)
        _draw_grid_in_box(frame, insurance_box, grid, line_width, pixelate=pixelate, blur=blur)

        writer.write(frame)
        idx += 1
        if idx % 30 == 0:
            print(f"  video frame {idx}/{total}", flush=True)

    cap.release()
    writer.release()

    subprocess.run([
        "ffmpeg", "-y", "-i", str(tmp_out),
        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
        "-an", str(dst)
    ], check=True, capture_output=True)
    tmp_out.unlink(missing_ok=True)
