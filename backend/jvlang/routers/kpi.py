"""KPI 仪表盘 API（SOP 第十节：效率 + 经营 + 平台健康）"""
from datetime import datetime, time, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from jvlang.database import get_db
from jvlang.models import Product, User
from jvlang.routers.auth import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])


class KpiResponse(BaseModel):
    efficiency: dict
    business: dict
    platform_health: dict


@router.get("", response_model=KpiResponse)
async def get_kpi(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    total_products = (await db.execute(select(func.count(Product.id)).where(Product.user_id == user.id))).scalar() or 0
    listed_count = (await db.execute(select(func.count(Product.id)).where(Product.user_id == user.id, Product.status == "listed"))).scalar() or 0
    hot_count = (await db.execute(select(func.count(Product.id)).where(Product.user_id == user.id, Product.status == "hot"))).scalar() or 0
    delisted_count = (await db.execute(select(func.count(Product.id)).where(Product.user_id == user.id, Product.status == "delisted"))).scalar() or 0

    seven_days_ago = datetime.now() - timedelta(days=7)
    mature_count = (await db.execute(
        select(func.count(Product.id)).where(
            Product.user_id == user.id,
            Product.status.in_(["listed", "hot", "delisted"]),
            Product.created_at <= seven_days_ago,
        )
    )).scalar() or 0

    efficiency = {
        "total_products": total_products,
        "listed_count": listed_count,
        "hot_count": hot_count,
        "delisted_count": delisted_count,
        "hot_rate": round(hot_count / max(mature_count, 1) * 100, 1),
        "hot_rate_target": 5.0,
    }

    business = {
        "month_gmv": 0,
        "month_gmv_target": 50000,
        "return_rate": 0,
        "return_rate_target": 40.0,
        "avg_order_value": 0,
        "avg_order_value_target": 28.0,
        "sell_through_rate": round(listed_count / max(total_products, 1) * 100, 1) if total_products else 0,
        "sell_through_target": 60.0,
    }

    platform_health = {
        "doudian": {"score": 4.5, "target": 4.4, "status": "ok"},
        "xhs": {"status": "unknown"},
        "pinduoduo": {"status": "unknown"},
    }

    return KpiResponse(efficiency=efficiency, business=business, platform_health=platform_health)
