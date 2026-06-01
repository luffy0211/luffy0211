from unittest.mock import AsyncMock, MagicMock

import pytest

from jvlang.agent_rpc.rpc_upload_batch import (
    _force_foreground_page,
    _is_3e3e_hot_item,
    _open_upload_browser,
)


@pytest.mark.asyncio
async def test_force_foreground_page_moves_and_focuses_page():
    client = MagicMock()
    client.send = AsyncMock(side_effect=[{"windowId": 7}, None])
    client.detach = AsyncMock()
    page = MagicMock()
    page.context.new_cdp_session = AsyncMock(return_value=client)
    page.evaluate = AsyncMock()
    page.bring_to_front = AsyncMock()
    page.wait_for_timeout = AsyncMock()

    await _force_foreground_page(page, "xhs upload")

    script = page.evaluate.await_args.args[0]
    assert "window.moveTo(0, 0)" in script
    assert "window.resizeTo" in script
    assert "window.focus()" in script
    client.send.assert_any_await("Browser.getWindowForTarget")
    client.send.assert_any_await(
        "Browser.setWindowBounds",
        {
            "windowId": 7,
            "bounds": {
                "windowState": "normal",
                "left": 0,
                "top": 0,
                "width": 1920,
                "height": 1040,
            },
        },
    )
    page.bring_to_front.assert_awaited_once()
    page.wait_for_timeout.assert_awaited_once_with(200)


@pytest.mark.asyncio
async def test_force_foreground_page_still_brings_to_front_when_move_fails():
    page = MagicMock()
    page.evaluate = AsyncMock(side_effect=RuntimeError("blocked"))
    page.bring_to_front = AsyncMock()
    page.wait_for_timeout = AsyncMock()

    await _force_foreground_page(page, "xhs upload")

    page.bring_to_front.assert_awaited_once()


@pytest.mark.asyncio
async def test_open_upload_browser_foreground_uses_isolated_visible_browser():
    context = MagicMock()
    browser = MagicMock()
    browser.new_context = AsyncMock(return_value=context)
    playwright = MagicMock()
    playwright.chromium.launch = AsyncMock(return_value=browser)
    launch_browser = AsyncMock()
    create_context = AsyncMock()

    result = await _open_upload_browser(
        playwright,
        "msedge",
        "xhs_state.json",
        True,
        launch_browser,
        create_context,
    )

    assert result == (browser, context)
    playwright.chromium.launch.assert_awaited_once()
    launch_kwargs = playwright.chromium.launch.await_args.kwargs
    assert launch_kwargs["channel"] == "msedge"
    assert launch_kwargs["headless"] is False
    assert "--window-position=0,0" in launch_kwargs["args"]
    assert "--start-maximized" in launch_kwargs["args"]
    browser.new_context.assert_awaited_once_with(
        storage_state="xhs_state.json",
        no_viewport=True,
    )
    launch_browser.assert_not_awaited()
    create_context.assert_not_awaited()


@pytest.mark.asyncio
async def test_open_upload_browser_background_uses_shared_helpers():
    context = MagicMock()
    browser = MagicMock()
    playwright = MagicMock()
    launch_browser = AsyncMock(return_value=browser)
    create_context = AsyncMock(return_value=context)

    result = await _open_upload_browser(
        playwright,
        "msedge",
        "xhs_state.json",
        False,
        launch_browser,
        create_context,
    )

    assert result == (browser, context)
    launch_browser.assert_awaited_once_with(playwright, channel="msedge", foreground=False)
    create_context.assert_awaited_once_with(
        browser,
        state_file="xhs_state.json",
        no_viewport=True,
    )


def test_is_3e3e_hot_item_detects_source_url_and_local_folder():
    assert _is_3e3e_hot_item({"source_url": "https://www.3e3e.cn/product/1"})
    assert _is_3e3e_hot_item({
        "image_path": r"C:\Users\Administrator\Desktop\童装\3e3e_20260601\abc"
    })


def test_is_3e3e_hot_item_ignores_non_3e3e_items():
    assert not _is_3e3e_hot_item({
        "source_url": "https://item.taobao.com/item.htm?id=1",
        "image_path": r"C:\tmp\taobao\abc",
    })
