"""v1.1.0 新架构的 browser 测试：BrowserSession 单例 + shim。"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from jvlang.utils.browser import (
    BrowserSession,
    launch_browser,
    create_context,
    handle_popups,
    check_login_state,
    DEFAULT_BROWSER_ARGS,
    BROWSER_ARGS_SAFE,
    CDP_CONNECT_TIMEOUT_SECONDS,
    DEFAULT_USER_AGENT,
    _CompatBrowser,
    _CompatContext,
    _IsolatedContext,
    force_page_foreground,
    open_isolated_task_context,
    _pick_free_port,
)


# ── BrowserSession singleton ──


@pytest.mark.asyncio
async def test_browser_session_get_returns_singleton():
    """BrowserSession.get() 多次调用必须返回同一实例。"""
    BrowserSession._instance = None
    fake_ctx = MagicMock()

    async def fake_start(self):
        self._ctx = fake_ctx
        self._mode = "persistent"

    with patch.object(BrowserSession, "_start", fake_start):
        s1 = await BrowserSession.get()
        s2 = await BrowserSession.get()
    assert s1 is s2
    assert s1.context is fake_ctx
    assert s1.mode == "persistent"
    BrowserSession._instance = None


@pytest.mark.asyncio
async def test_fallback_cdp_cleans_profile_owners_before_launch():
    session = BrowserSession()
    fake_ctx = MagicMock()
    fake_browser = MagicMock()
    fake_browser.contexts = [fake_ctx]
    fake_chromium = MagicMock()
    fake_chromium.connect_over_cdp = AsyncMock(return_value=fake_browser)
    session._pw = MagicMock()
    session._pw.chromium = fake_chromium
    session._check_profile_owners = MagicMock(return_value=["1234"])
    session._force_kill_profile_owners = AsyncMock()
    session._attach_death_watch = MagicMock()

    with patch("jvlang.utils.browser._find_edge_exe", return_value="C:/Edge/msedge.exe"), \
         patch("jvlang.utils.browser._pick_free_port", return_value=12345), \
         patch("jvlang.utils.browser._kill_port_owner", AsyncMock()) as kill_port, \
         patch("jvlang.utils.browser.subprocess.Popen"), \
         patch("jvlang.utils.browser.asyncio.sleep", AsyncMock()), \
         patch.dict("jvlang.utils.browser.os.environ", {"JVLANG_SHOW_BROWSER": "1"}):
        await session._fallback_cdp()

    session._force_kill_profile_owners.assert_awaited_once()
    kill_port.assert_awaited_once_with(9222)
    fake_chromium.connect_over_cdp.assert_awaited_once_with("http://127.0.0.1:12345")
    assert session.context is fake_ctx
    assert session.mode == "cdp"


# ── launch_browser shim ──


@pytest.mark.asyncio
async def test_launch_browser_returns_compat_wrapper():
    """默认路径返回 _CompatBrowser，不会真启 playwright。"""
    fake_session = MagicMock()
    fake_session.context = MagicMock()
    fake_session.mode = "persistent"
    fake_session.ensure_alive = AsyncMock()
    fake_session.show = AsyncMock()
    fake_session.hide = AsyncMock()
    fake_session.hide = AsyncMock()

    with patch(
        "jvlang.utils.browser.BrowserSession.get", AsyncMock(return_value=fake_session)
    ), patch("jvlang.utils.browser.asyncio.sleep", AsyncMock()):
        result = await launch_browser(None, channel="msedge")

    assert isinstance(result, _CompatBrowser)
    assert len(result.contexts) == 1
    assert isinstance(result.contexts[0], _CompatContext)
    fake_session.ensure_alive.assert_awaited_once()
    fake_session.show.assert_awaited_once()
    fake_session.hide.assert_not_awaited()


@pytest.mark.asyncio
async def test_launch_browser_close_is_noop():
    """shim.close() 不能关真实 Edge（单例由 BrowserSession 管）。"""
    fake_session = MagicMock()
    fake_session.context = MagicMock()
    fake_session.mode = "persistent"
    fake_session.ensure_alive = AsyncMock()
    fake_session.show = AsyncMock()
    fake_session.hide = AsyncMock()

    with patch(
        "jvlang.utils.browser.BrowserSession.get", AsyncMock(return_value=fake_session)
    ), patch("jvlang.utils.browser.asyncio.sleep", AsyncMock()):
        browser = await launch_browser()

    await browser.close()
    fake_session._teardown = AsyncMock()
    fake_session._teardown.assert_not_called()
    fake_session.show.assert_awaited_once()
    fake_session.hide.assert_not_awaited()


@pytest.mark.asyncio
async def test_launch_browser_foreground_marks_session_and_shows():
    fake_session = MagicMock()
    fake_session.context = MagicMock()
    fake_session.mode = "persistent"
    fake_session.ensure_alive = AsyncMock()
    fake_session.show = AsyncMock()
    fake_session.hide = AsyncMock()

    with patch(
        "jvlang.utils.browser.BrowserSession.get", AsyncMock(return_value=fake_session)
    ), patch("jvlang.utils.browser.asyncio.sleep", AsyncMock()):
        await launch_browser(None, channel="msedge", foreground=True)

    assert fake_session._foreground_requested is True
    fake_session.show.assert_awaited_once()
    fake_session.hide.assert_not_awaited()


@pytest.mark.asyncio
async def test_launch_browser_non_headless_defaults_to_foreground():
    fake_session = MagicMock()
    fake_session.context = MagicMock()
    fake_session.mode = "persistent"
    fake_session.ensure_alive = AsyncMock()
    fake_session.show = AsyncMock()
    fake_session.hide = AsyncMock()

    with patch(
        "jvlang.utils.browser.BrowserSession.get", AsyncMock(return_value=fake_session)
    ), patch("jvlang.utils.browser.asyncio.sleep", AsyncMock()):
        await launch_browser(None, channel="msedge", headless=False)

    assert fake_session._foreground_requested is True
    fake_session.show.assert_awaited_once()


@pytest.mark.asyncio
async def test_launch_browser_headless_does_not_force_foreground():
    fake_session = MagicMock()
    fake_session.context = MagicMock()
    fake_session.mode = "persistent"
    fake_session.ensure_alive = AsyncMock()
    fake_session.show = AsyncMock()
    fake_session.hide = AsyncMock()

    with patch(
        "jvlang.utils.browser.BrowserSession.get", AsyncMock(return_value=fake_session)
    ), patch("jvlang.utils.browser.asyncio.sleep", AsyncMock()):
        await launch_browser(None, channel="msedge", headless=True)

    assert fake_session._foreground_requested is False
    fake_session.show.assert_not_awaited()
    fake_session.hide.assert_awaited_once()


@pytest.mark.asyncio
async def test_compat_context_close_is_noop():
    """rpc handler 里 await context.close() 不能关掉真实 BrowserSession ctx。"""
    real_ctx = MagicMock()
    real_ctx.close = AsyncMock()
    fake_session = MagicMock()
    fake_session.context = real_ctx
    fake_session.ensure_alive = AsyncMock()

    proxy = _CompatContext(fake_session)
    await proxy.close()

    real_ctx.close.assert_not_called()


@pytest.mark.asyncio
async def test_compat_context_dynamic_forwarding_after_swap():
    """底层 ctx 被 swap 后，代理的调用必须落到新 ctx（自愈）。"""
    ctx_v1 = MagicMock()
    ctx_v2 = MagicMock()
    ctx_v2.new_page = AsyncMock(return_value="page-on-v2")
    fake_session = MagicMock()
    fake_session.context = ctx_v1
    fake_session.ensure_alive = AsyncMock()

    proxy = _CompatContext(fake_session)
    fake_session.context = ctx_v2  # swap
    page = await proxy.new_page()
    assert page == "page-on-v2"


# ── create_context shim ──


@pytest.mark.asyncio
async def test_compat_context_new_page_brings_foreground_page_on_screen():
    page = MagicMock()
    real_ctx = MagicMock()
    real_ctx.new_page = AsyncMock(return_value=page)
    fake_session = MagicMock()
    fake_session.context = real_ctx
    fake_session.ensure_alive = AsyncMock()
    fake_session._foreground_requested = True
    fake_session._show_page = AsyncMock()

    proxy = _CompatContext(fake_session)
    result = await proxy.new_page()

    assert result is page
    fake_session._show_page.assert_awaited_once_with(page)


@pytest.mark.asyncio
async def test_browser_session_show_page_moves_exact_cdp_window():
    session = BrowserSession()
    session._user_data_dir = "profile"
    client = MagicMock()
    client.send = AsyncMock(side_effect=[{"windowId": 99}, None])
    client.detach = AsyncMock()
    page = MagicMock()
    page.context.new_cdp_session = AsyncMock(return_value=client)
    page.evaluate = AsyncMock()
    page.bring_to_front = AsyncMock()

    with patch("jvlang.utils.browser._bring_browser_to_foreground"):
        await session._show_page(page)

    client.send.assert_any_await("Browser.getWindowForTarget")
    client.send.assert_any_await(
        "Browser.setWindowBounds",
        {
            "windowId": 99,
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


@pytest.mark.asyncio
async def test_force_page_foreground_moves_exact_cdp_window():
    client = MagicMock()
    client.send = AsyncMock(side_effect=[{"windowId": 12}, None])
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
            "windowId": 12,
            "bounds": {
                "windowState": "normal",
                "left": 0,
                "top": 0,
                "width": 1920,
                "height": 1040,
            },
        },
    )
    script = page.evaluate.await_args.args[0]
    assert "window.moveTo(0, 0)" in script
    assert "window.focus()" in script
    page.bring_to_front.assert_awaited_once()


@pytest.mark.asyncio
async def test_isolated_context_new_page_brings_foreground_page_on_screen():
    client = MagicMock()
    client.send = AsyncMock(side_effect=[{"windowId": 13}, None])
    client.detach = AsyncMock()
    page = MagicMock()
    page.context.new_cdp_session = AsyncMock(return_value=client)
    page.evaluate = AsyncMock()
    page.bring_to_front = AsyncMock()
    page.wait_for_timeout = AsyncMock()
    real_ctx = MagicMock()
    real_ctx.new_page = AsyncMock(return_value=page)
    fake_session = MagicMock()
    fake_session._foreground_requested = True
    fake_session._show_page = AsyncMock()

    proxy = _IsolatedContext(real_ctx, fake_session)
    result = await proxy.new_page()

    assert result is page
    fake_session._show_page.assert_not_called()
    page.bring_to_front.assert_awaited_once()


@pytest.mark.asyncio
async def test_open_isolated_task_context_foreground_uses_dedicated_browser():
    context = MagicMock()
    browser = MagicMock()
    browser.new_context = AsyncMock(return_value=context)
    playwright = MagicMock()
    playwright.chromium.launch = AsyncMock(return_value=browser)

    with patch("jvlang.utils.browser.launch_browser", AsyncMock()) as shared_launch:
        result = await open_isolated_task_context(
            playwright,
            channel="msedge",
            state_file="state.json",
            foreground=True,
            no_viewport=True,
        )

    assert result == (browser, context)
    playwright.chromium.launch.assert_awaited_once()
    launch_kwargs = playwright.chromium.launch.await_args.kwargs
    assert launch_kwargs["channel"] == "msedge"
    assert launch_kwargs["headless"] is False
    assert "--window-position=0,0" in launch_kwargs["args"]
    browser.new_context.assert_awaited_once_with(
        no_viewport=True,
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        user_agent=DEFAULT_USER_AGENT,
        storage_state="state.json",
    )
    shared_launch.assert_not_awaited()


@pytest.mark.asyncio
async def test_open_isolated_task_context_background_uses_shared_browser():
    context = MagicMock()
    browser = MagicMock()
    browser.new_isolated_context = AsyncMock(return_value=context)
    playwright = MagicMock()
    shared_launch = AsyncMock(return_value=browser)

    with patch("jvlang.utils.browser.launch_browser", shared_launch):
        result = await open_isolated_task_context(
            playwright,
            channel="msedge",
            state_file="state.json",
            foreground=False,
            no_viewport=True,
        )

    assert result == (browser, context)
    shared_launch.assert_awaited_once_with(playwright, channel="msedge", foreground=False)
    browser.new_isolated_context.assert_awaited_once_with(
        storage_state="state.json",
        no_viewport=True,
    )


@pytest.mark.asyncio
async def test_new_isolated_context_foreground_uses_dedicated_browser():
    real_ctx = MagicMock()
    owned_browser = MagicMock()
    owned_browser.new_context = AsyncMock(return_value=real_ctx)
    fake_pw = MagicMock()
    fake_pw.chromium.launch = AsyncMock(return_value=owned_browser)
    fake_session = MagicMock()
    fake_session.context = MagicMock()
    fake_session.ensure_alive = AsyncMock()
    fake_session._foreground_requested = True
    fake_session._pw = fake_pw
    fake_session._channel = "msedge"

    browser = _CompatBrowser(fake_session)
    context = await browser.new_isolated_context(storage_state="state.json", no_viewport=True)

    assert isinstance(context, _IsolatedContext)
    fake_pw.chromium.launch.assert_awaited_once()
    launch_kwargs = fake_pw.chromium.launch.await_args.kwargs
    assert launch_kwargs["headless"] is False
    assert "--window-position=0,0" in launch_kwargs["args"]
    owned_browser.new_context.assert_awaited_once()


@pytest.mark.asyncio
async def test_isolated_context_new_page_hides_background_page():
    page = MagicMock()
    page.evaluate = AsyncMock()
    real_ctx = MagicMock()
    real_ctx.new_page = AsyncMock(return_value=page)
    fake_session = MagicMock()
    fake_session._foreground_requested = False
    fake_session._set_page_window_bounds = AsyncMock()

    proxy = _IsolatedContext(real_ctx, fake_session)
    result = await proxy.new_page()

    assert result is page
    fake_session._set_page_window_bounds.assert_awaited_once_with(
        page, left=-32000, top=-32000, width=1920, height=1040
    )
    page.evaluate.assert_awaited_once_with("() => window.moveTo(-32000, -32000)")


@pytest.mark.asyncio
async def test_create_context_returns_singleton_context():
    """对 _CompatBrowser 走单例，不再 new_context。"""
    fake_ctx = MagicMock()
    fake_session = MagicMock()
    fake_session.context = fake_ctx
    fake_session.ensure_alive = AsyncMock()
    fake_session.migrate_legacy_state = AsyncMock()

    compat = _CompatBrowser(fake_session)
    result = await create_context(compat, state_file=None)

    assert isinstance(result, _CompatContext)
    # 通过代理调用透传到真 ctx
    fake_ctx.new_page = AsyncMock(return_value="page-proxy")
    page = await result.new_page()
    assert page == "page-proxy"
    fake_session.migrate_legacy_state.assert_not_called()


@pytest.mark.asyncio
async def test_create_context_triggers_state_migration(tmp_path):
    """有 state_file 时触发一次迁移。"""
    state = tmp_path / "s.json"
    state.write_text('{"cookies":[], "origins":[]}', encoding="utf-8")

    fake_ctx = MagicMock()
    fake_session = MagicMock()
    fake_session.context = fake_ctx
    fake_session.ensure_alive = AsyncMock()
    fake_session.migrate_legacy_state = AsyncMock()

    compat = _CompatBrowser(fake_session)
    await create_context(compat, state_file=str(state))

    fake_session.migrate_legacy_state.assert_awaited_once_with(str(state), force=True)


@pytest.mark.asyncio
async def test_create_context_stealth_path_uses_new_context():
    """stealth 返回的 Browser 对象走 new_context（原逻辑保留）。"""
    mock_browser = MagicMock()
    mock_context = MagicMock()
    mock_browser.new_context = AsyncMock(return_value=mock_context)

    result = await create_context(mock_browser, no_viewport=False)

    kw = mock_browser.new_context.call_args[1]
    assert kw["viewport"] == {"width": 1920, "height": 1080}
    assert kw["locale"] == "zh-CN"
    assert kw["user_agent"] == DEFAULT_USER_AGENT
    assert result is mock_context


# ── handle_popups ──


@pytest.mark.asyncio
async def test_handle_popups_found_and_clicked():
    mock_page = MagicMock()
    mock_page.evaluate = AsyncMock(side_effect=[True, False])
    await handle_popups(mock_page, max_attempts=3)
    assert mock_page.evaluate.call_count == 2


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


@pytest.mark.asyncio
async def test_check_login_state_failure():
    mock_page = MagicMock()
    mock_page.goto = AsyncMock()
    mock_page.wait_for_selector = AsyncMock(side_effect=Exception("timeout"))
    result = await check_login_state(mock_page, "https://example.com", ".logged-in")
    assert result is False


# ── Constants ──


def test_safe_args_excludes_fragile_flags():
    """v1.1.0 BROWSER_ARGS_SAFE 剔除与 --start-maximized 冲突或 Windows 无效的 flag。"""
    assert "--start-maximized" in BROWSER_ARGS_SAFE
    assert "--disable-blink-features=AutomationControlled" in BROWSER_ARGS_SAFE
    assert "--no-first-run" in BROWSER_ARGS_SAFE
    assert "--no-sandbox" not in BROWSER_ARGS_SAFE
    assert "--window-size=1920,1080" not in BROWSER_ARGS_SAFE


def test_default_browser_args_alias_still_exported():
    """DEFAULT_BROWSER_ARGS 为向后兼容别名。"""
    assert DEFAULT_BROWSER_ARGS is BROWSER_ARGS_SAFE


def test_default_user_agent():
    assert isinstance(DEFAULT_USER_AGENT, str)
    assert "Chrome" in DEFAULT_USER_AGENT


def test_cdp_connect_timeout_is_short_for_agent_startup():
    assert CDP_CONNECT_TIMEOUT_SECONDS <= 15


# ── 工具函数 ──


def test_pick_free_port_returns_int():
    p = _pick_free_port(default=54321)
    assert isinstance(p, int) and p > 0
