"""火山方舟 Seedance 2.0 API 封装 — 提交 + 轮询 + 下载 + 重试"""
from __future__ import annotations

import base64
import time
from pathlib import Path

import httpx

ARK_BASE = "https://ark.cn-beijing.volces.com/api/v3"

RES_DIM_BY_RATIO = {
    "9:16": {"480p": (480, 854), "720p": (720, 1280)},
    "16:9": {"480p": (854, 480), "720p": (1280, 720)},
    "1:1": {"480p": (640, 640), "720p": (960, 960)},
    "3:4": {"480p": (576, 768), "720p": (864, 1152)},
    "4:3": {"480p": (768, 576), "720p": (1152, 864)},
    "21:9": {"480p": (1024, 432), "720p": (1680, 720)},
}

# 重试配置
MAX_RETRIES = 4
RETRY_BACKOFF_SECONDS = 30

RETRIABLE_ERROR_CODES = {
    "InputImageSensitiveContentDetected.PrivacyInformation",
    "InputImageSensitiveContentDetected",
    "InputVideoSensitiveContentDetected.PrivacyInformation",
    "InputVideoSensitiveContentDetected",
    "InternalServiceError",
    "ServerOverloaded",
    "Timeout",
}

FATAL_ERROR_CODES = {
    "AccountOverdueError",
    "InvalidParameter",
    "AuthenticationError",
    "PermissionDenied",
    "Forbidden",
}


class SeedanceRetriableError(Exception):
    """需要重试的临时错误"""


class SeedanceFatalError(Exception):
    """不应重试的致命错误"""


def _classify_error(error_payload: dict | str) -> Exception:
    if isinstance(error_payload, str):
        text = error_payload
        code = ""
    else:
        err = error_payload.get("error") or {}
        code = err.get("code", "") if isinstance(err, dict) else ""
        text = (err.get("message", "") if isinstance(err, dict) else "") or str(error_payload)

    for fatal in FATAL_ERROR_CODES:
        if fatal in code or fatal in text:
            return SeedanceFatalError(f"[{code}] {text}")
    for retri in RETRIABLE_ERROR_CODES:
        if retri in code or retri in text:
            return SeedanceRetriableError(f"[{code}] {text}")
    return SeedanceRetriableError(f"[unknown {code}] {text}")


def _encode_data_url(path: Path) -> str:
    suffix = path.suffix.lower().lstrip(".")
    mime_map = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    mime = mime_map.get(suffix, "application/octet-stream")
    b64 = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{b64}"


def build_content(prompt: str, image_path: str, video_url: str) -> list[dict]:
    """构造 Seedance content 数组。图片用 base64，视频用公网 URL。"""
    p = Path(image_path)
    if not p.exists():
        raise FileNotFoundError(f"image not found: {image_path}")

    content: list[dict] = [{"type": "text", "text": prompt}]
    content.append({
        "type": "image_url",
        "image_url": {"url": _encode_data_url(p)},
        "role": "reference_image",
    })
    content.append({
        "type": "video_url",
        "video_url": {"url": video_url},
        "role": "reference_video",
    })
    return content


def submit_task(api_key: str, content: list[dict], ratio: str = "9:16",
                resolution: str = "720p", duration: int = 5) -> str:
    r = httpx.post(
        f"{ARK_BASE}/contents/generations/tasks",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "doubao-seedance-2-0-260128",
            "content": content,
            "ratio": ratio,
            "resolution": resolution,
            "duration": duration,
            "watermark": False,
            "generate_audio": False,
        },
        timeout=120,
    )
    if r.status_code >= 400:
        try:
            payload = r.json()
        except Exception:
            payload = r.text
        raise _classify_error(payload)
    return r.json()["id"]


def poll_task(api_key: str, task_id: str, timeout: int = 1200) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = httpx.get(
            f"{ARK_BASE}/contents/generations/tasks/{task_id}",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        status = data.get("status")
        if status == "succeeded":
            return data
        if status == "failed":
            raise _classify_error(data)
        time.sleep(5)
    raise SeedanceRetriableError(f"task {task_id} timeout")


def download_result(video_url: str, output_path: str) -> None:
    with httpx.stream("GET", video_url, timeout=180) as resp:
        resp.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in resp.iter_bytes():
                f.write(chunk)


def estimate_cost(ratio: str, resolution: str, duration: int) -> float:
    """Pro 720p: ¥0.028/千token"""
    w, h = RES_DIM_BY_RATIO.get(ratio, RES_DIM_BY_RATIO["9:16"])[resolution]
    tokens = (w * h * 24 * duration) / 1024
    return tokens * 28 / 1_000_000


def run_seedance(api_key: str, prompt: str, image_path: str, video_url: str,
                 ratio: str = "9:16", resolution: str = "720p",
                 duration: int = 5, output_path: str = "") -> tuple[str, float]:
    """完整执行一次 Seedance 生成（含重试）。返回 (output_path, cost_rmb)。"""
    content = build_content(prompt, image_path, video_url)
    cost = estimate_cost(ratio, resolution, duration)

    last_err: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            tid = submit_task(api_key, content, ratio, resolution, duration)
            result = poll_task(api_key, tid)
            content_out = result.get("content") or {}
            result_url = content_out.get("video_url")
            if not result_url:
                raise SeedanceRetriableError(f"no video_url in result")
            if not output_path:
                output_path = str(Path(output_path or ".") / f"seedance_{tid[:8]}.mp4")
            download_result(result_url, output_path)
            return output_path, cost
        except SeedanceFatalError:
            raise
        except SeedanceRetriableError as e:
            last_err = e
            if attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF_SECONDS * attempt
                time.sleep(wait)
        except Exception as e:
            last_err = SeedanceRetriableError(f"unexpected: {type(e).__name__}: {e}")
            if attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF_SECONDS * attempt
                time.sleep(wait)

    raise RuntimeError(f"all {MAX_RETRIES} attempts failed. last: {last_err}")
