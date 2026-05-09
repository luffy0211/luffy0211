def calc_profit(cost_price: float, sale_price: float, pricing_rule: dict) -> dict:
    """返回 (net_profit, profit_margin, breakdown_dict, score)"""
    if sale_price <= 0 or cost_price <= 0:
        return {"net_profit": 0.0, "profit_margin": 0.0, "breakdown": {"error": "missing price"}, "score": 0}

    fee_rate = pricing_rule.get("fee_rate", 0.05)
    payment_fee_rate = pricing_rule.get("payment_fee", 0.006)
    shipping_cost = pricing_rule.get("shipping_cost", 3.5)
    pre_return_rate = pricing_rule.get("pre_return_rate", 0.35)
    post_return_rate = pricing_rule.get("post_return_rate", 0.15)

    platform_fee = sale_price * fee_rate
    payment_fee = sale_price * payment_fee_rate
    return_shipping_loss = shipping_cost * 2 * post_return_rate
    return_pack_loss = cost_price * 0.05 * post_return_rate
    success_rate = 1 - post_return_rate

    revenue_per_unit = sale_price * success_rate
    cost_per_unit = cost_price
    fees_per_unit = platform_fee + payment_fee
    shipping_per_unit = shipping_cost + return_shipping_loss + return_pack_loss

    net_profit = revenue_per_unit - cost_per_unit - fees_per_unit - shipping_per_unit
    profit_margin = net_profit / sale_price if sale_price else 0

    if profit_margin >= 0.30:
        score = 100
    elif profit_margin >= 0:
        score = 30 + (profit_margin / 0.30) * 70
    else:
        score = max(0, 30 + profit_margin * 100)

    return {
        "net_profit": round(net_profit, 2),
        "profit_margin": round(profit_margin, 4),
        "breakdown": {
            "sale_price": round(sale_price, 2),
            "cost_price": round(cost_price, 2),
            "platform_fee": round(platform_fee, 2),
            "payment_fee": round(payment_fee, 2),
            "shipping_cost": round(shipping_cost, 2),
            "return_shipping_loss": round(return_shipping_loss, 2),
            "return_pack_loss": round(return_pack_loss, 2),
            "success_rate": round(success_rate, 3),
            "net_profit": round(net_profit, 2),
            "profit_margin": round(profit_margin, 4),
        },
        "score": round(score, 1),
    }
