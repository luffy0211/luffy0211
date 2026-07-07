import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playwright.async_api import async_playwright
from jvlang.utils.logger import setup_logger
from jvlang.config import BROWSER_CHANNEL, STATE_DIR, get_state_file

logger = setup_logger("qianniu_login")


async def login_and_save_state(account_name=None, timeout_minutes: int = 15):
    """千牛扫码登录并保存状态"""
    state_file = get_state_file("qianniu", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=BROWSER_CHANNEL,
            args=["--start-maximized"],
        )
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("打开千牛卖家中心（未登录会自动跳转扫码页）...")
        await page.goto("https://myseller.taobao.com/", timeout=60000)

        logger.info("=" * 60)
        logger.info(f"请在浏览器中使用淘宝APP扫码登录（最长{timeout_minutes}分钟）")
        logger.info("=" * 60)

        login_ok = False
        try:
            await page.wait_for_function(
                """() => {
                    const url = window.location.href;
                    if (url.includes('login') || url.includes('passport')) return false;
                    // 排除登录页特征：二维码、登录表单
                    if (document.querySelector('.qrcode, #qrcode, [class*="qrcode"], .login-btn, [class*="login-form"], canvas')) return false;
                    // 确认有卖家中心特征
                    return document.querySelector('[class*="workbench"], [class*="seller"], [class*="nav"], .sidebar, .menu, [class*="header"]') !== null;
                }""",
                timeout=timeout_minutes * 60 * 1000,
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


async def login_interactive(page, context, state_file: str, timeout_minutes: int = 15):
    """交互式重新登录（供 uploader 在状态失效时调用）"""
    logger.info("=" * 60)
    logger.info(f"登录状态已失效，请在浏览器中扫码重新登录（最长{timeout_minutes}分钟）")
    logger.info("=" * 60)

    try:
        await page.goto("https://myseller.taobao.com/", timeout=30000)
    except Exception:
        pass

    try:
        await page.wait_for_function(
            """() => {
                const url = window.location.href;
                if (url.includes('login') || url.includes('passport')) return false;
                if (document.querySelector('.qrcode, #qrcode, [class*="qrcode"], .login-btn, [class*="login-form"], canvas')) return false;
                return document.querySelector('[class*="workbench"], [class*="seller"], [class*="nav"], .sidebar, .menu, [class*="header"]') !== null;
            }""",
            timeout=timeout_minutes * 60 * 1000,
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
    import argparse

    parser = argparse.ArgumentParser(description="千牛登录工具")
    parser.add_argument("--account-name", default=None)
    parser.add_argument("--timeout-minutes", type=int, default=15)
    args = parser.parse_args()

    print("\n千牛登录工具")
    asyncio.run(login_and_save_state(args.account_name, args.timeout_minutes))
