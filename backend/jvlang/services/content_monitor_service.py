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

IMAGE_TEXT_PLATFORMS = {"doudian", "xhs", "qianniu", "pinduoduo", "shipinhao"}

PLATFORM_LABELS: dict[str, str] = {
    "doudian": "抖店", "xhs": "小红书", "qianniu": "千牛",
    "pinduoduo": "拼多多", "shipinhao": "视频号",
}

# 48h 热度阈值（按平台差异化）
HOT_THRESHOLDS: dict[str, dict] = {
    "xhs": {"views": 10000, "engagement_rate": 0.08},
    "doudian": {"views": 5000, "engagement_rate": 0.05},
    "qianniu": {"views": 5000, "engagement_rate": 0.05},
    "pinduoduo": {"views": 5000, "engagement_rate": 0.05},
    "shipinhao": {"views": 3000, "engagement_rate": 0.06},
}

# 无效阈值
INVALID_THRESHOLD = {"views": 100}


async def take_all_content_snapshots(db: AsyncSession) -> dict:
    """全平台内容热度快照（凌晨定时触发）。

    Returns:
        {"total_snapshots": N, "platforms": {"xhs": 5, ...}, "errors": [...]}
    """
    from jvlang.models import ImageTextContent
    from jvlang.agent_registry import agent_registry, AgentNotConnected

    result = await db.execute(
        select(ImageTextContent).where(ImageTextContent.status == "published")
    )
    published = result.scalars().all()

    if not published:
        logger.info("无已发布内容，跳过快照")
        return {"total_snapshots": 0, "platforms": {}, "errors": []}

    # 按平台分组
    by_platform: dict[str, list] = {}
    for c in published:
        by_platform.setdefault(c.platform, []).append(c)

    errors = []
    total = 0

    async def snapshot_platform(platform: str, contents: list) -> int:
        try:
            conn = agent_registry.get_any_for_user(None)
            content_ids = [c.platform_content_id for c in contents if c.platform_content_id]
            if not content_ids:
                return 0

            result = await agent_registry.call(
                conn.agent_id, "content_monitor",
                {"platform": platform, "content_ids": content_ids},
                timeout=120.0,
            )
            if not result.get("ok"):
                raise Exception(result.get("error", "RPC 返回失败"))

            return await _save_snapshots(db, contents, result.get("contents", []), platform)
        except AgentNotConnected:
            logger.warning(f"[{platform}] Agent 不在线，跳过内容快照")
            return 0
        except Exception as e:
            logger.error(f"[{platform}] 快照失败: {e}")
            errors.append({"platform": platform, "error": str(e)[:500]})
            return 0

    tasks = [snapshot_platform(p, cs) for p, cs in by_platform.items()]
    counts = await asyncio.wait_for(asyncio.gather(*tasks), timeout=300.0)
    total = sum(counts)

    await db.commit()
    logger.info(f"内容快照完成: {total} 条 ({len(errors)} 个平台失败)")
    return {"total_snapshots": total, "platforms": dict(zip(by_platform.keys(), counts)), "errors": errors}


async def _save_snapshots(db: AsyncSession, contents: list, scraped: list[dict], platform: str) -> int:
    """将抓取数据写入 ContentSnapshot。"""
    from jvlang.models import ContentSnapshot

    today = datetime.now().strftime("%Y-%m-%d")
    by_id = {c.platform_content_id: c for c in contents}
    count = 0

    for item in scraped:
        cid = item.get("platform_content_id", "")
        content = by_id.get(cid)
        if not content:
            continue

        views = int(item.get("views", 0))
        likes = int(item.get("likes", 0))
        comments = int(item.get("comments", 0))
        collects = int(item.get("collects", 0))
        shares = int(item.get("shares", 0))
        total_interactions = likes + comments + collects + shares
        engagement = total_interactions / max(views, 1)

        db.add(ContentSnapshot(
            content_id=content.id,
            product_id=content.product_id,
            platform=platform,
            snapshot_date=today,
            views=views,
            likes=likes,
            comments=comments,
            collects=collects,
            shares=shares,
            engagement_rate=round(engagement, 4),
        ))
        count += 1

    return count


async def check_content_thresholds(db: AsyncSession) -> dict:
    """热度阈值判定 — 48h 内发布的内容。

    Returns:
        {"hot": [...], "warning": [...], "normal": [...], "invalid": [...]}
    """
    from jvlang.models import ImageTextContent, ContentSnapshot

    cutoff = datetime.now() - timedelta(hours=48)
    result = await db.execute(
        select(ImageTextContent).where(
            ImageTextContent.status == "published",
            ImageTextContent.published_at >= cutoff,
        )
    )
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


async def get_content_stats(db: AsyncSession) -> dict:
    """聚合统计 — 概览卡片数据。"""
    from jvlang.models import ContentSnapshot, ImageTextContent

    snap_result = await db.execute(
        select(
            func.sum(ContentSnapshot.views).label("total_views"),
            func.sum(ContentSnapshot.likes + ContentSnapshot.comments + ContentSnapshot.collects + ContentSnapshot.shares).label("total_interactions"),
            func.avg(ContentSnapshot.engagement_rate).label("avg_engagement"),
        )
    )
    agg = snap_result.one()

    hot_result = await check_content_thresholds(db)
    published_result = await db.execute(
        select(func.count(ImageTextContent.id)).where(ImageTextContent.status == "published")
    )
    total_published = published_result.scalar() or 0

    # 最近 7 天新增
    week_ago = datetime.now() - timedelta(days=7)
    new_result = await db.execute(
        select(func.count(ImageTextContent.id)).where(
            ImageTextContent.status == "published",
            ImageTextContent.published_at >= week_ago,
        )
    )

    return {
        "total_views": agg.total_views or 0,
        "total_interactions": agg.total_interactions or 0,
        "avg_engagement_rate": round(float(agg.avg_engagement or 0), 4),
        "hot_count": len(hot_result["hot"]),
        "total_published": total_published,
        "new_this_week": new_result.scalar() or 0,
    }
