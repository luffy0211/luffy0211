"""Platform-level business monitor API.

This module only aggregates existing listing, content, and snapshot tables. It
does not trigger any collection job; collectors can keep writing into the same
tables and the monitor will pick the data up automatically.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import (
    ContentSnapshot,
    ImageTextContent,
    Product,
    ProductListing,
    ProductListingMonitorIgnore,
    SalesSnapshot,
    ShopAccount,
    User,
    XhsNoteMetric,
)
from jvlang.routers.auth import get_current_user
from jvlang.services.capability_service import require_feature, require_platform
from jvlang.services.xhs_note_contract import content_title_match_key, metric_title_match_key, normalize_title_match_key

router = APIRouter(dependencies=[Depends(get_current_user)])

PLATFORM_LABELS = {
    "xhs": "小红书",
    "xhs_note": "小红书笔记",
    "doudian": "抖店",
    "pinduoduo": "拼多多",
    "shipinhao": "视频号",
    "qianniu": "千牛",
    "taobao": "淘宝",
    "tmall": "天猫",
    "weixin": "微信小店",
}

PLATFORM_ORDER = [
    "xhs",
    "doudian",
    "pinduoduo",
    "shipinhao",
    "qianniu",
]

PLATFORM_DEFINITIONS = [
    {
        "code": "xhs",
        "label": "小红书",
        "state": "live",
        "summary": "销量、笔记热度、内容与商品承接",
        "capabilities": ["shop_account", "listing", "sales_monitor", "content_publish", "content_monitor"],
        "primary": True,
    },
    {
        "code": "doudian",
        "label": "抖店",
        "state": "live",
        "summary": "商品销量、图文热度与商品承接",
        "capabilities": ["shop_account", "listing", "sales_monitor", "content_publish", "content_monitor"],
        "primary": False,
    },
    {
        "code": "pinduoduo",
        "label": "拼多多",
        "state": "partial",
        "summary": "商品销量、库存与上架承接",
        "capabilities": ["shop_account", "listing", "sales_monitor"],
        "primary": False,
    },
    {
        "code": "shipinhao",
        "label": "视频号",
        "state": "partial",
        "summary": "商品销量、库存与视频号小店承接",
        "capabilities": ["shop_account", "listing", "sales_monitor", "content_publish"],
        "primary": False,
    },
    {
        "code": "qianniu",
        "label": "千牛",
        "state": "partial",
        "summary": "店铺商品与订单表现",
        "capabilities": ["shop_account", "listing", "sales_monitor"],
        "primary": False,
    },
]

XHS_ALIASES = {"xhs", "xhs_note", "xiaohongshu"}
XHS_SALES_PLATFORMS = ["xhs"]
XHS_CONTENT_PLATFORMS = ["xhs", "xhs_note"]
XHS_SHOP_PLATFORMS = ["xhs", "xhs_note", "xiaohongshu"]
SALES_MONITOR_PLATFORMS = {"xhs", "doudian", "qianniu", "shipinhao", "pinduoduo"}
SALES_SNAPSHOT_TRIGGER_PLATFORMS = SALES_MONITOR_PLATFORMS
CONTENT_SNAPSHOT_TRIGGER_PLATFORMS = {"xhs", "doudian"}


class TriggerSnapshotBody(BaseModel):
    browser_mode: str = "foreground"


class IgnoreSalesBody(BaseModel):
    platform: str = "xhs"
    reason: str = "confirmed_missing"


def _canonical_platform(platform: str) -> str:
    return "xhs" if platform in XHS_ALIASES else platform


def _platform_capabilities(platform: str) -> set[str]:
    platform = _canonical_platform(platform)
    for item in PLATFORM_DEFINITIONS:
        if item["code"] == platform:
            return set(item.get("capabilities") or [])
    return set()


def _has_platform_capability(platform: str, capability: str) -> bool:
    return capability in _platform_capabilities(platform)


def _platform_codes(platform: str, kind: str) -> list[str]:
    if not platform:
        return []
    if platform in XHS_ALIASES:
        if kind == "sales":
            return XHS_SALES_PLATFORMS
        if kind == "content":
            return XHS_CONTENT_PLATFORMS
        if kind == "shop":
            return XHS_SHOP_PLATFORMS
    return [platform]


def _in_filter(column, codes: list[str]):
    return [column.in_(codes)] if codes else []


def _normalize_title(value: str | None) -> str:
    return normalize_title_match_key(value)


def _published_content_filters() -> list[Any]:
    return [
        ImageTextContent.status == "published",
        ImageTextContent.published_at.is_not(None),
    ]


def _active_listing_filter(user_id: int, platform: str):
    ignore_codes = _platform_codes(platform, "sales")
    conditions = [
        ProductListingMonitorIgnore.user_id == user_id,
        ProductListingMonitorIgnore.product_listing_id == ProductListing.id,
    ]
    if ignore_codes:
        conditions.append(ProductListingMonitorIgnore.platform.in_(ignore_codes))
    ignored_exists = select(ProductListingMonitorIgnore.id).where(*conditions).exists()
    return ~ignored_exists


def _date_range(days: int) -> tuple[list[str], str, datetime]:
    today = datetime.now().date()
    start = today - timedelta(days=max(days, 1) - 1)
    dates = [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days)]
    return dates, dates[0], datetime.combine(start, datetime.min.time())


def _iso(value: Any) -> str | None:
    if not value:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _platform_label(platform: str) -> str:
    if platform in XHS_ALIASES:
        return "小红书"
    return PLATFORM_LABELS.get(platform, platform or "未知平台")


def _content_label(platform: str) -> str:
    return "笔记" if platform in XHS_ALIASES else "图文"


def _content_match_strategy(platform: str) -> str:
    return "shop_title" if platform in XHS_ALIASES else "title"


def _freshness_state(date_str: str | None) -> str:
    if not date_str:
        return "empty"
    try:
        age_days = (datetime.now().date() - datetime.strptime(date_str[:10], "%Y-%m-%d").date()).days
    except ValueError:
        return "partial"
    if age_days <= 1:
        return "fresh"
    if age_days <= 7:
        return "partial"
    return "stale"


def _action_hint(sales_7d: int, sales_delta_7d: int, views: int, content_count: int) -> str:
    if content_count == 0:
        return "补内容"
    if views >= 1000 and sales_7d <= 0:
        return "检查挂链/承接"
    if sales_delta_7d >= 20 or sales_7d >= 100:
        return "爆品跟进"
    if views >= 500:
        return "追加笔记"
    return "观察"


def _check_status(ok: bool, warn: bool = False) -> str:
    if ok:
        return "ok"
    return "warn" if warn else "blocker"


def _check(key: str, label: str, status: str, detail: str, count: int | None = None) -> dict[str, Any]:
    return {"key": key, "label": label, "status": status, "detail": detail, "count": count}


def _sales_status(
    product_status: str | None,
    listing_count: int,
    ignored_listing_count: int,
    latest_sales_date: str | None,
    latest_platform_sales_date: str | None,
) -> tuple[str, str]:
    if ignored_listing_count > 0 and listing_count == 0:
        return "ignored", "已忽略"
    if product_status == "delisted":
        return "delisted", "已下架"
    if latest_sales_date and latest_sales_date == latest_platform_sales_date:
        return "synced", "已同步"
    if latest_sales_date:
        return "stale_snapshot", "快照过期"
    if listing_count > 0 and latest_platform_sales_date:
        return "not_in_latest_snapshot", "当前采集未出现"
    if listing_count > 0:
        return "pending_snapshot", "待同步"
    return "not_listed", "未上架"


@router.get("/platforms")
async def platform_monitor_platforms():
    """Return the platform monitor contract consumed by the frontend."""
    return {"items": PLATFORM_DEFINITIONS, "primary_platform": "xhs"}


@router.get("/overview")
async def platform_overview(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    platform: str = Query("", description="平台筛选"),
    days: int = Query(14, ge=7, le=60),
):
    dates, cutoff, cutoff_dt = _date_range(days)
    platform = _canonical_platform(platform)
    platform_filter = _in_filter(SalesSnapshot.platform, _platform_codes(platform, "sales"))
    content_platform_filter = _in_filter(ContentSnapshot.platform, _platform_codes(platform, "content"))
    image_text_platform_filter = _in_filter(ImageTextContent.platform, _platform_codes(platform, "content"))
    listing_platform_filter = _in_filter(ShopAccount.platform_code, _platform_codes(platform, "shop"))

    sales_rows = (
        await db.execute(
            select(
                SalesSnapshot.snapshot_date,
                SalesSnapshot.platform,
                func.sum(SalesSnapshot.sales_7d).label("sales_7d"),
                func.sum(SalesSnapshot.sales_30d).label("sales_30d"),
                func.sum(SalesSnapshot.stock).label("stock"),
                func.count(distinct(SalesSnapshot.product_id)).label("product_count"),
                func.max(SalesSnapshot.created_at).label("updated_at"),
            )
            .select_from(SalesSnapshot)
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.snapshot_date >= cutoff, *platform_filter)
            .group_by(SalesSnapshot.snapshot_date, SalesSnapshot.platform)
            .order_by(SalesSnapshot.snapshot_date)
        )
    ).all()

    content_rows = (
        await db.execute(
            select(
                ContentSnapshot.snapshot_date,
                ContentSnapshot.platform,
                func.sum(ContentSnapshot.views).label("views"),
                func.sum(ContentSnapshot.likes).label("likes"),
                func.sum(ContentSnapshot.comments).label("comments"),
                func.sum(ContentSnapshot.collects).label("collects"),
                func.sum(ContentSnapshot.shares).label("shares"),
                func.avg(ContentSnapshot.engagement_rate).label("engagement_rate"),
                func.max(ContentSnapshot.created_at).label("updated_at"),
            )
            .select_from(ContentSnapshot)
            .join(Product, ContentSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, ContentSnapshot.snapshot_date >= cutoff, *content_platform_filter)
            .group_by(ContentSnapshot.snapshot_date, ContentSnapshot.platform)
            .order_by(ContentSnapshot.snapshot_date)
        )
    ).all()

    published_rows = (
        await db.execute(
            select(
                func.date(ImageTextContent.published_at).label("published_date"),
                ImageTextContent.platform,
                func.count(ImageTextContent.id).label("published_count"),
                func.max(ImageTextContent.published_at).label("updated_at"),
            )
            .select_from(ImageTextContent)
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.published_at.is_not(None),
                ImageTextContent.published_at >= cutoff_dt,
                *_published_content_filters(),
                *image_text_platform_filter,
            )
            .group_by(func.date(ImageTextContent.published_at), ImageTextContent.platform)
            .order_by(func.date(ImageTextContent.published_at))
        )
    ).all()

    listing_rows = (
        await db.execute(
            select(
                ShopAccount.platform_code,
                func.count(ProductListing.id).label("listing_count"),
                func.max(ProductListing.listed_at).label("updated_at"),
            )
            .select_from(ProductListing)
            .join(Product, ProductListing.product_id == Product.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(Product.user_id == user.id, ShopAccount.user_id == user.id, *listing_platform_filter)
            .where(_active_listing_filter(user.id, platform))
            .group_by(ShopAccount.platform_code)
        )
    ).all()

    day_map = {
        date: {
            "date": date,
            "sales_7d": 0,
            "sales_30d": 0,
            "stock": 0,
            "views": 0,
            "interactions": 0,
            "published_count": 0,
        }
        for date in dates
    }
    platform_data: dict[str, dict[str, Any]] = {}

    def ensure_platform(code: str) -> dict[str, Any]:
        code = _canonical_platform(code)
        if code not in platform_data:
            platform_data[code] = {
                "platform": code,
                "platform_label": _platform_label(code),
                "sales_points": [],
                "content_points": [],
                "listing_count": 0,
                "published_count": 0,
                "latest_sales_date": None,
                "latest_content_date": None,
                "latest_activity_at": None,
            }
        return platform_data[code]

    for row in sales_rows:
        code = _canonical_platform(row.platform or "")
        item = ensure_platform(code)
        point = {
            "date": row.snapshot_date,
            "sales_7d": int(row.sales_7d or 0),
            "sales_30d": int(row.sales_30d or 0),
            "stock": int(row.stock or 0),
            "product_count": int(row.product_count or 0),
            "updated_at": _iso(row.updated_at),
        }
        item["sales_points"].append(point)
        item["latest_sales_date"] = row.snapshot_date
        item["latest_activity_at"] = max(filter(None, [item["latest_activity_at"], _iso(row.updated_at)]), default=None)
        if row.snapshot_date in day_map:
            day_map[row.snapshot_date]["sales_7d"] += point["sales_7d"]
            day_map[row.snapshot_date]["sales_30d"] += point["sales_30d"]
            day_map[row.snapshot_date]["stock"] += point["stock"]

    for row in content_rows:
        code = _canonical_platform(row.platform or "")
        item = ensure_platform(code)
        interactions = int((row.likes or 0) + (row.comments or 0) + (row.collects or 0) + (row.shares or 0))
        point = {
            "date": row.snapshot_date,
            "views": int(row.views or 0),
            "likes": int(row.likes or 0),
            "comments": int(row.comments or 0),
            "collects": int(row.collects or 0),
            "shares": int(row.shares or 0),
            "interactions": interactions,
            "engagement_rate": round(float(row.engagement_rate or 0), 4),
            "updated_at": _iso(row.updated_at),
        }
        item["content_points"].append(point)
        item["latest_content_date"] = row.snapshot_date
        item["latest_activity_at"] = max(filter(None, [item["latest_activity_at"], _iso(row.updated_at)]), default=None)
        if row.snapshot_date in day_map:
            day_map[row.snapshot_date]["views"] += point["views"]
            day_map[row.snapshot_date]["interactions"] += interactions

    for row in published_rows:
        if not row.published_date:
            continue
        code = _canonical_platform(row.platform or "")
        item = ensure_platform(code)
        count = int(row.published_count or 0)
        item["published_count"] += count
        item["latest_activity_at"] = max(filter(None, [item["latest_activity_at"], _iso(row.updated_at)]), default=None)
        if row.published_date in day_map:
            day_map[row.published_date]["published_count"] += count

    for row in listing_rows:
        code = _canonical_platform(row.platform_code or "")
        item = ensure_platform(code)
        item["listing_count"] = int(row.listing_count or 0)
        item["latest_activity_at"] = max(filter(None, [item["latest_activity_at"], _iso(row.updated_at)]), default=None)

    codes = [platform] if platform else PLATFORM_ORDER
    for code in codes:
        ensure_platform(code)

    platforms = []
    for code, item in platform_data.items():
        sales_points = sorted(item["sales_points"], key=lambda x: x["date"])
        content_points = sorted(item["content_points"], key=lambda x: x["date"])
        latest_sales = sales_points[-1] if sales_points else {}
        first_sales = sales_points[0] if sales_points else {}
        latest_content = content_points[-1] if content_points else {}
        latest_date = item["latest_sales_date"] or item["latest_content_date"]
        platforms.append(
            {
                "platform": code,
                "platform_label": item["platform_label"],
                "freshness_state": _freshness_state(latest_date),
                "latest_snapshot_date": latest_date,
                "latest_activity_at": item["latest_activity_at"],
                "listing_count": item["listing_count"],
                "published_count": item["published_count"],
                "sales_7d": int(latest_sales.get("sales_7d") or 0),
                "sales_30d": int(latest_sales.get("sales_30d") or 0),
                "sales_delta_7d": int(latest_sales.get("sales_7d") or 0) - int(first_sales.get("sales_7d") or 0),
                "stock": int(latest_sales.get("stock") or 0),
                "views": int(latest_content.get("views") or 0),
                "interactions": int(latest_content.get("interactions") or 0),
                "engagement_rate": float(latest_content.get("engagement_rate") or 0),
            }
        )

    order_index = {code: i for i, code in enumerate(PLATFORM_ORDER)}
    platforms.sort(key=lambda x: (order_index.get(x["platform"], 999), x["platform"]))

    totals = {
        "sales_7d": sum(p["sales_7d"] for p in platforms),
        "sales_30d": sum(p["sales_30d"] for p in platforms),
        "sales_delta_7d": sum(p["sales_delta_7d"] for p in platforms),
        "views": sum(p["views"] for p in platforms),
        "interactions": sum(p["interactions"] for p in platforms),
        "published_count": sum(p["published_count"] for p in platforms),
        "listing_count": sum(p["listing_count"] for p in platforms),
        "stale_platforms": sum(1 for p in platforms if p["freshness_state"] in {"stale", "empty"}),
    }

    return {
        "days": days,
        "platform": platform,
        "dates": dates,
        "totals": totals,
        "daily": list(day_map.values()),
        "platforms": platforms,
    }


@router.get("/products")
async def platform_products(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    platform: str = Query("", description="平台筛选"),
    days: int = Query(14, ge=7, le=60),
    limit: int = Query(50, ge=1, le=200),
    include_ignored: bool = Query(False, description="是否包含已确认下架/忽略的上架记录"),
):
    _, cutoff, cutoff_dt = _date_range(days)
    platform = _canonical_platform(platform)
    sales_filter = _in_filter(SalesSnapshot.platform, _platform_codes(platform, "sales"))
    content_filter = _in_filter(ImageTextContent.platform, _platform_codes(platform, "content"))
    snapshot_filter = _in_filter(ContentSnapshot.platform, _platform_codes(platform, "content"))
    listing_filter = _in_filter(ShopAccount.platform_code, _platform_codes(platform, "shop"))

    sales_rows = (
        await db.execute(
            select(SalesSnapshot)
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.snapshot_date >= cutoff, *sales_filter)
            .order_by(SalesSnapshot.product_id, SalesSnapshot.platform, SalesSnapshot.snapshot_date)
        )
    ).scalars().all()

    content_count_rows = (
        await db.execute(
            select(
                ImageTextContent.product_id,
                ImageTextContent.platform,
                func.count(ImageTextContent.id).label("content_count"),
                func.max(ImageTextContent.published_at).label("latest_published_at"),
            )
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.published_at >= cutoff_dt,
                *_published_content_filters(),
                *content_filter,
            )
            .group_by(ImageTextContent.product_id, ImageTextContent.platform)
        )
    ).all()

    snapshot_rows = (
        await db.execute(
            select(ContentSnapshot)
            .join(Product, ContentSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, ContentSnapshot.snapshot_date >= cutoff, *snapshot_filter)
            .order_by(ContentSnapshot.product_id, ContentSnapshot.platform, ContentSnapshot.snapshot_date)
        )
    ).scalars().all()

    listing_records = (
        await db.execute(
            select(
                ProductListing.id,
                ProductListing.product_id,
                ProductListing.shop_account_id,
                ShopAccount.platform_code,
            )
            .join(Product, ProductListing.product_id == Product.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(Product.user_id == user.id, ShopAccount.user_id == user.id, *listing_filter)
        )
    ).all()

    listing_ids = [row.id for row in listing_records]
    ignored_listing_ids: set[int] = set()
    if listing_ids:
        ignored_rows = (
            await db.execute(
                select(ProductListingMonitorIgnore.product_listing_id).where(
                    ProductListingMonitorIgnore.user_id == user.id,
                    ProductListingMonitorIgnore.product_listing_id.in_(listing_ids),
                    ProductListingMonitorIgnore.platform.in_(_platform_codes(platform, "sales") or _platform_codes(platform, "shop")),
                )
            )
        ).scalars().all()
        ignored_listing_ids = set(ignored_rows)

    product_ids = {row.product_id for row in sales_rows}
    product_ids.update(row.product_id for row in content_count_rows)
    product_ids.update(row.product_id for row in snapshot_rows)
    for row in listing_records:
        if row.id not in ignored_listing_ids or include_ignored:
            product_ids.add(row.product_id)
    if not product_ids:
        return {"items": [], "total": 0, "days": days, "platform": platform}

    products = (
        await db.execute(select(Product).where(Product.user_id == user.id, Product.id.in_(product_ids)))
    ).scalars().all()
    product_map = {p.id: p for p in products}

    latest_sales_by_key: dict[tuple[int, str], SalesSnapshot] = {}
    first_sales_by_key: dict[tuple[int, str], SalesSnapshot] = {}
    for row in sales_rows:
        key = (row.product_listing_id or -row.product_id, row.platform)
        first_sales_by_key.setdefault(key, row)
        latest_sales_by_key[key] = row

    latest_content_by_id: dict[int, ContentSnapshot] = {}
    for row in snapshot_rows:
        latest_content_by_id[row.content_id] = row

    latest_platform_sales_date = max((row.snapshot_date for row in sales_rows), default=None)

    content_count_map: dict[int, int] = defaultdict(int)
    latest_published_map: dict[int, str | None] = defaultdict(lambda: None)
    for row in content_count_rows:
        content_count_map[row.product_id] += int(row.content_count or 0)
        latest = _iso(row.latest_published_at)
        if latest and (latest_published_map[row.product_id] is None or latest > latest_published_map[row.product_id]):
            latest_published_map[row.product_id] = latest

    listing_count_map: dict[int, int] = defaultdict(int)
    ignored_listing_count_map: dict[int, int] = defaultdict(int)
    for row in listing_records:
        if row.id in ignored_listing_ids:
            ignored_listing_count_map[row.product_id] += 1
        else:
            listing_count_map[row.product_id] += 1

    items = []
    for product_id, product in product_map.items():
        sales_7d = sales_30d = stock = sales_delta_7d = 0
        latest_sales_date = None
        for key, latest in latest_sales_by_key.items():
            if latest.product_id != product_id:
                continue
            first = first_sales_by_key.get(key)
            sales_7d += int(latest.sales_7d or 0)
            sales_30d += int(latest.sales_30d or 0)
            stock += int(latest.stock or 0)
            sales_delta_7d += int(latest.sales_7d or 0) - int(first.sales_7d if first else 0)
            if not latest_sales_date or latest.snapshot_date > latest_sales_date:
                latest_sales_date = latest.snapshot_date

        views = interactions = 0
        latest_content_date = None
        for latest in latest_content_by_id.values():
            if latest.product_id != product_id:
                continue
            views += int(latest.views or 0)
            interactions += int((latest.likes or 0) + (latest.comments or 0) + (latest.collects or 0) + (latest.shares or 0))
            if not latest_content_date or latest.snapshot_date > latest_content_date:
                latest_content_date = latest.snapshot_date

        content_count = content_count_map[product_id]
        listing_count = listing_count_map[product_id]
        ignored_listing_count = ignored_listing_count_map[product_id]
        if ignored_listing_count > 0 and listing_count == 0 and not include_ignored:
            continue
        sales_status, sales_status_label = _sales_status(
            product.status,
            listing_count,
            ignored_listing_count,
            latest_sales_date,
            latest_platform_sales_date,
        )
        items.append(
            {
                "product_id": product_id,
                "title": product.sale_title or product.title,
                "price": product.sale_price or product.price,
                "source": product.source,
                "status": product.status,
                "listing_count": listing_count,
                "ignored_listing_count": ignored_listing_count,
                "content_count": content_count,
                "latest_published_at": latest_published_map[product_id],
                "latest_sales_date": latest_sales_date,
                "latest_content_date": latest_content_date,
                "sales_status": sales_status,
                "sales_status_label": sales_status_label,
                "sales_7d": sales_7d,
                "sales_30d": sales_30d,
                "sales_delta_7d": sales_delta_7d,
                "stock": stock,
                "views": views,
                "interactions": interactions,
                "action_hint": _action_hint(sales_7d, sales_delta_7d, views, content_count),
            }
        )

    items.sort(key=lambda x: (x["sales_delta_7d"], x["sales_7d"], x["views"], x["content_count"]), reverse=True)
    return {"items": items[:limit], "total": len(items), "days": days, "platform": platform, "include_ignored": include_ignored}


async def _listing_ids_for_product_platform(
    db: AsyncSession,
    user_id: int,
    product_id: int,
    platform: str,
) -> list[ProductListing]:
    codes = _platform_codes(_canonical_platform(platform), "shop")
    rows = (
        await db.execute(
            select(ProductListing)
            .join(Product, ProductListing.product_id == Product.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(
                Product.user_id == user_id,
                Product.id == product_id,
                ShopAccount.user_id == user_id,
                ShopAccount.platform_code.in_(codes),
            )
        )
    ).scalars().all()
    return rows


@router.post("/products/{product_id}/sales-ignore")
async def ignore_product_sales_listing(
    product_id: int,
    body: IgnoreSalesBody = IgnoreSalesBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    platform = _canonical_platform(body.platform)
    await require_feature(db, user, "platform_monitor")
    await require_platform(db, user, platform, "sales_monitor")
    listings = await _listing_ids_for_product_platform(db, user.id, product_id, platform)
    if not listings:
        raise HTTPException(status_code=404, detail="没有找到这个平台的上架记录")

    existing = (
        await db.execute(
            select(ProductListingMonitorIgnore.product_listing_id).where(
                ProductListingMonitorIgnore.user_id == user.id,
                ProductListingMonitorIgnore.product_listing_id.in_([listing.id for listing in listings]),
                ProductListingMonitorIgnore.platform == platform,
            )
        )
    ).scalars().all()
    existing_ids = set(existing)
    created = 0
    for listing in listings:
        if listing.id in existing_ids:
            continue
        db.add(
            ProductListingMonitorIgnore(
                user_id=user.id,
                product_id=listing.product_id,
                product_listing_id=listing.id,
                shop_account_id=listing.shop_account_id,
                platform=platform,
                reason=body.reason or "confirmed_missing",
            )
        )
        created += 1
    if created:
        await db.commit()
    return {"ok": True, "product_id": product_id, "platform": platform, "ignored_count": created}


@router.delete("/products/{product_id}/sales-ignore")
async def restore_product_sales_listing(
    product_id: int,
    platform: str = Query("xhs"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    platform = _canonical_platform(platform)
    await require_feature(db, user, "platform_monitor")
    await require_platform(db, user, platform, "sales_monitor")
    listings = await _listing_ids_for_product_platform(db, user.id, product_id, platform)
    if not listings:
        raise HTTPException(status_code=404, detail="没有找到这个平台的上架记录")

    listing_ids = [listing.id for listing in listings]
    result = await db.execute(
        delete(ProductListingMonitorIgnore).where(
            ProductListingMonitorIgnore.user_id == user.id,
            ProductListingMonitorIgnore.product_listing_id.in_(listing_ids),
            ProductListingMonitorIgnore.platform == platform,
        )
    )
    await db.commit()
    return {
        "ok": True,
        "product_id": product_id,
        "platform": platform,
        "restored_count": int(result.rowcount or 0),
    }


@router.get("/contents")
async def platform_contents(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    platform: str = Query("", description="平台筛选"),
    days: int = Query(14, ge=7, le=60),
    limit: int = Query(50, ge=1, le=200),
):
    _, _, cutoff_dt = _date_range(days)
    platform = _canonical_platform(platform)
    filters = _in_filter(ImageTextContent.platform, _platform_codes(platform, "content"))

    contents = (
        await db.execute(
            select(ImageTextContent, Product)
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(Product.user_id == user.id, ImageTextContent.published_at >= cutoff_dt, *filters)
            .where(*_published_content_filters())
            .order_by(ImageTextContent.published_at.desc(), ImageTextContent.created_at.desc())
            .limit(limit)
        )
    ).all()

    content_ids = [content.id for content, _ in contents]
    latest_snapshots: dict[int, ContentSnapshot] = {}
    if content_ids:
        rows = (
            await db.execute(
                select(ContentSnapshot)
                .where(ContentSnapshot.content_id.in_(content_ids))
                .order_by(ContentSnapshot.content_id, ContentSnapshot.snapshot_date)
            )
        ).scalars().all()
        for row in rows:
            latest_snapshots[row.content_id] = row

    items = []
    for content, product in contents:
        snap = latest_snapshots.get(content.id)
        interactions = 0
        if snap:
            interactions = int((snap.likes or 0) + (snap.comments or 0) + (snap.collects or 0) + (snap.shares or 0))
        items.append(
            {
                "id": content.id,
                "product_id": content.product_id,
                "product_title": product.sale_title or product.title,
                "platform": content.platform,
                "platform_label": _platform_label(content.platform),
                "title": content.title,
                "status": content.status,
                "published_at": _iso(content.published_at),
                "created_at": _iso(content.created_at),
                "platform_content_id": content.platform_content_id,
                "views": int(snap.views or 0) if snap else 0,
                "likes": int(snap.likes or 0) if snap else 0,
                "comments": int(snap.comments or 0) if snap else 0,
                "collects": int(snap.collects or 0) if snap else 0,
                "shares": int(snap.shares or 0) if snap else 0,
                "interactions": interactions,
                "engagement_rate": round(float(snap.engagement_rate or 0), 4) if snap else 0,
                "snapshot_date": snap.snapshot_date if snap else None,
            }
        )

    return {"items": items, "total": len(items), "days": days, "platform": platform}


@router.get("/debug/xhs")
async def xhs_monitor_debug(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    today = datetime.now().strftime("%Y-%m-%d")

    sales_total = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(XHS_SALES_PLATFORMS))
        )
    ).scalar() or 0
    latest_sales = (
        await db.execute(
            select(func.max(SalesSnapshot.snapshot_date))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(XHS_SALES_PLATFORMS))
        )
    ).scalar()
    today_sales = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                SalesSnapshot.platform.in_(XHS_SALES_PLATFORMS),
                SalesSnapshot.snapshot_date == today,
            )
        )
    ).scalar() or 0

    listings = (
        await db.execute(
            select(func.count(ProductListing.id))
            .join(Product, ProductListing.product_id == Product.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(
                Product.user_id == user.id,
                ShopAccount.user_id == user.id,
                ShopAccount.platform_code.in_(XHS_SHOP_PLATFORMS),
            )
        )
    ).scalar() or 0
    ignored_listings = (
        await db.execute(
            select(func.count(ProductListingMonitorIgnore.id))
            .join(Product, ProductListingMonitorIgnore.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ProductListingMonitorIgnore.user_id == user.id,
                ProductListingMonitorIgnore.platform.in_(XHS_SALES_PLATFORMS),
            )
        )
    ).scalar() or 0

    content_total = (
        await db.execute(
            select(func.count(ImageTextContent.id))
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(Product.user_id == user.id, ImageTextContent.platform.in_(XHS_CONTENT_PLATFORMS), *_published_content_filters())
        )
    ).scalar() or 0
    content_with_remote_id = (
        await db.execute(
            select(func.count(ImageTextContent.id))
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.platform.in_(XHS_CONTENT_PLATFORMS),
                ImageTextContent.platform_content_id != "",
                *_published_content_filters(),
            )
        )
    ).scalar() or 0
    content_with_match_key = (
        await db.execute(
            select(func.count(ImageTextContent.id))
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.platform.in_(XHS_CONTENT_PLATFORMS),
                or_(ImageTextContent.title_match_key != "", ImageTextContent.title != ""),
                *_published_content_filters(),
            )
        )
    ).scalar() or 0
    content_snapshots = (
        await db.execute(
            select(func.count(ContentSnapshot.id))
            .join(Product, ContentSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, ContentSnapshot.platform.in_(XHS_CONTENT_PLATFORMS))
        )
    ).scalar() or 0
    latest_content_snapshot = (
        await db.execute(
            select(func.max(ContentSnapshot.snapshot_date))
            .join(Product, ContentSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, ContentSnapshot.platform.in_(XHS_CONTENT_PLATFORMS))
        )
    ).scalar()

    active_listings = max(0, int(listings) - int(ignored_listings))

    return {
        "platform": "xhs",
        "sales": {
            "rpc_method": "xhs_monitor",
            "listings": active_listings,
            "total_listings": listings,
            "ignored_listings": ignored_listings,
            "snapshots": sales_total,
            "today_snapshots": today_sales,
            "latest_snapshot_date": latest_sales,
            "ready": active_listings > 0 and bool(latest_sales),
        },
        "notes": {
            "rpc_method": "content_monitor",
            "contents": content_total,
            "contents_with_remote_id": content_with_remote_id,
            "contents_with_match_key": content_with_match_key,
            "match_strategy": "shop_title",
            "snapshots": content_snapshots,
            "latest_snapshot_date": latest_content_snapshot,
            "ready": content_with_match_key > 0 and bool(latest_content_snapshot),
        },
    }


@router.get("/debug/{platform}")
async def platform_monitor_debug(
    platform: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    platform = _canonical_platform((platform or "").strip())
    if platform not in SALES_MONITOR_PLATFORMS:
        raise HTTPException(status_code=400, detail=f"Unsupported monitor platform: {platform}")

    today = datetime.now().strftime("%Y-%m-%d")
    sales_codes = _platform_codes(platform, "sales")
    content_codes = _platform_codes(platform, "content")
    shop_codes = _platform_codes(platform, "shop")

    sales_total = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(sales_codes))
        )
    ).scalar() or 0
    latest_sales = (
        await db.execute(
            select(func.max(SalesSnapshot.snapshot_date))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(sales_codes))
        )
    ).scalar()
    today_sales = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                SalesSnapshot.platform.in_(sales_codes),
                SalesSnapshot.snapshot_date == today,
            )
        )
    ).scalar() or 0

    listings = (
        await db.execute(
            select(func.count(ProductListing.id))
            .join(Product, ProductListing.product_id == Product.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(
                Product.user_id == user.id,
                ShopAccount.user_id == user.id,
                ShopAccount.platform_code.in_(shop_codes),
            )
        )
    ).scalar() or 0
    ignored_listings = (
        await db.execute(
            select(func.count(ProductListingMonitorIgnore.id))
            .join(Product, ProductListingMonitorIgnore.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ProductListingMonitorIgnore.user_id == user.id,
                ProductListingMonitorIgnore.platform.in_(sales_codes),
            )
        )
    ).scalar() or 0

    content_total = (
        await db.execute(
            select(func.count(ImageTextContent.id))
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(Product.user_id == user.id, ImageTextContent.platform.in_(content_codes), *_published_content_filters())
        )
    ).scalar() or 0
    content_with_remote_id = (
        await db.execute(
            select(func.count(ImageTextContent.id))
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.platform.in_(content_codes),
                ImageTextContent.platform_content_id != "",
                *_published_content_filters(),
            )
        )
    ).scalar() or 0
    content_with_match_key = (
        await db.execute(
            select(func.count(ImageTextContent.id))
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.platform.in_(content_codes),
                or_(ImageTextContent.title_match_key != "", ImageTextContent.title != ""),
                *_published_content_filters(),
            )
        )
    ).scalar() or 0
    content_snapshots = (
        await db.execute(
            select(func.count(ContentSnapshot.id))
            .join(Product, ContentSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, ContentSnapshot.platform.in_(content_codes))
        )
    ).scalar() or 0
    latest_content_snapshot = (
        await db.execute(
            select(func.max(ContentSnapshot.snapshot_date))
            .join(Product, ContentSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, ContentSnapshot.platform.in_(content_codes))
        )
    ).scalar()

    active_listings = max(0, int(listings) - int(ignored_listings))
    return {
        "platform": platform,
        "sales": {
            "rpc_method": f"{platform}_monitor",
            "listings": active_listings,
            "total_listings": listings,
            "ignored_listings": ignored_listings,
            "snapshots": sales_total,
            "today_snapshots": today_sales,
            "latest_snapshot_date": latest_sales,
            "ready": active_listings > 0 and bool(latest_sales),
        },
        "notes": {
            "rpc_method": "content_monitor",
            "contents": content_total,
            "contents_with_remote_id": content_with_remote_id,
            "contents_with_match_key": content_with_match_key,
            "match_strategy": _content_match_strategy(platform),
            "snapshots": content_snapshots,
            "latest_snapshot_date": latest_content_snapshot,
            "ready": content_with_match_key > 0 and bool(latest_content_snapshot),
        },
    }


@router.get("/debug/xhs/reconcile")
async def xhs_monitor_reconcile(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    today = datetime.now().strftime("%Y-%m-%d")

    account_count = (
        await db.execute(
            select(func.count(ShopAccount.id)).where(
                ShopAccount.user_id == user.id,
                ShopAccount.platform_code.in_(XHS_SHOP_PLATFORMS),
                ShopAccount.status == "active",
            )
        )
    ).scalar() or 0

    listing_rows = (
        await db.execute(
            select(ProductListing.id, ProductListing.product_id, ProductListing.shop_account_id)
            .join(Product, ProductListing.product_id == Product.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(
                Product.user_id == user.id,
                ShopAccount.user_id == user.id,
                ShopAccount.platform_code.in_(XHS_SHOP_PLATFORMS),
            )
        )
    ).all()
    listing_ids = [row.id for row in listing_rows]
    ignored_listing_ids: set[int] = set()
    if listing_ids:
        ignored_listing_ids = set(
            (
                await db.execute(
                    select(ProductListingMonitorIgnore.product_listing_id).where(
                        ProductListingMonitorIgnore.user_id == user.id,
                        ProductListingMonitorIgnore.product_listing_id.in_(listing_ids),
                        ProductListingMonitorIgnore.platform.in_(XHS_SALES_PLATFORMS),
                    )
                )
            ).scalars().all()
        )

    active_listing_rows = [row for row in listing_rows if row.id not in ignored_listing_ids]
    active_listing_ids = {row.id for row in active_listing_rows}
    active_product_ids = {row.product_id for row in active_listing_rows}

    latest_sales_date = (
        await db.execute(
            select(func.max(SalesSnapshot.snapshot_date))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(XHS_SALES_PLATFORMS))
        )
    ).scalar()
    sales_snapshot_count = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(XHS_SALES_PLATFORMS))
        )
    ).scalar() or 0
    today_sales_snapshot_count = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                SalesSnapshot.platform.in_(XHS_SALES_PLATFORMS),
                SalesSnapshot.snapshot_date == today,
            )
        )
    ).scalar() or 0
    latest_sales_product_ids: set[int] = set()
    if latest_sales_date:
        latest_sales_product_ids = set(
            (
                await db.execute(
                    select(SalesSnapshot.product_id)
                    .join(Product, SalesSnapshot.product_id == Product.id)
                    .where(
                        Product.user_id == user.id,
                        SalesSnapshot.platform.in_(XHS_SALES_PLATFORMS),
                        SalesSnapshot.snapshot_date == latest_sales_date,
                    )
                )
            ).scalars().all()
        )

    content_rows = (
        await db.execute(
            select(ImageTextContent)
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.platform.in_(XHS_CONTENT_PLATFORMS),
                *_published_content_filters(),
            )
        )
    ).scalars().all()
    content_ids = [row.id for row in content_rows]
    content_with_title = [row for row in content_rows if content_title_match_key(row)]
    content_titles = {content_title_match_key(row) for row in content_with_title}
    content_without_listing = [
        row
        for row in content_rows
        if (
            row.product_listing_id is not None
            and row.product_listing_id not in active_listing_ids
        )
        or (
            row.product_listing_id is None
            and row.product_id not in active_product_ids
        )
    ]

    latest_content_snapshot = None
    content_snapshot_count = 0
    content_ids_with_snapshot: set[int] = set()
    if content_ids:
        content_snapshot_count = (
            await db.execute(select(func.count(ContentSnapshot.id)).where(ContentSnapshot.content_id.in_(content_ids)))
        ).scalar() or 0
        latest_content_snapshot = (
            await db.execute(select(func.max(ContentSnapshot.snapshot_date)).where(ContentSnapshot.content_id.in_(content_ids)))
        ).scalar()
        content_ids_with_snapshot = set(
            (
                await db.execute(select(ContentSnapshot.content_id).where(ContentSnapshot.content_id.in_(content_ids)))
            ).scalars().all()
        )

    metric_rows = (
        await db.execute(
            select(XhsNoteMetric)
            .where(or_(XhsNoteMetric.user_id == user.id, XhsNoteMetric.user_id.is_(None)))
            .order_by(XhsNoteMetric.scraped_at.desc(), XhsNoteMetric.id.desc())
            .limit(500)
        )
    ).scalars().all()
    candidate_metric_rows = [row for row in metric_rows if metric_title_match_key(row) in content_titles] if content_titles else []
    matched_metric_count = len({metric_title_match_key(row) for row in candidate_metric_rows})

    active_without_latest_snapshot = active_product_ids - latest_sales_product_ids if latest_sales_date else active_product_ids
    latest_snapshot_without_active_listing = latest_sales_product_ids - active_product_ids
    published_without_snapshot = [row for row in content_rows if row.id not in content_ids_with_snapshot]
    contents_without_title_count = len(content_rows) - len(content_with_title)

    checks = [
        _check(
            "shop_accounts",
            "店铺账号",
            _check_status(account_count > 0),
            f"可用小红书店铺账号 {int(account_count)} 个",
            int(account_count),
        ),
        _check(
            "active_listings",
            "有效上架",
            _check_status(len(active_listing_rows) > 0),
            f"有效上架 {len(active_listing_rows)} 个，忽略 {len(ignored_listing_ids)} 个",
            len(active_listing_rows),
        ),
        _check(
            "sales_snapshot",
            "销量快照",
            _check_status(bool(latest_sales_date), warn=len(active_listing_rows) > 0),
            f"最新销量快照 {latest_sales_date or '无'}，今日 {int(today_sales_snapshot_count)} 条",
            int(sales_snapshot_count),
        ),
        _check(
            "sales_match",
            "销量匹配",
            _check_status(len(active_without_latest_snapshot) == 0, warn=bool(latest_sales_date)),
            f"最新快照未覆盖有效上架 {len(active_without_latest_snapshot)} 个，快照中无有效上架 {len(latest_snapshot_without_active_listing)} 个",
            len(active_without_latest_snapshot),
        ),
        _check(
            "published_contents",
            "发布笔记",
            _check_status(len(content_rows) > 0, warn=len(active_listing_rows) > 0),
            f"已发布笔记 {len(content_rows)} 篇",
            len(content_rows),
        ),
        _check(
            "content_titles",
            "标题匹配键",
            _check_status(contents_without_title_count == 0, warn=len(content_rows) > 0),
            f"缺少标题的已发布笔记 {contents_without_title_count} 篇",
            contents_without_title_count,
        ),
        _check(
            "content_listing_link",
            "笔记承接商品",
            _check_status(len(content_without_listing) == 0, warn=len(content_rows) > 0),
            f"没有有效上架承接的已发布笔记 {len(content_without_listing)} 篇",
            len(content_without_listing),
        ),
        _check(
            "content_snapshot",
            "笔记热度快照",
            _check_status(len(published_without_snapshot) == 0, warn=len(content_rows) > 0),
            f"最新热度快照 {latest_content_snapshot or '无'}，未落快照笔记 {len(published_without_snapshot)} 篇",
            int(content_snapshot_count),
        ),
        _check(
            "metric_title_match",
            "采集标题匹配",
            _check_status(matched_metric_count >= len(content_with_title), warn=bool(metric_rows and content_with_title)),
            f"最近原始热度 {len(metric_rows)} 条，匹配发布标题 {matched_metric_count} 条",
            matched_metric_count,
        ),
    ]
    summary = {
        "ok": sum(1 for item in checks if item["status"] == "ok"),
        "warn": sum(1 for item in checks if item["status"] == "warn"),
        "blocker": sum(1 for item in checks if item["status"] == "blocker"),
    }

    return {
        "platform": "xhs",
        "generated_at": datetime.now().isoformat(),
        "summary": summary,
        "checks": checks,
        "sales": {
            "shop_accounts": int(account_count),
            "total_listings": len(listing_rows),
            "ignored_listings": len(ignored_listing_ids),
            "active_listings": len(active_listing_rows),
            "active_products": len(active_product_ids),
            "snapshots": int(sales_snapshot_count),
            "today_snapshots": int(today_sales_snapshot_count),
            "latest_snapshot_date": latest_sales_date,
            "active_without_latest_snapshot": len(active_without_latest_snapshot),
            "latest_snapshot_without_active_listing": len(latest_snapshot_without_active_listing),
        },
        "notes": {
            "published_contents": len(content_rows),
            "contents_with_title": len(content_with_title),
            "contents_without_title": contents_without_title_count,
            "contents_without_active_listing": len(content_without_listing),
            "snapshots": int(content_snapshot_count),
            "latest_snapshot_date": latest_content_snapshot,
            "published_without_snapshot": len(published_without_snapshot),
            "raw_metrics": len(metric_rows),
            "candidate_metrics": len(candidate_metric_rows),
            "matched_metrics": matched_metric_count,
            "match_strategy": "shop_title",
        },
    }


@router.get("/debug/{platform}/reconcile")
async def platform_monitor_reconcile(
    platform: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    platform = _canonical_platform((platform or "").strip())
    if platform == "xhs":
        return await xhs_monitor_reconcile(db=db, user=user)
    if platform not in SALES_MONITOR_PLATFORMS:
        raise HTTPException(status_code=400, detail=f"Unsupported monitor platform: {platform}")

    today = datetime.now().strftime("%Y-%m-%d")
    platform_label = _platform_label(platform)
    content_label = _content_label(platform)
    sales_codes = _platform_codes(platform, "sales")
    content_codes = _platform_codes(platform, "content")
    shop_codes = _platform_codes(platform, "shop")

    account_count = (
        await db.execute(
            select(func.count(ShopAccount.id)).where(
                ShopAccount.user_id == user.id,
                ShopAccount.platform_code.in_(shop_codes),
                ShopAccount.status == "active",
            )
        )
    ).scalar() or 0

    listing_rows = (
        await db.execute(
            select(ProductListing.id, ProductListing.product_id, ProductListing.shop_account_id)
            .join(Product, ProductListing.product_id == Product.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(
                Product.user_id == user.id,
                ShopAccount.user_id == user.id,
                ShopAccount.platform_code.in_(shop_codes),
            )
        )
    ).all()
    listing_ids = [row.id for row in listing_rows]
    ignored_listing_ids: set[int] = set()
    if listing_ids:
        ignored_listing_ids = set(
            (
                await db.execute(
                    select(ProductListingMonitorIgnore.product_listing_id).where(
                        ProductListingMonitorIgnore.user_id == user.id,
                        ProductListingMonitorIgnore.product_listing_id.in_(listing_ids),
                        ProductListingMonitorIgnore.platform.in_(sales_codes),
                    )
                )
            ).scalars().all()
        )

    active_listing_rows = [row for row in listing_rows if row.id not in ignored_listing_ids]
    active_listing_ids = {row.id for row in active_listing_rows}
    active_product_ids = {row.product_id for row in active_listing_rows}

    latest_sales_date = (
        await db.execute(
            select(func.max(SalesSnapshot.snapshot_date))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(sales_codes))
        )
    ).scalar()
    sales_snapshot_count = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(Product.user_id == user.id, SalesSnapshot.platform.in_(sales_codes))
        )
    ).scalar() or 0
    today_sales_snapshot_count = (
        await db.execute(
            select(func.count(SalesSnapshot.id))
            .join(Product, SalesSnapshot.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                SalesSnapshot.platform.in_(sales_codes),
                SalesSnapshot.snapshot_date == today,
            )
        )
    ).scalar() or 0
    latest_sales_product_ids: set[int] = set()
    if latest_sales_date:
        latest_sales_product_ids = set(
            (
                await db.execute(
                    select(SalesSnapshot.product_id)
                    .join(Product, SalesSnapshot.product_id == Product.id)
                    .where(
                        Product.user_id == user.id,
                        SalesSnapshot.platform.in_(sales_codes),
                        SalesSnapshot.snapshot_date == latest_sales_date,
                    )
                )
            ).scalars().all()
        )

    content_rows = (
        await db.execute(
            select(ImageTextContent)
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user.id,
                ImageTextContent.platform.in_(content_codes),
                *_published_content_filters(),
            )
        )
    ).scalars().all()
    content_ids = [row.id for row in content_rows]
    content_with_title = [row for row in content_rows if content_title_match_key(row)]
    content_without_listing = [
        row
        for row in content_rows
        if (
            row.product_listing_id is not None
            and row.product_listing_id not in active_listing_ids
        )
        or (
            row.product_listing_id is None
            and row.product_id not in active_product_ids
        )
    ]

    latest_content_snapshot = None
    content_snapshot_count = 0
    content_ids_with_snapshot: set[int] = set()
    if content_ids:
        content_snapshot_count = (
            await db.execute(select(func.count(ContentSnapshot.id)).where(ContentSnapshot.content_id.in_(content_ids)))
        ).scalar() or 0
        latest_content_snapshot = (
            await db.execute(select(func.max(ContentSnapshot.snapshot_date)).where(ContentSnapshot.content_id.in_(content_ids)))
        ).scalar()
        content_ids_with_snapshot = set(
            (
                await db.execute(select(ContentSnapshot.content_id).where(ContentSnapshot.content_id.in_(content_ids)))
            ).scalars().all()
        )

    active_without_latest_snapshot = active_product_ids - latest_sales_product_ids if latest_sales_date else active_product_ids
    latest_snapshot_without_active_listing = latest_sales_product_ids - active_product_ids
    published_without_snapshot = [row for row in content_rows if row.id not in content_ids_with_snapshot]
    contents_without_title_count = len(content_rows) - len(content_with_title)

    checks = [
        _check(
            "shop_accounts",
            "店铺账号",
            _check_status(account_count > 0),
            f"可用{platform_label}店铺账号 {int(account_count)} 个",
            int(account_count),
        ),
        _check(
            "active_listings",
            "有效上架",
            _check_status(len(active_listing_rows) > 0),
            f"有效上架 {len(active_listing_rows)} 个，忽略 {len(ignored_listing_ids)} 个",
            len(active_listing_rows),
        ),
        _check(
            "sales_snapshot",
            "销量快照",
            _check_status(bool(latest_sales_date), warn=len(active_listing_rows) > 0),
            f"最新销量快照 {latest_sales_date or '无'}，今日 {int(today_sales_snapshot_count)} 条",
            int(sales_snapshot_count),
        ),
        _check(
            "sales_match",
            "销量匹配",
            _check_status(len(active_without_latest_snapshot) == 0, warn=bool(latest_sales_date)),
            f"最新快照未覆盖有效上架 {len(active_without_latest_snapshot)} 个，快照中无有效上架 {len(latest_snapshot_without_active_listing)} 个",
            len(active_without_latest_snapshot),
        ),
        _check(
            "published_contents",
            f"发布{content_label}",
            _check_status(len(content_rows) > 0, warn=len(active_listing_rows) > 0),
            f"已发布{content_label} {len(content_rows)} 条",
            len(content_rows),
        ),
        _check(
            "content_titles",
            "标题匹配键",
            _check_status(contents_without_title_count == 0, warn=len(content_rows) > 0),
            f"缺少标题的已发布{content_label} {contents_without_title_count} 条",
            contents_without_title_count,
        ),
        _check(
            "content_listing_link",
            f"{content_label}承接商品",
            _check_status(len(content_without_listing) == 0, warn=len(content_rows) > 0),
            f"没有有效上架承接的已发布{content_label} {len(content_without_listing)} 条",
            len(content_without_listing),
        ),
        _check(
            "content_snapshot",
            f"{content_label}热度快照",
            _check_status(len(published_without_snapshot) == 0, warn=len(content_rows) > 0),
            f"最新热度快照 {latest_content_snapshot or '无'}，未落快照{content_label} {len(published_without_snapshot)} 条",
            int(content_snapshot_count),
        ),
    ]
    if not _has_platform_capability(platform, "content_monitor"):
        checks = [
            item
            for item in checks
            if item["key"] not in {"published_contents", "content_titles", "content_listing_link", "content_snapshot"}
        ]
    summary = {
        "ok": sum(1 for item in checks if item["status"] == "ok"),
        "warn": sum(1 for item in checks if item["status"] == "warn"),
        "blocker": sum(1 for item in checks if item["status"] == "blocker"),
    }
    return {
        "platform": platform,
        "generated_at": datetime.now().isoformat(),
        "summary": summary,
        "checks": checks,
        "sales": {
            "shop_accounts": int(account_count),
            "total_listings": len(listing_rows),
            "ignored_listings": len(ignored_listing_ids),
            "active_listings": len(active_listing_rows),
            "active_products": len(active_product_ids),
            "snapshots": int(sales_snapshot_count),
            "today_snapshots": int(today_sales_snapshot_count),
            "latest_snapshot_date": latest_sales_date,
            "active_without_latest_snapshot": len(active_without_latest_snapshot),
            "latest_snapshot_without_active_listing": len(latest_snapshot_without_active_listing),
        },
        "notes": {
            "published_contents": len(content_rows),
            "contents_with_title": len(content_with_title),
            "contents_without_title": contents_without_title_count,
            "contents_without_active_listing": len(content_without_listing),
            "snapshots": int(content_snapshot_count),
            "latest_snapshot_date": latest_content_snapshot,
            "published_without_snapshot": len(published_without_snapshot),
            "raw_metrics": 0,
            "candidate_metrics": 0,
            "matched_metrics": 0,
            "match_strategy": _content_match_strategy(platform),
        },
    }


@router.post("/debug/xhs/sales-snapshot")
async def trigger_xhs_sales_snapshot(
    body: TriggerSnapshotBody = TriggerSnapshotBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _trigger_sales_snapshot("xhs", body, db, user)


@router.post("/debug/{platform}/sales-snapshot")
async def trigger_platform_sales_snapshot(
    platform: str,
    body: TriggerSnapshotBody = TriggerSnapshotBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _trigger_sales_snapshot(platform, body, db, user)


async def _trigger_sales_snapshot(
    platform: str,
    body: TriggerSnapshotBody,
    db: AsyncSession,
    user: User,
):
    from jvlang.services.sales_monitor import take_snapshot_for_platform

    platform = _canonical_platform((platform or "").strip())
    if platform not in SALES_SNAPSHOT_TRIGGER_PLATFORMS:
        raise HTTPException(status_code=400, detail=f"Unsupported sales monitor platform: {platform}")
    await require_feature(db, user, "platform_monitor")
    await require_platform(db, user, platform, "sales_monitor")

    browser_mode = "hidden" if body.browser_mode == "hidden" else "foreground"
    result = await take_snapshot_for_platform(db, platform, browser_mode=browser_mode, user_id=user.id)
    return {"ok": True, "platform": platform, "result": result or {"products_count": 0, "snapshots_count": 0}}


@router.post("/debug/xhs/content-snapshot")
async def trigger_xhs_content_snapshot(
    body: TriggerSnapshotBody = TriggerSnapshotBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _trigger_content_snapshot("xhs", body, db, user)


@router.post("/debug/{platform}/content-snapshot")
async def trigger_platform_content_snapshot(
    platform: str,
    body: TriggerSnapshotBody = TriggerSnapshotBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _trigger_content_snapshot(platform, body, db, user)


async def _trigger_content_snapshot(
    platform: str,
    body: TriggerSnapshotBody,
    db: AsyncSession,
    user: User,
):
    platform = _canonical_platform((platform or "").strip())
    if platform not in CONTENT_SNAPSHOT_TRIGGER_PLATFORMS:
        raise HTTPException(status_code=400, detail=f"Unsupported content monitor platform: {platform}")
    await require_feature(db, user, "content_monitor")
    await require_platform(db, user, platform, "content_monitor")

    browser_mode = "hidden" if body.browser_mode == "hidden" else "foreground"
    if platform != "xhs":
        from jvlang.services.content_monitor_service import take_content_snapshot_for_platform

        result = await take_content_snapshot_for_platform(
            db,
            platform,
            user_id=user.id,
            browser_mode=browser_mode,
        )
        return {"ok": bool(result.get("ok")), "platform": platform, "result": result}

    from jvlang.services.xhs_note_monitor_service import trigger_xhs_note_monitor

    result = await trigger_xhs_note_monitor(
        db,
        user_id=user.id,
        source="all",
        browser_mode=browser_mode,
    )
    return {"ok": bool(result.get("ok")), "platform": "xhs", "result": result}
