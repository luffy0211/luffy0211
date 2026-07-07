from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jvlang.agent_rpc.task_browser import (
    force_page_foreground,
    open_isolated_task_context,
)


@pytest.mark.asyncio
async def test_task_browser_force_page_foreground_moves_exact_window():
    client = MagicMock()
    client.send = AsyncMock(side_effect=[{"windowId": 21}, None])
    client.detach = AsyncMock()
    page = MagicMock()
    page.context.new_cdp_session = AsyncMock(return_value=client)
    page.evaluate = AsyncMock()
    page.bring_to_front = AsyncMock()
    page.wait_for_timeout = AsyncMock()

    await force_page_foreground(page, "tracking")

    client.send.assert_any_await("Browser.getWindowForTarget")
    client.send.assert_any_await(
        "Browser.setWindowBounds",
        {
            "windowId": 21,
            "bounds": {
                "windowState": "normal",
                "left": 0,
                "top": 0,
                "width": 1920,
                "height": 1040,
            },
        },
    )
    assert "window.focus()" in page.evaluate.await_args.args[0]
    page.bring_to_front.assert_awaited_once()


@pytest.mark.asyncio
async def test_task_browser_foreground_uses_shared_isolated_context():
    context = MagicMock()
    shared_browser = MagicMock()
    shared_browser.new_isolated_context = AsyncMock(return_value=context)
    browser = MagicMock()
    browser.new_context = AsyncMock(return_value=context)
    playwright = MagicMock()
    playwright.chromium.launch = AsyncMock(return_value=browser)

    with patch("jvlang.agent_rpc.task_browser.launch_browser", AsyncMock(return_value=shared_browser)) as shared_launch:
        result = await open_isolated_task_context(
            playwright,
            channel="msedge",
            state_file="state.json",
            foreground=True,
            no_viewport=True,
        )

    assert result[0] is shared_browser
    assert result[1]._context is context
    assert result[1]._foreground is True
    playwright.chromium.launch.assert_not_awaited()
    shared_launch.assert_awaited_once_with(
        playwright,
        channel="msedge",
        foreground=False,
        headless=True,
    )
    shared_browser.new_isolated_context.assert_awaited_once_with(
        no_viewport=True,
        storage_state="state.json",
    )
