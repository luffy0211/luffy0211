"""
视频号登录 — 使用 BrowserSession 持久化 profile，扫码后保存 state
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jvlang.utils.browser import launch_browser
from jvlang.utils.logger import setup_logger
from jvlang.config import BROWSER_CHANNEL, STATE_DIR, get_state_file, SHIPINHAO_GOODS_URL

logger = setup_logger("shipinhao_login")


async def login_and_save_state(account_name=None):
    """视频号小店登录 — 用 BrowserSession 持久化 profile"""
    state_file = get_state_file("shipinhao", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("正在打开视频号小店...")
        await page.goto("https://store.weixin.qq.com/shop/goods/entry")
        logger.info("请扫码登录，完成后手动关闭浏览器窗口")

        # 等10分钟
        try:
            await asyncio.sleep(600)
        except KeyboardInterrupt:
            pass

        try:
            await context.storage_state(path=state_file)
            logger.info(f"状态已保存到 {state_file}")
        except Exception as e:
            logger.error(f"保存失败: {e}")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(login_and_save_state())
