"""AI 图片处理器 — 调用 GPT Image 2 + 本地存储 + 进度上报"""
import asyncio
import base64
import json
import logging
import os
import random
from datetime import datetime
from io import BytesIO

from PIL import Image
from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from jvlang.config import (
    OPENAI_API_KEY, OPENAI_IMAGE_MODEL,
    AI_IMAGE_SUBDIR, AI_IMAGE_QUALITY as JPG_QUALITY,
    MAX_IMAGES_PER_TASK, RATE_LIMIT_DELAY,
)
from jvlang.models import Product, Task
from jvlang.services.ai_prompt_builder import build_prompt, generate_model_params

logger = logging.getLogger("ai_image_processor")

MAX_RETRIES = 2
RETRY_DELAY = 3


async def _extract_features(title: str, color: str, material: str, fabric: str) -> dict:
    """调用 GPT-4o-mini 提取服装结构化特征，失败时返回最简 fallback"""
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)
    try:
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": "你是童装商品分析助手。根据输入的标题/颜色/材质/面料，输出 JSON，字段：garment_type, colors_detail, pattern_detail, collar, sleeve, fabric_texture, key_features。只输出 JSON。"
            }, {
                "role": "user",
                "content": f"标题:{title}\n颜色:{color}\n材质:{material}\n面料:{fabric}"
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
            "pattern_detail": "", "collar": "", "sleeve": "",
            "fabric_texture": fabric or material, "key_features": ""
        }


async def _call_openai_with_reference(image_path: str, prompt: str) -> dict | None:
    """发送参考图+prompt 到 GPT Image 2，返回 {"image_bytes": bytes} 或 {"content_filtered": True} 或 None"""
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    ext = os.path.splitext(image_path)[1].lower().replace(".", "")
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext

    try:
        resp = await client.chat.completions.create(
            model=OPENAI_IMAGE_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{image_b64}"}}
                ]
            }],
            max_tokens=4096,
        )
        content = resp.choices[0].message.content
        if not content:
            return None
        return {"raw_content": content}
    except Exception as e:
        error_msg = str(e)
        if "content_filter" in error_msg.lower() or "safety" in error_msg.lower():
            return {"content_filtered": True}
        raise


async def _save_generated_image(image_bytes: bytes, product_dir: str, index: int) -> str:
    """保存为 JPG 到 gpt_processed/ 子目录"""
    subdir = os.path.join(product_dir, AI_IMAGE_SUBDIR)
    os.makedirs(subdir, exist_ok=True)
    filename = f"img_{index + 1:02d}.jpg"
    filepath = os.path.join(subdir, filename)
    img = Image.open(BytesIO(image_bytes))
    img.convert("RGB").save(filepath, "JPEG", quality=JPG_QUALITY)
    return filepath


async def _process_single_image(image_path: str, prompt: str, product_dir: str, index: int) -> str | None:
    """处理单张图片，返回保存路径或 None"""
    import httpx

    for attempt in range(MAX_RETRIES + 1):
        try:
            result = await _call_openai_with_reference(image_path, prompt)
            if result is None:
                logger.error(f"API 返回空响应 [{image_path}]")
                return None
            if result.get("content_filtered"):
                logger.warning(f"图片被内容审查拦截 [{image_path}]")
                return None

            raw = result.get("raw_content", "")
            if raw.startswith("http"):
                async with httpx.AsyncClient() as http:
                    r = await http.get(raw, timeout=30)
                    r.raise_for_status()
                    img_bytes = r.content
            elif raw.startswith("data:image"):
                img_bytes = base64.b64decode(raw.split(",", 1)[1])
            elif "https://" in raw:
                import re
                urls = re.findall(r'https://[^\s"\'<>]+\.(?:png|jpg|jpeg|webp)', raw)
                if urls:
                    async with httpx.AsyncClient() as http:
                        r = await http.get(urls[0], timeout=30)
                        r.raise_for_status()
                        img_bytes = r.content
                else:
                    img_bytes = base64.b64decode(raw)
            else:
                img_bytes = base64.b64decode(raw)

            return await _save_generated_image(img_bytes, product_dir, index)
        except Exception as e:
            if attempt < MAX_RETRIES:
                wait = RETRY_DELAY * (2 ** attempt)
                logger.warning(f"第{attempt+1}次失败，{wait}s后重试: {e}")
                await asyncio.sleep(wait)
            else:
                logger.error(f"图片处理最终失败 [{image_path}]: {e}")
                return None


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

    # 先估算总数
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
    total_images = estimated_total

    for pid in product_ids:
        await asyncio.sleep(RATE_LIMIT_DELAY)

        # 检查取消
        async with db_factory() as s:
            t = await s.get(Task, task_id)
            if t and t.status == "cancelled":
                async with db_factory() as s2:
                    t2 = await s2.get(Task, task_id)
                    if t2:
                        t2.result_json = json.dumps({"cancelled": True, "processed": processed}, ensure_ascii=False)
                        await s2.commit()
                return

        async with db_factory() as s:
            product = await s.get(Product, pid)
            if not product:
                continue

            main_images = [x for x in (product.main_images or "").split(";") if x.strip()]
            if not main_images:
                continue

            product_dir = os.path.dirname(main_images[0])

            # 特征提取（仅首次）
            if force or not product.ai_features_json or product.ai_features_json == "{}":
                features = await _extract_features(
                    product.title or "", product.color or "",
                    product.material or "", product.fabric or ""
                )
                product.ai_features_json = json.dumps(features, ensure_ascii=False)
                await s.commit()

            # per-product 随机模特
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

                prompt = build_prompt(scene, product, model_params, idx)
                result_path = await _process_single_image(img_path, prompt, product_dir, idx)

                if result_path:
                    ai_list[idx] = result_path
                    success_count += 1
                else:
                    ai_list[idx] = None
                    failed_count += 1

                product.ai_images = json.dumps(ai_list, ensure_ascii=False)
                processed += 1
                total_images = processed
                await s.commit()

                # 进度写入 task
                task.result_json = json.dumps({
                    "success_count": success_count,
                    "failed_count": failed_count,
                    "skipped_count": skipped_count,
                    "total_products": len(product_ids),
                    "completed_products": product_ids.index(pid) + (1 if idx == len(main_images) - 1 else 0),
                    "total_images": total_images,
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
