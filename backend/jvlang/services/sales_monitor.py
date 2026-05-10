"""
Sales monitor — 每日拉取三平台销量，写入 SalesSnapshot

数据来源（SOP 第四节）：
  抖店:   开放平台 API
  小红书: Playwright 商家后台
  拼多多: Playwright 商家后台

刷新频率: 每日 1 次
触发逻辑: 每次刷新后检查累计 >= 100 单触发爆品/下架判定
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("sales_monitor")

PLATFORMS = ["doudian", "xhs", "pinduoduo"]


async def fetch_doudian_sales(product_id: int) -> dict:
    # TODO: 接入抖店开放平台 API (order/list)
    return {"sales_7d": 0, "sales_30d": 0, "stock": 0}


async def fetch_xhs_sales(product_id: int) -> dict:
    return {"sales_7d": 0, "sales_30d": 0, "stock": 0}


async def fetch_pdd_sales(product_id: int) -> dict:
    return {"sales_7d": 0, "sales_30d": 0, "stock": 0}


FETCHERS = {
    "doudian": fetch_doudian_sales,
    "xhs": fetch_xhs_sales,
    "pinduoduo": fetch_pdd_sales,
}


async def take_snapshot(db: AsyncSession, product_id: int, platform: str) -> Optional[dict]:
    from jvlang.models import SalesSnapshot

    fetcher = FETCHERS.get(platform)
    if not fetcher:
        return None

    try:
        data = await fetcher(product_id)
        today = datetime.now().strftime("%Y-%m-%d")

        snap = SalesSnapshot(
            product_id=product_id,
            platform=platform,
            snapshot_date=today,
            sales_7d=data.get("sales_7d", 0),
            sales_30d=data.get("sales_30d", 0),
            stock=data.get("stock", 0),
        )
        db.add(snap)
        await db.commit()
        return data
    except Exception as e:
        logger.error(f"拉取销量失败 [product={product_id}, {platform}]: {e}")
        await db.rollback()
        return None


async def take_all_snapshots(db: AsyncSession) -> dict:
    from jvlang.models import Product

    result = await db.execute(
        select(Product.id).where(Product.status == "listed")
    )
    products = result.all()

    total = 0
    for row in products:
        pid = row[0]
        for platform in PLATFORMS:
            await take_snapshot(db, pid, platform)
            total += 1

    logger.info(f"快照完成: {len(products)} 商品 × {len(PLATFORMS)} 平台 = {total}")
    return {"products_count": len(products), "snapshots_count": total}


async def get_7day_total(db: AsyncSession, product_id: int) -> dict:
    from jvlang.models import SalesSnapshot

    seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    result = await db.execute(
        select(
            SalesSnapshot.platform,
            func.sum(SalesSnapshot.sales_7d).label("total"),
        )
        .where(
            SalesSnapshot.product_id == product_id,
            SalesSnapshot.snapshot_date >= seven_days_ago,
        )
        .group_by(SalesSnapshot.platform)
    )
    rows = result.all()

    platforms = {}
    total = 0
    for row in rows:
        platforms[row[0]] = row[1] or 0
        total += row[1] or 0

    return {"product_id": product_id, "total_7d": total, "platforms": platforms}


async def check_hot_products(db: AsyncSession) -> list[dict]:
    from jvlang.models import Product

    result = await db.execute(
        select(Product.id, Product.title).where(Product.status == "listed")
    )
    products = result.all()

    hot_list = []
    for row in products:
        pid, title = row[0], row[1]
        stats = await get_7day_total(db, pid)
        if stats["total_7d"] >= 100:
            hot_list.append({"product_id": pid, "title": title, **stats})

    return hot_list


async def check_delist_candidates(db: AsyncSession) -> list[dict]:
    from jvlang.models import Product

    seven_days_ago = datetime.now() - timedelta(days=7)

    result = await db.execute(
        select(Product.id, Product.title, Product.created_at).where(
            Product.status == "listed",
            Product.created_at <= seven_days_ago,
        )
    )
    products = result.all()

    delist_list = []
    for row in products:
        pid, title, created = row[0], row[1], row[2]
        stats = await get_7day_total(db, pid)
        if stats["total_7d"] < 100:
            delist_list.append({
                "product_id": pid,
                "title": title,
                "listed_at": created.isoformat() if created else None,
                **stats,
            })

    return delist_list
