import math
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from jvlang.database import get_db
from jvlang.models import PricingRule, Product, User
from jvlang.routers.auth import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])


class PricingRuleCreate(BaseModel):
    platform_code: Optional[str] = None
    profit_rate: float = Field(default=0.20, ge=0.01, le=2.0)
    fee_rate: float = Field(default=0.05, ge=0.0, le=1.0)
    pre_return_rate: float = Field(default=0.35, ge=0.0, le=1.0)
    post_return_rate: float = Field(default=0.15, ge=0.0, le=1.0)
    shipping_cost: float = Field(default=3.5, ge=0.0)
    payment_fee: float = Field(default=0.006, ge=0.0, le=1.0)


class PricingRuleOut(BaseModel):
    id: int
    platform_code: Optional[str]
    profit_rate: float
    fee_rate: float
    pre_return_rate: float
    post_return_rate: float
    shipping_cost: float
    payment_fee: float
    created_at: datetime

    model_config = {"from_attributes": True}


class ApplyRequest(BaseModel):
    product_ids: list[int] = Field(max_length=500)
    platform_code: Optional[str] = None


@router.get("", response_model=list[PricingRuleOut])
async def list_rules(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(PricingRule).where(PricingRule.user_id == user.id)
    )
    return result.scalars().all()


@router.post("", response_model=PricingRuleOut)
async def save_rule(
    body: PricingRuleCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    platform_code = body.platform_code.strip() if body.platform_code else None

    success_rate = 1 - body.pre_return_rate - body.post_return_rate
    if success_rate <= 0:
        raise HTTPException(400, "发货前+发货后退货率超过100%，无法定价")

    result = await db.execute(
        select(PricingRule).where(
            PricingRule.user_id == user.id,
            PricingRule.platform_code == platform_code,
        )
    )
    existing = result.scalars().first()

    if existing:
        existing.profit_rate = body.profit_rate
        existing.fee_rate = body.fee_rate
        existing.pre_return_rate = body.pre_return_rate
        existing.post_return_rate = body.post_return_rate
        existing.shipping_cost = body.shipping_cost
        existing.payment_fee = body.payment_fee
    else:
        existing = PricingRule(
            user_id=user.id,
            platform_code=platform_code,
            profit_rate=body.profit_rate,
            fee_rate=body.fee_rate,
            pre_return_rate=body.pre_return_rate,
            post_return_rate=body.post_return_rate,
            shipping_cost=body.shipping_cost,
            payment_fee=body.payment_fee,
        )
        db.add(existing)

    await db.commit()
    await db.refresh(existing)
    return existing


@router.delete("/{rule_id}")
async def delete_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(PricingRule).where(PricingRule.id == rule_id, PricingRule.user_id == user.id)
    )
    rule = result.scalars().first()
    if not rule:
        raise HTTPException(404, "规则不存在")
    await db.delete(rule)
    await db.commit()
    return {"message": "已删除"}


@router.post("/apply")
async def apply_pricing(
    body: ApplyRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not body.product_ids:
        raise HTTPException(400, "product_ids 不能为空")

    platform_code = body.platform_code.strip() if body.platform_code else None
    result = await db.execute(
        select(PricingRule).where(
            PricingRule.user_id == user.id,
            PricingRule.platform_code == platform_code,
        )
    )
    rule = result.scalars().first()

    if not rule and platform_code:
        result = await db.execute(
            select(PricingRule).where(
                PricingRule.user_id == user.id,
                PricingRule.platform_code.is_(None),
            )
        )
        rule = result.scalars().first()

    if not rule:
        raise HTTPException(400, "请先创建定价规则")

    success_rate = 1 - rule.pre_return_rate - rule.post_return_rate
    if success_rate <= 0:
        raise HTTPException(400, "定价参数异常：退货率超过100%")

    shipping_term = rule.shipping_cost * (1 + rule.post_return_rate / success_rate)
    denominator = 1 - rule.fee_rate - rule.profit_rate - (rule.pre_return_rate / success_rate) * rule.payment_fee
    if denominator <= 0:
        raise HTTPException(400, "定价参数异常：扣点+利润+手续费超过100%")

    result = await db.execute(
        select(Product).where(
            Product.id.in_(body.product_ids),
            Product.user_id == user.id,
        )
    )
    products = result.scalars().all()

    updated = 0
    for product in products:
        try:
            cost = float(product.price)
        except (ValueError, TypeError):
            continue
        product.sale_price = str(math.floor((cost + shipping_term) / denominator) + 0.9)
        updated += 1

    await db.commit()

    return {
        "updated": updated,
        "rule": {
            "id": rule.id,
            "platform_code": rule.platform_code,
            "profit_rate": rule.profit_rate,
            "fee_rate": rule.fee_rate,
            "pre_return_rate": rule.pre_return_rate,
            "post_return_rate": rule.post_return_rate,
            "shipping_cost": rule.shipping_cost,
            "payment_fee": rule.payment_fee,
            "multiplier": round(rule.profit_rate, 4),
        },
    }
