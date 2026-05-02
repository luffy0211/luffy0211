"""
浏览器启动 + 上下文创建 + 弹窗处理 + 登录状态检查。

Phase 2: 集成 anti_detect 模块实现反自动化检测。
"""

import asyncio
from typing import Optional

from playwright.async_api import async_playwright, Browser, BrowserContext, Page

try:
    from luffy.utils.logger import setup_logger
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


async def launch_browser(
    playwright,
    channel: str = "msedge",
    args: Optional[list] = None,
    headless: bool = False,
) -> Browser:
    """启动浏览器。channel 可选 'chrome', 'msedge', 'chromium'。"""
    if args is None:
        try:
            from luffy.anti_detect.stealth import get_stealth_args
        except ImportError:
            from anti_detect.stealth import get_stealth_args
        args = get_stealth_args()

    browser = await playwright.chromium.launch(
        headless=headless,
        channel=channel,
        args=args,
    )
    logger.info(f"浏览器已启动 (channel={channel})")
    return browser


async def create_context(
    browser: Browser,
    state_file: Optional[str] = None,
    stealth: bool = True,
    no_viewport: bool = False,
    user_agent: Optional[str] = None,
    browser_type: str = "edge",
) -> BrowserContext:
    """创建浏览器上下文。

    - stealth=True（默认）时注入完整反检测脚本
    - browser_type: "chrome" 或 "edge"，用于匹配 UA 和 userAgentData
    - user_agent 不传时自动获取匹配的浏览器 UA
    - no_viewport=True 时不设 viewport（使用最大化窗口）
    """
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

    # 设置 User-Agent
    if user_agent is None:
        try:
            from luffy.anti_detect.fingerprint import build_user_agent
        except ImportError:
            from anti_detect.fingerprint import build_user_agent
        user_agent = build_user_agent(browser=browser_type)
    kwargs["user_agent"] = user_agent

    context = await browser.new_context(**kwargs)

    # 注入反检测脚本
    if stealth:
        try:
            from luffy.anti_detect.fingerprint import get_latest_chrome_version
            from luffy.anti_detect.stealth import apply_stealth_scripts
        except ImportError:
            from anti_detect.fingerprint import get_latest_chrome_version
            from anti_detect.stealth import apply_stealth_scripts
        chrome_version = get_latest_chrome_version()
        await apply_stealth_scripts(context, chrome_version, browser=browser_type)
        browser_name = "Edge" if browser_type == "edge" else "Chrome"
        logger.info(f"Stealth 反检测已注入 ({browser_name} {chrome_version})")

    logger.info("浏览器上下文已创建")
    return context


async def apply_stealth(page: Page):
    """为已存在的 page 应用反检测（在 add_init_script 不可用时使用）。"""
    try:
        from luffy.anti_detect.stealth import apply_stealth_scripts  # noqa: F401
    except ImportError:
        from anti_detect.stealth import apply_stealth_scripts  # noqa: F401
    # 对于已存在的 page，只能通过 add_init_script 对后续导航生效
    # 不过 page 级别的 stealth 可以通过 evaluate 立即应用部分脚本
    logger.warning("apply_stealth(page) 对已有 page 只能部分生效，建议在 context 级别注入")


async def handle_popups(page: Page, max_attempts: int = 3):
    """扫描并关闭弹窗。"""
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
    """检查登录状态是否有效。"""
    try:
        await page.goto(check_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_selector(success_indicator, timeout=timeout)
        logger.info("登录状态有效")
        return True
    except Exception:
        logger.warning("登录状态已过期或无效")
        return False
