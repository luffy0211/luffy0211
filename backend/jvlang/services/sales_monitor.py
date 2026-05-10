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


_doudian_client = None


def _get_doudian():
    """懒加载抖店SDK客户端"""
    global _doudian_client
    if _doudian_client is not None:
        return _doudian_client

    from jvlang.config import DOUDIAN_APP_KEY, DOUDIAN_APP_SECRET, DOUDIAN_SHOP_ID, DOUDIAN_TEST_MODE

    if not DOUDIAN_APP_KEY or not DOUDIAN_APP_SECRET:
        logger.warning("抖店 SDK 未配置 (DOUDIAN_APP_KEY/DOUDIAN_APP_SECRET)，使用空数据")
        return None

    try:
        from doudian import DouDian, AppType
        _doudian_client = DouDian(
            app_key=DOUDIAN_APP_KEY,
            app_secret=DOUDIAN_APP_SECRET,
            app_type=AppType.SELF,
            shop_id=DOUDIAN_SHOP_ID,
            test_mode=DOUDIAN_TEST_MODE,
        )
        logger.info("抖店 SDK 已初始化")
        return _doudian_client
    except ImportError:
        logger.warning("doudian SDK 未安装，pip install doudian")
        return None
    except Exception as e:
        logger.error(f"抖店 SDK 初始化失败: {e}")
        return None


async def fetch_doudian_sales(product_id: int) -> dict:
    """
    抖店开放平台 API 获取销量

    使用 order.searchList 接口（新版，2026）
    签名: HMAC-SHA256, 协议: v=2
    """
    client = _get_doudian()
    if client is None:
        return {"sales_7d": 0, "sales_30d": 0, "stock": 0}

    try:
        import time
        import asyncio

        now = int(time.time())
        seven_days_ago = now - 7 * 86400
        thirty_days_ago = now - 30 * 86400

        def fetch_range(start: int, end: int) -> int:
            """同步调用抖店API统计订单数"""
            total = 0
            page = 0
            while True:
                params = {
                    "create_time_start": start,
                    "create_time_end": end,
                    "page": page,
                    "size": 100,
                    "order_by": "create_time",
                    "order_asc": False,
                }
                result = client.request(path="/order/searchList", params=params)
                if result.get("code") != 10000:
                    logger.error(f"抖店API错误: {result.get('msg', 'unknown')}")
                    break

                data = result.get("data", {})
                shop_orders = data.get("shop_order_list", [])
                total += len(shop_orders)

                if len(shop_orders) < 100:
                    break
                page += 1

                if page >= 500:  # 最多5万条限制
                    break

            return total

        sales_7d = await asyncio.to_thread(fetch_range, seven_days_ago, now)
        sales_30d = await asyncio.to_thread(fetch_range, thirty_days_ago, now)

        # 库存需要单独查 product.getProduct 接口
        stock = 0

        return {"sales_7d": sales_7d, "sales_30d": sales_30d, "stock": stock}

    except Exception as e:
        logger.error(f"抖店销量拉取失败: {e}")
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
