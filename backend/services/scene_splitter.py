import io
import os
import uuid
import numpy as np
from PIL import Image
import cv2

# 位置标签（行, 列）→ 中文名
POSITION_LABELS = {
    (0, 0): "左上", (0, 1): "中上", (0, 2): "右上", (0, 3): "右上2",
    (1, 0): "左下", (1, 1): "中下", (1, 2): "右下", (1, 3): "右下2",
    (2, 0): "左底", (2, 1): "中底", (2, 2): "右底", (2, 3): "右底2",
}

MIN_SOURCE_DIM = 1024   # 原图最小尺寸，低于此不裁切
MIN_UPSCALE_DIM = 1536  # 裁切后短边至少放大到此尺寸
ENTROPY_THRESHOLD = 5.5 # 信息熵阈值，低于此视为空洞块（纯色/纯墙壁/天花板）

# FSRCNN x3 超分模型路径
_MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "models")
_FSRCNN_MODEL = os.path.join(_MODEL_DIR, "FSRCNN_x3.pb")
_sr_model = None


def _get_sr_model():
    """懒加载 FSRCNN x3 超分模型（单例）。"""
    global _sr_model
    if _sr_model is None:
        sr = cv2.dnn_superres.DnnSuperResImpl_create()
        sr.readModel(_FSRCNN_MODEL)
        sr.setModel("fsrcnn", 3)
        _sr_model = sr
    return _sr_model


def _get_grid(w: int, h: int) -> tuple[int, int]:
    """根据宽高比决定网格（行数, 列数）。"""
    ratio = w / h
    if ratio > 2.0:
        return 2, 4   # 超宽全景
    elif ratio > 1.33:
        return 2, 3   # 普通横图
    elif ratio >= 0.75:
        return 2, 2   # 接近正方
    else:
        return 3, 2   # 竖图


def _position_label(row: int, col: int) -> str:
    return POSITION_LABELS.get((row, col), f"{row}-{col}")


def _image_entropy(img: Image.Image) -> float:
    """计算图像信息熵，用于判断内容丰富程度。低熵 = 纯色/空洞区域。"""
    gray = img.convert("L")
    arr = np.array(gray).flatten()
    # 计算直方图
    hist, _ = np.histogram(arr, bins=256, range=(0, 256))
    hist = hist[hist > 0]  # 去掉零值
    probs = hist / hist.sum()
    return -float(np.sum(probs * np.log2(probs)))


def _upscale(img: Image.Image, min_dim: int = MIN_UPSCALE_DIM) -> Image.Image:
    """FSRCNN x3 AI 超分辨率上采样，确保短边不低于 min_dim。
    如果超分模型加载失败，回退到 LANCZOS。"""
    w, h = img.size
    short_side = min(w, h)
    if short_side >= min_dim:
        return img

    try:
        sr = _get_sr_model()
        # PIL → OpenCV BGR
        cv_img = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        # FSRCNN x3 超分
        result = sr.upsample(cv_img)
        # OpenCV BGR → PIL RGB
        result_pil = Image.fromarray(cv2.cvtColor(result, cv2.COLOR_BGR2RGB))
        # 如果超分后仍不够大，再用 LANCZOS 补到目标尺寸
        rw, rh = result_pil.size
        if min(rw, rh) < min_dim:
            scale = min_dim / min(rw, rh)
            result_pil = result_pil.resize(
                (int(rw * scale), int(rh * scale)), Image.LANCZOS
            )
        return result_pil
    except Exception as e:
        print(f"[scene_splitter] FSRCNN 超分失败，回退 LANCZOS: {e}")
        scale = min_dim / short_side
        return img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)


def split_scene(
    image_bytes: bytes,
    parent_label: str,
    output_dir: str,
    overlap: float = 0.2,
) -> tuple[list[dict], dict]:
    """
    将大场景图按网格裁切为子场景。
    自动过滤空洞块（纯天花板/墙壁），并上采样提升清晰度。

    Returns:
        (crops_list, grid_info)
        crops_list: [{"id", "url", "label", "row", "col"}, ...]
        grid_info: {"rows": int, "cols": int}
    """
    img = Image.open(io.BytesIO(image_bytes))
    w, h = img.size

    # 太小不裁
    if w < MIN_SOURCE_DIM and h < MIN_SOURCE_DIM:
        return [], {"rows": 0, "cols": 0}

    rows, cols = _get_grid(w, h)

    # 基础格子尺寸
    cell_w = w / cols
    cell_h = h / rows

    # 重叠量（单边）
    overlap_w = int(cell_w * overlap)
    overlap_h = int(cell_h * overlap)

    os.makedirs(output_dir, exist_ok=True)

    crops = []
    for r in range(rows):
        for c in range(cols):
            # 基础坐标
            x1 = int(c * cell_w)
            y1 = int(r * cell_h)
            x2 = int((c + 1) * cell_w)
            y2 = int((r + 1) * cell_h)

            # 加重叠（不超出边界）
            x1 = max(0, x1 - overlap_w)
            y1 = max(0, y1 - overlap_h)
            x2 = min(w, x2 + overlap_w)
            y2 = min(h, y2 + overlap_h)

            crop = img.crop((x1, y1, x2, y2))

            # 熵值过滤：跳过空洞块（纯天花板、纯墙壁等）
            entropy = _image_entropy(crop)
            if entropy < ENTROPY_THRESHOLD:
                continue

            # LANCZOS 上采样
            crop = _upscale(crop)

            # 保存
            crop_id = str(uuid.uuid4())[:8]
            filename = f"{crop_id}_crop.jpg"
            filepath = os.path.join(output_dir, filename)

            crop_rgb = crop.convert("RGB")
            crop_rgb.save(filepath, format="JPEG", quality=95)

            label = f"{parent_label} - {_position_label(r, c)}"
            crops.append({
                "id": crop_id,
                "url": f"/uploads/backgrounds/{filename}",
                "label": label,
                "row": r,
                "col": c,
            })

    return crops, {"rows": rows, "cols": cols}
