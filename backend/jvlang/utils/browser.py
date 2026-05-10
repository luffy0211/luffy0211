"""
浏览器启动 + 上下文创建 + 弹窗处理 + 登录状态检查。
"""

import asyncio
import sys
from typing import Optional

from playwright.async_api import async_playwright, Browser, BrowserContext, Page

try:
    from jvlang.utils.logger import setup_logger
except ImportError:
    from utils.logger import setup_logger

logger = setup_logger("browser")

POPUP_JS = """
() => {
    const findAndClick = (root) => {
        const btns = root.querySelectorAll('button, .weui-desktop-btn, .weui-btn');
        for (const btn of btns) {
            const text = btn.innerText || '';
            if (text.includes('我知道了') || text.includes('确定') || text.includes('知道了')) {
                btn.click();
                return true;
            }
        }
        return false;
    };
    let found = findAndClick(document);
    const microApp = document.querySelector('micro-app[name="goods"]');
    if (microApp && microApp.shadowRoot) {
        if (findAndClick(microApp.shadowRoot)) found = true;
    }
    const microAppGeneric = document.querySelector('micro-app');
    if (microAppGeneric && microAppGeneric.shadowRoot && microAppGeneric !== microApp) {
        if (findAndClick(microAppGeneric.shadowRoot)) found = true;
    }
    return found;
}
"""

DEFAULT_BROWSER_ARGS = [
    "--start-maximized",
    "--disable-blink-features=AutomationControlled",
    "--disable-dev-shm-usage",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-infobars",
    "--window-size=1920,1080",
]

def _bring_browser_to_foreground(delay: float = 0.3):
    """等待窗口出现后将浏览器窗口置前（Windows 专属）。"""
    if sys.platform != "win32":
        return
    import time
    import ctypes
    try:
        user32 = ctypes.windll.user32
    except Exception:
        return

    time.sleep(delay)

    HWND_TOPMOST = -1
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SW_SHOW = 5
    SW_RESTORE = 9

    for attempt in range(8):
        user32.AllowSetForegroundWindow(-1)
        hwnd = user32.FindWindowW("Chrome_WidgetWin_1", None)
        if hwnd:
            user32.ShowWindow(hwnd, SW_RESTORE)
            ctypes.windll.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE)
            ctypes.windll.user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE)
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            logger.info("浏览器窗口已置前")
            return
        time.sleep(0.5)

    logger.warning("未找到浏览器窗口")


DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


async def launch_browser(
    playwright,
    channel: str = "msedge",
    args: Optional[list] = None,
    headless: bool = False,
) -> Browser:
    if args is None:
        args = DEFAULT_BROWSER_ARGS

    browser = await playwright.chromium.launch(
        headless=headless,
        channel=channel,
        args=args,
    )
    logger.info(f"浏览器已启动 (channel={channel})")
    _bring_browser_to_foreground()
    return browser


async def create_context(
    browser: Browser,
    state_file: Optional[str] = None,
    no_viewport: bool = False,
    user_agent: Optional[str] = None,
    browser_type: str = "edge",
) -> BrowserContext:
    kwargs = {}
    if state_file:
        kwargs["storage_state"] = state_file

    if no_viewport:
        kwargs["no_viewport"] = True
    else:
        kwargs["viewport"] = {"width": 1920, "height": 1080}
        kwargs["locale"] = "zh-CN"
        kwargs["timezone_id"] = "Asia/Shanghai"
        kwargs["extra_http_headers"] = {"Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}

    kwargs["user_agent"] = user_agent or DEFAULT_USER_AGENT

    context = await browser.new_context(**kwargs)
    logger.info("浏览器上下文已创建")
    return context


async def handle_popups(page: Page, max_attempts: int = 3):
    logger.info("正在扫描并清理弹窗...")
    for i in range(max_attempts):
        try:
            if await page.evaluate(POPUP_JS):
                logger.info(f"成功关闭弹窗 (第{i+1}次)")
                await asyncio.sleep(1)
            else:
                break
        except Exception as e:
            logger.warning(f"弹窗处理异常: {e}")
            break


async def check_login_state(page: Page, check_url: str, success_indicator: str, timeout: int = 10000) -> bool:
    try:
        await page.goto(check_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_selector(success_indicator, timeout=timeout)
        logger.info("登录状态有效")
        return True
    except Exception:
        logger.warning("登录状态已过期或无效")
        return False
