"""
任务执行器 — 在后台线程中运行采集/上架任务，
桥接 FastAPI 与现有 Playwright 模块。
"""
import asyncio
import json
import sys
import threading
import logging
from datetime import datetime

logger = logging.getLogger("task_executor")


def execute_task_background(task_id: int):
    """在新线程中启动一个事件循环来执行任务（避免阻塞主 uvicorn 循环）"""
    def _target():
        # Windows 必须显式设置 ProactorEventLoop 策略，
        # 否则 Playwright 无法 create_subprocess_exec
        if sys.platform.startswith("win"):
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_task(task_id))
        finally:
            loop.close()

    t = threading.Thread(target=_target, daemon=True)
    t.start()


async def run_task(task_id: int):
    from luffy.database import async_session
    from luffy.models import Task, TaskItem
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    async with async_session() as db:
        result = await db.execute(
            select(Task).options(selectinload(Task.items)).where(Task.id == task_id)
        )
        task = result.scalars().first()
        if not task or task.status in ("cancelled", "running"):
            return

        task.status = "running"
        task.started_at = datetime.now()
        await db.commit()

        try:
            if task.type == "crawl":
                await _run_crawl(db, task)
            elif task.type == "upload":
                await _run_upload(db, task)

            task.status = "done"
        except Exception as e:
            logger.exception(f"任务 {task_id} 执行失败")
            task.status = "failed"
            task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
        finally:
            task.finished_at = datetime.now()
            await db.commit()


async def _run_crawl(db, task):
    """执行采集任务：逐个 URL 委派给已连接的本地 Agent 跑 Playwright"""
    from luffy.services.crawler_service import detect_source
    from luffy.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from luffy.models import Product

    config = json.loads(task.config_json) if task.config_json else {}
    global_source = config.get("source", "")
    agent_id = config.get("agent_id") or "default"

    for item in task.items:
        if task.status == "cancelled":
            break
        try:
            item.status = "running"
            await db.commit()

            # 优先用全局指定的 source，否则按 URL 自动识别
            source = global_source or detect_source(item.url)
            try:
                product_data = await agent_registry.call(
                    agent_id, "crawl_url", {"url": item.url, "source": source}
                )
            except AgentNotConnected:
                raise RuntimeError(f"本地代理 {agent_id} 未连接,无法采集")
            except AgentCallError as e:
                raise RuntimeError(f"本地代理执行失败: {e}")

            product = Product(
                title=product_data.get("title", ""),
                price=product_data.get("price", ""),
                url=item.url,
                style=product_data.get("style", ""),
                color=product_data.get("color", ""),
                season=product_data.get("season", ""),
                material=product_data.get("material", ""),
                fabric=product_data.get("fabric", ""),
                safety_level=product_data.get("safety_level", ""),
                height=product_data.get("height", ""),
                gender=product_data.get("gender", ""),
                main_images=product_data.get("main_images", ""),
                sku_images=product_data.get("sku_images", ""),
                source=source,
                status="crawled",
                crawled_at=datetime.now(),
            )
            db.add(product)
            await db.flush()
            item.product_id = product.id
            item.status = "success"
        except Exception as e:
            logger.error(f"采集失败 [{item.url}]: {e}")
            item.status = "failed"
            item.error_msg = str(e)
        finally:
            await db.commit()


async def _run_upload(db, task):
    """执行上架任务：委派给本地 Agent 按平台逐条上架。"""
    from collections import defaultdict
    from luffy.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from luffy.models import Product, TaskItem
    from luffy.services.uploader_service import _build_item_dict

    config = json.loads(task.config_json) if task.config_json else {}
    agent_id = config.get("agent_id") or "default"

    # 按平台分组
    groups: dict[str, list] = defaultdict(list)
    for item in task.items:
        if item.platform:
            groups[item.platform].append(item)

    for platform, items in groups.items():
        if task.status == "cancelled":
            break

        # 从 DB 取商品数据打包传给 agent
        item_dicts = []
        for item in items:
            product = await db.get(Product, item.product_id)
            if product:
                item_dicts.append(_build_item_dict(product))
            else:
                item.status = "failed"
                item.error_msg = f"商品 {item.product_id} 不存在"
                await db.commit()

        if not item_dicts:
            continue

        try:
            result = await agent_registry.call(
                agent_id, "upload_batch",
                {"platform": platform, "items": item_dicts},
                timeout=600.0,
            )
            results = result.get("results", []) if result else []
            for item, r in zip(items, results):
                if r.get("ok"):
                    item.status = "success"
                else:
                    item.status = "failed"
                    item.error_msg = r.get("error", "上架失败")
        except AgentNotConnected:
            for item in items:
                item.status = "failed"
                item.error_msg = "本地代理未连接"
        except AgentCallError as e:
            for item in items:
                item.status = "failed"
                item.error_msg = str(e)
        except Exception as e:
            logger.exception("upload_batch agent call error")
            for item in items:
                item.status = "failed"
                item.error_msg = str(e)[:300]
        finally:
            await db.commit()
