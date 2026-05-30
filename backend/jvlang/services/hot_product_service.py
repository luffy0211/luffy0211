"""
Hot product service — 爆品流程

触发: 7 日累计 >= 100 单
动作:
  1. 飞书 + 前端双通道通知
  2. status = "hot"（不可逆）
  3. 追加内容投放 (5 图文 + 1 视频)
  4. 延长预售 12 → 15 天
  5. 通知工厂排产
"""
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("hot_product_service")

ESTIMATED_PRODUCTION_QTY = 200


async def trigger_hot_product(
    db: AsyncSession,
    product_id: int,
    total_sales: int,
    platforms: dict,
    dry_run: bool = False,
    user_id: int | None = None,
) -> dict:
    from jvlang.models import Product
    from jvlang.services.notify_service import notify_hot_product, notify_production

    query = select(Product).where(Product.id == product_id)
    if user_id is not None:
        query = query.where(Product.user_id == user_id)
    result = await db.execute(query)
    product = result.scalars().first()

    if not product:
        return {"success": False, "error": "商品不存在"}

    title = product.title or f"#{product_id}"

    from jvlang.services.content_scheduler import ContentScheduler
    cs = ContentScheduler()
    plans = await cs.schedule_batch([product_id], platforms=["doudian", "xhs", "pinduoduo"])

    if dry_run:
        logger.info(f"爆品流程 dry-run: #{product_id} {title} ({total_sales}单)")
        return {
            "success": True,
            "dry_run": True,
            "product_id": product_id,
            "title": title,
            "total_sales": total_sales,
            "status": product.status,
            "would_status": "hot",
            "production_qty": ESTIMATED_PRODUCTION_QTY,
            "content_plans": len(plans),
            "would_notify": True,
            "would_register_jobs": True,
        }

    product.status = "hot"
    await db.commit()

    await notify_hot_product(product_id, title, total_sales, platforms)
    await notify_production(product_id, title, ESTIMATED_PRODUCTION_QTY)
    cs.register_jobs(plans)

    logger.info(f"爆品流程完成: #{product_id} {title} ({total_sales}单)")
    return {
        "success": True,
        "product_id": product_id,
        "title": title,
        "total_sales": total_sales,
        "status": "hot",
        "production_qty": ESTIMATED_PRODUCTION_QTY,
        "content_plans": len(plans),
    }


async def scan_and_trigger(
    db: AsyncSession,
    dry_run: bool = False,
    user_id: int | None = None,
) -> dict:
    from jvlang.services.sales_monitor import check_hot_products

    hot_list = await check_hot_products(db, user_id=user_id, include_existing_hot=False)
    results = {"triggered": 0, "details": []}

    for item in hot_list:
        r = await trigger_hot_product(
            db,
            item["product_id"],
            item["total_7d"],
            item["platforms"],
            dry_run=dry_run,
            user_id=user_id,
        )
        results["details"].append(r)
        if r["success"]:
            results["triggered"] += 1

    return results
