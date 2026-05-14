"""
任务执行器 — 在后台线程中运行采集/上架任务，
通过 Agent RPC 委派给本地代理执行 Playwright 操作。
"""
import asyncio
import json
import os
import sys
import threading
import logging
from collections import defaultdict
from datetime import datetime

from jvlang.services.crawler_service import detect_source

logger = logging.getLogger("task_executor")


def execute_task_background(task_id: int):
    def _target():
        if sys.platform.startswith("win"):
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_task(task_id))
        except Exception:
            logger.exception(f"后台任务 {task_id} 线程崩溃")
            _mark_task_failed_sync(task_id)
        finally:
            loop.close()

    t = threading.Thread(target=_target, daemon=True)
    t.start()


def _mark_task_failed_sync(task_id: int):
    """线程崩溃时的同步 fallback：直接用 sqlite3 写库，不依赖 asyncio/sqlalchemy session"""
    import sqlite3
    from datetime import datetime
    try:
        db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.db")
        conn = sqlite3.connect(db_path)
        conn.execute(
            "UPDATE tasks SET status = 'failed', result_json = ?, finished_at = ? WHERE id = ?",
            (json.dumps({"error": "任务执行器内部异常"}, ensure_ascii=False),
             datetime.now().isoformat(), task_id),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass  # 最后的努力失败，放弃


async def run_task(task_id: int):
    from jvlang.database import async_session
    from jvlang.models import Task, TaskItem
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
            elif task.type == "tracking-export":
                await _run_tracking_export(db, task)
            elif task.type == "after-sale-query":
                await _run_after_sale_query(db, task)

            # 重新加载状态 — 子函数可能因 cancel 提前返回，或被其他 session 取消
            await db.refresh(task)
            if task.status not in ("failed", "cancelled"):
                task.status = "done"
        except Exception as e:
            logger.exception(f"任务 {task_id} 执行失败")
            task.status = "failed"
            task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
        finally:
            task.finished_at = datetime.now()
            await db.commit()


async def _run_crawl(db, task):
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.models import Product

    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json) if task.config_json else {}
    global_source = config.get("source", "")
    conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()

    for item in task.items:
        await db.refresh(task)
        if task.status == "cancelled":
            break
        try:
            item.status = "running"
            await db.commit()

            source = global_source or detect_source(item.url)
            product_data = await agent_registry.call(conn.agent_id, "crawl_url", {"url": item.url, "source": source}, timeout=120.0)

            product = Product(
                user_id=task.user_id,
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
                oss_image_urls="",
                source=source,
                status="crawled",
                crawled_at=datetime.now(),
            )
            db.add(product)
            await db.flush()

            # 将 agent 传来的 base64 首图上传到 OSS
            oss_b64 = product_data.get("oss_image_b64", "")
            if oss_b64:
                try:
                    import base64, tempfile, time
                    from jvlang.utils.oss_upload import upload_first_image
                    img_data = base64.b64decode(oss_b64)
                    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                        tmp.write(img_data)
                        tmp_path = tmp.name
                    oss_url = upload_first_image(tmp_path, product.id)
                    os.unlink(tmp_path)
                    if oss_url:
                        product.oss_image_urls = oss_url
                        await db.flush()
                        logger.info(f"OSS 上传成功: product={product.id}")
                except Exception:
                    logger.exception(f"OSS 上传失败: product={product.id}")

            item.product_id = product.id
            item.status = "success"
        except (AgentNotConnected, AgentCallError) as e:
            logger.error(f"Agent 调用失败 [{item.url}]: {e}")
            item.status = "failed"
            item.error_msg = str(e)
        except Exception as e:
            logger.error(f"采集失败 [{item.url}]: {e}")
            item.status = "failed"
            item.error_msg = str(e)
        finally:
            await db.commit()


async def _run_upload(db, task):
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.models import Product, TaskItem
    from jvlang.services.uploader_service import _build_item_dict

    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json) if task.config_json else {}
    conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
    groups: dict[str, list] = defaultdict(list)
    for item in task.items:
        if item.platform:
            groups[item.platform].append(item)

    for platform, items in groups.items():
        await db.refresh(task)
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
                conn.agent_id, "upload_batch",
                {"platform": platform, "items": item_dicts},
                timeout=600.0,
            )
            results = result.get("results", []) if result else []
            for idx, (item, r) in enumerate(zip(items, results)):
                if r.get("ok"):
                    item.status = "success"
                    if idx < len(item_dicts):
                        used_title = item_dicts[idx].get("title", "")
                        if used_title:
                            product = await db.get(Product, item.product_id)
                            if product:
                                product.sale_title = used_title
                                product.status = "listed"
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


async def _run_tracking_export(db, task):
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.models import ShopAccount

    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json or "{}")
    account_id = config.get("account_id")
    account_name = None
    if account_id:
        acct = await db.get(ShopAccount, account_id)
        if acct and acct.user_id == task.user_id:
            account_name = acct.account_name

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
        params = {"account_name": account_name} if account_name else {}
        result = await agent_registry.call(conn.agent_id, "tracking_export", params, timeout=600.0)
        if task.status != "cancelled":
            task.status = "done"
            task.result_json = json.dumps(result, ensure_ascii=False)
    except AgentNotConnected:
        task.status = "failed"
        task.result_json = json.dumps({"error": "本地代理未连接"}, ensure_ascii=False)
    except AgentCallError as e:
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)[:500]}, ensure_ascii=False)
    task.finished_at = datetime.now()
    await db.commit()


async def _run_after_sale_query(db, task):
    """抖店售后工作台 — 待商家收货订单关键字匹配"""
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.models import ShopAccount

    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json or "{}")
    keywords = config.get("keywords") or []
    account_id = config.get("account_id")
    account_name = None
    if account_id:
        acct = await db.get(ShopAccount, account_id)
        if acct and acct.user_id == task.user_id:
            account_name = acct.account_name

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
        params = {"keywords": keywords}
        if account_name:
            params["account_name"] = account_name
        result = await agent_registry.call(conn.agent_id, "after_sale_query",
                                           params, timeout=600.0)
        if task.status != "cancelled":
            task.status = "done"
            task.result_json = json.dumps(result, ensure_ascii=False)
    except AgentNotConnected:
        task.status = "failed"
        task.result_json = json.dumps({"error": "本地代理未连接"}, ensure_ascii=False)
    except AgentCallError as e:
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)[:500]}, ensure_ascii=False)
    task.finished_at = datetime.now()
    await db.commit()
