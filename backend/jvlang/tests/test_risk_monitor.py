"""Tests for services/risk_monitor.py — pure functions, no DB/external deps."""
import time
from jvlang.services.risk_monitor import (
    PLATFORM_LIMITS,
    record_operation,
    check_rate_limit,
    _op_counters,
)


class TestRecordOperation:
    def test_adds_timestamp(self):
        before = len(_op_counters.get("test_r1", []))
        record_operation("test_r1")
        after = len(_op_counters.get("test_r1", []))
        assert after == before + 1

    def test_new_platform_initialized(self):
        record_operation("brand_new_r2")
        assert "brand_new_r2" in _op_counters


class TestCheckRateLimit:
    def test_under_limit_ok(self):
        for i in range(3):
            record_operation("under_limit_t")
        result = check_rate_limit("xhs")
        assert result["ok"] is True
        assert result["remaining"] >= 0

    def test_no_limit_configured(self):
        result = check_rate_limit("unknown_xyz")
        assert result["ok"] is True
        assert result["limit"] is None

    def test_has_required_keys(self):
        result = check_rate_limit("xhs")
        for key in ("ok", "current", "limit", "remaining"):
            assert key in result


class TestPlatformLimits:
    def test_xhs(self):
        assert PLATFORM_LIMITS["xhs"]["max_ops_per_hour"] == 5
        assert PLATFORM_LIMITS["xhs"]["min_post_interval_seconds"] == 900

    def test_pinduoduo(self):
        assert PLATFORM_LIMITS["pinduoduo"]["max_upload_per_day"] == 20
        assert PLATFORM_LIMITS["pinduoduo"]["max_stores_per_device"] == 3

    def test_doudian(self):
        assert PLATFORM_LIMITS["doudian"]["max_api_calls_per_minute"] == 100
