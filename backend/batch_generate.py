"""
批量 AI 模特生图 — 封装 API易 images/edits（并发版）。

三图模式: 衣服(IMAGE1) + 模特(IMAGE2) + 场景参考(IMAGE3) → 换装到场景

用法:
  python batch_generate.py -i ./clothes/ -m ./model.png -r ./scenes/ --all-refs
  python batch_generate.py -i ./clothes/ -m ./model.png -r ./scenes/ --all-refs -c 8 --dry-run

依赖: pip install requests pillow python-dotenv
"""
import argparse
import base64
import os
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

import requests
from dotenv import load_dotenv
from PIL import Image

load_dotenv(Path(__file__).resolve().parent / ".env")

API_KEY = os.getenv("OPENAI_API_KEY", "")
API_BASE = os.getenv("OPENAI_BASE_URL", "https://api.apiyi.com/v1")
API_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2-all")

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

DEFAULT_PROMPT = (
    "IMAGE 1 is the clothing to wear. IMAGE 2 is the child model. IMAGE 3 is the scene to keep. "
    "Dress the child model from IMAGE 2 in the exact clothing from IMAGE 1. "
    "The clothing must be reproduced EXACTLY — identical colors, identical patterns, identical fabric texture, "
    "identical collar, identical sleeves, identical every detail. Do not change, add, or remove anything from IMAGE 1. "
    "The pants are cropped/capri length (六分裤), ending mid-calf. Preserve this exact length. "
    "Place the child model from IMAGE 2 into the exact scene from IMAGE 3. "
    "Copy the pose, body angle, posture, and composition from IMAGE 3 exactly — only swap the person. "
    "Keep IMAGE 3 background, lighting direction, shadow positions, color tone, and environment exactly the same. "
    "The child model is a young East Asian girl, age 5-7, round soft cheeks, bright eyes, "
    "long dark hair, natural child proportions, visible skin texture. "
    "Photorealistic children's fashion e-commerce photo. Real photo, not CGI. "
    "Natural skin texture, no watermarks, no text, no logos, no plastic skin, no AI artifacts."
)


def find_images(folder: str) -> list[Path]:
    folder = Path(folder)
    if not folder.is_dir():
        print(f"[ERROR] 文件夹不存在: {folder}")
        sys.exit(1)
    imgs = sorted(p for p in folder.iterdir() if p.suffix.lower() in SUPPORTED_EXTS)
    print(f"[INFO] 衣服图片: {len(imgs)} 张")
    return imgs


def find_ref_images(ref_path: str) -> list[Path]:
    p = Path(ref_path)
    if not p.exists():
        print(f"[ERROR] 参考图路径不存在: {ref_path}")
        sys.exit(1)
    if p.is_file():
        return [p]
    return sorted(f for f in p.iterdir() if f.suffix.lower() in SUPPORTED_EXTS)


def _read_file(path: str) -> tuple[bytes, str]:
    """读取文件返回 (bytes, filename)。用完记得 bytes 会被 GC。"""
    with open(path, "rb") as f:
        return f.read(), os.path.basename(path)


def call_apiyi(clothing_path: str, model_path: str, ref_path: str,
               prompt: str, timeout: int = 180) -> bytes | None:
    """调用 API易 images/edits，成功返回图片 bytes，失败返回 None。"""
    api_url = f"{API_BASE}/images/edits"

    try:
        # 先读文件再构建 multipart，避免文件句柄泄露
        cloth_data, cloth_name = _read_file(clothing_path)
        files = [("image", (cloth_name, cloth_data, "image/jpeg"))]

        if model_path and os.path.exists(model_path):
            model_data, model_name = _read_file(model_path)
            files.append(("image", (model_name, model_data, "image/png")))

        if ref_path and os.path.exists(ref_path):
            ref_data, ref_name = _read_file(ref_path)
            files.append(("image", (ref_name, ref_data, "image/png")))

        form = {
            "model": (None, API_MODEL),
            "prompt": (None, prompt),
            "response_format": (None, "b64_json"),
        }

        resp = requests.post(
            api_url,
            headers={"Authorization": f"Bearer {API_KEY}"},
            data=form,
            files=files,
            timeout=timeout,
        )

        if resp.status_code != 200:
            return None

        result = resp.json()
        b64 = result.get("data", [{}])[0].get("b64_json", "")
        if not b64:
            return None
        if b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]

        b64_padded = b64 + "=" * ((4 - len(b64) % 4) % 4)
        return base64.b64decode(b64_padded)

    except Exception as e:
        import traceback
        print(f"  [ERR] {e}", file=sys.stderr)
        return None


def save_image(img_bytes: bytes, output_dir: str, name: str) -> str:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    filepath = out / f"{name}.jpg"
    img = Image.open(BytesIO(img_bytes))
    img.convert("RGB").save(str(filepath), "JPEG", quality=92)
    return str(filepath)


def build_jobs(clothes: list[Path], refs: list[Path], all_refs: bool, per_item: int) -> list[tuple[Path, Path, str]]:
    jobs = []
    for cloth in clothes:
        cname = cloth.stem
        if all_refs:
            for ref in refs:
                jobs.append((cloth, ref, f"{cname}__{ref.stem}"))
        else:
            for ni in range(per_item):
                ref = refs[ni % len(refs)]
                rname = ref.stem
                suffix = f"__{rname}" if per_item > 1 else f"__{rname}" if len(refs) > 1 else ""
                name = f"{cname}{suffix}_{ni+1:02d}" if per_item > 1 and len(refs) <= 1 else f"{cname}{suffix}"
                jobs.append((cloth, ref, name))
    return jobs


def _do_one(job: tuple, model_path: str, prompt: str, output_dir: str,
            retries: int, timeout: int) -> tuple[str, bool, str]:
    """执行单个 job → (name, ok, detail)。线程安全（无共享状态）。"""
    cloth, ref, name = job
    for attempt in range(retries + 1):
        img_bytes = call_apiyi(str(cloth), model_path, str(ref), prompt, timeout)
        if img_bytes:
            path = save_image(img_bytes, output_dir, name)
            return (name, True, os.path.basename(path))
        if attempt < retries:
            time.sleep(3 * (2 ** attempt))
    return (name, False, "FAIL")


def main():
    parser = argparse.ArgumentParser(description="批量 AI 模特生图 — 衣服换到模特+场景（并发）")
    parser.add_argument("--input", "-i", required=True, help="衣服图片文件夹 (IMAGE 1)")
    parser.add_argument("--model", "-m", required=True, help="固定模特图路径 (IMAGE 2)")
    parser.add_argument("--ref", "-r", required=True, help="参考场景图，单张或文件夹 (IMAGE 3)")
    parser.add_argument("--output", "-o", default="", help="输出目录（默认 input 下的 gpt_processed/）")
    parser.add_argument("--prompt", "-p", default=DEFAULT_PROMPT, help="生图 prompt（英文）")
    parser.add_argument("--all-refs", action="store_true", help="每件衣服 × 全部参考图各一张")
    parser.add_argument("--per-item", "-n", type=int, default=1, help="每件衣服生几张 (默认 1)")
    parser.add_argument("--concurrency", "-c", type=int, default=5, help="并发数 (默认 5)")
    parser.add_argument("--retries", type=int, default=2, help="失败重试次数 (默认 2)")
    parser.add_argument("--timeout", type=int, default=180, help="单次请求超时秒数 (默认 180)")
    parser.add_argument("--start", type=int, default=0, help="从第几个 job 开始 (断点续传)")
    parser.add_argument("--dry-run", action="store_true", help="只预览不调用 API")
    args = parser.parse_args()

    if not API_KEY:
        print("[ERROR] .env 中缺少 OPENAI_API_KEY")
        sys.exit(1)

    clothes = find_images(args.input)
    refs = find_ref_images(args.ref)
    if not clothes:
        print("[ERROR] 没有找到衣服图片"); sys.exit(1)
    if not refs:
        print("[ERROR] 没有找到参考图"); sys.exit(1)

    jobs = build_jobs(clothes, refs, args.all_refs, args.per_item)
    if args.start > 0:
        jobs = jobs[args.start:]

    total = len(jobs)
    output_base = args.output or os.path.join(args.input, "gpt_processed")

    print(f"[INFO] 模特图: {args.model}")
    print(f"[INFO] 参考场景: {len(refs)} 张")
    print(f"[INFO] 任务数: {total} (={len(clothes)}件 × {len(refs) if args.all_refs else args.per_item}场景)")
    print(f"[INFO] 并发数: {args.concurrency}")
    print(f"[INFO] API: {API_BASE} | 模型: {API_MODEL}")
    print()

    if args.dry_run:
        print("── 预览 (dry-run) ──")
        for i, (cloth, ref, name) in enumerate(jobs):
            print(f"  [{i+1:03d}] {cloth.name}  +  {ref.name}  ->  {name}.jpg")
        print(f"\n共 {total} 张，确认后去掉 --dry-run 执行")
        return

    success = 0
    failed = 0
    done = 0
    lock = threading.Lock()
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {
            pool.submit(_do_one, job, args.model, args.prompt, output_base, args.retries, args.timeout): job
            for job in jobs
        }
        for future in as_completed(futures):
            name, ok, detail = future.result()
            with lock:
                done += 1
                if ok:
                    success += 1
                    print(f"[{done:03d}/{total}] OK  {name}  ->  {detail}")
                else:
                    failed += 1
                    print(f"[{done:03d}/{total}] FAIL {name}")
                elapsed = time.time() - t0
                rate = done / elapsed if elapsed > 0 else 0
                eta = (total - done) / rate if rate > 0 else 0
                print(f"      进度 {done}/{total} | 成功 {success} | 失败 {failed} | {rate:.1f}张/min | ETA {eta/60:.1f}min")

    elapsed = time.time() - t0
    print(f"\n{'='*50}")
    print(f"完成: {success}/{total} 成功, {failed} 失败, 耗时 {elapsed/60:.1f}min, {total/elapsed*60:.1f}张/min")
    if failed > 0:
        print(f"失败率: {failed/total*100:.1f}%")


if __name__ == "__main__":
    main()
