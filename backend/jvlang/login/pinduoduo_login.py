"""
拼多多商家后台登录 — 扫码/账号登录 + 保存状态
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playwright.async_api import async_playwright
from utils.browser import launch_browser
from utils.logger import setup_logger
import config as jvlang_config

BROWSER_CHANNEL = jvlang_config.BROWSER_CHANNEL
STATE_DIR = jvlang_config.STATE_DIR
get_state_file = jvlang_config.get_state_file
PINDUODUO_LOGIN_URL = jvlang_config.PINDUODUO_LOGIN_URL

logger = setup_logger("pinduoduo_login")


async def login_and_save_state(account_name=None):
    """拼多多商家后台登录并保存状态"""
    state_file = get_state_file("pinduoduo", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("打开拼多多商家后台...")
        await page.goto(PINDUODUO_LOGIN_URL, timeout=60000)

        logger.info("=" * 60)
        logger.info("请在浏览器中完成登录（扫码或账号密码）")
        logger.info("登录成功后手动关闭浏览器窗口，自动保存状态")
        logger.info("=" * 60)

        # 等待浏览器被手动关闭，或页面跳转到非登录页
        login_ok = False
        try:
            await page.wait_for_url("**/mms.pinduoduo.com/**goods**", timeout=600000)
            login_ok = True
            logger.info("检测到已进入商品管理页面！正在保存状态...")
        except Exception:
            pass

        if not login_ok:
            try:
                await page.wait_for_url("**/mms.pinduoduo.com/home**", timeout=600000)
                login_ok = True
                logger.info("检测到已进入首页！正在保存状态...")
                await asyncio.sleep(2)
            except Exception:
                pass

        if not login_ok:
            try:
                await page.wait_for_event("close", timeout=600)
                login_ok = True
                logger.info("检测到浏览器已关闭！正在保存状态...")
            except Exception:
                pass

        if login_ok or page.url != PINDUODUO_LOGIN_URL:
            login_ok = True

        if login_ok:
            try:
                await context.storage_state(path=state_file)
                logger.info(f"状态已保存到 {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")

        await browser.close()


async def login_interactive(page, context, state_file: str):
    """交互式重新登录（供 uploader 在状态失效时调用）"""
    logger.info("=" * 60)
    logger.info("登录状态已失效，请在浏览器中重新登录（最长5分钟）")
    logger.info("=" * 60)

    try:
        await page.goto(PINDUODUO_LOGIN_URL, timeout=30000)
    except Exception:
        pass

    try:
        await page.wait_for_function("() => window.__pdd_login_ok__ === true", timeout=600000)
        logger.info("检测到登录确认！")
        await context.storage_state(path=state_file)
        logger.info(f"登录状态已更新: {state_file}")
        return True
    except Exception as e:
        logger.error(f"重新登录失败: {e}")
        return False


if __name__ == "__main__":
    print("\n拼多多商家登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())