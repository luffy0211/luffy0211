import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser
from jvlang.utils.logger import setup_logger
from jvlang.config import BROWSER_CHANNEL, STATE_DIR, get_state_file

logger = setup_logger("3e3e_login")


async def login_and_save_state(account_name=None):
    """3e3e 平台登录并保存浏览器状态"""
    state_file = get_state_file("3e3e", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("正在打开 3e3e 首页...")
        await page.goto("https://www.3e3e.cn/", timeout=60000)
        await asyncio.sleep(2)

        # 点击登录按钮（首页文字可能是"登录"或"请登录"）
        logger.info("正在点击登录...")
        login_btn = page.locator('xpath=//*[contains(text(),"登录")]').first
        if await login_btn.count() > 0:
            await login_btn.click()
            logger.info("已点击登录按钮")
        else:
            logger.warning("未找到登录按钮，尝试直接跳转 /user/login")
            await page.goto("https://www.3e3e.cn/user/login", timeout=60000)

        logger.info("请在 120 秒内完成手机号验证码登录！")

        login_ok = False
        try:
            # 等待"个人中心"出现即表示登录成功
            await page.wait_for_selector(
                'xpath=//*[contains(text(),"个人中心")]',
                timeout=120000,
                state="visible",
            )
            await asyncio.sleep(2)
            logger.info("检测到'个人中心'，登录成功！正在保存状态...")
            login_ok = True
        except Exception:
            logger.error("自动检测超时或登录失败")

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
