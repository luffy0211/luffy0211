import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser, create_context
from jvlang.utils.logger import setup_logger

logger = setup_logger("qianniu_login")


async def _detect_login(page) -> bool:
    """轮询检测登录成功"""
    indicators = [
        ".sidebar", ".menu", "[class*='avatar']", "[class*='user']",
        ".tbh5-header", ".seller-header", "[class*='header']",
    ]
    for i in range(600):
        await asyncio.sleep(1)
        try:
            url = page.url
            if "login" not in url.lower() and "passport" not in url.lower():
                for sel in indicators:
                    if await page.query_selector(sel):
                        logger.info(f"[{i}s] 检测到登录成功")
                        return True
                if "myseller.taobao.com" in url or "item.upload.taobao.com" in url:
                    logger.info(f"[{i}s] URL已进入后台: {url[:80]}")
                    return True
        except Exception:
            pass
    return False


async def login_and_save_state(account_name=None):
    """千牛扫码登录并保存状态"""
    from config import get_state_file, BROWSER_CHANNEL
    state_file = get_state_file("qianniu", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, no_viewport=True)
        page = await context.new_page()

        logger.info("打开千牛工作台登录页...")
        await page.goto("https://loginmyseller.taobao.com/")

        logger.info("=" * 60)
        logger.info("请在浏览器中使用淘宝APP扫码登录")
        logger.info("=" * 60)

        auto_task = asyncio.create_task(_detect_login(page))
        close_task = asyncio.create_task(context.wait_for_event("close"))

        done, pending = await asyncio.wait(
            [auto_task, close_task],
            timeout=600,
            return_when=asyncio.FIRST_COMPLETED,
        )
        for t in pending:
            t.cancel()

        if auto_task in done and auto_task.result():
            logger.info("自动检测到登录成功，正在保存...")
        elif close_task in done:
            logger.info("浏览器已关闭，正在保存...")
        else:
            logger.info("超时，强制保存当前状态...")

        try:
            await context.storage_state(path=state_file)
            logger.info(f"✓ 登录状态已保存到: {state_file}")
        except Exception as e:
            logger.error(f"保存状态失败: {e}")

        await browser.close()


async def login_interactive(page, context, state_file: str):
    logger.info("登录状态已失效，请在浏览器中扫码重新登录（最长10分钟）")

    try:
        await page.wait_for_selector(
            ".sidebar, .menu, [class*='avatar'], [class*='user'], .tbh5-header, .seller-header",
            timeout=600000,
            state="attached"
        )
        logger.info("重新登录成功！")
        
        await asyncio.sleep(3)
        await context.storage_state(path=state_file)
        logger.info(f"登录状态已更新: {state_file}")
        return True
    except Exception as e:
        logger.error(f"重新登录失败: {e}")
        return False


if __name__ == "__main__":
    print("\n千牛登录工具")
    asyncio.run(login_and_save_state())