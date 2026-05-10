import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from playwright.async_api import async_playwright

import logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("pinduoduo_login")


async def login_and_save_state(account_name=None):
    """拼多多商家后台扫码登录并保存状态"""
    state_file = config.get_state_file("pinduoduo", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=config.BROWSER_CHANNEL,
            args=["--start-maximized"]
        )

        context = await browser.new_context(
            no_viewport=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )

        page = await context.new_page()

        logger.info("打开拼多多商家后台...")
        await page.goto("https://mms.pinduoduo.com/login/")

        logger.info("=" * 60)
        logger.info("请在浏览器中使用拼多多商家版APP扫码登录")
        logger.info("或输入手机号+密码登录")
        logger.info("最长等待 180 秒...")
        logger.info("=" * 60)

        login_ok = False
        try:
            await page.wait_for_url(
                lambda u: "/login" not in u and "mms.pinduoduo.com" in u,
                timeout=180000,
            )
            logger.info("检测到登录成功！")
            login_ok = True
        except Exception as e:
            logger.error(f"登录超时或失败: {e}")

        if login_ok:
            await asyncio.sleep(3)
            try:
                await context.storage_state(path=state_file)
                logger.info(f"登录状态已保存到: {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")

        await asyncio.sleep(3)
        await browser.close()


async def login_interactive(page, context, state_file: str):
    """交互式重新登录（供 uploader 在状态失效时调用）"""
    logger.info("=" * 60)
    logger.info("拼多多登录状态已失效，请在浏览器中重新登录")
    logger.info("最长等待 180 秒...")
    logger.info("=" * 60)

    try:
        await page.goto("https://mms.pinduoduo.com/login/")
        await page.wait_for_url(
            lambda u: "/login" not in u and "mms.pinduoduo.com" in u,
            timeout=180000,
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
    print("\n拼多多商家后台登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
