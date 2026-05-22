"""
视频号小店登录 — 走 BrowserSession 持久化 profile，cookie 不丢失
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from utils.browser import launch_browser
import config

import logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("shipinhao_login")


async def login_and_save_state(account_name=None):
    """视频号小店扫码登录 — 走 BrowserSession，cookie 在持久化 profile 里"""
    state_file = config.get_state_file("shipinhao", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=config.BROWSER_CHANNEL, foreground=True)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("打开视频号小店后台...")
        await page.goto(config.SHIPINHAO_GOODS_URL)

        logger.info("=" * 60)
        logger.info("请在浏览器中完成登录（扫码或账号密码）")
        logger.info("登录成功后，手动关闭浏览器窗口即可自动保存")
        logger.info("=" * 60)

        # 等5分钟，用户扫码后手动关浏览器
        await asyncio.sleep(300)
        logger.info("时间到，保存当前状态...")

        try:
            await context.storage_state(path=state_file)
            logger.info(f"✓ 登录状态已保存到: {state_file}")
        except Exception as e:
            logger.error(f"保存状态失败: {e}")

        # 不调用 browser.close()，用户已关


async def login_interactive(page, context, state_file: str):
    """交互式登录（供 uploader 在状态失效时调用）"""
    logger.info("=" * 60)
    logger.info("登录状态已失效，请在浏览器中扫码重新登录")
    logger.info("最长等待 120 秒...")
    logger.info("=" * 60)

    try:
        await page.wait_for_selector(
            ".sidebar, .menu, .goods-list, .product-list, "
            "[class*='goods'], [class*='product'], [class*='header'], "
            "[class*='nav'], [class*='tab'], [class*='shop-name']",
            timeout=120000,
            state="attached",
        )
        logger.info("✓ 重新登录成功！")
        await asyncio.sleep(3)
        await context.storage_state(path=state_file)
        logger.info(f"✓ 登录状态已更新: {state_file}")
        return True
    except Exception as e:
        logger.error(f"重新登录失败: {e}")
        return False


if __name__ == "__main__":
    print("\n视频号登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
