"""Tests for services/content_scheduler.py — pure scheduling logic."""
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jvlang.models import ImageTextContent, Product, User

from jvlang.services.content_scheduler import (
    DAILY_LIMITS,
    CONTENT_BATCH,
    ContentScheduler,
    get_golden_slots,
    distribute_content,
    stagger_cross_platform,
)


async def _current_user(db_session):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    return result.scalar_one()


def _patch_async_session(monkeypatch, db_session):
    import jvlang.database as database

    session_factory = async_sessionmaker(
        db_session.bind,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    monkeypatch.setattr(database, "async_session", session_factory)


async def _add_product(db_session, user_id: int, title: str) -> Product:
    product = Product(
        user_id=user_id,
        title=title,
        price="39.9",
        source="selection",
        status="listed",
    )
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)
    return product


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

    def test_single_product_does_not_schedule_unsupported_videos(self):
        plans = distribute_content("doudian", 1)
        videos = [p for p in plans if p["content_type"] == "video"]
        assert videos == []

    def test_multi_product_fills_available_slots(self):
        plans = distribute_content("xhs", 3)
        img_text = [p for p in plans if p["content_type"] == "image_text"]
        assert len(img_text) > 0

    def test_all_plans_have_required_fields(self):
        for platform in ("doudian", "xhs", "qianniu"):
            plans = distribute_content(platform, 2)
            for p in plans:
                assert "product_index" in p
                assert "scheduled_at" in p
                assert "content_type" in p
                assert "platform" in p
                assert p["platform"] == platform

    def test_requesting_only_unsupported_video_returns_no_plans(self):
        plans = distribute_content("doudian", 1, content_types=["video"])
        assert plans == []

    def test_qianniu_schedules_image_text_only(self):
        plans = distribute_content("qianniu", 1)
        assert plans
        assert {p["content_type"] for p in plans} == {"image_text"}

    def test_platforms_without_content_publisher_do_not_schedule(self):
        for platform in ("pinduoduo", "shipinhao"):
            assert distribute_content(platform, 1) == []


class TestStaggerCrossPlatform:
    def test_idempotent_on_single_product(self):
        plans = distribute_content("doudian", 1)
        before = len(plans)
        after = stagger_cross_platform(plans)
        assert len(after) == before

    def test_handles_empty(self):
        assert stagger_cross_platform([]) == []


class TestContentScheduler:
    @pytest.mark.asyncio
    async def test_schedule_batch_maps_product_id_from_product_index(self):
        product_ids = [101, 202]
        scheduler = ContentScheduler()
        plans = await scheduler.schedule_batch(
            product_ids,
            platforms=["doudian"],
            content_types=["image_text"],
        )

        assert plans
        for plan in plans:
            assert plan["product_id"] == product_ids[plan["product_index"]]

    @pytest.mark.asyncio
    async def test_schedule_batch_skips_unknown_platform(self):
        scheduler = ContentScheduler()
        plans = await scheduler.schedule_batch([101], platforms=["unknown"])
        assert plans == []

    @pytest.mark.asyncio
    async def test_publish_at_time_requires_content_record(self):
        scheduler = ContentScheduler()
        result = await scheduler.publish_at_time(
            product_id=101,
            platform="xhs",
            content_type="image_text",
            content_id=None,
        )
        assert result["success"] is False
        assert "ImageTextContent" in result["error"]

    @pytest.mark.asyncio
    async def test_publish_at_time_rejects_content_product_mismatch(
        self,
        db_session,
        auth_headers,
        monkeypatch,
    ):
        _patch_async_session(monkeypatch, db_session)
        user = await _current_user(db_session)
        expected_product = await _add_product(db_session, user.id, "Expected product")
        other_product = await _add_product(db_session, user.id, "Other product")
        content = ImageTextContent(
            product_id=other_product.id,
            platform="xhs",
            title="Scheduled content",
            body="Body",
            image_urls='["image.jpg"]',
            status="scheduled",
        )
        db_session.add(content)
        await db_session.commit()
        await db_session.refresh(content)

        scheduler = ContentScheduler()
        result = await scheduler.publish_at_time(
            product_id=expected_product.id,
            platform="xhs",
            content_type="image_text",
            content_id=content.id,
        )

        assert result["success"] is False
        assert "expected" in result["error"]

    @pytest.mark.asyncio
    async def test_publish_at_time_rejects_content_platform_mismatch(
        self,
        db_session,
        auth_headers,
        monkeypatch,
    ):
        _patch_async_session(monkeypatch, db_session)
        user = await _current_user(db_session)
        product = await _add_product(db_session, user.id, "Platform mismatch product")
        content = ImageTextContent(
            product_id=product.id,
            platform="xhs",
            title="Scheduled content",
            body="Body",
            image_urls='["image.jpg"]',
            status="scheduled",
        )
        db_session.add(content)
        await db_session.commit()
        await db_session.refresh(content)

        scheduler = ContentScheduler()
        result = await scheduler.publish_at_time(
            product_id=product.id,
            platform="doudian",
            content_type="image_text",
            content_id=content.id,
        )

        assert result["success"] is False
        assert "platform" in result["error"]


class TestConstants:
    def test_daily_limits(self):
        assert DAILY_LIMITS["doudian"] == 4
        assert DAILY_LIMITS["xhs"] == 4
        assert DAILY_LIMITS["pinduoduo"] == 3

    def test_content_batch(self):
        assert CONTENT_BATCH["image_text"] == 10
        assert CONTENT_BATCH["video"] == 1
