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
        await page.goto("https://store.weixin.qq.com/shop/goods/entry")
        logger.info("请在浏览器中完成登录（扫码或账号密码），完成后可手动关闭浏览器自动保存")

        # 轮询等待登录成功或浏览器关闭
        login_ok = True
        for _ in range(600):  # 最长 10 分钟
            await asyncio.sleep(1)
            # 检测登录成功
            url = page.url
            if ("login" not in url and "passport" not in url) \
                    or "store.weixin.qq.com/shop" in url \
                    or "channels.ec" in url:
                logger.info(f"自动检测到登录成功: url={url[:100]}")
                break
            # 检测浏览器是否关闭
            if page.is_closed():
                logger.info("浏览器已关闭，正在保存登录状态...")
                break
        else:
            logger.info("等待超时，强制保存")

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
