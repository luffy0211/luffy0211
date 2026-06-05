"""Agent RPC: batch_generate - outfit anchors + reference photos."""
from __future__ import annotations

import asyncio
import base64
import logging
import mimetypes
import os
import sys
import time
from io import BytesIO
from pathlib import Path

logger = logging.getLogger("agent.rpc_batch_generate")

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
TOP_KEYWORDS = ("上衣", "top", "shirt", "blouse", "vest", "sleeveless")
PANTS_KEYWORDS = ("裤", "pants", "trouser", "bottom")
FIXED_CONCURRENCY = 5

DEFAULT_PROMPT = (
    "IMAGE 1 is the exact top garment anchor. IMAGE 2 is the exact pants garment anchor. "
    "IMAGE 3 is the reference photo with the model and scene. "
    "Put the exact top from IMAGE 1 and the exact pants from IMAGE 2 onto the model in IMAGE 3. "
    "Do not change any clothing details from IMAGE 1 or IMAGE 2: keep identical colors, patterns, "
    "fabric texture, collar, straps, lace, embroidery, ruffles, waist, pant length, hems, seams, "
    "proportions, and silhouette. Treat the two garment anchor images as the source of truth. "
    "Completely remove and ignore the original outfit from IMAGE 3. The generated model must wear only "
    "the top from IMAGE 1 and the pants from IMAGE 2. "
    "Keep everything else from IMAGE 3 unchanged: the same model identity, face, hair, body shape, "
    "pose, camera angle, framing, background, lighting, shadows, and color tone. "
    "Only replace the clothing. Photorealistic real e-commerce fashion photo. "
    "No text, no watermark, no logo, no CGI, no extra accessories, no outfit redesign."
)


def _find_images(folder: str) -> list[str]:
    folder_path = Path(folder)
    if not folder_path.is_dir():
        return []
    return sorted(
        str(p) for p in folder_path.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    )


def _find_ref_images(ref_path: str) -> list[str]:
    p = Path(ref_path)
    if not p.exists():
        return []
    if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS:
        return [str(p)]
    if p.is_dir():
        return sorted(
            str(f) for f in p.iterdir()
            if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS
        )
    return []


def _select_by_keywords(images: list[str], keywords: tuple[str, ...]) -> str:
    for image in images:
        stem = Path(image).stem.lower()
        if any(keyword.lower() in stem for keyword in keywords):
            return image
    return ""


def _resolve_clothing_anchors(clothing_folder: str) -> tuple[str, str, list[str]]:
    images = _find_images(clothing_folder)
    if len(images) < 2:
        return "", "", images

    top = _select_by_keywords(images, TOP_KEYWORDS)
    pants = _select_by_keywords(images, PANTS_KEYWORDS)

    if not top:
        top = next((image for image in images if image != pants), images[0])
    if not pants:
        pants = next((image for image in images if image != top), "")
    if top == pants:
        pants = next((image for image in images if image != top), "")

    return top, pants, images


def _build_jobs(top_path: str, pants_path: str, refs: list[str]) -> list[dict]:
    jobs = []
    for index, ref in enumerate(refs, start=1):
        jobs.append({
            "top": top_path,
            "pants": pants_path,
            "ref": ref,
            "name": f"{index:02d}_{Path(ref).stem}",
        })
    return jobs


def _default_output_dir(ref_folder: str) -> str:
    p = Path(ref_folder)
    base = p if p.is_dir() else p.parent
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return str(base / f"gpt_processed_{stamp}")


def _read_file(path: str) -> tuple[bytes, str, str]:
    with open(path, "rb") as f:
        data = f.read()
    mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    return data, os.path.basename(path), mime


def _call_apiyi_sync(
    top_path: str,
    pants_path: str,
    ref_path: str,
    prompt: str,
    api_base: str,
    api_key: str,
    model: str,
    timeout: int,
) -> dict | None:
    """Call images/edits and return {"b64_json": ...} on success."""
    import requests

    api_url = f"{api_base}/images/edits"

    try:
        top_data, top_name, top_mime = _read_file(top_path)
        pants_data, pants_name, pants_mime = _read_file(pants_path)
        ref_data, ref_name, ref_mime = _read_file(ref_path)
        files = [
            ("image", (top_name, top_data, top_mime)),
            ("image", (pants_name, pants_data, pants_mime)),
            ("image", (ref_name, ref_data, ref_mime)),
        ]

        form = {
            "model": (None, model),
            "prompt": (None, prompt),
            "response_format": (None, "b64_json"),
        }

        resp = requests.post(
            api_url,
            headers={"Authorization": f"Bearer {api_key}"},
            data=form,
            files=files,
            timeout=timeout,
        )

        if resp.status_code != 200:
            logger.warning("[batch_gen] HTTP %s: %s", resp.status_code, resp.text[:200])
            return None

        result = resp.json()
        b64 = result.get("data", [{}])[0].get("b64_json", "")
        if not b64:
            return None
        if b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        return {"b64_json": b64}

    except Exception as e:
        logger.warning("[batch_gen] API call failed: %s", e)
        return None


def _save_image(b64: str, output_dir: str, name: str) -> str:
    try:
        from PIL import Image as PILImage
    except ImportError:
        PILImage = None

    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, f"{name}.jpg")

    b64_padded = b64 + "=" * ((4 - len(b64) % 4) % 4)
    img_bytes = base64.b64decode(b64_padded)

    if PILImage:
        img = PILImage.open(BytesIO(img_bytes))
        img.convert("RGB").save(filepath, "JPEG", quality=92)
    else:
        with open(filepath, "wb") as f:
            f.write(img_bytes)

    return filepath


def _do_one_job(
    job: dict,
    prompt: str,
    output_dir: str,
    api_base: str,
    api_key: str,
    model: str,
    retries: int,
    timeout: int,
) -> dict:
    """Run one image job and return {top, pants, ref, name, ok, output_path, error}."""
    top_path = job["top"]
    pants_path = job["pants"]
    ref_path = job["ref"]
    name = job["name"]

    for attempt in range(retries + 1):
        result = _call_apiyi_sync(top_path, pants_path, ref_path, prompt, api_base, api_key, model, timeout)
        if result and result.get("b64_json"):
            path = _save_image(result["b64_json"], output_dir, name)
            return {
                "top": top_path,
                "pants": pants_path,
                "ref": ref_path,
                "name": name,
                "ok": True,
                "output_path": path,
            }
        if attempt < retries:
            time.sleep(3 * (2 ** attempt))

    return {
        "top": top_path,
        "pants": pants_path,
        "ref": ref_path,
        "name": name,
        "ok": False,
        "output_path": "",
        "error": "API 调用失败",
    }


async def rpc_batch_generate(params: dict) -> dict:
    """Generate one output per reference image using top/pants garment anchors."""
    clothing_folder = params.get("clothing_folder", "")
    ref_folder = params.get("ref_folder", "")
    output_dir = params.get("output_dir", "")
    prompt = params.get("prompt") or DEFAULT_PROMPT
    retries = params.get("retries", 2)
    timeout = params.get("timeout", 240)
    api_base = params.get("api_base", "https://api.apiyi.com/v1")
    api_key = params.get("api_key", "")
    model = params.get("model", "gpt-image-2-all")
    concurrency = FIXED_CONCURRENCY

    if not api_key:
        return {"success": False, "error": "缺少 api_key"}
    if not clothing_folder or not os.path.isdir(clothing_folder):
        return {"success": False, "error": f"服装锚点文件夹不存在: {clothing_folder}"}
    if not ref_folder or not os.path.exists(ref_folder):
        return {"success": False, "error": f"参考图文件夹不存在: {ref_folder}"}

    top_path, pants_path, clothing_images = _resolve_clothing_anchors(clothing_folder)
    if not top_path or not pants_path:
        return {
            "success": False,
            "error": f"服装锚点文件夹至少需要 2 张图片，当前找到 {len(clothing_images)} 张",
        }

    refs = _find_ref_images(ref_folder)
    if not refs:
        return {"success": False, "error": "没有找到参考图"}

    output_dir = output_dir or _default_output_dir(ref_folder)
    jobs = _build_jobs(top_path, pants_path, refs)
    total = len(jobs)

    logger.info(
        "[batch_gen] start: top=%s pants=%s refs=%s total=%s concurrency=%s output=%s",
        top_path,
        pants_path,
        len(refs),
        total,
        concurrency,
        output_dir,
    )

    jobs_result: list[dict] = []
    success_count = 0
    failed_count = 0
    lock = asyncio.Lock()
    loop = asyncio.get_running_loop()
    sem = asyncio.Semaphore(concurrency)

    async def _run_one(job: dict):
        nonlocal success_count, failed_count
        async with sem:
            result = await loop.run_in_executor(
                None,
                _do_one_job,
                job,
                prompt,
                output_dir,
                api_base,
                api_key,
                model,
                retries,
                timeout,
            )
        async with lock:
            jobs_result.append(result)
            if result.get("ok"):
                success_count += 1
            else:
                failed_count += 1

    await asyncio.gather(*[_run_one(j) for j in jobs])
    jobs_result.sort(key=lambda item: item.get("name", ""))

    return {
        "success": success_count > 0,
        "total": total,
        "success_count": success_count,
        "failed_count": failed_count,
        "output_dir": output_dir,
        "top_anchor": top_path,
        "pants_anchor": pants_path,
        "jobs": jobs_result,
    }
