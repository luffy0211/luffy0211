"""
内容热度监控 — 快照抓取 + 阈值判定 + 聚合统计。

依赖 Agent RPC `content_monitor`（同事实现）。
凌晨 01:45 定时触发，asyncio.gather 5 平台并发。
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("content_monitor_service")

IMAGE_TEXT_PLATFORMS = {"doudian", "xhs", "xhs_note", "qianniu", "pinduoduo", "shipinhao"}

PLATFORM_LABELS: dict[str, str] = {
    "doudian": "抖店", "xhs": "小红书", "xhs_note": "小红书笔记", "qianniu": "千牛",
    "pinduoduo": "拼多多", "shipinhao": "视频号",
}

# 48h 热度阈值（按平台差异化）
HOT_THRESHOLDS: dict[str, dict] = {
    "xhs": {"views": 10000, "engagement_rate": 0.08},
    "xhs_note": {"views": 10000, "engagement_rate": 0.08},
    "doudian": {"views": 5000, "engagement_rate": 0.05},
    "qianniu": {"views": 5000, "engagement_rate": 0.05},
    "pinduoduo": {"views": 5000, "engagement_rate": 0.05},
    "shipinhao": {"views": 3000, "engagement_rate": 0.06},
}

# 无效阈值
INVALID_THRESHOLD = {"views": 100}


def _is_unsupported_rpc_error(message: str) -> bool:
    text = (message or "").lower()
    markers = ("unsupported", "not implemented", "unknown method", "no handler", "未实现", "不支持")
    return any(marker in text for marker in markers)


def _to_int(value) -> int:
    if value is None or value == "":
        return 0
    try:
        return int(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return 0


def _normalize_title(value) -> str:
    return " ".join(str(value or "").strip().lower().split())


async def _content_account_payload(db: AsyncSession, contents: list) -> dict:
    shop_account_id = next((c.shop_account_id for c in contents if c.shop_account_id), None)
    if not shop_account_id:
        return {}

    from jvlang.models import ShopAccount

    account = await db.get(ShopAccount, shop_account_id)
    if not account:
        return {"shop_account_id": shop_account_id}
    return {
        "shop_account_id": account.id,
        "account_name": account.account_name or "",
    }


async def take_all_content_snapshots(
    db: AsyncSession,
    user_id: int | None = None,
    browser_mode: str = "foreground",
) -> dict:
    """全平台内容热度快照（凌晨定时触发）。

    Returns:
        {"total_snapshots": N, "platforms": {"xhs": 5, ...}, "errors": [...], "unsupported": [...]}
    """
    from jvlang.models import ImageTextContent, Product
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError

    query = select(ImageTextContent).where(ImageTextContent.status == "published")
    if user_id is not None:
        query = query.join(Product).where(Product.user_id == user_id)
    result = await db.execute(query)
    published = result.scalars().all()

    if not published:
        logger.info("无已发布内容，跳过快照")
        return {"total_snapshots": 0, "platforms": {}, "errors": [], "unsupported": []}

    # 按平台分组
    by_platform: dict[str, list] = {}
    for c in published:
        by_platform.setdefault(c.platform, []).append(c)

    errors = []
    unsupported = []
    total = 0

    async def snapshot_platform(platform: str, contents: list) -> int:
        content_ids = [c.platform_content_id for c in contents if c.platform_content_id]
        content_refs = [
            {
                "local_id": c.id,
                "platform_content_id": c.platform_content_id or "",
                "title": c.title or "",
            }
            for c in contents
            if (c.platform_content_id or c.title)
        ]
        if not content_refs:
            return 0

        try:
            conn = agent_registry.get_any_for_user(user_id) if user_id is not None else agent_registry.get_any()
            account_payload = await _content_account_payload(db, contents)

            result = await agent_registry.call(
                conn.agent_id, "content_monitor",
                {
                    "platform": platform,
                    "content_ids": content_ids,
                    "contents": content_refs,
                    "capability": "content_monitor",
                    **account_payload,
                    "browser_mode": "hidden" if browser_mode == "hidden" else "foreground",
                },
                timeout=120.0,
            )
            if not isinstance(result, dict):
                raise ValueError("RPC 返回格式无效")

            error_msg = str(result.get("error", ""))
            if result.get("unsupported") or _is_unsupported_rpc_error(error_msg):
                logger.warning(f"[{platform}] content_monitor 未支持，跳过内容快照: {error_msg}")
                unsupported.append({"platform": platform, "error": error_msg or "unsupported"})
                return 0
            if not result.get("ok"):
                raise ValueError(error_msg or "RPC 返回失败")

            for item in result.get("errors", []) or []:
                if isinstance(item, dict):
                    errors.append({"platform": platform, "partial": True, **item})
                else:
                    errors.append({"platform": platform, "partial": True, "error": str(item)[:500]})

            scraped = result.get("contents", [])
            if scraped is None:
                scraped = []
            if not isinstance(scraped, list):
                raise ValueError("RPC contents 返回格式无效")

            return await _save_snapshots(db, contents, scraped, platform)
        except AgentNotConnected:
            logger.warning(f"[{platform}] Agent 不在线，跳过内容快照")
            errors.append({"platform": platform, "error": "Agent 不在线", "category": "agent_offline", "high_value": True})
            return 0
        except AgentCallError as e:
            message = str(e)
            if _is_unsupported_rpc_error(message):
                logger.warning(f"[{platform}] content_monitor 未实现，跳过内容快照: {message}")
                unsupported.append({"platform": platform, "error": message[:500]})
                return 0
            logger.error(f"[{platform}] Agent RPC 快照失败: {message}")
            errors.append({"platform": platform, "error": message[:500], "category": "content_publish"})
            return 0
        except Exception as e:
            logger.error(f"[{platform}] 快照失败: {e}")
            errors.append({"platform": platform, "error": str(e)[:500]})
            return 0

    tasks = [snapshot_platform(p, cs) for p, cs in by_platform.items()]
    counts = await asyncio.wait_for(asyncio.gather(*tasks), timeout=300.0)
    total = sum(counts)

    if errors:
        from jvlang.services.failure_ledger import classify_failure, record_failure

        for err in errors:
            if err.get("partial"):
                continue
            detail = str(err.get("error") or "内容快照失败")
            category = str(err.get("category") or classify_failure(detail, default="content_publish"))
            await record_failure(
                db,
                user_id=user_id,
                task_type="content_monitor",
                platform=str(err.get("platform") or ""),
                failure_category=category,
                failure_detail=detail,
                high_value=bool(err.get("high_value")) or category in {"agent_offline", "login_state"},
                context={"browser_mode": browser_mode},
            )

    await db.commit()
    logger.info(f"内容快照完成: {total} 条 ({len(errors)} 个平台失败)")
    return {
        "total_snapshots": total,
        "platforms": dict(zip(by_platform.keys(), counts)),
        "errors": errors,
        "unsupported": unsupported,
    }


async def _save_snapshots(db: AsyncSession, contents: list, scraped: list[dict], platform: str) -> int:
    """将抓取数据写入 ContentSnapshot；同一内容同一天重复抓取时更新旧快照。"""
    from jvlang.models import ContentSnapshot

    today = datetime.now().strftime("%Y-%m-%d")
    by_id = {c.platform_content_id: c for c in contents if c.platform_content_id}
    by_title = {}
    for c in contents:
        key = _normalize_title(c.title)
        if key and key not in by_title:
            by_title[key] = c
    content_ids = [c.id for c in contents]
    existing_by_content_id: dict[int, ContentSnapshot] = {}
    if content_ids:
        existing_result = await db.execute(
            select(ContentSnapshot).where(
                ContentSnapshot.content_id.in_(content_ids),
                ContentSnapshot.snapshot_date == today,
            )
        )
        existing_by_content_id = {s.content_id: s for s in existing_result.scalars().all()}

    count = 0
    seen_content_ids: set[int] = set()

    for item in scraped:
        cid = item.get("platform_content_id") or item.get("content_id") or ""
        title = item.get("title") or item.get("note_title") or ""
        content = by_id.get(cid) if cid else None
        if content is None:
            content = by_title.get(_normalize_title(title))
        if not content or content.id in seen_content_ids:
            continue
        seen_content_ids.add(content.id)

        views = _to_int(item.get("views"))
        likes = _to_int(item.get("likes"))
        comments = _to_int(item.get("comments"))
        collects = _to_int(item.get("collects"))
        shares = _to_int(item.get("shares"))
        total_interactions = likes + comments + collects + shares
        engagement = total_interactions / max(views, 1)

        snap = existing_by_content_id.get(content.id)
        if snap is None:
            snap = ContentSnapshot(
                content_id=content.id,
                product_id=content.product_id,
                platform=platform,
                snapshot_date=today,
            )
            db.add(snap)
            existing_by_content_id[content.id] = snap

        snap.product_id = content.product_id
        snap.platform = platform
        snap.views = views
        snap.likes = likes
        snap.comments = comments
        snap.collects = collects
        snap.shares = shares
        snap.engagement_rate = round(engagement, 4)
        count += 1

    return count


async def take_content_snapshot_for_platform(
    db: AsyncSession,
    platform: str,
    user_id: int | None = None,
    browser_mode: str = "foreground",
) -> dict:
    """Capture content metrics for one platform through Agent RPC."""
    from jvlang.models import ImageTextContent, Product
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError

    platform = (platform or "").strip().lower()
    if platform not in IMAGE_TEXT_PLATFORMS:
        return {
            "ok": False,
            "platform": platform,
            "total_snapshots": 0,
            "errors": [{"platform": platform, "error": f"unsupported content monitor platform: {platform}"}],
            "unsupported": [],
        }

    query = select(ImageTextContent).where(ImageTextContent.platform == platform, ImageTextContent.status == "published")
    if user_id is not None:
        query = query.join(Product).where(Product.user_id == user_id)
    result = await db.execute(query)
    contents = result.scalars().all()
    content_refs = [
        {
            "local_id": c.id,
            "platform_content_id": c.platform_content_id or "",
            "title": c.title or c.published_title or "",
        }
        for c in contents
        if (c.platform_content_id or c.title or c.published_title)
    ]
    if not content_refs:
        return {
            "ok": True,
            "platform": platform,
            "count": 0,
            "total_snapshots": 0,
            "platforms": {platform: 0},
            "errors": [],
            "unsupported": [],
            "skipped_reason": "no_published_contents",
        }

    try:
        conn = agent_registry.get_any_for_user(user_id) if user_id is not None else agent_registry.get_any()
        account_payload = await _content_account_payload(db, contents)
        rpc_result = await agent_registry.call(
            conn.agent_id,
            "content_monitor",
            {
                "platform": platform,
                "content_ids": [ref["platform_content_id"] for ref in content_refs if ref["platform_content_id"]],
                "contents": content_refs,
                "capability": "content_monitor",
                **account_payload,
                "browser_mode": "hidden" if browser_mode == "hidden" else "foreground",
                "limit": max(50, len(content_refs)),
            },
            timeout=300.0,
        )
        if not isinstance(rpc_result, dict):
            raise ValueError("content_monitor RPC returned invalid result")

        error_msg = str(rpc_result.get("error", ""))
        if rpc_result.get("unsupported") or _is_unsupported_rpc_error(error_msg):
            return {
                "ok": True,
                "platform": platform,
                "count": 0,
                "total_snapshots": 0,
                "platforms": {platform: 0},
                "errors": [],
                "unsupported": [{"platform": platform, "error": error_msg or "unsupported"}],
            }
        if not rpc_result.get("ok"):
            raise ValueError(error_msg or "content_monitor RPC returned failure")

        scraped = rpc_result.get("contents", []) or []
        if not isinstance(scraped, list):
            raise ValueError("content_monitor contents returned invalid result")
        saved = await _save_snapshots(db, contents, scraped, platform)
        await db.commit()
        return {
            "ok": True,
            "platform": platform,
            "count": int(rpc_result.get("count") or len(scraped)),
            "total_snapshots": saved,
            "snapshots_count": saved,
            "platforms": {platform: saved},
            "errors": rpc_result.get("errors", []) or [],
            "unsupported": [],
        }
    except AgentNotConnected:
        return {
            "ok": False,
            "platform": platform,
            "count": 0,
            "total_snapshots": 0,
            "platforms": {platform: 0},
            "errors": [{"platform": platform, "error": "Agent not connected"}],
            "unsupported": [],
        }
    except AgentCallError as exc:
        message = str(exc)
        if _is_unsupported_rpc_error(message):
            return {
                "ok": True,
                "platform": platform,
                "count": 0,
                "total_snapshots": 0,
                "platforms": {platform: 0},
                "errors": [],
                "unsupported": [{"platform": platform, "error": message[:500]}],
            }
        return {
            "ok": False,
            "platform": platform,
            "count": 0,
            "total_snapshots": 0,
            "platforms": {platform: 0},
            "errors": [{"platform": platform, "error": message[:500]}],
            "unsupported": [],
        }
    except Exception as exc:
        return {
            "ok": False,
            "platform": platform,
            "count": 0,
            "total_snapshots": 0,
            "platforms": {platform: 0},
            "errors": [{"platform": platform, "error": str(exc)[:500]}],
            "unsupported": [],
        }


async def check_content_thresholds(db: AsyncSession, user_id: int | None = None) -> dict:
    """热度阈值判定 — 48h 内发布的内容。

    Returns:
        {"hot": [...], "warning": [...], "normal": [...], "invalid": [...]}
    """
    from jvlang.models import ImageTextContent, ContentSnapshot, Product

    cutoff = datetime.now() - timedelta(hours=48)
    query = select(ImageTextContent).where(
        ImageTextContent.status == "published",
        ImageTextContent.published_at >= cutoff,
    )
    if user_id is not None:
        query = query.join(Product).where(Product.user_id == user_id)
    result = await db.execute(query)
    recent = result.scalars().all()

    # Batch load latest snapshots — one query instead of N
    content_ids = [c.id for c in recent]
    snap_map: dict[int, ContentSnapshot] = {}
    if content_ids:
        snap_result = await db.execute(
            select(ContentSnapshot).where(ContentSnapshot.content_id.in_(content_ids))
            .order_by(ContentSnapshot.content_id, ContentSnapshot.snapshot_date.desc())
        )
        for s in snap_result.scalars().all():
            if s.content_id not in snap_map:
                snap_map[s.content_id] = s  # first per content_id is the latest (desc order)

    hot, warning, normal, invalid = [], [], [], []

    for c in recent:
        snap = snap_map.get(c.id)
        if not snap:
            continue

        threshold = HOT_THRESHOLDS.get(c.platform, {"views": 5000, "engagement_rate": 0.05})
        entry = {
            "content_id": c.id,
            "product_id": c.product_id,
            "platform": c.platform,
            "title": c.title,
            "views": snap.views,
            "engagement_rate": snap.engagement_rate,
            "likes": snap.likes,
            "comments": snap.comments,
        }

        if snap.views < INVALID_THRESHOLD["views"]:
            invalid.append(entry)
        elif snap.views >= threshold["views"] and snap.engagement_rate >= threshold["engagement_rate"]:
            hot.append(entry)
        elif snap.views < 500:
            warning.append(entry)
        else:
            normal.append(entry)

    return {"hot": hot, "warning": warning, "normal": normal, "invalid": invalid}


async def get_content_stats(db: AsyncSession, user_id: int | None = None) -> dict:
    """聚合统计 — 概览卡片数据。"""
    from jvlang.models import ContentSnapshot, ImageTextContent, Product

    snap_query = select(
        func.sum(ContentSnapshot.views).label("total_views"),
        func.sum(ContentSnapshot.likes + ContentSnapshot.comments + ContentSnapshot.collects + ContentSnapshot.shares).label("total_interactions"),
        func.avg(ContentSnapshot.engagement_rate).label("avg_engagement"),
    )
    if user_id is not None:
        snap_query = snap_query.join(Product, ContentSnapshot.product_id == Product.id).where(Product.user_id == user_id)
    snap_result = await db.execute(snap_query)
    agg = snap_result.one()

    hot_result = await check_content_thresholds(db, user_id=user_id)
    published_query = select(func.count(ImageTextContent.id)).where(ImageTextContent.status == "published")
    if user_id is not None:
        published_query = published_query.join(Product).where(Product.user_id == user_id)
    published_result = await db.execute(published_query)
    total_published = published_result.scalar() or 0

    # 最近 7 天新增
    week_ago = datetime.now() - timedelta(days=7)
    new_query = select(func.count(ImageTextContent.id)).where(
        ImageTextContent.status == "published",
        ImageTextContent.published_at >= week_ago,
    )
    if user_id is not None:
        new_query = new_query.join(Product).where(Product.user_id == user_id)
    new_result = await db.execute(new_query)

    return {
        "total_views": agg.total_views or 0,
        "total_interactions": agg.total_interactions or 0,
        "avg_engagement_rate": round(float(agg.avg_engagement or 0), 4),
        "hot_count": len(hot_result["hot"]),
        "total_published": total_published,
        "new_this_week": new_result.scalar() or 0,
    }
