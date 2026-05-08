import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from jvlang.utils.browser import (
    launch_browser,
    create_context,
    handle_popups,
    check_login_state,
    DEFAULT_BROWSER_ARGS,
    DEFAULT_USER_AGENT,
    POPUP_JS,
)


# ── launch_browser ──


@pytest.mark.asyncio
async def test_launch_browser_default_args():
    mock_playwright = MagicMock()
    mock_browser = MagicMock()
    mock_playwright.chromium.launch = AsyncMock(return_value=mock_browser)

    result = await launch_browser(mock_playwright)

    call_kwargs = mock_playwright.chromium.launch.call_args[1]
    assert call_kwargs["channel"] == "msedge"
    assert call_kwargs["headless"] is False
    assert call_kwargs["args"] == DEFAULT_BROWSER_ARGS
    assert result is mock_browser


@pytest.mark.asyncio
async def test_launch_browser_custom_args():
    mock_playwright = MagicMock()
    mock_browser = MagicMock()
    mock_playwright.chromium.launch = AsyncMock(return_value=mock_browser)
    custom_args = ["--kiosk"]

    result = await launch_browser(mock_playwright, args=custom_args, headless=True)

    call_kwargs = mock_playwright.chromium.launch.call_args[1]
    assert call_kwargs["args"] == custom_args
    assert call_kwargs["headless"] is True
    assert result is mock_browser


@pytest.mark.asyncio
async def test_launch_browser_custom_channel():
    mock_playwright = MagicMock()
    mock_browser = MagicMock()
    mock_playwright.chromium.launch = AsyncMock(return_value=mock_browser)

    await launch_browser(mock_playwright, channel="chrome")

    call_kwargs = mock_playwright.chromium.launch.call_args[1]
    assert call_kwargs["channel"] == "chrome"


# ── create_context ──


@pytest.mark.asyncio
async def test_create_context_with_state_file():
    mock_browser = MagicMock()
    mock_context = MagicMock()
    mock_browser.new_context = AsyncMock(return_value=mock_context)

    result = await create_context(mock_browser, state_file="/path/to/state.json")

    call_kwargs = mock_browser.new_context.call_args[1]
    assert call_kwargs["storage_state"] == "/path/to/state.json"
    assert call_kwargs["user_agent"] == DEFAULT_USER_AGENT
    assert result is mock_context


@pytest.mark.asyncio
async def test_create_context_no_viewport():
    mock_browser = MagicMock()
    mock_context = MagicMock()
    mock_browser.new_context = AsyncMock(return_value=mock_context)

    await create_context(mock_browser, no_viewport=True)

    call_kwargs = mock_browser.new_context.call_args[1]
    assert call_kwargs["no_viewport"] is True
    assert "viewport" not in call_kwargs
    assert "locale" not in call_kwargs


@pytest.mark.asyncio
async def test_create_context_default_viewport():
    mock_browser = MagicMock()
    mock_context = MagicMock()
    mock_browser.new_context = AsyncMock(return_value=mock_context)

    await create_context(mock_browser)

    call_kwargs = mock_browser.new_context.call_args[1]
    assert call_kwargs["viewport"] == {"width": 1920, "height": 1080}
    assert call_kwargs["locale"] == "zh-CN"
    assert call_kwargs["timezone_id"] == "Asia/Shanghai"
    assert call_kwargs["extra_http_headers"] == {"Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
    assert call_kwargs["user_agent"] == DEFAULT_USER_AGENT


@pytest.mark.asyncio
async def test_create_context_custom_user_agent():
    mock_browser = MagicMock()
    mock_context = MagicMock()
    mock_browser.new_context = AsyncMock(return_value=mock_context)

    await create_context(mock_browser, user_agent="MyAgent/1.0")

    call_kwargs = mock_browser.new_context.call_args[1]
    assert call_kwargs["user_agent"] == "MyAgent/1.0"


# ── handle_popups ──


@pytest.mark.asyncio
async def test_handle_popups_found_and_clicked():
    mock_page = MagicMock()
    mock_page.evaluate = AsyncMock(side_effect=[True, False])

    await handle_popups(mock_page, max_attempts=3)

    assert mock_page.evaluate.call_count == 2
    mock_page.evaluate.assert_any_call(POPUP_JS)


@pytest.mark.asyncio
async def test_handle_popups_none_found():
    mock_page = MagicMock()
    mock_page.evaluate = AsyncMock(return_value=False)

    await handle_popups(mock_page, max_attempts=3)

    mock_page.evaluate.assert_called_once_with(POPUP_JS)


@pytest.mark.asyncio
async def test_handle_popups_exception_handled():
    mock_page = MagicMock()
    mock_page.evaluate = AsyncMock(side_effect=Exception("JS error"))

    await handle_popups(mock_page)

    mock_page.evaluate.assert_called_once()


# ── check_login_state ──


@pytest.mark.asyncio
async def test_check_login_state_success():
    mock_page = MagicMock()
    mock_page.goto = AsyncMock()
    mock_page.wait_for_selector = AsyncMock()

    result = await check_login_state(mock_page, "https://example.com", ".logged-in")

    assert result is True
    mock_page.goto.assert_called_once_with(
        "https://example.com", wait_until="domcontentloaded", timeout=30000
    )
    mock_page.wait_for_selector.assert_called_once_with(".logged-in", timeout=10000)


@pytest.mark.asyncio
async def test_check_login_state_failure():
    mock_page = MagicMock()
    mock_page.goto = AsyncMock()
    mock_page.wait_for_selector = AsyncMock(side_effect=Exception("timeout"))

    result = await check_login_state(mock_page, "https://example.com", ".logged-in")

    assert result is False


@pytest.mark.asyncio
async def test_check_login_state_custom_timeout():
    mock_page = MagicMock()
    mock_page.goto = AsyncMock()
    mock_page.wait_for_selector = AsyncMock()

    await check_login_state(mock_page, "https://example.com", ".logged-in", timeout=5000)

    mock_page.wait_for_selector.assert_called_once_with(".logged-in", timeout=5000)


# ── Constants ──


def test_default_browser_args():
    assert "--start-maximized" in DEFAULT_BROWSER_ARGS
    assert "--disable-blink-features=AutomationControlled" in DEFAULT_BROWSER_ARGS
    assert "--disable-dev-shm-usage" in DEFAULT_BROWSER_ARGS
    assert "--no-sandbox" in DEFAULT_BROWSER_ARGS


def test_default_user_agent():
    assert isinstance(DEFAULT_USER_AGENT, str)
    assert len(DEFAULT_USER_AGENT) > 0
    assert "Chrome" in DEFAULT_USER_AGENT
