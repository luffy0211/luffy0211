"""
定价模块 — 尺码档定价 + PricingRule 利润反推双模式

默认走尺码档定价（与成本解耦，自有工厂控成本）：
  90cm  → 19.9
  100cm → 29.9
  110-140cm → 39.9

特殊商品走 PricingRule 利润反推（代发款/爆品追加/季末清仓）。
"""

import logging
from typing import Optional

logger = logging.getLogger("pricing")

SIZE_PRICE_MAP: dict[str, tuple[str, float]] = {
    "90":  ("19.9", 0),
    "100": ("29.9", 0),
    "110": ("39.9", 0),
    "120": ("39.9", 0),
    "130": ("39.9", 0),
    "140": ("39.9", 0),
}
DEFAULT_PRICE = ("39.9", 0)

DOUDIAN_COMMISSION_RATE = 0.20


def get_price_by_size(size: str) -> str:
    size_key = str(size).replace("cm", "").strip()
    price, _ = SIZE_PRICE_MAP.get(size_key, DEFAULT_PRICE)
    return price


def apply_pricing(
    size: str,
    platform: str,
    pricing_mode: str = "size_based",
    cost_price: Optional[float] = None,
    pricing_rule=None,
) -> dict:
    """
    统一定价入口，所有 uploader 调用此函数。

    参数:
        size: 尺码 (如 "90", "100", "120")
        platform: 平台代码 (doudian / xhs / pdd)
        pricing_mode: "size_based" (默认) 或 "rule_based"
        cost_price: 成本价 (rule_based 模式需要)
        pricing_rule: PricingRule ORM 对象 (rule_based 模式需要)

    返回:
        {"size", "sale_price", "market_price", "platform", "commission", "presale_days"}
    """
    import math

    size_key = str(size).replace("cm", "").strip()

    if pricing_mode == "rule_based" and pricing_rule and cost_price is not None:
        success_rate = 1 - pricing_rule.pre_return_rate - pricing_rule.post_return_rate
        if success_rate <= 0:
            logger.warning("退货率超过100%，回退到尺码档定价")
            sale_price = get_price_by_size(size_key)
        else:
            shipping_term = pricing_rule.shipping_cost * (1 + pricing_rule.post_return_rate / success_rate)
            denominator = 1 - pricing_rule.fee_rate - pricing_rule.profit_rate - (pricing_rule.pre_return_rate / success_rate) * pricing_rule.payment_fee
            if denominator <= 0:
                logger.warning("定价参数异常，回退到尺码档定价")
                sale_price = get_price_by_size(size_key)
            else:
                sale_price = str(math.floor((cost_price + shipping_term) / denominator) + 0.9)
    else:
        sale_price = get_price_by_size(size_key)

    commission_rate = DOUDIAN_COMMISSION_RATE if platform == "doudian" else 0
    market_price = str(round(float(sale_price) * 3, 2))

    return {
        "size": size_key,
        "sale_price": sale_price,
        "market_price": market_price,
        "platform": platform,
        "commission": round(float(sale_price) * commission_rate, 1),
        "presale_days": 12,
    }


def compute_presale_extension(current_days: int, is_hot: bool) -> int:
    """爆品触发后延长预售天数: 12 → 15"""
    if is_hot and current_days < 15:
        return 15
    return current_days
