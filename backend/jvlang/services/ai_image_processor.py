"""AI 图片处理器 — 调用 GPT Image 2 (API易 httpx) + 本地存储 + 进度上报"""
import asyncio
import base64
import json
import logging
import os
import random
from datetime import datetime
from io import BytesIO

import httpx
from PIL import Image
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import async_sessionmaker

from jvlang.config import (
    OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_IMAGE_MODEL,
    AI_IMAGE_SUBDIR, AI_IMAGE_QUALITY as JPG_QUALITY,
    AI_MODEL_IMAGE_GIRL, AI_MODEL_IMAGE_BOY,
    MAX_IMAGES_PER_TASK, RATE_LIMIT_DELAY,
)
from jvlang.models import Product, Task
from jvlang.services.ai_prompt_builder import build_prompt, generate_model_params

logger = logging.getLogger("ai_image_processor")

MAX_RETRIES = 2
RETRY_DELAY = 3


async def _extract_features(title: str, color: str, material: str, fabric: str) -> dict:
    """调用 GPT-4o-mini 提取服装结构化特征（英文输出），失败时返回最简 fallback"""
    client = AsyncOpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)
    try:
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": "You are a children's clothing product analyst. Given a product title/color/material/fabric (may be in Chinese), output ONLY a JSON object in English with these fields: garment_type (complete clothing description in English, e.g. 'pink floral print dress set with leggings and cardigan'), colors_detail (specific colors in English), pattern_detail (pattern description), collar (collar/neckline style), sleeve (sleeve style), fabric_texture (fabric feel and weight), key_features (key design details like bows, ruffles, zippers). Output only JSON, no explanation."
            }, {
                "role": "user",
                "content": f"Title: {title}\nColor: {color}\nMaterial: {material}\nFabric: {fabric}"
            }],
            temperature=0.3,
            max_tokens=500,
        )
        text = resp.choices[0].message.content.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text)
    except Exception as e:
        logger.warning(f"LLM 特征提取失败，使用 fallback: {e}")
        return {
            "garment_type": title, "colors_detail": color,
            "pattern_detail": "match reference image exactly", "collar": "match reference image exactly",
            "sleeve": "match reference image exactly",
            "fabric_texture": fabric or material, "key_features": ""
        }


async def _call_api_images_edit(clothing_path: str, prompt: str, model_path: str | None = None) -> dict | None:
    """通过 API易 images.edit (multipart) 发送参考图+prompt
    双参考图模式：clothing_path (衣服) + model_path (固定模特，可选)
    返回 {"b64_json": "..."} 或 {"content_filtered": True} 或 None
    """
    api_url = f"{OPENAI_BASE_URL}/images/edits"

    async with httpx.AsyncClient(timeout=180.0) as http:
        for attempt in range(MAX_RETRIES + 1):
            try:
                form = {
                    "model": (None, OPENAI_IMAGE_MODEL),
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

                resp = await http.post(
                    api_url,
                    headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                    data=form,
                    files=files,
                )

                if resp.status_code != 200:
                    error_text = resp.text[:500]
                    if "content_filter" in error_text.lower() or "safety" in error_text.lower():
                        return {"content_filtered": True}
                    if resp.status_code == 429:
                        wait = RETRY_DELAY * (2 ** attempt)
                        logger.warning(f"429 限流, {wait}s后重试")
                        await asyncio.sleep(wait)
                        continue
                    logger.error(f"API 错误 {resp.status_code}: {error_text}")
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
                    logger.warning(f"第{attempt+1}次失败，{RETRY_DELAY}s后重试: {e}")
                    await asyncio.sleep(RETRY_DELAY)
                else:
                    logger.error(f"API 调用最终失败: {e}")
                    return None


def _get_model_image_path(gender: str) -> str | None:
    """根据性别返回固定模特图路径"""
    if "男" in (gender or ""):
        return AI_MODEL_IMAGE_BOY if AI_MODEL_IMAGE_BOY else None
    return AI_MODEL_IMAGE_GIRL if AI_MODEL_IMAGE_GIRL else None


async def _save_generated_image(image_b64: str, product_dir: str, index: int) -> str:
    """base64→JPG 保存到 gpt_processed/ 子目录"""
    subdir = os.path.join(product_dir, AI_IMAGE_SUBDIR)
    os.makedirs(subdir, exist_ok=True)
    filename = f"img_{index + 1:02d}.jpg"
    filepath = os.path.join(subdir, filename)

    b64 = image_b64
    b64 += "=" * ((4 - len(b64) % 4) % 4)
    img_bytes = base64.b64decode(b64)

    img = Image.open(BytesIO(img_bytes))
    img.convert("RGB").save(filepath, "JPEG", quality=JPG_QUALITY)
    return filepath


async def _process_single_image(
    clothing_path: str, prompt: str, product_dir: str, index: int, model_path: str | None = None
) -> str | None:
    """处理单张图片，返回保存路径或 None"""
    result = await _call_api_images_edit(clothing_path, prompt, model_path)
    if result is None:
        logger.error(f"API 返回空响应 [{clothing_path}]")
        return None
    if result.get("content_filtered"):
        logger.warning(f"图片被内容审查拦截 [{clothing_path}]")
        return None
    return await _save_generated_image(result["b64_json"], product_dir, index)


async def run_ai_process(db_factory: async_sessionmaker, task_id: int):
    """后台入口，由 task_executor 调用"""
    async with db_factory() as db:
        task = await db.get(Task, task_id)
        if not task or task.status == "cancelled":
            return
        task.status = "running"
        task.started_at = datetime.now()
        await db.commit()

    config = json.loads(task.config_json or "{}")
    product_ids = config.get("product_ids", [])
    scene = config.get("scene", "outdoor")
    force = config.get("force", False)
    preview = config.get("preview", False)

    estimated_total = 0
    for pid in product_ids:
        async with db_factory() as s:
            p = await s.get(Product, pid)
            if p:
                imgs = [x for x in (p.main_images or "").split(";") if x.strip()]
                estimated_total += len(imgs)
            if preview:
                estimated_total = 1
                break

    if estimated_total > MAX_IMAGES_PER_TASK:
        async with db_factory() as s:
            t = await s.get(Task, task_id)
            if t:
                t.status = "failed"
                t.result_json = json.dumps({"error": f"超过单任务上限 {MAX_IMAGES_PER_TASK} 张"}, ensure_ascii=False)
                await s.commit()
        return

    success_count = 0
    failed_count = 0
    skipped_count = 0
    processed = 0

    for pid in product_ids:
        await asyncio.sleep(RATE_LIMIT_DELAY)

        async with db_factory() as s:
            t = await s.get(Task, task_id)
            if t and t.status == "cancelled":
                t.result_json = json.dumps({"cancelled": True, "processed": processed}, ensure_ascii=False)
                await s.commit()
                return

        async with db_factory() as s:
            product = await s.get(Product, pid)
            if not product:
                continue

            main_images = [x for x in (product.main_images or "").split(";") if x.strip()]
            if not main_images:
                continue

            product_dir = os.path.dirname(main_images[0])
            model_path = _get_model_image_path(product.gender or "")

            # 特征提取（仅首次）
            if force or not product.ai_features_json or product.ai_features_json == "{}":
                features = await _extract_features(
                    product.title or "", product.color or "",
                    product.material or "", product.fabric or ""
                )
                product.ai_features_json = json.dumps(features, ensure_ascii=False)
                await s.commit()

            # per-product 随机模特参数（用于 prompt 中的文字描述）
            random.seed(pid)
            model_params = generate_model_params(product.gender or "")

            ai_list = json.loads(product.ai_images or "[]")
            while len(ai_list) < len(main_images):
                ai_list.append(None)

            for idx, img_path in enumerate(main_images):
                if preview and processed >= 1:
                    break

                if not force and idx < len(ai_list) and ai_list[idx] is not None:
                    skipped_count += 1
                    processed += 1
                    continue

                prompt = build_prompt(scene, product, model_params, idx, has_model_image=bool(model_path))
                result_path = await _process_single_image(img_path, prompt, product_dir, idx, model_path)

                if result_path:
                    ai_list[idx] = result_path
                    success_count += 1
                else:
                    ai_list[idx] = None
                    failed_count += 1

                product.ai_images = json.dumps(ai_list, ensure_ascii=False)
                processed += 1
                await s.commit()

                task.result_json = json.dumps({
                    "success_count": success_count,
                    "failed_count": failed_count,
                    "skipped_count": skipped_count,
                    "total_products": len(product_ids),
                    "completed_products": product_ids.index(pid) + (1 if idx == len(main_images) - 1 else 0),
                    "total_images": processed,
                    "current_product_id": pid,
                    "current_product_title": product.title,
                }, ensure_ascii=False)
                await s.commit()

            if preview and processed >= 1:
                break

    async with db_factory() as s:
        task_final = await s.get(Task, task_id)
        if task_final and task_final.status not in ("failed", "cancelled"):
            task_final.status = "done"
            task_final.finished_at = datetime.now()
            task_final.result_json = json.dumps({
                "success_count": success_count,
                "failed_count": failed_count,
                "skipped_count": skipped_count,
            }, ensure_ascii=False)
            await s.commit()
