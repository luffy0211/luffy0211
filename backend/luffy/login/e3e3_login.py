import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from luffy.utils.browser import launch_browser
from luffy.utils.logger import setup_logger
from luffy.config import E3E3_STATE_FILE, BROWSER_CHANNEL, STATE_DIR

logger = setup_logger("3e3e_login")


async def login_and_save_state():
    """3e3e 平台登录并保存浏览器状态"""
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("正在打开 3e3e 登录页...")
        await page.goto("https://www.3e3e.cn/login", timeout=60000)

        logger.info("请在 120 秒内完成登录操作！")

        login_ok = False
        try:
            await page.wait_for_url(
                "**/3e3e.cn/**",
                timeout=120000,
            )
            await page.wait_for_selector(
                ".user-info, .user-name, .header-user, [class*='avatar'], [class*='user']",
                timeout=30000,
                state="attached",
            )
            logger.info("检测到登录成功！正在保存状态...")
            login_ok = True
        except Exception:
            logger.error("自动检测超时或登录失败")

        if login_ok:
            await asyncio.sleep(2)
            try:
                await context.storage_state(path=E3E3_STATE_FILE)
                logger.info(f"状态已保存到 {E3E3_STATE_FILE}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(login_and_save_state())
