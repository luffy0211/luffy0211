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
logger = logging.getLogger("doudian_login")


async def _extract_shop_identity(page, account_name=None):
    """Best-effort shop identity extraction after DouDian login."""
    identity = {
        "platform": "doudian",
        "external_shop_id": "",
        "external_shop_name": "",
        "fingerprint": "",
    }
    try:
        data = await page.evaluate(
            """() => {
                const selectors = [
                    '[class*="shop-name"]',
                    '[class*="shopName"]',
                    '[class*="seller-name"]',
                    '[class*="sellerName"]',
                    '[class*="user-name"]',
                    '[class*="userName"]',
                    '[class*="merchant"]'
                ];
                for (const selector of selectors) {
                    const el = document.querySelector(selector);
                    const text = (el && el.textContent || '').trim();
                    if (text && text.length <= 80) {
                        return { shop_name: text };
                    }
                }
                const body = document.body ? document.body.innerText : '';
                const match = body.match(/店铺名称\\s*[:：]?\\s*([^\\n\\r]{2,40})/);
                return { shop_name: match ? match[1].trim() : '' };
            }"""
        )
        shop_name = (data or {}).get("shop_name") or ""
        if shop_name:
            identity["external_shop_name"] = shop_name
            identity["fingerprint"] = f"doudian:name:{shop_name}"
        elif account_name:
            identity["fingerprint"] = f"doudian:account:{account_name}"
    except Exception as e:
        logger.warning(f"extract shop identity failed: {e}")
    return identity


async def login_and_save_state(account_name=None, timeout_minutes: int = 10):
    """抖店商家后台扫码登录并保存状态"""
    state_file = config.get_state_file("doudian", account_name)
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

        logger.info("打开抖店商家后台...")
        await page.goto("https://fxg.jinritemai.com/index.html")
        
        logger.info("=" * 60)
        logger.info("请在浏览器中使用抖音APP扫码登录")
        logger.info("登录成功后，脚本会自动保存登录状态")
        logger.info(f"最长等待 {timeout_minutes} 分钟，扫码完成后自动继续...")
        logger.info("=" * 60)

        deadline = asyncio.get_running_loop().time() + max(1, timeout_minutes) * 60
        login_ok = False
        while asyncio.get_running_loop().time() < deadline:
            try:
                await page.wait_for_selector(
                    ".sidebar, .menu, [class*='avatar'], [class*='user'], [class*='shop-name'], [class*='header-right']",
                    timeout=5000,
                    state="attached"
                )
                logger.info("✓ 检测到登录成功！")
                login_ok = True
                break
            except Exception:
                await asyncio.sleep(1)
        if not login_ok:
            logger.warning("登录超时或未检测到登录成功")

        identity = {}
        if login_ok:
            await asyncio.sleep(3)
            identity = await _extract_shop_identity(page, account_name)
            try:
                await context.storage_state(path=state_file)
                logger.info(f"✓ 登录状态已保存到: {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")
        
        await asyncio.sleep(3)
        await browser.close()
        return {"state_file": state_file, "identity": identity}


async def login_interactive(page, context, state_file: str):
    """交互式登录（供 uploader 在状态失效时调用）
    
    Args:
        page: 当前页面（已在登录页）
        context: 浏览器上下文
        state_file: 状态文件保存路径
    
    Returns:
        bool: 登录是否成功
    """
    logger.info("=" * 60)
    logger.info("登录状态已失效，请在浏览器中扫码重新登录")
    logger.info("等待时间不限，扫码完成后自动继续...")
    logger.info("=" * 60)

    while True:
        try:
            await page.wait_for_selector(
                ".sidebar, .menu, [class*='avatar'], [class*='user'], [class*='shop-name'], [class*='header-right']",
                timeout=5000,
                state="attached"
            )
            logger.info("✓ 重新登录成功！")
            await asyncio.sleep(3)
            await context.storage_state(path=state_file)
            logger.info(f"✓ 登录状态已更新: {state_file}")
            return True
        except Exception:
            await asyncio.sleep(1)


if __name__ == "__main__":
    print("\n抖店登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
