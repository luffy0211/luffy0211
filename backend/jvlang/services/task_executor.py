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
UPLOAD_BATCH_TIMEOUT_SECONDS = 600.0
DOUDIAN_SINGLE_UPLOAD_TIMEOUT_SECONDS = 1200.0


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


def _canonical_platform(platform: str) -> str:
    return "xhs" if platform in {"xhs", "xhs_note", "xiaohongshu"} else platform


def _collect_platform_for_source(source: str) -> str:
    value = (source or "").strip().lower()
    if value == "tmall":
        return "taobao"
    if value in {"3e3e", "taobao"}:
        return value
    return ""


def _account_id_for_platform(account_ids: dict, platform: str) -> int | None:
    return account_ids.get(platform) or account_ids.get(_canonical_platform(platform))


async def _release_open_transaction(db) -> None:
    """Close read transactions before long Agent RPC calls to reduce SQLite lock pressure."""
    if db.in_transaction():
        await db.commit()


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


async def _load_task_shop_account(
    db,
    *,
    user_id: int | None,
    shop_account_id: int | None,
    platform_code: str,
    capability: str,
    missing_error: str,
):
    if not user_id or not shop_account_id:
        raise RuntimeError(missing_error)

    try:
        account_id = int(shop_account_id)
    except (TypeError, ValueError):
        raise RuntimeError(missing_error)

    from jvlang.models import ShopAccount
    from jvlang.services.login_state_service import canonical_shop_platform, is_supported_capability

    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user_id:
        raise RuntimeError("店铺账号不存在或无权操作，请重新创建任务")
    if (account.status or "active") != "active":
        raise RuntimeError(f"店铺账号已停用，请重新启用或更换账号: {account.account_name}")
    if canonical_shop_platform(account.platform_code) != canonical_shop_platform(platform_code):
        raise RuntimeError(f"店铺账号与平台不匹配，请重新创建任务: {platform_code}")
    if not is_supported_capability(account.platform_code, capability):
        raise RuntimeError(f"店铺账号不支持该能力，请重新登录: {platform_code}/{capability}")
    return account


async def _resolve_collect_account_for_agent(
    db,
    *,
    user_id: int | None,
    platform_code: str,
    agent_id: str,
    shop_account_id: int | None = None,
):
    if not user_id or not agent_id:
        return None

    from jvlang.models import LoginState, ShopAccount
    from sqlalchemy import select as sa_select

    canonical_platform = _collect_platform_for_source(platform_code) or platform_code
    query = (
        sa_select(ShopAccount)
        .join(LoginState, LoginState.shop_account_id == ShopAccount.id)
        .where(
            LoginState.user_id == user_id,
            LoginState.platform_code == canonical_platform,
            LoginState.capability == "collect",
            LoginState.login_status == "active",
            LoginState.agent_id == agent_id,
            ShopAccount.user_id == user_id,
            ShopAccount.platform_code == canonical_platform,
            ShopAccount.status == "active",
        )
        .order_by(LoginState.updated_at.desc())
        .limit(1)
    )
    if shop_account_id:
        query = query.where(ShopAccount.id == shop_account_id)
    result = await db.execute(query)
    return result.scalars().first()


async def _resolve_collect_account_name_for_agent(
    db,
    *,
    user_id: int | None,
    platform_code: str,
    agent_id: str,
) -> str | None:
    account = await _resolve_collect_account_for_agent(
        db,
        user_id=user_id,
        platform_code=platform_code,
        agent_id=agent_id,
    )
    return account.account_name if account else None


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
            elif task.type == "tracking-export-unmarked":
                await _run_tracking_export_unmarked(db, task)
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
            collect_platform = (
                _collect_platform_for_source(config.get("collect_platform", ""))
                or _collect_platform_for_source(source)
            )
            rpc_params = {"url": item.url, "source": source, "browser_mode": browser_mode}
            if collect_platform:
                collect_account_id = config.get("collect_shop_account_id") or None
                if collect_account_id:
                    collect_account = await _load_task_shop_account(
                        db,
                        user_id=task.user_id,
                        shop_account_id=collect_account_id,
                        platform_code=collect_platform,
                        capability="collect",
                        missing_error=f"{collect_platform} 未登录，请先在账号管理中登录采集账号",
                    )
                    await _require_current_agent_login_state(
                        db,
                        user_id=task.user_id,
                        shop_account_id=collect_account.id,
                        platform_code=collect_platform,
                        capability="collect",
                        agent_id=conn.agent_id,
                    )
                else:
                    collect_account = await _resolve_collect_account_for_agent(
                        db,
                        user_id=task.user_id,
                        platform_code=collect_platform,
                        agent_id=conn.agent_id,
                    )
                    if not collect_account:
                        raise RuntimeError(f"{collect_platform} 未登录，请先在账号管理中登录采集账号")
                rpc_params["account_name"] = collect_account.account_name
                rpc_params["shop_account_id"] = collect_account.id
                rpc_params["capability"] = "collect"
                logger.info(
                    "[crawl] resolved collect account: task=%s item=%s platform=%s agent=%s account=%s",
                    task.id,
                    item.id,
                    collect_platform,
                    conn.agent_id,
                    collect_account.account_name,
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
                account_names[_canonical_platform(pcode)] = acct.account_name
                account_meta[_canonical_platform(pcode)] = {"shop_account_id": acct.id, "capability": "listing"}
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
                shop_account_id=_account_id_for_platform(account_ids, item.platform),
                shop_account_name=(
                    account_names.get(item.platform)
                    or account_names.get(_canonical_platform(item.platform))
                    or ""
                ),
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

        platform_account_id = _account_id_for_platform(account_ids, platform)
        platform_account_name = (
            account_names.get(platform)
            or account_names.get(_canonical_platform(platform))
            or ""
        )

        # 从 DB 取商品数据打包传给 agent
        item_payloads = []
        for item in items:
            product = await db.get(Product, item.product_id)
            if product:
                item_payloads.append((item, _build_item_dict(product)))
            else:
                item.status = "failed"
                item.error_msg = f"商品 {item.product_id} 不存在"
                await record_task_item_failure(
                    db,
                    task=task,
                    item=item,
                    failure_detail=item.error_msg,
                    shop_account_id=platform_account_id,
                    shop_account_name=platform_account_name,
                    context={"platform": platform},
                )
                await db.commit()

        if not item_payloads:
            continue

        try:
            if not platform_account_id:
                raise RuntimeError(f"{platform} 未绑定店铺账号，请在账号管理重新登录后再创建任务")
            valid_items = [item for item, _item_dict in item_payloads]
            item_dicts = [_item_dict for _item, _item_dict in item_payloads]
            rpc_params = {"platform": platform, "items": item_dicts, "browser_mode": browser_mode}
            if workflow_source:
                rpc_params["workflow_source"] = workflow_source
            meta = account_meta.get(platform) or account_meta.get(_canonical_platform(platform))
            if platform_account_name:
                rpc_params["account_name"] = platform_account_name
            if meta:
                await _require_current_agent_login_state(
                    db,
                    user_id=task.user_id,
                    shop_account_id=meta["shop_account_id"],
                    platform_code=platform,
                    capability=meta["capability"],
                    agent_id=conn.agent_id,
                )
                rpc_params.update(meta)
            else:
                raise RuntimeError(f"{platform} 店铺账号无效，请重新创建任务")
            await _release_open_transaction(db)
            if platform == "doudian":
                results = []
                for single_item_dict in item_dicts:
                    single_rpc_params = dict(rpc_params)
                    single_rpc_params["items"] = [single_item_dict]
                    try:
                        single_result = await agent_registry.call(
                            conn.agent_id,
                            "upload_batch",
                            single_rpc_params,
                            timeout=DOUDIAN_SINGLE_UPLOAD_TIMEOUT_SECONDS,
                        )
                        single_results = single_result.get("results", []) if single_result else []
                        results.append(single_results[0] if single_results else {"ok": False, "error": "Agent 未返回上架结果"})
                    except AgentCallError as e:
                        results.append({"ok": False, "error": str(e)})
            else:
                result = await agent_registry.call(
                    conn.agent_id, "upload_batch", rpc_params,
                    timeout=UPLOAD_BATCH_TIMEOUT_SECONDS,
                )
                results = result.get("results", []) if result else []
            failed_by_category: dict[str, int] = defaultdict(int)
            for idx, (item, r) in enumerate(zip(valid_items, results)):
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
                                plat_account_id = platform_account_id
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
                        shop_account_id=platform_account_id,
                        shop_account_name=platform_account_name,
                        context={
                            "platform": platform,
                            "raw_result": r,
                            "browser_mode": browser_mode,
                            "workflow_source": workflow_source,
                        },
                    )
            if len(results) < len(valid_items):
                for item in valid_items[len(results):]:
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
                        shop_account_id=platform_account_id,
                        shop_account_name=platform_account_name,
                        context={
                            "platform": platform,
                            "result_count": len(results),
                            "item_count": len(valid_items),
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
                        shop_account_id=platform_account_id,
                        shop_account_name=platform_account_name,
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
                    shop_account_id=platform_account_id,
                    shop_account_name=platform_account_name,
                    notify=False,
                    context={"platform": platform, "browser_mode": browser_mode},
                )
            await record_task_batch_failure(
                db,
                task=task,
                platform=platform,
                failure_detail="本地代理未连接",
                failure_category="agent_offline",
                shop_account_id=platform_account_id,
                shop_account_name=platform_account_name,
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
                    shop_account_id=platform_account_id,
                    shop_account_name=platform_account_name,
                    notify=False,
                    context={"platform": platform, "browser_mode": browser_mode},
                )
            await record_task_batch_failure(
                db,
                task=task,
                platform=platform,
                failure_detail=str(e),
                failure_category=classify_failure(str(e)),
                shop_account_id=platform_account_id,
                shop_account_name=platform_account_name,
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
                    shop_account_id=platform_account_id,
                    shop_account_name=platform_account_name,
                    notify=False,
                    context={"platform": platform, "browser_mode": browser_mode},
                )
            await record_task_batch_failure(
                db,
                task=task,
                platform=platform,
                failure_detail=str(e)[:300],
                failure_category=classify_failure(str(e)),
                shop_account_id=platform_account_id,
                shop_account_name=platform_account_name,
                failed_count=len(items),
                context={"browser_mode": browser_mode},
            )
        finally:
            await db.commit()


async def _run_tracking_export(db, task):
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError

    task_model = type(task)
    task_id = task.id
    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json or "{}")
    browser_mode = _browser_mode(config)
    shop_account_id = config.get("account_id") or None
    try:
        account = await _load_task_shop_account(
            db,
            user_id=task.user_id,
            shop_account_id=shop_account_id,
            platform_code="doudian",
            capability="after_sale",
            missing_error="抖店售后任务缺少店铺账号，请在账号管理重新登录后再创建任务",
        )
    except RuntimeError as e:
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
        return

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
        await _require_current_agent_login_state(
            db,
            user_id=task.user_id,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="after_sale",
            agent_id=conn.agent_id,
        )
        params = {
            "browser_mode": browser_mode,
            "account_name": account.account_name,
            "shop_account_id": account.id,
            "capability": "after_sale",
        }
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


async def _run_tracking_export_unmarked(db, task):
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError

    task_model = type(task)
    task_id = task.id
    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json or "{}")
    browser_mode = _browser_mode(config)
    shop_account_id = config.get("account_id") or None
    try:
        account = await _load_task_shop_account(
            db,
            user_id=task.user_id,
            shop_account_id=shop_account_id,
            platform_code="doudian",
            capability="after_sale",
            missing_error="抖店售后任务缺少店铺账号，请在账号管理重新登录后再创建任务",
        )
    except RuntimeError as e:
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
        return

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
        await _require_current_agent_login_state(
            db,
            user_id=task.user_id,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="after_sale",
            agent_id=conn.agent_id,
        )
        params = {
            "browser_mode": browser_mode,
            "account_name": account.account_name,
            "shop_account_id": account.id,
            "capability": "after_sale",
        }
        await _release_open_transaction(db)
        result = await agent_registry.call(
            conn.agent_id,
            "tracking_export_unmarked",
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

    task_model = type(task)
    task_id = task.id
    await db.refresh(task)
    if task.status == "cancelled":
        return

    config = json.loads(task.config_json or "{}")
    browser_mode = _browser_mode(config)
    keywords = config.get("keywords") or []
    shop_account_id = config.get("account_id") or None
    try:
        account = await _load_task_shop_account(
            db,
            user_id=task.user_id,
            shop_account_id=shop_account_id,
            platform_code="doudian",
            capability="after_sale",
            missing_error="抖店售后任务缺少店铺账号，请在账号管理重新登录后再创建任务",
        )
    except RuntimeError as e:
        task.status = "failed"
        task.result_json = json.dumps({"error": str(e)}, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
        return

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
        await _require_current_agent_login_state(
            db,
            user_id=task.user_id,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="after_sale",
            agent_id=conn.agent_id,
        )
        params = {
            "keywords": keywords,
            "browser_mode": browser_mode,
            "account_name": account.account_name,
            "shop_account_id": account.id,
            "capability": "after_sale",
        }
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
