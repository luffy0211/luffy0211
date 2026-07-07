import importlib
import types
from unittest.mock import AsyncMock, MagicMock

import pytest

from jvlang.agent_rpc.rpc_upload_batch import (
    DOUDIAN_LIST_TABS,
    _extract_current_page_product_id,
    _extract_doudian_current_page_product_id,
    _extract_platform_product_id,
    _extract_pinduoduo_goods_id_from_url,
    _force_foreground_page,
    _is_3e3e_hot_item,
    _open_upload_browser,
)
from jvlang.agent_rpc import rpc_upload_batch as upload_rpc

upload_rpc = importlib.import_module("jvlang.agent_rpc.rpc_upload_batch")


def test_apply_doudian_stock_overrides_forces_spot_stock_only():
    module = types.SimpleNamespace(
        DEFAULT_STOCK="100",
        DEFAULT_SPOT_STOCK="100",
        SPOT_STOCK="100",
        DEFAULT_PRESALE_STOCK="0",
        PRESALE_STOCK="0",
    )

    upload_rpc._apply_doudian_stock_overrides(module)

    assert module.DEFAULT_STOCK == "0"
    assert module.DEFAULT_SPOT_STOCK == "0"
    assert module.SPOT_STOCK == "0"
    assert module.DEFAULT_PRESALE_STOCK == "100"
    assert module.PRESALE_STOCK == "100"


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


def test_extract_pinduoduo_goods_id_from_url_prefers_goods_id():
    url = "https://mms.pinduoduo.com/goods/goods_add/index?type=add&id=193172284427&goods_id=962165676543"

    assert _extract_pinduoduo_goods_id_from_url(url) == "962165676543"


@pytest.mark.asyncio
async def test_extract_current_page_product_id_returns_visible_id():
    page = MagicMock()
    page.wait_for_timeout = AsyncMock()
    page.evaluate = AsyncMock(return_value={"productId": "1234567890", "source": "global-label"})

    result = await _extract_current_page_product_id(
        page,
        {"sale_title": "Test Sale Title", "title": "Fallback Title"},
        "qianniu",
    )

    assert result == "1234567890"
    page.wait_for_timeout.assert_awaited_once_with(3000)
    args = page.evaluate.await_args.args[1]
    assert args == [["Test Sale Title", "Fallback Title"], "qianniu"]


class _DoudianListPage:
    def __init__(self, *, review_id: str = "", all_id: str = ""):
        self.url = "https://fxg.jinritemai.com/ffa/g/list"
        self.review_id = review_id
        self.all_id = all_id
        self.active_tab = ""
        self.clicked_tabs = []
        self.wait_for_timeout = AsyncMock()

    async def reload(self, *args, **kwargs):
        return None

    async def evaluate(self, script, arg=None):
        if "tabText" in script:
            self.active_tab = arg
            self.clicked_tabs.append(arg)
            return True
        if "first-row-not-found" in script:
            if self.active_tab == DOUDIAN_LIST_TABS[4]:
                return {"productId": self.review_id, "source": "first-row-label" if self.review_id else "first-row-not-found"}
            if self.active_tab == DOUDIAN_LIST_TABS[0]:
                return {"productId": self.all_id, "source": "first-row-label" if self.all_id else "first-row-not-found"}
            return {"productId": "", "source": "first-row-not-found"}
        if "titleCandidates" in script:
            return {"productId": "", "source": "not-found"}
        return ""


@pytest.mark.asyncio
async def test_extract_doudian_product_id_prefers_review_first_row(monkeypatch):
    monkeypatch.setattr(upload_rpc, "_cache_doudian_post_submit_url", lambda *args, **kwargs: None)
    page = _DoudianListPage(review_id="361234567890", all_id="369999999999")

    result = await _extract_doudian_current_page_product_id(page, {"title": "Some Product"})

    assert result == "361234567890"
    assert page.clicked_tabs == [DOUDIAN_LIST_TABS[4]]


@pytest.mark.asyncio
async def test_extract_doudian_product_id_falls_back_to_all_first_row(monkeypatch):
    monkeypatch.setattr(upload_rpc, "_cache_doudian_post_submit_url", lambda *args, **kwargs: None)
    page = _DoudianListPage(review_id="", all_id="369999999999")

    result = await _extract_doudian_current_page_product_id(page, {"title": "Some Product"})

    assert result == "369999999999"
    assert page.clicked_tabs == [DOUDIAN_LIST_TABS[4], DOUDIAN_LIST_TABS[0]]


@pytest.mark.asyncio
async def test_extract_platform_product_id_uses_current_page_before_list(monkeypatch):
    page = MagicMock()
    context = MagicMock()
    context.new_page = AsyncMock()
    current_page_id = AsyncMock(return_value="9876543210")
    monkeypatch.setattr(upload_rpc, "_extract_current_page_product_id", current_page_id)

    result = await _extract_platform_product_id(
        page,
        context,
        "qianniu_state.json",
        "qianniu",
        {"title": "Visible Product"},
        "https://myseller.taobao.com/home.htm/SellManage/on_sale",
        None,
    )

    assert result == "9876543210"
    current_page_id.assert_awaited_once_with(page, {"title": "Visible Product"}, "qianniu", False)
    context.new_page.assert_not_called()


@pytest.mark.asyncio
async def test_extract_platform_product_id_pinduoduo_uses_edit_url_before_list():
    page = MagicMock()
    page.url = "https://mms.pinduoduo.com/goods/goods_add/index?type=add&id=193172284427&goods_id=962165676543"
    page.wait_for_timeout = AsyncMock()
    context = MagicMock()
    context.new_page = AsyncMock()

    result = await _extract_platform_product_id(
        page,
        context,
        "pinduoduo_state.json",
        "pinduoduo",
        {"title": "PDD Product"},
        "https://mms.pinduoduo.com/goods/goods_list",
        None,
    )

    assert result == "962165676543"
    context.new_page.assert_not_called()


@pytest.mark.asyncio
async def test_extract_platform_product_id_pinduoduo_falls_back_to_list_page():
    page = MagicMock()
    page.url = "https://mms.pinduoduo.com/goods/goods_add/index?type=add&id=193172284427"
    page.wait_for_timeout = AsyncMock()
    context = MagicMock()
    list_page = MagicMock()
    list_page.goto = AsyncMock()
    list_page.wait_for_timeout = AsyncMock()
    list_page.evaluate = AsyncMock(return_value="1054825791999")
    list_page.close = AsyncMock()
    context.new_page = AsyncMock(return_value=list_page)

    result = await _extract_platform_product_id(
        page,
        context,
        "pinduoduo_state.json",
        "pinduoduo",
        {"title": "PDD Product"},
        "https://mms.pinduoduo.com/goods/goods_list",
        None,
    )

    assert result == "1054825791999"
    context.new_page.assert_awaited_once()
    list_page.goto.assert_awaited_once()
    list_page.close.assert_awaited_once()
