"""3e3e 选品执行器 — 通过 Agent RPC 在本地执行爬取 → 写入 Product 表 → OSS 上传首图"""
import asyncio
import json
import logging
from datetime import datetime

from jvlang.database import async_session
from jvlang.models import SelectionTask
from jvlang.agent_registry import agent_registry, AgentNotConnected

logger = logging.getLogger("selection.runner")


async def run_selection(task_id: int, max_items: int = 0, browser_mode: str = "hidden"):
    """后台执行 3e3e 选品：调 agent RPC 爬取 → 入库。max_items=0 表示不限制。"""
    async with async_session() as db:
        task = await db.get(SelectionTask, task_id)
        if not task:
            return
        task.status = "running"
        task.started_at = datetime.now()
        task.progress_pct = 5
        await db.commit()

    if not task.user_id:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = "选品任务缺少用户关联"
            task.finished_at = datetime.now()
            await db.commit()
        return

    try:
        conn = agent_registry.get_any_for_user(task.user_id)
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
            conn.agent_id,
            "3e3e_selection",
            {
                "max_items": max_items,
                "user_id": task.user_id,
                "browser_mode": "foreground" if browser_mode == "foreground" else "hidden",
            },
            timeout=3600.0,
        )
    except asyncio.CancelledError:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = "用户取消"
            task.finished_at = datetime.now()
            await db.commit()
        raise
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
    from jvlang.services.product_factory import build_product_from_crawl, upload_first_image_oss, upload_bg_image_oss

    async with async_session() as db:
        try:
            for idx, pdata in enumerate(products_data):
                product = build_product_from_crawl(pdata, task.user_id, "3e3e", normalize=True)
                db.add(product)
                await db.flush()

                image_urls = pdata.get("image_urls", [])
                await upload_first_image_oss(
                    product,
                    oss_b64="",
                    image_urls=image_urls,
                )
                # upload_bg_image_oss 内部用 image_urls[5]（第 6 张），传完整列表
                await upload_bg_image_oss(
                    product,
                    oss_b64="",
                    image_urls=image_urls,
                )

                product_ids.append(product.id)

                task = await db.get(SelectionTask, task_id)
                task.progress_pct = 5 + int((idx + 1) / total * 90)

            await db.commit()
        except asyncio.CancelledError:
            await db.rollback()
            async with async_session() as db2:
                task = await db2.get(SelectionTask, task_id)
                task.status = "failed"
                task.error_msg = "用户取消"
                task.finished_at = datetime.now()
                await db2.commit()
            raise
        except Exception as e:
            await db.rollback()
            logger.exception(f"[selection] 入库失败: task={task_id}")
            async with async_session() as db2:
                task = await db2.get(SelectionTask, task_id)
                task.status = "failed"
                task.error_msg = f"入库失败: {str(e)[:300]}"
                task.finished_at = datetime.now()
                await db2.commit()
            return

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
