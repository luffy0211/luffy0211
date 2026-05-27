"""Agent RPC: rpc_batch_generate — 批量 AI 模特生图（衣服换到模特+场景）"""
import asyncio
import base64
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

logger = logging.getLogger("agent.rpc_batch_generate")

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def _find_images(folder: str) -> list[str]:
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(
        str(p) for p in folder.iterdir()
        if p.suffix.lower() in SUPPORTED_EXTS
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
            if f.suffix.lower() in SUPPORTED_EXTS
        )
    return []


def _build_jobs(clothes: list[str], refs: list[str], all_refs: bool, per_item: int) -> list[dict]:
    jobs = []
    for cloth in clothes:
        cname = Path(cloth).stem
        if all_refs:
            for ref in refs:
                rname = Path(ref).stem
                jobs.append({"cloth": cloth, "ref": ref, "name": f"{cname}__{rname}"})
        else:
            for ni in range(per_item):
                ref = refs[ni % len(refs)]
                rname = Path(ref).stem
                suffix = f"__{rname}_{ni+1:02d}" if per_item > 1 else f"__{rname}" if len(refs) > 1 else ""
                name = f"{cname}{suffix}" if suffix else cname
                jobs.append({"cloth": cloth, "ref": ref, "name": name})
    return jobs


def _read_file(path: str) -> tuple[bytes, str]:
    with open(path, "rb") as f:
        return f.read(), os.path.basename(path)


def _call_apiyi_sync(clothing_path: str, model_path: str, ref_path: str,
                     prompt: str, api_base: str, api_key: str, model: str,
                     timeout: int) -> dict | None:
    """同步调用 API易 images/edits，返回 {"b64_json": ...} 或 None"""
    import requests

    api_url = f"{api_base}/images/edits"

    try:
        cloth_data, cloth_name = _read_file(clothing_path)
        files = [("image", (cloth_name, cloth_data, "image/jpeg"))]

        if model_path and os.path.exists(model_path):
            model_data, model_name = _read_file(model_path)
            files.append(("image", (model_name, model_data, "image/png")))

        if ref_path and os.path.exists(ref_path):
            ref_data, ref_name = _read_file(ref_path)
            files.append(("image", (ref_name, ref_data, "image/png")))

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
            logger.warning(f"[batch_gen] HTTP {resp.status_code}: {resp.text[:200]}")
            return None

        result = resp.json()
        b64 = result.get("data", [{}])[0].get("b64_json", "")
        if not b64:
            return None
        if b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        return {"b64_json": b64}

    except Exception as e:
        logger.warning(f"[batch_gen] API 调用失败: {e}")
        return None


def _save_image(b64: str, output_dir: str, name: str) -> str:
    try:
        from PIL import Image as PILImage
    except ImportError:
        PILImage = None

    subdir = os.path.join(output_dir, "gpt_processed")
    os.makedirs(subdir, exist_ok=True)
    filepath = os.path.join(subdir, f"{name}.jpg")

    b64_padded = b64 + "=" * ((4 - len(b64) % 4) % 4)
    img_bytes = base64.b64decode(b64_padded)

    if PILImage:
        img = PILImage.open(BytesIO(img_bytes))
        img.convert("RGB").save(filepath, "JPEG", quality=92)
    else:
        with open(filepath, "wb") as f:
            f.write(img_bytes)

    return filepath


def _do_one_job(job: dict, model_path: str, prompt: str, output_dir: str,
                api_base: str, api_key: str, model: str,
                retries: int, timeout: int) -> dict:
    """执行单个 job，返回 {cloth, ref, name, ok, output_path, error}。纯同步，线程安全。"""
    cloth = job["cloth"]
    ref = job["ref"]
    name = job["name"]

    for attempt in range(retries + 1):
        result = _call_apiyi_sync(cloth, model_path, ref, prompt, api_base, api_key, model, timeout)
        if result and result.get("b64_json"):
            path = _save_image(result["b64_json"], output_dir, name)
            return {"cloth": cloth, "ref": ref, "name": name, "ok": True, "output_path": path}
        if attempt < retries:
            time.sleep(3 * (2 ** attempt))

    return {"cloth": cloth, "ref": ref, "name": name, "ok": False, "output_path": "", "error": "API 调用失败"}


async def rpc_batch_generate(params: dict) -> dict:
    """Agent 本地批量生成模特穿搭图。

    params:
      clothing_folder: str
      model_path: str
      ref_folder: str
      prompt: str
      all_refs: bool
      per_item: int
      concurrency: int
      retries: int
      timeout: int
      api_base: str
      api_key: str
      model: str
    """
    clothing_folder = params.get("clothing_folder", "")
    model_path = params.get("model_path", "")
    ref_folder = params.get("ref_folder", "")
    prompt = params.get("prompt", "")
    all_refs = params.get("all_refs", False)
    per_item = params.get("per_item", 1)
    concurrency = params.get("concurrency", 5)
    retries = params.get("retries", 2)
    timeout = params.get("timeout", 180)
    api_base = params.get("api_base", "https://api.apiyi.com/v1")
    api_key = params.get("api_key", "")
    model = params.get("model", "gpt-image-2-all")

    if not api_key:
        return {"success": False, "error": "缺少 api_key"}
    if not clothing_folder or not os.path.isdir(clothing_folder):
        return {"success": False, "error": f"衣服文件夹不存在: {clothing_folder}"}
    if not model_path or not os.path.exists(model_path):
        return {"success": False, "error": f"模特图不存在: {model_path}"}

    clothes = _find_images(clothing_folder)
    refs = _find_ref_images(ref_folder) if ref_folder else []
    if not clothes:
        return {"success": False, "error": "衣服文件夹中没有图片"}
    if not refs:
        return {"success": False, "error": "没有找到参考图"}

    jobs = _build_jobs(clothes, refs, all_refs, per_item)
    output_dir = os.path.join(clothing_folder, "gpt_processed")
    total = len(jobs)

    logger.info(f"[batch_gen] 开始: {len(clothes)}件衣服 × {len(refs)}场景 = {total}张, 并发{concurrency}")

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
                None, _do_one_job, job, model_path, prompt, output_dir,
                api_base, api_key, model, retries, timeout
            )
        async with lock:
            jobs_result.append(result)
            if result.get("ok"):
                success_count += 1
            else:
                failed_count += 1

    await asyncio.gather(*[_run_one(j) for j in jobs])

    return {
        "success": success_count > 0,
        "total": total,
        "success_count": success_count,
        "failed_count": failed_count,
        "jobs": jobs_result,
    }
