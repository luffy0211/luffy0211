"""
打开抖店浏览器保持登录态，永不自动关闭，只能手动关闭。
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
import config


async def main():
    state_file = config.DOUDIAN_STATE_FILE
    if not os.path.exists(state_file):
        print(f"[ERROR] State file not found: {state_file}")
        return

    print(f"Opening Doudian with state: {state_file}")
    print("Browser will stay open until you close it manually.\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=config.BROWSER_CHANNEL,
            args=["--start-maximized"],
        )
        context = await browser.new_context(
            storage_state=state_file,
            no_viewport=True,
        )
        page = await context.new_page()
        await page.evaluate("() => { window.moveTo(0, 0); window.resizeTo(1920, 1040); }")
        await page.bring_to_front()
        await page.goto("https://fxg.jinritemai.com/ffa/mshop/homepage/index")

        print("Browser opened. Press Ctrl+C or close the browser window to exit.")
        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            print("\nClosing...")

        await browser.close()
        print("Browser closed.")


if __name__ == "__main__":
    asyncio.run(main())
