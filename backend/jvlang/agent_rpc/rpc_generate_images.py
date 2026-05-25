"""Agent RPC: rpc_generate_images — 调用 API易 生成模特穿搭图"""
import os
import sys
import json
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


async def _call_apiyi_edit(clothing_path: str, prompt: str, model_path: str | None,
                           ref_path: str | None, api_base: str, api_key: str) -> dict | None:
    """调用 API易 images/edits 生成单张模特穿搭图。
    参考图：image[0]=衣服, image[1]=固定模特, image[2]=用户上传参考图(场景/风格)"""
    import httpx

    api_url = f"{api_base}/images/edits"
    timeout = httpx.Timeout(180.0)

    async with httpx.AsyncClient(timeout=timeout) as http:
        for attempt in range(MAX_RETRIES + 1):
            try:
                form = {
                    "model": (None, "gpt-image-2"),
                    "prompt": (None, prompt),
                    "response_format": (None, "b64_json"),
                    "output_format": (None, "png"),
                }
                files = [
                    ("image[]", (os.path.basename(clothing_path), open(clothing_path, "rb"), "image/jpeg"))
                ]
                if model_path and os.path.exists(model_path):
                    files.append(
                        ("image[]", (os.path.basename(model_path), open(model_path, "rb"), "image/png"))
                    )
                if ref_path and os.path.exists(ref_path):
                    files.append(
                        ("image[]", (os.path.basename(ref_path), open(ref_path, "rb"), "image/png"))
                    )

                resp = await http.post(
                    api_url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    data=form,
                    files=files,
                )

                if resp.status_code != 200:
                    error_text = resp.text[:500]
                    if "content_filter" in error_text.lower() or "safety" in error_text.lower():
                        return {"content_filtered": True}
                    if resp.status_code == 429:
                        wait = RETRY_DELAY * (2 ** attempt)
                        logger.warning(f"[gen_images] 429 限流, {wait}s后重试")
                        await asyncio.sleep(wait)
                        continue
                    logger.error(f"[gen_images] API {resp.status_code}: {error_text}")
                    if attempt < MAX_RETRIES:
                        await asyncio.sleep(RETRY_DELAY)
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
                    await asyncio.sleep(RETRY_DELAY)
                else:
                    logger.error(f"[gen_images] 最终失败: {e}")
                    return None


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
    """Agent 本地调用 API易 生成模特穿搭图。

    params:
      prompt: str — 英文生图 prompt
      clothing_images: list[str] — 衣服图路径（agent本地）
      model_image: str | None — 固定模特参考图路径
      ref_image_base64: str — 参考图 base64（用户上传的场景/风格图）
      api_base: str — API易 base URL
      api_key: str — API易 key
    """
    prompt = params.get("prompt", "")
    clothing_images = params.get("clothing_images", [])
    model_image = params.get("model_image", "")
    ref_image_base64 = params.get("ref_image_base64", "")
    api_base = params.get("api_base", "https://api.apiyi.com/v1")
    api_key = params.get("api_key", "")

    if not api_key:
        return {"success": False, "error": "缺少 api_key"}
    if not clothing_images:
        return {"success": False, "error": "没有衣服图片"}
    if not prompt:
        return {"success": False, "error": "缺少 prompt"}

    # Validate images exist
    valid_clothes = []
    for p in clothing_images[:MAX_IMAGES]:
        if os.path.exists(p):
            valid_clothes.append(p)
        else:
            logger.warning(f"[gen_images] 图片不存在跳过: {p}")

    if not valid_clothes:
        return {"success": False, "error": "所有衣服图片都不存在"}

    model_path = model_image if model_image and os.path.exists(model_image) else None
    if model_path:
        logger.info(f"[gen_images] 固定模特图: {model_path}")

    # 参考图：用户上传的 base64 → 临时文件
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

    output_dir = os.path.dirname(valid_clothes[0])
    generated = []
    failed = 0

    for i, img_path in enumerate(valid_clothes):
        logger.info(f"[gen_images] 生图 {i+1}/{len(valid_clothes)}: {os.path.basename(img_path)}")
        # Merge model + ref into single third reference for API
        result = await _call_apiyi_edit(img_path, prompt, model_path, ref_path, api_base, api_key)

        if result is None:
            failed += 1
            continue
        if result.get("content_filtered"):
            logger.warning(f"[gen_images] {i+1} 被内容审查拦截")
            failed += 1
            continue

        saved = _save_image(result["b64_json"], output_dir, i)
        generated.append(saved)
        logger.info(f"[gen_images] 已保存: {saved}")

    return {
        "success": len(generated) > 0,
        "generated": generated,
        "failed": failed,
        "total": len(valid_clothes),
    }
