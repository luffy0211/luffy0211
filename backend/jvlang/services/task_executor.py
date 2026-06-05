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

TRACKING_EXPORT_TIMEOUT_SECONDS = 7200.0
AFTER_SALE_QUERY_TIMEOUT_SECONDS = 3600.0


def _browser_mode(config: dict, default: str = "foreground") -> str:
    mode = (config.get("browser_mode") or default or "foreground").strip().lower()
    return "hidden" if mode == "hidden" else "foreground"


def _json_object(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _rpc_result_failed(result) -> bool:
    return isinstance(result, dict) and result.get("ok") is False


async def _release_open_transaction(db) -> None:
    """Close read transactions before long Agent RPC calls to reduce SQLite lock pressure."""
    if db.in_transaction():
        await db.rollback()


async def _finalize_item_task_status(db, task) -> None:
    from jvlang.models import TaskItem
    from sqlalchemy import select as sa_select

    if task.status in ("failed", "cancelled"):
        return

    items = (await db.execute(sa_select(TaskItem).where(TaskItem.task_id == task.id))).scalars().all()
    total = len(items)
    if total == 0:
        task.status = "done"
        return

    success_count = sum(1 for item in items if item.status in ("success", "done", "completed"))
    failed_count = sum(1 for item in items if item.status == "failed")
    pending_count = total - success_count - failed_count

    if success_count == total:
        final_status = "done"
    elif success_count == 0:
        final_status = "failed"
    else:
        final_status = "partial"

    payload = _json_object(task.result_json)
    payload["summary"] = {
        "total_items": total,
        "success_count": success_count,
        "failed_count": failed_count,
        "pending_count": pending_count,
    }
    if final_status == "failed":
        payload.setdefault("error", "all task items failed")
    elif final_status == "partial":
        payload.setdefault("warning", "partial task items failed")

    task.status = final_status
    task.result_json = json.dumps(payload, ensure_ascii=False)


async def _require_current_agent_login_state(
    db,
    *,
    user_id: int | None,
    shop_account_id: int | None,
    platform_code: str,
    capability: str,
    agent_id: str,
):
    from jvlang.services.login_state_service import require_current_agent_login_state

    return await require_current_agent_login_state(
        db,
        user_id=user_id,
        shop_account_id=shop_account_id,
        platform_code=platform_code,
        capability=capability,
        agent_id=agent_id,
    )


async def _resolve_collect_account_name_for_agent(
    db,
    *,
    user_id: int | None,
    platform_code: str,
    agent_id: str,
) -> str | None:
    if not user_id:
        return None

    from jvlang.models import LoginState, ShopAccount
    from sqlalchemy import select as sa_select

    result = await db.execute(
        sa_select(ShopAccount.account_name)
        .join(LoginState, LoginState.shop_account_id == ShopAccount.id)
        .where(
            LoginState.user_id == user_id,
            LoginState.platform_code == platform_code,
            LoginState.capability == "collect",
            LoginState.login_status == "active",
            LoginState.agent_id == agent_id,
            ShopAccount.status == "active",
        )
        .order_by(LoginState.updated_at.desc())
    )
    return result.scalar_one_or_none()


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
        conn = sqlite3.connect(db_path, timeout=30)
        conn.execute("PRAGMA busy_timeout=30000")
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
    from jvlang.models import Task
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
            elif task.type == "ai-process":
                await _run_ai_process_wrapper(db, task)

            # 重新加载状态 — 子函数可能因 cancel 提前返回，或被其他 session 取消
            await db.refresh(task)
            if task.status not in ("failed", "cancelled"):
                if task.type in ("crawl", "upload"):
                    await _finalize_item_task_status(db, task)
                else:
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
    from jvlang.models import TaskItem
    from jvlang.services.failure_ledger import record_task_item_failure
    from sqlalchemy import select as sa_select

    await db.refresh(task)
    if task.status == "cancelled":
        return
    items = (await db.execute(sa_select(TaskItem).where(TaskItem.task_id == task.id))).scalars().all()

    config = json.loads(task.config_json) if task.config_json else {}
    global_source = config.get("source", "")
    browser_mode = _browser_mode(config)
    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
    except AgentNotConnected as e:
        for item in items:
            item.status = "failed"
            item.error_msg = "本地代理未连接"
            await record_task_item_failure(
                db,
                task=task,
                item=item,
                failure_detail=str(e),
                failure_category="agent_offline",
                context={"url": item.url, "source": global_source},
                notify=False,
            )
        from jvlang.services.failure_ledger import record_task_batch_failure
        await record_task_batch_failure(
            db,
            task=task,
            platform=global_source,
            failure_detail=str(e),
            failure_category="agent_offline",
            failed_count=len(items),
            context={"browser_mode": browser_mode},
        )
        await db.commit()
        return

    for item in items:
        await db.refresh(task)
        if task.status == "cancelled":
            break
        source = ""
        try:
            item.status = "running"
            await db.commit()

            source = global_source or detect_source(item.url)
            rpc_params = {"url": item.url, "source": source, "browser_mode": browser_mode}
            if source == "3e3e":
                account_name = await _resolve_collect_account_name_for_agent(
                    db,
                    user_id=task.user_id,
                    platform_code="3e3e",
                    agent_id=conn.agent_id,
                )
                if not account_name:
                    raise RuntimeError("3e3e 未登录，请先在账号管理中登录")
                rpc_params["account_name"] = account_name
                logger.info(
                    "[crawl] resolved 3e3e account: task=%s item=%s agent=%s account=%s",
                    task.id,
                    item.id,
                    conn.agent_id,
                    account_name,
                )
            product_data = await agent_registry.call(
                conn.agent_id,
                "crawl_url",
                rpc_params,
                timeout=120.0,
            )

            from jvlang.services.product_factory import build_product_from_crawl, upload_first_image_oss, upload_bg_image_oss
            product = build_product_from_crawl(product_data, task.user_id, source)
            product.url = item.url
            db.add(product)
            await db.flush()
            await upload_first_image_oss(product, oss_b64=product_data.get("oss_image_b64", ""))
            await upload_bg_image_oss(product, oss_b64=product_data.get("oss_bg_image_b64", ""))
            await db.flush()

            item.product_id = product.id
            item.status = "success"
        except (AgentNotConnected, AgentCallError) as e:
            logger.error(f"Agent 调用失败 [{item.url}]: {e}")
            item.status = "failed"
            item.error_msg = str(e)
            await record_task_item_failure(
                db,
                task=task,
                item=item,
                failure_detail=str(e),
                context={"url": item.url, "source": source},
                notify=isinstance(e, AgentNotConnected),
            )
        except Exception as e:
            logger.error(f"采集失败 [{item.url}]: {e}")
            item.status = "failed"
            item.error_msg = str(e)
            await record_task_item_failure(
                db,
                task=task,
                item=item,
                failure_detail=str(e),
                context={"url": item.url, "source": source},
            )
        finally:
            await db.commit()


async def _run_upload(db, task):
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.models import Product, ShopAccount, TaskItem
    from jvlang.services.uploader_service import _build_item_dict
    from jvlang.services.failure_ledger import (
        classify_failure,
        record_task_batch_failure,
        record_task_item_failure,
    )
    from sqlalchemy import select as sa_select

    await db.refresh(task)
    if task.status == "cancelled":
        return
    items_all = (await db.execute(sa_select(TaskItem).where(TaskItem.task_id == task.id))).scalars().all()

    config = json.loads(task.config_json) if task.config_json else {}
    browser_mode = _browser_mode(config, default="foreground")
    workflow_source = (config.get("workflow_source") or "").strip()
    account_ids: dict[str, int] = config.get("account_ids") or {}
    # Pre-resolve account names per platform
    account_names: dict[str, str] = {}
    account_meta: dict[str, dict] = {}
    if account_ids:
        from jvlang.models import ShopAccount
        for pcode, aid in account_ids.items():
            acct = await db.get(ShopAccount, aid)
            if acct and acct.user_id == task.user_id:
                account_names[pcode] = acct.account_name
                account_meta[pcode] = {"shop_account_id": acct.id, "capability": "listing"}
    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
    except AgentNotConnected as e:
        for item in items_all:
            item.status = "failed"
            item.error_msg = "本地代理未连接"
            await record_task_item_failure(
                db,
                task=task,
                item=item,
                failure_detail=str(e),
                failure_category="agent_offline",
                shop_account_id=account_ids.get(item.platform) if account_ids else None,
                shop_account_name=account_names.get(item.platform, ""),
                notify=False,
                context={"platform": item.platform, "browser_mode": browser_mode},
            )
        await record_task_batch_failure(
            db,
            task=task,
            failure_detail=str(e),
            failure_category="agent_offline",
            failed_count=len(items_all),
            context={"browser_mode": browser_mode},
        )
        await db.commit()
        return
    groups: dict[str, list] = defaultdict(list)
    for item in items_all:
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
                await record_task_item_failure(
                    db,
                    task=task,
                    item=item,
                    failure_detail=item.error_msg,
                    shop_account_id=account_ids.get(platform) if account_ids else None,
                    shop_account_name=account_names.get(platform, ""),
                    context={"platform": platform},
                )
                await db.commit()

        if not item_dicts:
            continue

        try:
            rpc_params = {"platform": platform, "items": item_dicts, "browser_mode": browser_mode}
            if workflow_source:
                rpc_params["workflow_source"] = workflow_source
            if platform in account_names:
                rpc_params["account_name"] = account_names[platform]
            if platform in account_meta:
                await _require_current_agent_login_state(
                    db,
                    user_id=task.user_id,
                    shop_account_id=account_meta[platform]["shop_account_id"],
                    platform_code=platform,
                    capability=account_meta[platform]["capability"],
                    agent_id=conn.agent_id,
                )
                rpc_params.update(account_meta[platform])
            result = await agent_registry.call(
                conn.agent_id, "upload_batch", rpc_params,
                timeout=600.0,
            )
            results = result.get("results", []) if result else []
            failed_by_category: dict[str, int] = defaultdict(int)
            for idx, (item, r) in enumerate(zip(items, results)):
                if r.get("ok"):
                    item.status = "success"
                    platform_product_id = r.get("platform_product_id", "")
                    if idx < len(item_dicts):
                        used_title = item_dicts[idx].get("title", "")
                        sale_price = item_dicts[idx].get("sale_price", "")
                        if used_title:
                            product = await db.get(Product, item.product_id)
                            if product:
                                product.sale_title = used_title
                                product.status = "listed"
                                plat_account_id = account_ids.get(platform) if account_ids else None
                                if plat_account_id:
                                    from jvlang.models import ProductListing
                                    from sqlalchemy import select as sa_select
                                    existing = (await db.execute(
                                        sa_select(ProductListing).where(
                                            ProductListing.product_id == product.id,
                                            ProductListing.shop_account_id == plat_account_id,
                                        )
                                    )).scalars().first()
                                    if existing:
                                        existing.sale_title = used_title
                                        existing.sale_price = sale_price
                                        existing.listed_at = datetime.now()
                                        if platform_product_id:
                                            existing.platform_product_id = platform_product_id
                                    else:
                                        db.add(ProductListing(
                                            product_id=product.id,
                                            shop_account_id=plat_account_id,
                                            sale_title=used_title,
                                            sale_price=sale_price,
                                            platform_product_id=platform_product_id,
                                            listed_at=datetime.now(),
                                        ))
                else:
                    item.status = "failed"
                    item.error_msg = r.get("error", "上架失败")
                    category = classify_failure(item.error_msg)
                    failed_by_category[category] += 1
                    await record_task_item_failure(
                        db,
                        task=task,
                        item=item,
                        failure_detail=item.error_msg,
                        failure_category=category,
                        shop_account_id=account_ids.get(platform) if account_ids else None,
                        shop_account_name=account_names.get(platform, ""),
                        context={
                            "platform": platform,
                            "raw_result": r,
                            "browser_mode": browser_mode,
                            "workflow_source": workflow_source,
                        },
                    )
            if len(results) < len(items):
                for item in items[len(results):]:
                    item.status = "failed"
                    item.error_msg = "Agent 未返回上架结果"
                    category = "unknown"
                    failed_by_category[category] += 1
                    await record_task_item_failure(
                        db,
                        task=task,
                        item=item,
                        failure_detail=item.error_msg,
                        failure_category=category,
                        shop_account_id=account_ids.get(platform) if account_ids else None,
                        shop_account_name=account_names.get(platform, ""),
                        context={
                            "platform": platform,
                            "result_count": len(results),
                            "item_count": len(items),
                            "browser_mode": browser_mode,
                        },
                    )
            total_failed = sum(failed_by_category.values())
            for category, count in failed_by_category.items():
                if count >= 3 or (len(results) > 1 and count == len(results)):
                    await record_task_batch_failure(
                        db,
                        task=task,
                        platform=platform,
                        failure_detail=f"{platform} 上架连续失败: {category} x {count}",
                        failure_category=category,
                        shop_account_id=account_ids.get(platform) if account_ids else None,
                        shop_account_name=account_names.get(platform, ""),
                        failed_count=count,
                        context={
                            "total_failed": total_failed,
                            "total_results": len(results),
                            "browser_mode": browser_mode,
                            "workflow_source": workflow_source,
                        },
                    )
        except AgentNotConnected:
            for item in items:
                item.status = "failed"
                item.error_msg = "本地代理未连接"
                await record_task_item_failure(
                    db,
                    task=task,
                    item=item,
                    failure_detail=item.error_msg,
                    shop_account_id=account_ids.get(platform) if account_ids else None,
                    shop_account_name=account_names.get(platform, ""),
                    notify=False,
                    context={"platform": platform, "browser_mode": browser_mode},
                )
            await record_task_batch_failure(
                db,
                task=task,
                platform=platform,
                failure_detail="本地代理未连接",
                failure_category="agent_offline",
                shop_account_id=account_ids.get(platform) if account_ids else None,
                shop_account_name=account_names.get(platform, ""),
                failed_count=len(items),
                context={"browser_mode": browser_mode},
            )
        except AgentCallError as e:
            for item in items:
                item.status = "failed"
                item.error_msg = str(e)
                await record_task_item_failure(
                    db,
                    task=task,
                    item=item,
                    failure_detail=str(e),
                    shop_account_id=account_ids.get(platform) if account_ids else None,
                    shop_account_name=account_names.get(platform, ""),
                    notify=False,
                    context={"platform": platform, "browser_mode": browser_mode},
                )
            await record_task_batch_failure(
                db,
                task=task,
                platform=platform,
                failure_detail=str(e),
                failure_category=classify_failure(str(e)),
                shop_account_id=account_ids.get(platform) if account_ids else None,
                shop_account_name=account_names.get(platform, ""),
                failed_count=len(items),
                context={"browser_mode": browser_mode},
            )
        except Exception as e:
            logger.exception("upload_batch agent call error")
            for item in items:
                item.status = "failed"
                item.error_msg = str(e)[:300]
                await record_task_item_failure(
                    db,
                    task=task,
                    item=item,
                    failure_detail=str(e)[:300],
                    shop_account_id=account_ids.get(platform) if account_ids else None,
                    shop_account_name=account_names.get(platform, ""),
                    notify=False,
                    context={"platform": platform, "browser_mode": browser_mode},
                )
            await record_task_batch_failure(
                db,
                task=task,
                platform=platform,
                failure_detail=str(e)[:300],
                failure_category=classify_failure(str(e)),
                shop_account_id=account_ids.get(platform) if account_ids else None,
                shop_account_name=account_names.get(platform, ""),
                failed_count=len(items),
                context={"browser_mode": browser_mode},
            )
        finally:
            await db.commit()


async def _run_tracking_export(db, task):
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.models import ShopAccount

    task_model = type(task)
    task_id = task.id
    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json or "{}")
    browser_mode = _browser_mode(config)
    account_name = config.get("account_name") or None
    shop_account_id = config.get("account_id") or None
    if not account_name:
        account_id = shop_account_id
        if account_id:
            acct = await db.get(ShopAccount, account_id)
            if acct and acct.user_id == task.user_id:
                account_name = acct.account_name
                shop_account_id = acct.id

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
        await _require_current_agent_login_state(
            db,
            user_id=task.user_id,
            shop_account_id=shop_account_id,
            platform_code="doudian",
            capability="after_sale",
            agent_id=conn.agent_id,
        )
        params = {"browser_mode": browser_mode}
        if account_name:
            params["account_name"] = account_name
        if shop_account_id:
            params["shop_account_id"] = shop_account_id
            params["capability"] = "after_sale"
        await _release_open_transaction(db)
        result = await agent_registry.call(
            conn.agent_id,
            "tracking_export",
            params,
            timeout=TRACKING_EXPORT_TIMEOUT_SECONDS,
        )
        task = await db.get(task_model, task_id)
        if not task:
            return
        if task.status != "cancelled":
            task.status = "failed" if _rpc_result_failed(result) else "done"
            task.result_json = json.dumps(result, ensure_ascii=False)
    except AgentNotConnected:
        task = await db.get(task_model, task_id)
        if not task:
            return
        task.status = "failed"
        task.result_json = json.dumps({"error": "本地代理未连接"}, ensure_ascii=False)
    except AgentCallError as e:
        task = await db.get(task_model, task_id)
        if not task:
            return
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        task = await db.get(task_model, task_id)
        if not task:
            return
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)[:500]}, ensure_ascii=False)
    task.finished_at = datetime.now()
    await db.commit()


async def _run_after_sale_query(db, task):
    """抖店售后工作台 — 待商家收货订单关键字匹配"""
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.models import ShopAccount

    task_model = type(task)
    task_id = task.id
    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json or "{}")
    browser_mode = _browser_mode(config)
    keywords = config.get("keywords") or []
    account_name = config.get("account_name") or None
    shop_account_id = config.get("account_id") or None
    if not account_name:
        account_id = shop_account_id
        if account_id:
            acct = await db.get(ShopAccount, account_id)
            if acct and acct.user_id == task.user_id:
                account_name = acct.account_name
                shop_account_id = acct.id

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
        await _require_current_agent_login_state(
            db,
            user_id=task.user_id,
            shop_account_id=shop_account_id,
            platform_code="doudian",
            capability="after_sale",
            agent_id=conn.agent_id,
        )
        params = {"keywords": keywords, "browser_mode": browser_mode}
        if account_name:
            params["account_name"] = account_name
        if shop_account_id:
            params["shop_account_id"] = shop_account_id
            params["capability"] = "after_sale"
        await _release_open_transaction(db)
        result = await agent_registry.call(
            conn.agent_id,
            "after_sale_query",
            params,
            timeout=AFTER_SALE_QUERY_TIMEOUT_SECONDS,
        )
        task = await db.get(task_model, task_id)
        if not task:
            return
        if task.status != "cancelled":
            task.status = "failed" if _rpc_result_failed(result) else "done"
            task.result_json = json.dumps(result, ensure_ascii=False)
    except AgentNotConnected:
        task = await db.get(task_model, task_id)
        if not task:
            return
        task.status = "failed"
        task.result_json = json.dumps({"error": "本地代理未连接"}, ensure_ascii=False)
    except AgentCallError as e:
        task = await db.get(task_model, task_id)
        if not task:
            return
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        task = await db.get(task_model, task_id)
        if not task:
            return
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)[:500]}, ensure_ascii=False)
    task.finished_at = datetime.now()
    await db.commit()


async def _run_ai_process_wrapper(db, task):
    """AI 处理不需要 agent，直接调用 processor"""
    from jvlang.database import async_session as session_factory
    from jvlang.models import Task
    from jvlang.services.ai_image_processor import run_ai_process

    task.status = "running"
    task.started_at = datetime.now()
    await db.commit()

    try:
        await run_ai_process(session_factory, task.id)
    except Exception as e:
        logger.exception(f"AI 处理任务 {task.id} 崩溃")
        async with session_factory() as s:
            t = await s.get(Task, task.id)
            if t and t.status not in ("failed", "cancelled"):
                t.status = "failed"
                t.result_json = json.dumps({"error": str(e)[:500]})
                t.finished_at = datetime.now()
                await s.commit()
    finally:
        async with session_factory() as s:
            t = await s.get(Task, task.id)
            if t and t.finished_at is None:
                t.finished_at = datetime.now()
                await s.commit()
