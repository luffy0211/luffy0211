"""Tests for services/pricing.py — pure functions, no DB needed."""
import pytest
from jvlang.services.pricing import (
    SIZE_PRICE_MAP,
    DEFAULT_PRICE,
    get_price_by_size,
    apply_pricing,
    compute_presale_extension,
)


class TestGetPriceBySize:
    def test_90_returns_19_9(self):
        assert get_price_by_size("90") == "19.9"

    def test_100_returns_29_9(self):
        assert get_price_by_size("100") == "29.9"

    def test_110_140_all_return_39_9(self):
        for size in ("110", "120", "130", "140"):
            assert get_price_by_size(size) == "39.9", f"size {size} failed"

    def test_cm_suffix_stripped(self):
        assert get_price_by_size("90cm") == "19.9"
        assert get_price_by_size("120cm") == "39.9"

    def test_unknown_size_returns_default(self):
        assert get_price_by_size("999") == DEFAULT_PRICE[0]
        assert get_price_by_size("xxx") == DEFAULT_PRICE[0]


class TestApplyPricingSizeBased:
    def test_90_doudian(self):
        r = apply_pricing("90", "doudian")
        assert r["sale_price"] == "19.9"
        assert r["market_price"] == "59.7"
        assert r["commission"] == 4.0
        assert r["presale_days"] == 12

    def test_100_xhs_no_commission(self):
        r = apply_pricing("100", "xhs")
        assert r["sale_price"] == "29.9"
        assert r["commission"] == 0

    def test_120_pinduoduo_no_commission(self):
        r = apply_pricing("120", "pinduoduo")
        assert r["sale_price"] == "39.9"
        assert r["commission"] == 0

    def test_unknown_platform_no_commission(self):
        r = apply_pricing("100", "unknown_platform")
        assert r["commission"] == 0
        assert r["sale_price"] == "29.9"


class TestApplyPricingRuleBased:
    class FakeRule:
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)

    def test_simple_rule(self):
        rule = self.FakeRule(
            profit_rate=0.15, fee_rate=0.02,
            pre_return_rate=0.05, post_return_rate=0.03,
            shipping_cost=5.0, payment_fee=0.006,
        )
        r = apply_pricing("100", "doudian", pricing_mode="rule_based", cost_price=20.0, pricing_rule=rule)
        assert float(r["sale_price"]) > 0
        assert r["commission"] > 0

    def test_excessive_return_rate_falls_back_to_size(self):
        rule = self.FakeRule(
            profit_rate=0.15, fee_rate=0.02,
            pre_return_rate=0.80, post_return_rate=0.30,
            shipping_cost=5.0, payment_fee=0.006,
        )
        r = apply_pricing("90", "doudian", pricing_mode="rule_based", cost_price=10.0, pricing_rule=rule)
        assert r["sale_price"] == "19.9"

    def test_missing_cost_price_falls_back_to_size(self):
        rule = self.FakeRule(
            profit_rate=0.15, fee_rate=0.02,
            pre_return_rate=0.05, post_return_rate=0.03,
            shipping_cost=5.0, payment_fee=0.006,
        )
        r = apply_pricing("120", "xhs", pricing_mode="rule_based", cost_price=None, pricing_rule=rule)
        assert r["sale_price"] == "39.9"


class TestComputePresaleExtension:
    def test_hot_extends_to_15(self):
        assert compute_presale_extension(12, is_hot=True) == 15

    def test_hot_already_15_keeps_15(self):
        assert compute_presale_extension(15, is_hot=True) == 15

    def test_not_hot_keeps_current(self):
        assert compute_presale_extension(12, is_hot=False) == 12

    def test_not_hot_already_15(self):
        assert compute_presale_extension(15, is_hot=False) == 15
