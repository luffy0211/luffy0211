"""3e3e 选品执行器 — 通过 Agent RPC 在本地执行爬取 → 数据清洗 → 写入 Product 表 → OSS 上传首图"""
import base64
import json
import logging
import os
import tempfile
import httpx
from datetime import datetime

from jvlang.database import async_session
from jvlang.models import SelectionTask, Product
from jvlang.agent_registry import agent_registry, AgentNotConnected
from jvlang.utils.oss_upload import upload_first_image
from jvlang.services.selection.normalizer import (
    normalize_price, extract_season, extract_safety_class, extract_age_range,
)

logger = logging.getLogger("selection.runner")


async def run_selection(task_id: int):
    """后台执行 3e3e 选品：调 agent RPC 爬取 → 入库"""
    async with async_session() as db:
        task = await db.get(SelectionTask, task_id)
        if not task:
            return
        task.status = "running"
        task.started_at = datetime.now()
        task.progress_pct = 5
        await db.commit()

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
    except AgentNotConnected:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = "本地代理未连接，请先下载并运行 jvlang-agent.exe"
            task.finished_at = datetime.now()
            await db.commit()
        return

    try:
        result = await agent_registry.call(
            conn.agent_id, "3e3e_selection", {"max_items": 200, "user_id": task.user_id}, timeout=3600.0,
        )
    except Exception as e:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = f"Agent 调用失败: {str(e)[:300]}"
            task.finished_at = datetime.now()
            await db.commit()
        return

    if not result.get("ok"):
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = result.get("error", "选品失败")[:300]
            task.finished_at = datetime.now()
            await db.commit()
        return

    products_data = result.get("products", [])
    if not products_data:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "done"
            task.progress_pct = 100
            task.result_json = json.dumps({"product_ids": [], "total": 0}, ensure_ascii=False)
            task.finished_at = datetime.now()
            await db.commit()
        return

    product_ids = []
    total = len(products_data)
    for idx, pdata in enumerate(products_data):
        # ── 数据清洗 ──
        title = pdata.get("title", "")
        raw_price = pdata.get("price", "")
        cleaned_price = normalize_price(raw_price)
        season = pdata.get("season", "") or extract_season(title)
        safety_class, safety_label = extract_safety_class(title)
        age_range = pdata.get("height", "") or extract_age_range(title)

        async with async_session() as db:
            product = Product(
                user_id=task.user_id,
                title=title,
                price=str(cleaned_price) if cleaned_price else str(raw_price),
                url=pdata.get("url", ""),
                style=pdata.get("style", ""),
                color=pdata.get("color", ""),
                season=season,
                material=pdata.get("material", ""),
                fabric=pdata.get("fabric", ""),
                safety_level=safety_class or pdata.get("safety_level", ""),
                height=age_range or pdata.get("height", ""),
                gender=pdata.get("gender", ""),
                main_images=pdata.get("main_images", ""),
                sku_images=pdata.get("sku_images", ""),
                source="3e3e",
                status="crawled",
                crawled_at=datetime.now(),
            )
            db.add(product)
            await db.commit()
            await db.refresh(product)

            # 首图上传 OSS
            oss_b64 = pdata.get("oss_image_b64", "")
            image_urls = pdata.get("image_urls", [])

            if oss_b64 or image_urls:
                try:
                    if oss_b64:
                        img_data = base64.b64decode(oss_b64)
                        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                            tmp.write(img_data)
                            tmp_path = tmp.name
                    elif image_urls:
                        # fallback: download first image URL directly
                        async with httpx.AsyncClient(timeout=15) as client:
                            resp = await client.get(image_urls[0])
                            resp.raise_for_status()
                        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                            tmp.write(resp.content)
                            tmp_path = tmp.name
                    else:
                        tmp_path = ""

                    if tmp_path:
                        oss_url = upload_first_image(tmp_path, product.id)
                        os.unlink(tmp_path)
                        if oss_url:
                            product.oss_image_urls = oss_url
                            await db.commit()
                            logger.info(f"OSS ok: product={product.id}")
                except Exception as e:
                    logger.warning(f"OSS upload failed for product {product.id}: {e}")

            product_ids.append(product.id)

            task = await db.get(SelectionTask, task_id)
            task.progress_pct = 5 + int((idx + 1) / total * 90)
            await db.commit()

    async with async_session() as db:
        task = await db.get(SelectionTask, task_id)
        task.status = "done"
        task.progress_pct = 100
        task.result_json = json.dumps({
            "product_ids": product_ids,
            "total": len(product_ids),
            "image_dir": result.get("image_dir", ""),
        }, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
