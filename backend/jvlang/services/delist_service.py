"""
Delist service — 下架逻辑

触发: 上架满 7 天，累计销量未达 100
动作: 各平台下架 → status="delisted" → 通知选品补位
"""
import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("delist_service")


async def delist_product(db: AsyncSession, product_id: int, reason: str = "") -> dict:
    from jvlang.models import Product

    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalars().first()

    if not product:
        return {"success": False, "error": "商品不存在"}

    product.status = "delisted"
    await db.commit()

    logger.info(f"下架: #{product_id} {product.title} — {reason}")
    return {"success": True, "product_id": product_id, "status": "delisted"}


async def batch_delist(db: AsyncSession, product_ids: list[int], stats_map: dict) -> dict:
    from jvlang.services.notify_service import notify_delist

    results = {"success": 0, "failed": 0, "details": []}

    for pid in product_ids:
        stats = stats_map.get(pid, {})
        total = stats.get("total_7d", 0)
        platforms = stats.get("platforms", {})

        reason = f"7d_total={total}"
        for p, c in platforms.items():
            reason += f" {p}={c}"

        r = await delist_product(db, pid, reason)
        results["details"].append(r)

        if r["success"]:
            results["success"] += 1
            await notify_delist(pid, stats.get("title", ""), total, platforms)
        else:
            results["failed"] += 1

    return results


async def archive_old_delisted(db: AsyncSession, days: int = 30) -> int:
    from jvlang.models import Product

    cutoff = datetime.now() - timedelta(days=days)
    result = await db.execute(select(Product).where(Product.status == "delisted"))
    products = result.scalars().all()

    count = 0
    for product in products:
        if product.created_at and product.created_at <= cutoff:
            product.status = "archived"
            count += 1
            logger.info(f"归档: #{product.id} {product.title}")

    await db.commit()
    return count
