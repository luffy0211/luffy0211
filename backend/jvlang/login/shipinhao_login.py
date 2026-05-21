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
    """视频号小店登录并保存浏览器状态（独立浏览器，不混用单例）"""
    state_file = get_state_file("shipinhao", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=BROWSER_CHANNEL,
            args=["--start-maximized", "--no-sandbox", "--disable-gpu-sandbox"],
        )
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("正在打开视频号小店后台...")
        await page.goto("https://channels.weixin.qq.com/shop")
        logger.info("请扫码登录，完成后手动关闭浏览器窗口即可自动保存")
        logger.info("（等待10分钟，扫码完成后手动关掉浏览器）")

        # 简单等待10分钟，用户手动关浏览器后自动保
        try:
            await asyncio.sleep(600)
            logger.info("等待超时，强制保存")
        except KeyboardInterrupt:
            pass

        try:
            await context.storage_state(path=state_file)
            logger.info(f"✓ 登录状态已保存到 {state_file}")
        except Exception as e:
            logger.error(f"保存状态失败: {e}")

        # 不调用 browser.close()，用户已经关了


if __name__ == "__main__":
    asyncio.run(login_and_save_state())
