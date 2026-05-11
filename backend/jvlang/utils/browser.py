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
    "--window-position=0,0",
    "--window-size=1920,1080",
    "--disable-blink-features=AutomationControlled",
    "--disable-backgrounding-occluded-windows",
    "--disable-features=CalculateNativeWinOcclusion,RendererCodeIntegrity",
    "--disable-infobars",
]

def _bring_browser_to_foreground():
    """置顶并最大化浏览器窗口。ALT key trick 绕过 Windows 前台切换保护，避免任务栏闪烁。"""
    if sys.platform != "win32":
        return
    import time
    import ctypes

    VK_RMENU = 0xA5
    KEYEVENTF_KEYUP = 0x0002
    SW_RESTORE = 9
    SW_SHOWMAXIMIZED = 3

    try:
        user32 = ctypes.windll.user32
    except Exception:
        return

    # 重试循环：等待 Edge 窗口出现（最多 2s）
    hwnd = None
    for _ in range(20):
        hwnd = user32.FindWindowW("Chrome_WidgetWin_1", None)
        if hwnd:
            break
        time.sleep(0.1)

    if not hwnd:
        return

    # 最小化时先还原，否则 maximize 可能无效
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.15)

    # 最大化
    user32.ShowWindow(hwnd, SW_SHOWMAXIMIZED)

    # ALT key trick：绕过 Windows 前台切换保护后置顶
    user32.keybd_event(VK_RMENU, 0, 0, 0)
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(VK_RMENU, 0, KEYEVENTF_KEYUP, 0)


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
    foreground: bool = False,
    use_cloakbrowser: bool = False,
    use_stealth: bool = False,
) -> Browser:
    """
    use_stealth=True: 自动选用最佳反检测（CloakBrowser > Camoufox > 裸Playwright）。
    小红书/拼多多等强风控平台建议开启。
    """
    if args is None:
        args = DEFAULT_BROWSER_ARGS

    stealth_mode = use_cloakbrowser or use_stealth

    if stealth_mode:
        try:
            import cloakbrowser
            browser = await cloakbrowser.launch_async(headless=headless, args=args, stealth_args=True, humanize=True)
            logger.info("浏览器已启动 (CloakBrowser, 49 C++ 反检测补丁)")
        except ImportError:
            try:
                from camoufox import Camoufox
                browser = Camoufox(headless=headless, humanize=True)
                logger.info("浏览器已启动 (Camoufox Firefox 反检测)")
            except ImportError:
                logger.warning("无反检测方案，使用裸 Playwright（风控风险高）")
                browser = await playwright.chromium.launch(headless=headless, channel=channel, args=args, chromium_sandbox=True)
    else:
        # Kill 残留 Edge 进程
        import subprocess as _sp
        import os as _os
        _sp.run(["taskkill", "/F", "/IM", "msedge.exe"], capture_output=True)
        await asyncio.sleep(1)
        # PyInstaller 环境下 channel 检测可能失效，改用 executable_path
        launch_kwargs = {"headless": headless, "args": args, "chromium_sandbox": True}
        if channel == "msedge" and getattr(sys, "frozen", False):
            edge_paths = [
                "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
                "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
            ]
            for ep in edge_paths:
                if _os.path.exists(ep):
                    launch_kwargs["executable_path"] = ep
                    break
        else:
            launch_kwargs["channel"] = channel
        last_err = None
        for attempt in range(3):
            try:
                browser = await playwright.chromium.launch(**launch_kwargs)
                logger.info(f"浏览器已启动 ({launch_kwargs.get('executable_path', channel)})")
                break
            except Exception as e:
                last_err = e
                if attempt < 2:
                    delay = 3 * (attempt + 1)
                    logger.warning(f"浏览器启动失败，{delay}秒后重试({attempt+2}/3): {e}")
                    await asyncio.sleep(delay)
                else:
                    raise last_err

    if foreground:
        await asyncio.sleep(0.8)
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
