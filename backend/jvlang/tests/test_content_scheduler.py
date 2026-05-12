"""Tests for services/content_scheduler.py — pure scheduling logic."""
from datetime import datetime, timedelta
from jvlang.services.content_scheduler import (
    GOLDEN_HOURS,
    DAILY_LIMITS,
    CONTENT_BATCH,
    get_golden_slots,
    distribute_content,
    stagger_cross_platform,
)


class TestGoldenSlots:
    def test_doudian_has_two_windows_per_day(self):
        slots = get_golden_slots("doudian")
        assert 2 <= len(slots) <= 6
        hours_seen = set(s.hour for s in slots)
        for h in hours_seen:
            assert h in (7, 20)

    def test_xhs_slots(self):
        slots = get_golden_slots("xhs")
        hours_seen = set(s.hour for s in slots)
        for h in hours_seen:
            assert h in (12, 21)

    def test_pinduoduo_slots(self):
        slots = get_golden_slots("pinduoduo")
        hours_seen = set(s.hour for s in slots)
        for h in hours_seen:
            assert h in (9, 19)

    def test_unknown_platform_falls_back(self):
        slots = get_golden_slots("unknown")
        hours_seen = set(s.hour for s in slots)
        for h in hours_seen:
            assert h == 9


class TestDistributeContent:
    def test_single_product_fills_available_slots(self):
        plans = distribute_content("doudian", 1)
        img_text = [p for p in plans if p["content_type"] == "image_text"]
        assert 1 <= len(img_text) <= 10

    def test_single_product_produces_videos(self):
        plans = distribute_content("doudian", 1)
        videos = [p for p in plans if p["content_type"] == "video"]
        assert len(videos) >= 1

    def test_multi_product_fills_available_slots(self):
        plans = distribute_content("xhs", 3)
        img_text = [p for p in plans if p["content_type"] == "image_text"]
        assert len(img_text) > 0

    def test_all_plans_have_required_fields(self):
        for platform in ("doudian", "xhs", "pinduoduo"):
            plans = distribute_content(platform, 2)
            for p in plans:
                assert "product_index" in p
                assert "scheduled_at" in p
                assert "content_type" in p
                assert "platform" in p
                assert p["platform"] == platform

    def test_video_in_evening(self):
        plans = distribute_content("doudian", 1)
        videos = [p for p in plans if p["content_type"] == "video"]
        for v in videos:
            assert v["scheduled_at"].hour >= 18


class TestStaggerCrossPlatform:
    def test_idempotent_on_single_product(self):
        plans = distribute_content("doudian", 1)
        before = len(plans)
        after = stagger_cross_platform(plans)
        assert len(after) == before

    def test_handles_empty(self):
        assert stagger_cross_platform([]) == []


class TestConstants:
    def test_daily_limits(self):
        assert DAILY_LIMITS["doudian"] == 4
        assert DAILY_LIMITS["xhs"] == 4
        assert DAILY_LIMITS["pinduoduo"] == 3

    def test_content_batch(self):
        assert CONTENT_BATCH["image_text"] == 10
        assert CONTENT_BATCH["video"] == 1
