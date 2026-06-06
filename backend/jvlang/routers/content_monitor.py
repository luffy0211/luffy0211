"""内容监控 API — 图文热度统计 + 快照触发"""
from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from jvlang.database import get_db
from jvlang.models import User, ImageTextContent, ContentSnapshot, Product
from jvlang.routers.auth import get_current_user
from jvlang.services.capability_service import require_feature
from jvlang.services.content_monitor_service import PLATFORM_LABELS, IMAGE_TEXT_PLATFORMS

router = APIRouter(dependencies=[Depends(get_current_user)])

VALID_STATUSES = {"published", "scheduled", "failed", "dry_run", "review"}


class SnapshotRequest(BaseModel):
    browser_mode: str = "foreground"


@router.get("/stats")
async def content_stats(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    from jvlang.services.content_monitor_service import get_content_stats
    return await get_content_stats(db, user_id=user.id)


@router.get("/contents")
async def list_contents(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    platform: str = Query("", description="平台筛选"),
    status: str = Query("", description="状态筛选: published/scheduled/failed"),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
):
    if platform and platform not in IMAGE_TEXT_PLATFORMS:
        raise HTTPException(422, f"无效平台: {platform}")
    if status and status not in VALID_STATUSES:
        raise HTTPException(422, f"无效状态: {status}")

    # base WHERE clauses
    filters = [Product.user_id == user.id]
    if platform:
        filters.append(ImageTextContent.platform == platform)
    if status:
        filters.append(ImageTextContent.status == status)

    # main query with eager-loaded product
    q = select(ImageTextContent).join(Product).options(joinedload(ImageTextContent.product))
    for f in filters:
        q = q.where(f)
    q = q.order_by(ImageTextContent.created_at.desc()).offset(offset).limit(limit)

    result = await db.execute(q)
    contents = result.unique().scalars().all()

    # batch load latest snapshots
    content_ids = [c.id for c in contents]
    snapshots_map: dict[int, dict] = {}
    if content_ids:
        from sqlalchemy import and_
        from sqlalchemy.sql import text as sa_text

        # Using a subquery trick for "latest per content_id" without window functions
        # Simpler: load all snapshots for these content_ids in one query, group in Python
        snap_result = await db.execute(
            select(ContentSnapshot).where(ContentSnapshot.content_id.in_(content_ids))
            .order_by(ContentSnapshot.content_id, ContentSnapshot.snapshot_date.desc())
        )
        all_snaps = snap_result.scalars().all()
        for s in all_snaps:
            if s.content_id not in snapshots_map:
                snapshots_map[s.content_id] = {
                    "views": s.views, "likes": s.likes, "comments": s.comments,
                    "collects": s.collects, "shares": s.shares, "engagement_rate": s.engagement_rate,
                }

    items = []
    for c in contents:
        product = c.product
        snap = snapshots_map.get(c.id)
        items.append({
            "id": c.id,
            "product_id": c.product_id,
            "product_title": product.title if product else "",
            "platform": c.platform,
            "platform_label": PLATFORM_LABELS.get(c.platform, c.platform),
            "title": c.title,
            "body": c.body[:200] if c.body else "",
            "tags": c.tags,
            "status": c.status,
            "scheduled_at": c.scheduled_at.isoformat() if c.scheduled_at else None,
            "published_at": c.published_at.isoformat() if c.published_at else None,
            "platform_content_id": c.platform_content_id,
            "error_msg": c.error_msg,
            "snapshot": snap,
        })

    # count with SAME filters
    count_q = select(func.count(ImageTextContent.id)).join(Product)
    for f in filters:
        count_q = count_q.where(f)
    count_result = await db.execute(count_q)
    total = count_result.scalar() or 0

    return {"items": items, "total": total}


@router.get("/hot-contents")
async def hot_contents(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    limit: int = Query(20, le=100),
    offset: int = Query(0),
):
    from jvlang.services.content_monitor_service import check_content_thresholds
    thresholds = await check_content_thresholds(db, user_id=user.id)
    hot = thresholds.get("hot", [])
    return {"items": hot[offset:offset + limit], "total": len(hot)}


@router.post("/snapshot")
async def trigger_snapshot(
    body: SnapshotRequest = SnapshotRequest(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await require_feature(db, user, "content_monitor")
    from jvlang.services.content_monitor_service import take_all_content_snapshots
    return await take_all_content_snapshots(
        db,
        user_id=user.id,
        browser_mode="hidden" if body.browser_mode == "hidden" else "foreground",
    )


@router.get("/trends")
async def content_trends(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    days: int = Query(7, le=30),
):
    from datetime import datetime, timedelta

    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    result = await db.execute(
        select(
            ContentSnapshot.snapshot_date,
            ContentSnapshot.platform,
            func.sum(ContentSnapshot.views).label("views"),
            func.sum(ContentSnapshot.likes).label("likes"),
            func.avg(ContentSnapshot.engagement_rate).label("avg_engagement"),
        ).select_from(ContentSnapshot).join(
            Product, ContentSnapshot.product_id == Product.id,
        ).where(
            Product.user_id == user.id,
            ContentSnapshot.snapshot_date >= cutoff,
        ).group_by(
            ContentSnapshot.snapshot_date, ContentSnapshot.platform,
        ).order_by(ContentSnapshot.snapshot_date)
    )
    rows = result.all()

    trends: dict[str, dict] = {}
    for row in rows:
        date_str = row.snapshot_date
        trends.setdefault(date_str, {})
        trends[date_str][row.platform] = {
            "views": row.views,
            "likes": row.likes,
            "avg_engagement": round(float(row.avg_engagement or 0), 4),
        }

    return {"trends": trends, "days": days}
