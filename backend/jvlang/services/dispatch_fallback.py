"""
Dispatch fallback — 第 12 天 3e3e 代发兜底

规则: 工厂为主 → 第 12 天未发货（已退款除外）→ 3e3e 代发
约束: 必须是 3e3e 在架同款 / 代发成本入库 / 代发率 >10% 预警
"""
import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("dispatch_fallback")

PRESALE_DAYS = 12
DISPATCH_RATE_WARN_THRESHOLD = 0.10


async def find_unshipped_orders(db: AsyncSession, product_id: int) -> list[dict]:
    # TODO: 对接三平台订单 API
    return []


async def check_3e3e_availability(product_title: str, source_item_id: str = "") -> bool:
    # TODO: 调用 3e3e 搜索 API
    return True


async def trigger_dispatch_fallback(db: AsyncSession, order_id: str, product_title: str) -> dict:
    from jvlang.services.notify_service import notify_dispatch_fallback

    # TODO: 实际调用 3e3e 下单 + 回填物流单号
    await notify_dispatch_fallback(order_id, product_title, "第12天未发货，走3e3e代发")
    return {"success": True, "order_id": order_id, "method": "3e3e"}


async def run_daily_fallback_check(db: AsyncSession) -> dict:
    from jvlang.models import Product

    cutoff = datetime.now() - timedelta(days=PRESALE_DAYS)

    result = await db.execute(
        select(Product.id, Product.title).where(
            Product.status.in_(["listed", "hot"]),
            Product.created_at <= cutoff,
        )
    )
    products = result.all()

    total_fallback = 0
    for row in products:
        pid, title = row[0], row[1]
        orders = await find_unshipped_orders(db, pid)

        for order in orders:
            r = await trigger_dispatch_fallback(db, order.get("order_id", ""), title)
            if r["success"]:
                total_fallback += 1

    logger.info(f"代发兜底: {len(products)} 商品, {total_fallback} 笔")
    return {"products_checked": len(products), "fallback_count": total_fallback}


async def calculate_dispatch_rate(db: AsyncSession) -> float:
    # TODO: 从 Order 表统计
    return 0.0
