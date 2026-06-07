from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from jvlang.uploader import doudian_image_text_publisher_v2 as publisher


class _FakeAsyncPlaywright:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeLocator:
    @property
    def first(self):
        return self

    async def wait_for(self, *args, **kwargs):
        return None

    async def text_content(self):
        return "发布"

    async def click(self):
        return None


class _FakePage:
    def __init__(self):
        self.screenshot = AsyncMock()
        self._locator = _FakeLocator()

    def locator(self, selector):
        return self._locator


@pytest.mark.asyncio
async def test_doudian_image_text_publish_closes_isolated_browser_on_success(tmp_path, monkeypatch):
    state_file = tmp_path / "doudian_state.json"
    state_file.write_text('{"cookies": [], "origins": []}', encoding="utf-8")
    image_file = tmp_path / "image.jpg"
    image_file.write_bytes(b"fake-image")

    page = _FakePage()
    context = SimpleNamespace(
        new_page=AsyncMock(return_value=page),
        close=AsyncMock(),
    )
    browser = SimpleNamespace(close=AsyncMock())
    open_context = AsyncMock(return_value=(browser, context))

    monkeypatch.setattr(publisher, "async_playwright", lambda: _FakeAsyncPlaywright())
    monkeypatch.setattr(publisher, "open_isolated_task_context", open_context)
    monkeypatch.setattr(publisher, "force_page_foreground", AsyncMock())
    monkeypatch.setattr(publisher, "_navigate", AsyncMock(return_value=True))
    monkeypatch.setattr(publisher, "_open_drawer", AsyncMock(return_value=True))
    monkeypatch.setattr(publisher, "_select_nolink_card", AsyncMock(return_value=True))
    monkeypatch.setattr(publisher, "_upload_images", AsyncMock(return_value=1))
    monkeypatch.setattr(publisher, "_fill_title", AsyncMock())
    monkeypatch.setattr(publisher, "_fill_body", AsyncMock())
    monkeypatch.setattr(publisher, "_select_music", AsyncMock(return_value=True))
    monkeypatch.setattr(publisher, "_pick_music_keyword", lambda keyword="": "music")
    monkeypatch.setattr(publisher.asyncio, "sleep", AsyncMock())

    result = await publisher.publish(
        title="title",
        content="content",
        images=[str(image_file)],
        state_file=str(state_file),
        browser_mode="foreground",
    )

    assert result["ok"] is True
    open_context.assert_awaited_once()
    assert open_context.await_args.kwargs["foreground"] is True
    context.close.assert_awaited_once()
    browser.close.assert_awaited_once()
