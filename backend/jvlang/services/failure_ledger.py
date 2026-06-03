"""Failure ledger and high-value alert helpers for internal launch trials."""
from __future__ import annotations

import csv
import io
import json
import logging
from collections.abc import Mapping
from datetime import datetime, time, timedelta
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.models import TaskFailure

logger = logging.getLogger("failure_ledger")


IMMEDIATE_ALERT_CATEGORIES = {"agent_offline", "login_state"}
CSV_COLUMNS = [
    "id",
    "created_at",
    "status",
    "platform",
    "shop_account_name",
    "task_type",
    "task_id",
    "task_item_id",
    "product_id",
    "product_title",
    "failure_category",
    "failure_detail",
    "retry_count",
    "retry_result",
    "next_action",
    "high_value",
    "notified",
]


def classify_failure(message: str | None, default: str = "unknown") -> str:
    text = (message or "").strip().lower()
    if not text:
        return default

    if any(k in text for k in ("agent not connected", "no agent connected", "本地代理未连接", "agent disconnected", "agent offline")):
        return "agent_offline"
    if any(k in text for k in ("登录", "login", "cookie", "扫码", "state", "passport", "未授权", "unauthorized")):
        return "login_state"
    if any(k in text for k in ("未知字段", "字段", "field", "selector", "locator", "not found", "strict mode", "找不到", "不存在")):
        return "unknown_field"
    if any(k in text for k in ("图片", "image", "upload", "oss", "主图", "sku图")):
        return "image_upload"
    if any(k in text for k in ("sku", "尺码", "库存", "规格", "颜色", "价格")):
        return "sku_fill"
    if any(k in text for k in ("提交", "submit", "button", "校验", "必填", "blocked", "审核")):
        return "submit_blocked"
    if any(k in text for k in ("content", "publish", "发布", "笔记", "图文")):
        return "content_publish"
    if any(k in text for k in ("match", "匹配", "no_matches", "productlisting")):
        return "monitor_match"
    return default


def default_next_action(category: str) -> str:
    if category in {"agent_offline", "login_state"}:
        return "manual_recover"
    if category in {"unknown_field", "sku_fill", "submit_blocked", "content_publish"}:
        return "fix_rpc"
    if category == "image_upload":
        return "check_material"
    if category == "monitor_match":
        return "check_data"
    return "retry"


def _json_dumps(value: Mapping[str, Any] | None) -> str:
    if not value:
        return "{}"
    try:
        return json.dumps(dict(value), ensure_ascii=False, default=str)
    except Exception:
        return "{}"


async def record_failure(
    db: AsyncSession,
    *,
    user_id: int | None = None,
    task_id: int | None = None,
    task_item_id: int | None = None,
    task_type: str = "",
    platform: str = "",
    shop_account_id: int | None = None,
    shop_account_name: str = "",
    operator_name: str = "",
    product_id: int | None = None,
    product_title: str = "",
    failure_category: str | None = None,
    failure_detail: str = "",
    retry_count: int = 0,
    retry_result: str = "not_retried",
    owner: str = "",
    screenshot_path: str = "",
    log_ref: str = "",
    next_action: str | None = None,
    high_value: bool | None = None,
    context: Mapping[str, Any] | None = None,
    notify: bool = True,
) -> TaskFailure:
    category = failure_category or classify_failure(failure_detail)
    is_high_value = bool(high_value) if high_value is not None else category in IMMEDIATE_ALERT_CATEGORIES
    row = TaskFailure(
        user_id=user_id,
        task_id=task_id,
        task_item_id=task_item_id,
        task_type=task_type or "",
        platform=platform or "",
        shop_account_id=shop_account_id,
        shop_account_name=shop_account_name or "",
        operator_name=operator_name or "",
        product_id=product_id,
        product_title=product_title or "",
        status="failed",
        failure_category=category,
        failure_detail=(failure_detail or "")[:2000],
        retry_count=retry_count,
        retry_result=retry_result or "not_retried",
        owner=owner or "",
        screenshot_path=screenshot_path or "",
        log_ref=log_ref or "",
        next_action=next_action or default_next_action(category),
        high_value=is_high_value,
        context_json=_json_dumps(context),
    )
    db.add(row)
    await db.flush()

    if notify and is_high_value:
        await notify_failure(row, context=context)
    return row


async def notify_failure(row: TaskFailure, context: Mapping[str, Any] | None = None) -> bool:
    from jvlang.services.notify_service import notify_error

    message = (
        f"类型: {row.failure_category}\n"
        f"平台: {row.platform or '-'}\n"
        f"账号: {row.shop_account_name or row.shop_account_id or '-'}\n"
        f"任务: {row.task_type or '-'} #{row.task_id or '-'}\n"
        f"商品: {row.product_title or row.product_id or '-'}\n"
        f"错误: {row.failure_detail[:500]}"
    )
    try:
        result = await notify_error(
            "failure_ledger",
            message,
            {
                "failure_id": row.id,
                "task_id": row.task_id,
                "task_item_id": row.task_item_id,
                "category": row.failure_category,
                "platform": row.platform,
                "shop_account_id": row.shop_account_id,
                "product_id": row.product_id,
                "context": dict(context or {}),
            },
        )
        row.notified = bool(result.get("frontend") or result.get("feishu"))
        return row.notified
    except Exception:
        logger.exception("failed to send high-value failure notification")
        return False


async def record_task_item_failure(
    db: AsyncSession,
    *,
    task,
    item,
    failure_detail: str,
    failure_category: str | None = None,
    shop_account_id: int | None = None,
    shop_account_name: str = "",
    high_value: bool | None = None,
    context: Mapping[str, Any] | None = None,
    notify: bool = False,
) -> TaskFailure:
    product_title = ""
    if getattr(item, "product_id", None):
        from jvlang.models import Product

        product = await db.get(Product, item.product_id)
        if product:
            product_title = product.title or product.sale_title or ""

    return await record_failure(
        db,
        user_id=getattr(task, "user_id", None),
        task_id=getattr(task, "id", None),
        task_item_id=getattr(item, "id", None),
        task_type=getattr(task, "type", ""),
        platform=getattr(item, "platform", ""),
        shop_account_id=shop_account_id,
        shop_account_name=shop_account_name,
        product_id=getattr(item, "product_id", None),
        product_title=product_title,
        failure_category=failure_category,
        failure_detail=failure_detail,
        high_value=high_value,
        context=context,
        notify=notify,
    )


async def record_task_batch_failure(
    db: AsyncSession,
    *,
    task,
    platform: str = "",
    failure_detail: str,
    failure_category: str | None = None,
    shop_account_id: int | None = None,
    shop_account_name: str = "",
    failed_count: int = 0,
    context: Mapping[str, Any] | None = None,
    notify: bool = True,
) -> TaskFailure:
    context_data = dict(context or {})
    context_data["failed_count"] = failed_count
    return await record_failure(
        db,
        user_id=getattr(task, "user_id", None),
        task_id=getattr(task, "id", None),
        task_type=getattr(task, "type", ""),
        platform=platform,
        shop_account_id=shop_account_id,
        shop_account_name=shop_account_name,
        failure_category=failure_category,
        failure_detail=failure_detail,
        high_value=True,
        context=context_data,
        notify=notify,
    )


async def list_failures(
    db: AsyncSession,
    *,
    user_id: int,
    page: int = 1,
    page_size: int = 50,
    days: int | None = None,
    status: str = "",
    platform: str = "",
    failure_category: str = "",
) -> dict:
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    start_at: datetime | None = None
    end_at: datetime | None = None
    if days is not None:
        start_at, end_at, _safe_days = _window_bounds(days)
    filters = _failure_filters(
        user_id=user_id,
        status=status,
        platform=platform,
        failure_category=failure_category,
        start_at=start_at,
        end_at=end_at,
    )
    query = select(TaskFailure)
    count_query = select(func.count(TaskFailure.id))
    for clause in filters:
        query = query.where(clause)
        count_query = count_query.where(clause)

    total = (await db.execute(count_query)).scalar() or 0
    rows = (
        await db.execute(
            query.order_by(desc(TaskFailure.created_at), desc(TaskFailure.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return {"total": total, "items": [failure_to_dict(row) for row in rows]}


def _failure_filters(
    *,
    user_id: int,
    status: str = "",
    platform: str = "",
    failure_category: str = "",
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> list:
    filters = [TaskFailure.user_id == user_id]
    if status:
        filters.append(TaskFailure.status == status)
    if platform:
        filters.append(TaskFailure.platform == platform)
    if failure_category:
        filters.append(TaskFailure.failure_category == failure_category)
    if start_at is not None:
        filters.append(TaskFailure.created_at >= start_at)
    if end_at is not None:
        filters.append(TaskFailure.created_at <= end_at)
    return filters


def _window_bounds(days: int) -> tuple[datetime, datetime, int]:
    safe_days = min(max(1, days), 30)
    end_at = datetime.now()
    start_date = (end_at - timedelta(days=safe_days - 1)).date()
    start_at = datetime.combine(start_date, time.min)
    return start_at, end_at, safe_days


async def summarize_failures(
    db: AsyncSession,
    *,
    user_id: int,
    days: int = 1,
    status: str = "",
    platform: str = "",
    failure_category: str = "",
) -> dict:
    start_at, end_at, safe_days = _window_bounds(days)
    filters = _failure_filters(
        user_id=user_id,
        status=status,
        platform=platform,
        failure_category=failure_category,
        start_at=start_at,
        end_at=end_at,
    )

    total = await _count_failures(db, filters)
    high_value = await _count_failures(db, [*filters, TaskFailure.high_value.is_(True)])
    notified = await _count_failures(db, [*filters, TaskFailure.notified.is_(True)])
    fix_rpc = await _count_failures(db, [*filters, TaskFailure.next_action == "fix_rpc"])
    manual_recover = await _count_failures(
        db,
        [*filters, TaskFailure.next_action == "manual_recover"],
    )

    top_rows = (
        await db.execute(
            _apply_filters(select(TaskFailure), filters)
            .order_by(desc(TaskFailure.created_at), desc(TaskFailure.id))
            .limit(5)
        )
    ).scalars().all()

    return {
        "window": {
            "days": safe_days,
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
        },
        "total": total,
        "high_value": high_value,
        "notified": notified,
        "fix_rpc": fix_rpc,
        "manual_recover": manual_recover,
        "by_category": await _group_counts(db, filters, TaskFailure.failure_category),
        "by_platform": await _group_counts(db, filters, TaskFailure.platform),
        "by_next_action": await _group_counts(db, filters, TaskFailure.next_action),
        "top_items": [failure_to_dict(row) for row in top_rows],
    }


async def export_failures_csv(
    db: AsyncSession,
    *,
    user_id: int,
    days: int = 1,
    status: str = "",
    platform: str = "",
    failure_category: str = "",
) -> str:
    start_at, end_at, _safe_days = _window_bounds(days)
    filters = _failure_filters(
        user_id=user_id,
        status=status,
        platform=platform,
        failure_category=failure_category,
        start_at=start_at,
        end_at=end_at,
    )
    rows = (
        await db.execute(
            _apply_filters(select(TaskFailure), filters)
            .order_by(desc(TaskFailure.created_at), desc(TaskFailure.id))
            .limit(5000)
        )
    ).scalars().all()

    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for row in rows:
        item = failure_to_dict(row)
        writer.writerow({key: item.get(key, "") for key in CSV_COLUMNS})
    return "\ufeff" + output.getvalue()


def _apply_filters(query, filters: list):
    for clause in filters:
        query = query.where(clause)
    return query


async def _count_failures(db: AsyncSession, filters: list) -> int:
    return (await db.execute(_apply_filters(select(func.count(TaskFailure.id)), filters))).scalar() or 0


async def _group_counts(db: AsyncSession, filters: list, column) -> dict[str, int]:
    count_expr = func.count(TaskFailure.id)
    rows = (
        await db.execute(
            _apply_filters(select(column, count_expr), filters)
            .group_by(column)
            .order_by(desc(count_expr))
        )
    ).all()
    return {str(key or "unknown"): int(count or 0) for key, count in rows}


def failure_to_dict(row: TaskFailure) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "task_id": row.task_id,
        "task_item_id": row.task_item_id,
        "task_type": row.task_type,
        "platform": row.platform,
        "shop_account_id": row.shop_account_id,
        "shop_account_name": row.shop_account_name,
        "operator_name": row.operator_name,
        "product_id": row.product_id,
        "product_title": row.product_title,
        "status": row.status,
        "failure_category": row.failure_category,
        "failure_detail": row.failure_detail,
        "retry_count": row.retry_count,
        "retry_result": row.retry_result,
        "owner": row.owner,
        "manual_minutes": row.manual_minutes,
        "screenshot_path": row.screenshot_path,
        "log_ref": row.log_ref,
        "next_action": row.next_action,
        "high_value": row.high_value,
        "notified": row.notified,
        "fixed_at": row.fixed_at.isoformat() if row.fixed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
