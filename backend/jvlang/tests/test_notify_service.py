"""Tests for services/notify_service.py — event building, subscribe/unsubscribe."""
import asyncio
import pytest
from jvlang.services import notify_service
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
)


@pytest.fixture(autouse=True)
def disable_external_feishu(monkeypatch):
    monkeypatch.setattr(notify_service, "NOTIFY_FEISHU", False)
    monkeypatch.setattr(notify_service, "FEISHU_WEBHOOK_URL", "")
    monkeypatch.setattr(notify_service, "FEISHU_TITLE_PREFIX", "Jvlang")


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


class FakeFeishuResponse:
    def __init__(self, status_code=200, data=None, text=""):
        self.status_code = status_code
        self._data = data if data is not None else {"code": 0, "msg": "success"}
        self.text = text

    def json(self):
        if self._data == "not-json":
            raise ValueError("not json")
        return self._data


class TestFeishu:
    def test_build_feishu_payload_includes_keyword_and_color(self):
        payload = notify_service._build_feishu_payload("Test Title", "Message", "error")

        title = payload["card"]["header"]["title"]["content"]
        content = payload["card"]["elements"][0]["content"]

        assert title.startswith("Jvlang [错误]")
        assert "Jvlang" in content
        assert "业务告警" in content
        assert "时间：" in content
        assert payload["card"]["header"]["template"] == "red"

    def test_feishu_response_ok_accepts_code_zero(self):
        response = FakeFeishuResponse(data={"code": 0, "msg": "success"})
        assert notify_service._feishu_response_ok(response) is True

    def test_feishu_response_ok_rejects_nonzero_code(self):
        response = FakeFeishuResponse(data={"code": 9499, "msg": "keyword not found"})
        assert notify_service._feishu_response_ok(response) is False

    def test_feishu_response_ok_rejects_http_failure(self):
        response = FakeFeishuResponse(status_code=500, data={"code": 0}, text="server error")
        assert notify_service._feishu_response_ok(response) is False

    @pytest.mark.asyncio
    async def test_notify_feishu_posts_keyword_payload(self, monkeypatch):
        captured = {}

        class FakeClient:
            def __init__(self, timeout):
                self.timeout = timeout

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def post(self, url, json):
                captured["url"] = url
                captured["payload"] = json
                return FakeFeishuResponse(data={"code": 0, "msg": "success"})

        monkeypatch.setattr(notify_service, "FEISHU_WEBHOOK_URL", "https://open.feishu.cn/open-apis/bot/v2/hook/test")
        monkeypatch.setattr(notify_service.httpx, "AsyncClient", FakeClient)

        result = await notify_service._notify_feishu("Critical", "Agent offline", "error")

        assert result is True
        assert captured["url"].endswith("/test")
        assert "Jvlang" in captured["payload"]["card"]["header"]["title"]["content"]

    @pytest.mark.asyncio
    async def test_notify_error_accepts_level(self, monkeypatch):
        calls = []

        async def fake_send(event_type, title, message, level="info", data=None):
            calls.append((event_type, title, message, level, data))
            return {"frontend": True, "feishu": True}

        monkeypatch.setattr(notify_service, "send", fake_send)

        result = await notify_service.notify_error("failure_ledger", "monitor warning", level="warning")

        assert result["feishu"] is True
        assert calls[0][0] == "error"
        assert calls[0][3] == "warning"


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
