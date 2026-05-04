import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser
from jvlang.utils.logger import setup_logger
from jvlang.config import BROWSER_CHANNEL, STATE_DIR, get_state_file

logger = setup_logger("shipinhao_login")


async def login_and_save_state(account_name=None):
    """视频号小店登录并保存浏览器状态"""
    state_file = get_state_file("shipinhao", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("正在打开视频号小店后台...")
        await page.goto("https://store.weixin.qq.com/")

        logger.info("请在 120 秒内完成登录（扫码或账号密码）！")

        login_ok = False
        try:
            await page.wait_for_selector(
                ".shop-header, .weui-desktop-account__nickname",
                timeout=120000,
                state="attached",
            )
            logger.info("检测到登录成功！正在保存状态...")
            login_ok = True
        except Exception:
            logger.warning("登录超时或未完成")

        if login_ok:
            try:
                await context.storage_state(path=state_file)
                logger.info(f"状态已保存到 {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(login_and_save_state())
