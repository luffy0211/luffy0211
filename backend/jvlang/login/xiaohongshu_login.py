import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from playwright.async_api import async_playwright

# 简化版logger
import logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("xhs_login")


async def login_and_save_state(account_name=None):
    """小红书商家后台登录并保存状态"""
    state_file = config.get_state_file("xhs", account_name)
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
        await page.evaluate("() => { window.moveTo(0, 0); window.resizeTo(1920, 1040); }")
        await page.bring_to_front()

        logger.info("打开小红书商家后台...")
        await page.goto("https://ark.xiaohongshu.com/")

        
        logger.info("=" * 60)
        logger.info("请在浏览器中完成登录（扫码或账号密码）")
        logger.info("登录成功后，浏览器会自动保存登录状态")
        logger.info("等待 120 秒...")
        logger.info("=" * 60)
        
        login_ok = False
        try:
            # 等待登录后的页面元素（根据实际页面调整）
            await page.wait_for_selector(
                ".user-info, .avatar, [class*='user'], [class*='header']",
                timeout=120000,
                state="attached"
            )
            logger.info("✓ 检测到登录成功！")
            login_ok = True
        except Exception as e:
            logger.error(f"扫码登录超时或失败: {e}")

        if login_ok:
            try:
                await context.storage_state(path=state_file)
                logger.info(f"✓ 登录状态已保存到: {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")
        
        await asyncio.sleep(3)
        await browser.close()


# 保留旧名作为别名，兼容可能的外部引用
login_xiaohongshu = login_and_save_state

if __name__ == "__main__":
    print("\n小红书登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
