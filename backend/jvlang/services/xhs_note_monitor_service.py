"""Xiaohongshu note monitor orchestration.

The Agent scrapes Ark and creator-center note metrics. The cloud service stores
the merged raw metrics in xhs_note_metrics and also bridges matched rows into
ContentSnapshot so the existing platform monitor can show note performance.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.services.xhs_note_contract import (
    content_title_match_key,
    metric_title_match_key,
    normalize_title_match_key,
)

XHS_CODES = ("xhs", "xhs_note", "xiaohongshu")
XHS_CONTENT_CODES = ("xhs", "xhs_note")
RPC_TIMEOUT_SECONDS = 600.0


def _normalize_title(value: str | None) -> str:
    return normalize_title_match_key(value)


def _to_int(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    try:
        return int(str(value).replace(",", "").strip() or 0)
    except (TypeError, ValueError):
        return 0


def _iso(value: Any) -> str | None:
    if not value:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


async def _content_title_maps(db: AsyncSession, user_id: int) -> dict[str, Any]:
    from jvlang.models import ImageTextContent, Product

    rows = (
        await db.execute(
            select(ImageTextContent, Product)
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user_id,
                ImageTextContent.platform.in_(XHS_CONTENT_CODES),
                ImageTextContent.status == "published",
                ImageTextContent.published_at.is_not(None),
            )
            .order_by(ImageTextContent.created_at.desc())
        )
    ).all()
    by_shop: dict[tuple[int | None, str], list[Any]] = {}
    by_title: dict[str, list[Any]] = {}
    for content, product in rows:
        key = content_title_match_key(content)
        if not key:
            continue
        by_shop.setdefault((content.shop_account_id, key), []).append((content, product))
        by_title.setdefault(key, []).append((content, product))
    return {
        "shop": {key: values[0] for key, values in by_shop.items() if len(values) == 1},
        "shop_ambiguous": {key for key, values in by_shop.items() if len(values) > 1},
        "title": {key: values[0] for key, values in by_title.items() if len(values) == 1},
        "title_ambiguous": {key for key, values in by_title.items() if len(values) > 1},
    }


def _match_metric_to_content(metric, title_maps: dict[str, Any]):
    key = metric_title_match_key(metric)
    if not key:
        return None, None, "unmatched", "", "missing_title_match_key"

    if metric.shop_account_id:
        shop_key = (metric.shop_account_id, key)
        if shop_key in title_maps["shop_ambiguous"]:
            return None, None, "ambiguous", "shop_title", "duplicate_shop_title"
        matched = title_maps["shop"].get(shop_key)
        if matched:
            return matched[0], matched[1], "matched", "shop_title", ""
        return None, None, "unmatched", "shop_title", "no_shop_title_match"

    if key in title_maps["title_ambiguous"]:
        return None, None, "ambiguous", "legacy_title", "duplicate_legacy_title"
    matched = title_maps["title"].get(key)
    if matched:
        return matched[0], matched[1], "matched", "legacy_title", "legacy_metric_backfilled"
    return None, None, "unmatched", "legacy_title", "no_legacy_title_match"


async def list_xhs_note_metrics(
    db: AsyncSession,
    *,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    matched_only: bool = False,
) -> dict:
    from jvlang.models import XhsNoteMetric

    title_maps = await _content_title_maps(db, user_id)
    query = select(XhsNoteMetric).order_by(
        XhsNoteMetric.scraped_at.desc(),
        XhsNoteMetric.published_at.desc(),
        XhsNoteMetric.id.desc(),
    )
    query = query.where(or_(XhsNoteMetric.user_id == user_id, XhsNoteMetric.user_id.is_(None)))
    if matched_only:
        rows = (await db.execute(query.limit(500))).scalars().all()
    else:
        rows = (await db.execute(query.limit(max(limit, 1)).offset(max(offset, 0)))).scalars().all()

    items = []
    for row in rows:
        content, product, match_status, match_method, match_reason = _match_metric_to_content(row, title_maps)
        if matched_only and not content:
            continue
        interactions = int((row.likes or 0) + (row.comments or 0) + (row.collects or 0) + (row.shares or 0))
        items.append(
            {
                "id": row.id,
                "note_key": row.note_key,
                "title": row.title,
                "published_at": row.published_at,
                "ark_views": int(row.ark_views or 0),
                "creator_views": int(row.creator_views or 0),
                "views": int(row.creator_views or row.ark_views or 0),
                "likes": int(row.likes or 0),
                "comments": int(row.comments or 0),
                "collects": int(row.collects or 0),
                "shares": int(row.shares or 0),
                "interactions": interactions,
                "status": row.status,
                "pay_gmv": int(row.pay_gmv or 0),
                "pay_order_count": int(row.pay_order_count or 0),
                "scraped_at": _iso(row.scraped_at),
                "updated_at": _iso(row.updated_at),
                "content_id": content.id if content else None,
                "product_id": content.product_id if content else None,
                "product_title": (product.sale_title or product.title) if product else "",
                "matched": bool(content),
                "match_status": match_status,
                "match_method": match_method,
                "match_reason": match_reason,
            }
        )

    if matched_only:
        total = len(items)
        items = items[max(offset, 0):max(offset, 0) + max(limit, 1)]
    else:
        total = (
            await db.execute(
                select(func.count(XhsNoteMetric.id)).where(or_(XhsNoteMetric.user_id == user_id, XhsNoteMetric.user_id.is_(None)))
            )
        ).scalar() or 0
    return {"items": items, "total": int(total), "limit": limit, "offset": offset}


async def sync_xhs_note_metrics_to_content_snapshots(db: AsyncSession, *, user_id: int) -> dict:
    from jvlang.models import ContentSnapshot, XhsNoteMetric

    title_maps = await _content_title_maps(db, user_id)
    if not title_maps["shop"] and not title_maps["title"]:
        return {"snapshots_count": 0, "matched_count": 0, "metrics_count": 0, "ambiguous_count": 0}

    metrics = (
        await db.execute(
            select(XhsNoteMetric)
            .where(or_(XhsNoteMetric.user_id == user_id, XhsNoteMetric.user_id.is_(None)))
            .order_by(XhsNoteMetric.scraped_at.desc(), XhsNoteMetric.id.desc())
            .limit(500)
        )
    ).scalars().all()
    today = datetime.now().strftime("%Y-%m-%d")
    content_ids = [content.id for content, _ in title_maps["shop"].values()]
    content_ids.extend(content.id for content, _ in title_maps["title"].values())
    content_ids = list(dict.fromkeys(content_ids))
    existing_by_content_id: dict[int, ContentSnapshot] = {}
    if content_ids:
        existing_rows = (
            await db.execute(
                select(ContentSnapshot).where(
                    ContentSnapshot.content_id.in_(content_ids),
                    ContentSnapshot.snapshot_date == today,
                )
            )
        ).scalars().all()
        existing_by_content_id = {row.content_id: row for row in existing_rows}

    saved = 0
    matched = 0
    ambiguous = 0
    seen: set[int] = set()
    for metric in metrics:
        metric.title_match_key = metric_title_match_key(metric)
        content, product, match_status, match_method, match_reason = _match_metric_to_content(metric, title_maps)
        metric.match_status = match_status
        metric.match_method = match_method
        metric.match_reason = match_reason
        metric.matched_at = datetime.now()
        if match_status == "ambiguous":
            ambiguous += 1
        if not content:
            metric.matched_content_id = None
            metric.matched_product_id = None
            continue
        if metric.user_id is None:
            metric.user_id = user_id
        if metric.shop_account_id is None and content.shop_account_id:
            metric.shop_account_id = content.shop_account_id
        metric.matched_content_id = content.id
        metric.matched_product_id = content.product_id
        if content.id in seen:
            continue
        seen.add(content.id)
        matched += 1

        snap = existing_by_content_id.get(content.id)
        if snap is None:
            snap = ContentSnapshot(content_id=content.id, product_id=content.product_id, platform=content.platform or "xhs", snapshot_date=today)
            db.add(snap)
            existing_by_content_id[content.id] = snap

        views = int(metric.creator_views or metric.ark_views or 0)
        likes = int(metric.likes or 0)
        comments = int(metric.comments or 0)
        collects = int(metric.collects or 0)
        shares = int(metric.shares or 0)
        interactions = likes + comments + collects + shares
        snap.product_id = content.product_id
        snap.platform = content.platform or "xhs"
        snap.views = views
        snap.likes = likes
        snap.comments = comments
        snap.collects = collects
        snap.shares = shares
        snap.engagement_rate = round(interactions / max(views, 1), 4)
        saved += 1

    await db.commit()
    return {"snapshots_count": saved, "matched_count": matched, "metrics_count": len(metrics), "ambiguous_count": ambiguous}


async def _select_xhs_account(db: AsyncSession, user_id: int):
    from jvlang.models import ShopAccount

    result = await db.execute(
        select(ShopAccount)
        .where(ShopAccount.user_id == user_id, ShopAccount.platform_code.in_(XHS_CODES))
        .order_by(ShopAccount.updated_at.desc(), ShopAccount.id.desc())
        .limit(1)
    )
    return result.scalars().first()


async def _select_agent(db: AsyncSession, *, user_id: int, account) -> Any:
    from jvlang.agent_registry import agent_registry
    from jvlang.services.login_state_service import find_login_state, require_current_agent_login_state

    state = None
    if account:
        for capability in ("content", "listing"):
            state = await find_login_state(
                db,
                user_id=user_id,
                shop_account_id=account.id,
                platform_code=account.platform_code,
                capability=capability,
            )
            if state and state.login_status == "active" and state.agent_id:
                try:
                    conn = agent_registry.get(state.agent_id)
                    await require_current_agent_login_state(
                        db,
                        user_id=user_id,
                        shop_account_id=account.id,
                        platform_code=account.platform_code,
                        capability=capability,
                        agent_id=conn.agent_id,
                    )
                    return conn
                except Exception:
                    continue
    return agent_registry.get_any_for_user(user_id)


async def trigger_xhs_note_monitor(
    db: AsyncSession,
    *,
    user_id: int,
    source: str = "all",
    browser_mode: str = "foreground",
    limit: int = 50,
    max_scrolls: int = 20,
    timeout: int = 120,
    scrolls: int = 3,
) -> dict:
    from jvlang.agent_registry import agent_registry
    from jvlang.services.xhs_note_metrics_store import save_xhs_note_metrics

    source = (source or "all").strip().lower()
    if source not in {"ark", "creator", "all"}:
        raise ValueError(f"unsupported xhs note monitor source: {source}")

    account = await _select_xhs_account(db, user_id)
    conn = await _select_agent(db, user_id=user_id, account=account)
    payload = {
        "platform": "xhs",
        "source": source,
        "account_name": account.account_name if account else "",
        "shop_account_id": account.id if account else None,
        "capability": "content",
        "browser_mode": "hidden" if browser_mode == "hidden" else "foreground",
        "limit": limit,
        "max_scrolls": max_scrolls,
        "timeout": timeout,
        "scrolls": scrolls,
    }
    result = await agent_registry.call(conn.agent_id, "content_monitor", payload, timeout=RPC_TIMEOUT_SECONDS)
    if not isinstance(result, dict):
        raise RuntimeError("content_monitor RPC returned invalid result")

    db_save: dict[str, Any] = {}
    sources = result.get("sources") or {}
    if source in {"ark", "all"} and isinstance(sources.get("ark"), dict) and sources["ark"].get("ok"):
        db_save["ark"] = await save_xhs_note_metrics(
            "ark",
            sources["ark"].get("notes", []) or [],
            user_id=user_id,
            shop_account_id=account.id if account else None,
            account_name=account.account_name if account else "",
        )
    if source in {"creator", "all"} and isinstance(sources.get("creator"), dict) and sources["creator"].get("ok"):
        db_save["creator"] = await save_xhs_note_metrics(
            "creator",
            sources["creator"].get("notes", []) or [],
            user_id=user_id,
            shop_account_id=account.id if account else None,
            account_name=account.account_name if account else "",
        )

    snapshot_result = await sync_xhs_note_metrics_to_content_snapshots(db, user_id=user_id)
    return {
        "ok": bool(result.get("ok")),
        "platform": "xhs",
        "source": source,
        "account_name": account.account_name if account else "",
        "count": int(result.get("count") or len(result.get("contents") or [])),
        "db_save": db_save,
        "total_snapshots": snapshot_result["snapshots_count"],
        "snapshots_count": snapshot_result["snapshots_count"],
        "matched_count": snapshot_result["matched_count"],
        "metrics_count": snapshot_result["metrics_count"],
        "ambiguous_count": snapshot_result.get("ambiguous_count", 0),
        "errors": result.get("errors", []) or [],
        "raw": {
            "source": result.get("source"),
            "count": result.get("count"),
        },
    }
