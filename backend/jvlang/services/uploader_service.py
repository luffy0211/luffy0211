"""上架服务 — item_dict 构建 + 定价计算"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jvlang.models import Product


def _compute_sale_price(cost: float, pricing_rule) -> str:
    success_rate = 1 - pricing_rule.pre_return_rate - pricing_rule.post_return_rate
    if success_rate <= 0:
        return ""
    shipping_term = pricing_rule.shipping_cost * (1 + pricing_rule.post_return_rate / success_rate)
    denominator = 1 - pricing_rule.fee_rate - pricing_rule.profit_rate - (pricing_rule.pre_return_rate / success_rate) * pricing_rule.payment_fee
    if denominator <= 0:
        return ""
    return str(math.floor((cost + shipping_term) / denominator) + 0.9)


def _build_item_dict(product: Product, pricing_rule=None, optimized_title: str = "") -> dict:
    main_images = product.main_images or ""
    sku_images = product.sku_images or ""

    def _dirname(path: str) -> str:
        sep = '\\' if '\\' in path else '/'
        if sep in path:
            return path.rsplit(sep, 1)[0]
        return ''

    image_folder = ''
    if main_images:
        first_path = main_images.split(';')[0].strip()
        if first_path:
            image_folder = _dirname(first_path)

    sku_dirs = set()
    if sku_images:
        for p in sku_images.split(';'):
            p = p.strip()
            if p:
                d = _dirname(p)
                if d:
                    sku_dirs.add(d)
    sku_folder = ' '.join(sorted(sku_dirs))

    if pricing_rule:
        try:
            cost = float(product.price)
        except (ValueError, TypeError):
            cost = 0
        sale_price = _compute_sale_price(cost, pricing_rule) or product.sale_price or product.price or ""
    else:
        sale_price = product.sale_price or product.price or ""

    attrs = {}
    for key, label in [("style", "风格"), ("season", "适用季节"), ("fabric", "面料"),
                       ("safety_level", "安全等级"), ("gender", "适用性别"),
                       ("material", "材质成分"), ("color", "颜色分类"), ("height", "身高")]:
        v = getattr(product, key, "") or ""
        if v:
            attrs[label] = v

    return {
        "title": optimized_title or product.sale_title or product.title or "",
        "price": product.price or "",
        "sale_price": sale_price,
        "image_path": image_folder,
        "color": product.color or "",
        "style": product.style or "",
        "material": product.material or "",
        "material_composition": product.material or "",
        "fabric": product.fabric or "",
        "safety_level": product.safety_level or "",
        "season": product.season or "",
        "sizes": product.height or "",
        "color_image_paths": sku_folder,
        "source_url": product.url or "",
        "main_image_urls": product.main_images or "",
        "sku_image_urls": product.sku_images or "",
        "attrs": attrs,
    }
