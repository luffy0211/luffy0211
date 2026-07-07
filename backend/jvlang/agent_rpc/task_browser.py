"""Task-scoped browser helpers for hot-loaded RPC modules."""
import logging

logger = logging.getLogger("agent.rpc_task_browser")

try:
    from utils.browser import BROWSER_ARGS_SAFE, DEFAULT_USER_AGENT, launch_browser
except Exception:  # pragma: no cover - frozen fallback
    BROWSER_ARGS_SAFE = [
        "--start-maximized",
        "--disable-blink-features=AutomationControlled",
        "--disable-backgrounding-occluded-windows",
        "--disable-features=CalculateNativeWinOcclusion,TranslateUI,OptimizationGuideModelDownloading,Translate,DestroyProfileOnBrowserClose",
        "--disable-dev-shm-usage",
        "--disable-infobars",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    DEFAULT_USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
    launch_browser = None


async def force_page_foreground(page, reason: str = ""):
    """Move the exact task page to the visible screen area."""
    client = None
    try:
        client = await page.context.new_cdp_session(page)
        info = await client.send("Browser.getWindowForTarget")
        window_id = info.get("windowId")
        if window_id is not None:
            await client.send(
                "Browser.setWindowBounds",
                {
                    "windowId": window_id,
                    "bounds": {
                        "windowState": "normal",
                        "left": 0,
                        "top": 0,
                        "width": 1920,
                        "height": 1040,
                    },
                },
            )
    except Exception as e:
        logger.debug("[browser] foreground CDP window move skipped (%s): %s", reason, e)
    finally:
        if client is not None:
            try:
                await client.detach()
            except Exception:
                pass
    try:
        await page.evaluate(
            """() => {
                window.moveTo(0, 0);
                window.resizeTo(window.screen?.availWidth || 1920, window.screen?.availHeight || 1040);
                window.focus();
            }"""
        )
    except Exception as e:
        logger.debug("[browser] foreground evaluate skipped (%s): %s", reason, e)
    try:
        await page.bring_to_front()
    except Exception as e:
        logger.debug("[browser] foreground bring_to_front skipped (%s): %s", reason, e)
    try:
        await page.wait_for_timeout(200)
    except Exception:
        pass
    logger.info("[browser] foreground page requested: %s", reason or "page")


class _TaskScopedContext:
    """Keep task contexts isolated while avoiding parallel Edge process launches."""

    def __init__(self, context, foreground: bool):
        self._context = context
        self._foreground = foreground

    async def new_page(self):
        page = await self._context.new_page()
        if self._foreground:
            await force_page_foreground(page, "task context")
        return page

    async def close(self):
        return await self._context.close()

    def __getattr__(self, name):
        return getattr(self._context, name)


async def open_isolated_task_context(
    playwright,
    channel: str = "msedge",
    state_file: str | None = None,
    foreground: bool = True,
    no_viewport: bool = True,
    **context_kwargs,
):
    """Open an isolated task context without mixing foreground pages."""
    if launch_browser is None:
        if not foreground or playwright is None:
            raise RuntimeError("task browser requires shared browser helper")
        browser_args = list(dict.fromkeys([
            "--window-position=0,0",
            "--window-size=1920,1040",
            *BROWSER_ARGS_SAFE,
        ]))
        browser = await playwright.chromium.launch(
            channel=channel,
            headless=False,
            args=browser_args,
        )
        kwargs = {
            "no_viewport": no_viewport,
            "locale": "zh-CN",
            "timezone_id": "Asia/Shanghai",
            "user_agent": DEFAULT_USER_AGENT,
            **context_kwargs,
        }
        if state_file:
            kwargs["storage_state"] = state_file
        context = await browser.new_context(**kwargs)
        logger.info("[browser] fallback foreground task browser launched (channel=%s)", channel)
        return browser, context

    # Use one shared Edge/CDP process and parallel isolated contexts. Passing
    # headless=True here only disables launch_browser's "always foreground"
    # policy; BrowserSession still starts the real Edge process headed.
    browser = await launch_browser(
        playwright,
        channel=channel,
        foreground=False,
        headless=True,
    )
    context = await browser.new_isolated_context(
        storage_state=state_file,
        no_viewport=no_viewport,
        **context_kwargs,
    )
    logger.info(
        "[browser] shared isolated task context created (channel=%s, foreground=%s)",
        channel,
        foreground,
    )
    return browser, _TaskScopedContext(context, foreground)
