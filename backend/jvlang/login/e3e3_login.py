import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.logger import setup_logger
from jvlang.config import BROWSER_CHANNEL, STATE_DIR, get_state_file

logger = setup_logger("3e3e_login")


async def login_and_save_state(account_name=None):
    """3e3e 平台登录并保存浏览器状态"""
    state_file = get_state_file("3e3e", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=BROWSER_CHANNEL,
            args=["--start-maximized"],
        )
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("正在跳转 3e3e 登录页...")
        await page.goto("https://www.3e3e.cn/user/login", timeout=60000)

        logger.info("请在 120 秒内完成手机号验证码登录！")

        try:
            await page.wait_for_url("**3e3e.cn**", timeout=120000)
            await page.wait_for_function(
                "() => !window.location.href.includes('/user/login')",
                timeout=10000,
            )
            logger.info("检测到登录成功，正在保存状态...")
        except Exception:
            logger.info("超时但尝试保存当前状态...")
        await asyncio.sleep(1)

        await context.storage_state(path=state_file)
        logger.info(f"浏览器状态已保存: {state_file}")

    return state_file
