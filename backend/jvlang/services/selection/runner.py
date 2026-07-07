"""3e3e 选品执行器 — 通过 Agent RPC 在本地执行爬取 → 写入 Product 表 → OSS 上传首图"""
import asyncio
import json
import logging
from contextlib import suppress
from datetime import datetime

from jvlang.database import async_session
from jvlang.models import LoginState, SelectionTask, ShopAccount
from jvlang.agent_registry import agent_registry, AgentNotConnected
from sqlalchemy import select

logger = logging.getLogger("selection.runner")


def _is_browser_context_closed_error(error: Exception | str) -> bool:
    text = str(error).lower()
    return (
        "target page, context or browser has been closed" in text
        or "browser.new_context" in text
        or "browser has been closed" in text
    )


async def _advance_progress(task_id: int, pct: int) -> None:
    async with async_session() as db:
        task = await db.get(SelectionTask, task_id)
        if not task or task.status != "running":
            return
        if (task.progress_pct or 0) >= pct:
            return
        task.progress_pct = pct
        await db.commit()


async def _pace_agent_progress(task_id: int, cap: int = 70) -> None:
    """Keep long Agent crawls visibly moving while the RPC is still in-flight."""
    pct = 8
    while True:
        await asyncio.sleep(5)
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            if not task or task.status != "running":
                return
            current = task.progress_pct or 0
            if current >= cap:
                continue
            pct = min(cap, max(current + 4, pct))
            task.progress_pct = pct
            await db.commit()


def _split_path_list(value: str | None) -> list[str]:
    return [p.strip() for p in str(value or "").split(";") if p.strip()]


def _product_has_complete_local_images(pdata: dict) -> tuple[bool, str]:
    """校验 Agent 返回的本地图片落盘结果，避免空图片商品进入上架池。"""
    main_paths = _split_path_list(pdata.get("main_images", ""))
    if not main_paths:
        return False, "主图本地路径为空"

    image_download = pdata.get("image_download") or {}
    main_stats = image_download.get("main") or {}
    sku_stats = image_download.get("sku") or {}
    if main_stats and not main_stats.get("complete", False):
        return False, f"主图下载不完整 {main_stats.get('saved_count', 0)}/{main_stats.get('url_count', 0)}"
    if sku_stats and not sku_stats.get("complete", True):
        return False, f"SKU 图下载不完整 {sku_stats.get('saved_count', 0)}/{sku_stats.get('url_count', 0)}"

    return True, ""


async def _resolve_selection_account_name(user_id: int, agent_id: str) -> str | None:
    if not user_id or not agent_id:
        return None
    async with async_session() as db:
        result = await db.execute(
            select(ShopAccount.account_name)
            .join(LoginState, LoginState.shop_account_id == ShopAccount.id)
            .where(
                LoginState.user_id == user_id,
                LoginState.platform_code == "3e3e",
                LoginState.capability == "collect",
                LoginState.login_status == "active",
                LoginState.agent_id == agent_id,
                ShopAccount.user_id == user_id,
                ShopAccount.platform_code == "3e3e",
                ShopAccount.status == "active",
            )
            .order_by(LoginState.updated_at.desc())
        )
        return result.scalar_one_or_none()


async def _resolve_selection_connection(user_id: int):
    conns = agent_registry.connections_for_user(user_id)
    if not conns:
        raise AgentNotConnected(f"no agent connected for user {user_id}")

    first_conn = conns[0]
    for conn in conns:
        account_name = await _resolve_selection_account_name(user_id, conn.agent_id)
        if account_name:
            return conn, account_name
    return first_conn, None


async def _call_selection_agent(
    conn,
    task,
    max_items: int,
    browser_mode: str,
    account_name: str | None = None,
) -> dict:
    params = {
        "max_items": max_items,
        "user_id": task.user_id,
        "browser_mode": "hidden" if browser_mode == "hidden" else "foreground",
    }
    if account_name:
        params["account_name"] = account_name

    async def _invoke() -> dict:
        return await agent_registry.call(conn.agent_id, "3e3e_selection", params, timeout=3600.0)

    try:
        result = await _invoke()
    except Exception as e:
        if not _is_browser_context_closed_error(e):
            raise
        logger.warning("[selection] browser context closed; retrying once: task=%s", task.id)
        await asyncio.sleep(2)
        return await _invoke()

    if not result.get("ok") and _is_browser_context_closed_error(result.get("error", "")):
        logger.warning("[selection] browser context closed result; retrying once: task=%s", task.id)
        await asyncio.sleep(2)
        return await _invoke()
    return result


async def run_selection(task_id: int, max_items: int = 0, browser_mode: str = "foreground"):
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
        conn, account_name = await _resolve_selection_connection(task.user_id)
    except AgentNotConnected:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = "本地代理未连接，请先下载并运行 jvlang-agent.exe"
            task.finished_at = datetime.now()
            await db.commit()
        return

    if not account_name:
        logger.warning(
            "[selection] no active 3e3e collect login for connected agents: task=%s user=%s agents=%s",
            task_id,
            task.user_id,
            [c.agent_id for c in agent_registry.connections_for_user(task.user_id)],
        )
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = "3e3e 未登录，请先在账号管理中登录"
            task.finished_at = datetime.now()
            await db.commit()
        return

    logger.info(
        "[selection] resolved 3e3e account: task=%s user=%s agent=%s account=%s",
        task_id,
        task.user_id,
        conn.agent_id,
        account_name,
    )
    progress_task = asyncio.create_task(_pace_agent_progress(task_id))
    try:
        result = await _call_selection_agent(conn, task, max_items, browser_mode, account_name)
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
    finally:
        progress_task.cancel()
        with suppress(asyncio.CancelledError):
            await progress_task

    if not result.get("ok"):
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = result.get("error", "选品失败")[:300]
            task.finished_at = datetime.now()
            await db.commit()
        return

    await _advance_progress(task_id, 72)

    products_data = result.get("products", [])
    agent_failed_items = result.get("failed_items", []) or []
    if not products_data:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            if agent_failed_items or result.get("image_download_failed"):
                task.status = "failed"
                task.error_msg = result.get("error", "采集图片未完整下载，未写入商品")[:300]
            else:
                task.status = "done"
            task.progress_pct = 100
            task.result_json = json.dumps({
                "product_ids": [],
                "total": 0,
                "image_dir": result.get("image_dir", ""),
                "failed_items": agent_failed_items[:20],
                "image_download_failed": result.get("image_download_failed", 0),
            }, ensure_ascii=False)
            task.finished_at = datetime.now()
            await db.commit()
        return

    valid_products = []
    skipped_products = []
    for pdata in products_data:
        ok, reason = _product_has_complete_local_images(pdata)
        if ok:
            valid_products.append(pdata)
        else:
            skipped_products.append({
                "title": pdata.get("title", ""),
                "url": pdata.get("url", ""),
                "reason": reason,
                "image_download": pdata.get("image_download", {}),
            })

    if not valid_products:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.progress_pct = 100
            task.error_msg = "采集图片未完整下载，未写入商品"
            task.result_json = json.dumps({
                "product_ids": [],
                "total": 0,
                "image_dir": result.get("image_dir", ""),
                "failed_items": (agent_failed_items + skipped_products)[:20],
                "image_download_failed": result.get("image_download_failed", 0) + len(skipped_products),
            }, ensure_ascii=False)
            task.finished_at = datetime.now()
            await db.commit()
        return

    product_ids = []
    total = len(valid_products)
    from jvlang.services.product_factory import build_product_from_crawl, upload_first_image_oss, upload_bg_image_oss
    await _advance_progress(task_id, 75)

    async with async_session() as db:
        try:
            for idx, pdata in enumerate(valid_products):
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
                task.progress_pct = 75 + int((idx + 1) / total * 20)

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
            "failed_items": (agent_failed_items + skipped_products)[:20],
            "image_download_failed": result.get("image_download_failed", 0) + len(skipped_products),
        }, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
