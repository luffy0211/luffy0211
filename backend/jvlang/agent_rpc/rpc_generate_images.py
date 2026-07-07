"""Agent RPC: rpc_generate_images — 调用 API易 生成模特穿搭图"""
import os
import sys
import base64
import logging
import asyncio
from io import BytesIO

logger = logging.getLogger("agent.rpc_generate_images")

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

try:
    from PIL import Image
except ImportError:
    Image = None

MAX_IMAGES = 5
MAX_RETRIES = 2
RETRY_DELAY = 3


def _strengthen_clothing_prompt(prompt: str, has_ref_image: bool) -> str:
    """Add a last-mile product fidelity contract before image edits."""
    guard = (
        "NON-NEGOTIABLE PRODUCT FIDELITY: IMAGE 1 is the only source for the outfit. "
        "The child must wear the exact garment from IMAGE 1, with the same top, bottom, "
        "colors, stripe direction, pattern, collar, sleeves, hem, fabric texture, and fit. "
        "Do not invent, simplify, replace, recolor, or borrow any clothing item. "
    )
    if has_ref_image:
        guard += (
            "IMAGE 3 is only a reference for background, lighting, camera angle, and pose. "
            "Never copy clothing, shoes, hats, bags, accessories, outfit colors, logos, or "
            "person identity from IMAGE 3. If IMAGE 3 conflicts with IMAGE 1, IMAGE 1 wins. "
            "Do not add trees, flowers, plants, toys, balloons, animals, extra people, "
            "furniture, benches, signs, text, logos, bags, hats, props, decorative objects, "
            "or architecture unless that exact object is already clearly visible in IMAGE 3. "
            "Do not make the child hold or touch any object unless it already exists in "
            "IMAGE 3 and is reachable. The child must be physically integrated into the "
            "existing scene with correct scale, perspective, foot contact, and shadows. "
        )
    else:
        guard += (
            "No scene reference is provided. Do not refer to IMAGE 3. Use a simple clean "
            "children's fashion setting with no props. Do not add trees, flowers, plants, "
            "toys, balloons, animals, extra people, furniture, benches, signs, text, logos, "
            "bags, hats, or decorative objects. "
        )
    guard += (
        "Before final output, verify the visible outfit matches IMAGE 1. "
        "If unsure, prioritize exact clothing reproduction and no-extra-object discipline "
        "over pose or scene accuracy. "
    )
    return f"{guard}\n\n{prompt}"


def _call_apiyi_edit_sync(clothing_path: str, prompt: str, model_path: str | None,
                          ref_path: str | None, api_base: str, api_key: str, model: str) -> dict | None:
    """同步调用 API易 images/edits（在 thread pool 中运行）。"""
    import requests

    api_url = f"{api_base}/images/edits"

    for attempt in range(MAX_RETRIES + 1):
        try:
            form = {
                "model": (None, model),
                "prompt": (None, prompt),
                "response_format": (None, "b64_json"),
            }
            files = [
                ("image", (os.path.basename(clothing_path), open(clothing_path, "rb"), "image/jpeg"))
            ]
            if model_path and os.path.exists(model_path):
                files.append(
                    ("image", (os.path.basename(model_path), open(model_path, "rb"), "image/png"))
                )
            if ref_path and os.path.exists(ref_path):
                files.append(
                    ("image", (os.path.basename(ref_path), open(ref_path, "rb"), "image/png"))
                )

            resp = requests.post(
                api_url,
                headers={"Authorization": f"Bearer {api_key}"},
                data=form,
                files=files,
                timeout=180,
            )

            if resp.status_code != 200:
                error_text = resp.text[:500]
                if "content_filter" in error_text.lower() or "safety" in error_text.lower():
                    return {"content_filtered": True}
                if resp.status_code == 429:
                    wait = RETRY_DELAY * (2 ** attempt)
                    logger.warning(f"[gen_images] 429 限流, {wait}s后重试")
                    import time as _time
                    _time.sleep(wait)
                    continue
                logger.error(f"[gen_images] API {resp.status_code}: {error_text}")
                if attempt < MAX_RETRIES:
                    import time as _time
                    _time.sleep(RETRY_DELAY)
                    continue
                return None

            result = resp.json()
            b64 = result.get("data", [{}])[0].get("b64_json", "")
            if not b64:
                return None
            if b64.startswith("data:"):
                b64 = b64.split(",", 1)[1]
            return {"b64_json": b64}

        except Exception as e:
            if attempt < MAX_RETRIES:
                logger.warning(f"[gen_images] 第{attempt+1}次失败: {e}")
                import time as _time
                _time.sleep(RETRY_DELAY)
            else:
                logger.error(f"[gen_images] 最终失败: {e}")
                return None


async def _call_apiyi_edit(clothing_path: str, prompt: str, model_path: str | None,
                           ref_path: str | None, api_base: str, api_key: str, model: str) -> dict | None:
    """调用 API易 images/edits — 在线程池中运行同步请求。"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None, _call_apiyi_edit_sync, clothing_path, prompt, model_path, ref_path, api_base, api_key, model
    )


def _save_image(b64: str, output_dir: str, index: int) -> str:
    """保存 base64 图片到 gpt_processed/ 目录，返回路径。"""
    subdir = os.path.join(output_dir, "gpt_processed")
    os.makedirs(subdir, exist_ok=True)
    filepath = os.path.join(subdir, f"img_{index + 1:02d}.jpg")

    b64_padded = b64 + "=" * ((4 - len(b64) % 4) % 4)
    img_bytes = base64.b64decode(b64_padded)

    if Image:
        img = Image.open(BytesIO(img_bytes))
        img.convert("RGB").save(filepath, "JPEG", quality=92)
    else:
        with open(filepath, "wb") as f:
            f.write(img_bytes)

    return filepath


async def rpc_generate_images(params: dict) -> dict:
    """Agent 本地调用 API易 生成 3 张模特穿搭图。v2.0.15-image-fix

    params:
      prompts: list[str] — 3 个英文 prompts（对应 3 张输出图）
      clothing_images: list[str] — 白底衣服图（只用第一张）
      model_image: str — 固定模特图路径
      ref_image_base64: str — 用户上传参考图 base64
      api_base: str
      api_key: str
      model: str
    """
    prompts = params.get("prompts", [])
    clothing_images = params.get("clothing_images", [])
    model_image = params.get("model_image", "")
    ref_image_base64 = params.get("ref_image_base64", "")
    api_base = params.get("api_base", "https://api.apiyi.com/v1")
    api_key = params.get("api_key", "")
    model = params.get("model", "gpt-image-2-all")

    if not api_key:
        return {"success": False, "error": "缺少 api_key"}
    if not clothing_images:
        return {"success": False, "error": "没有衣服图片"}
    if not prompts:
        return {"success": False, "error": "缺少 prompt"}

    # 只用第一张白底衣服图
    clothing_path = clothing_images[0] if clothing_images else ""
    if not clothing_path or not os.path.exists(clothing_path):
        return {"success": False, "error": f"衣服图不存在: {clothing_path}"}

    # 查找模特图（多路径尝试）
    model_path = None
    search_paths = [model_image] if model_image else []
    search_paths.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Jvlang", "data", "models", "model_template_girl.png"))
    for p in search_paths:
        if p and os.path.exists(p):
            model_path = p
            break
    if model_path:
        logger.info(f"[gen_images] 固定模特图: {model_path}")

    # 参考图：base64 → 临时文件
    ref_path = None
    if ref_image_base64:
        try:
            ref_dir = os.path.join(BASE_DIR, "data", "ref_images")
            os.makedirs(ref_dir, exist_ok=True)
            ref_path = os.path.join(ref_dir, f"ref_{int(__import__('time').time())}.png")
            b64_padded = ref_image_base64 + "=" * ((4 - len(ref_image_base64) % 4) % 4)
            with open(ref_path, "wb") as f:
                f.write(base64.b64decode(b64_padded))
            logger.info(f"[gen_images] 参考图已保存: {ref_path}")
        except Exception as e:
            logger.warning(f"[gen_images] 参考图保存失败: {e}")

    output_dir = os.path.dirname(clothing_path)
    strengthened_prompts = [
        _strengthen_clothing_prompt(str(p), bool(ref_path))
        for p in prompts
    ]

    async def gen_one(i: int, prompt: str):
        logger.info(f"[gen_images] 生图 {i+1}/{len(prompts)}: {prompt[:80]}...")
        result = await _call_apiyi_edit(clothing_path, prompt, model_path, ref_path, api_base, api_key, model)
        if result is None:
            return None
        if result.get("content_filtered"):
            logger.warning(f"[gen_images] {i+1} 被内容审查拦截")
            return None
        saved = _save_image(result["b64_json"], output_dir, i)
        logger.info(f"[gen_images] 已保存: {saved}")
        return saved

    results = await asyncio.gather(*[gen_one(i, p) for i, p in enumerate(strengthened_prompts)])
    generated = [r for r in results if r is not None]
    failed = len(results) - len(generated)

    # 编码为 base64 传回服务端上传 OSS
    generated_b64 = []
    for path in generated:
        try:
            with open(path, "rb") as f:
                generated_b64.append(base64.b64encode(f.read()).decode())
        except Exception:
            logger.exception("base64 编码失败: %s", path)

    return {
        "success": len(generated) > 0,
        "generated": generated,
        "generated_b64": generated_b64,
        "failed": failed,
        "total": len(prompts),
    }
