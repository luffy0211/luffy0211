"""Tests for services/notify_service.py — event building, subscribe/unsubscribe."""
import asyncio
import pytest
from jvlang.services.notify_service import (
    _build_event,
    subscribe,
    unsubscribe,
    _subscribers,
    send,
    notify_hot_product,
    notify_delist,
    notify_error,
    notify_dispatch_fallback,
    NOTIFY_FEISHU,
    NOTIFY_FRONTEND,
)


class TestBuildEvent:
    def test_has_required_fields(self):
        event = _build_event("test_type", "Test Title", "Test message", level="info", data={"k": "v"})
        assert event["type"] == "test_type"
        assert event["title"] == "Test Title"
        assert event["message"] == "Test message"
        assert event["level"] == "info"
        assert event["data"] == {"k": "v"}
        assert "timestamp" in event

    def test_default_level_info(self):
        event = _build_event("x", "y", "z")
        assert event["level"] == "info"

    def test_default_data_empty_dict(self):
        event = _build_event("x", "y", "z")
        assert event["data"] == {}


class TestSubscribeUnsubscribe:
    def test_subscribe_returns_id_and_queue(self):
        sub_id, queue = subscribe()
        assert isinstance(sub_id, int)
        assert isinstance(queue, asyncio.Queue)
        unsubscribe(sub_id)

    def test_unsubscribe_removes_subscriber(self):
        sub_id, queue = subscribe()
        assert sub_id in _subscribers
        unsubscribe(sub_id)
        assert sub_id not in _subscribers

    def test_subscribe_increments_id(self):
        id1, q1 = subscribe()
        id2, q2 = subscribe()
        assert id2 > id1
        unsubscribe(id1)
        unsubscribe(id2)


class TestSendWithoutSubscribers:
    @pytest.mark.asyncio
    async def test_send_returns_results(self):
        result = await send("test", "Test", "Message", level="info")
        assert "frontend" in result
        assert "feishu" in result


class TestNotifyHelpers:
    @pytest.mark.asyncio
    async def test_notify_hot_product(self):
        result = await notify_hot_product(1, "Test Item", 150, {"doudian": 100, "xhs": 50})
        assert "frontend" in result

    @pytest.mark.asyncio
    async def test_notify_delist(self):
        result = await notify_delist(1, "Test Item", 45, {"doudian": 30, "xhs": 15})
        assert "frontend" in result

    @pytest.mark.asyncio
    async def test_notify_error(self):
        result = await notify_error("test_module", "Something went wrong")
        assert "frontend" in result

    @pytest.mark.asyncio
    async def test_notify_dispatch_fallback(self):
        result = await notify_dispatch_fallback("ORD-001", "Test Product", "第12天未发货")
        assert "frontend" in result
