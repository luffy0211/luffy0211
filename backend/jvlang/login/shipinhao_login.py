"""
视频号小店登录 — 扫码登录 + 保存状态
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
SHIPINHAO_LOGIN_URL = jvlang_config.SHIPINHAO_LOGIN_URL

logger = setup_logger("shipinhao_login")


async def login_and_save_state(account_name=None):
    """视频号小店扫码登录并保存状态"""
    state_file = get_state_file("shipinhao", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL, foreground=True)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()
        await asyncio.sleep(0.5)
        await page.evaluate("() => { window.moveTo(0, 0); window.resizeTo(1920, 1040); }")
        await page.bring_to_front()

        logger.info("打开视频号小店后台...")
        await page.goto(SHIPINHAO_LOGIN_URL, timeout=60000)

        logger.info("=" * 60)
        logger.info("请在浏览器中完成登录（扫码或账号密码，最长5分钟）")
        logger.info("=" * 60)

        login_ok = False
        try:
            await page.wait_for_function(
                """() => {
                    const url = window.location.href;
                    if (!url.includes('store.weixin.qq.com/shop')) return false;
                    if (url.includes('login') || url.includes('passport')) return false;
                    // 排除登录页特征：二维码、登录按钮
                    if (document.querySelector('.qrcode, #qrcode, [class*="qrcode"], .login-btn, #login_btn, canvas, [class*="login-form"]')) return false;
                    // 确认有后台管理特征
                    return document.querySelector('.sidebar, .menu, [class*="goods"], [class*="header"], [class*="nav"], [class*="tab"]') !== null;
                }""",
                timeout=300000,
            )
            await asyncio.sleep(2)
            logger.info("检测到登录成功！正在保存状态...")
            login_ok = True
        except Exception:
            logger.error("登录超时或未检测到登录成功")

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
        await page.goto(SHIPINHAO_LOGIN_URL, timeout=30000)
    except Exception:
        pass

    try:
        await page.wait_for_function(
            """() => {
                const url = window.location.href;
                if (!url.includes('store.weixin.qq.com/shop')) return false;
                if (url.includes('login') || url.includes('passport')) return false;
                if (document.querySelector('.qrcode, #qrcode, [class*="qrcode"], .login-btn, #login_btn, canvas, [class*="login-form"]')) return false;
                return document.querySelector('.sidebar, .menu, [class*="goods"], [class*="header"], [class*="nav"], [class*="tab"]') !== null;
            }""",
            timeout=300000,
        )
        logger.info("重新登录成功！")
        await asyncio.sleep(2)
        await context.storage_state(path=state_file)
        logger.info(f"登录状态已更新: {state_file}")
        return True
    except Exception as e:
        logger.error(f"重新登录失败: {e}")
        return False


if __name__ == "__main__":
    print("\n视频号登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
