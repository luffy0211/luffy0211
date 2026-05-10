"""拼多多商家后台商品上架 — Playwright 自动化

风控规则（SOP 第十一节）：
  - 同设备不超过 3 个店铺
  - 上架频率 ≤ 20 款/天/店
  - 价格不要频繁变动
  - 操作间隔 ≥ 30 秒
"""
import asyncio
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime
from playwright.async_api import async_playwright, Page
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import read_upload_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.services.pricing import apply_pricing
from jvlang.config import (
    PINDUODUO_STATE_FILE, BROWSER_CHANNEL,
    PINDUODUO_UPLOAD_EXCEL, PINDUODUO_UPLOAD_COLUMNS,
    PINDUODUO_GOODS_URL, PINDUODUO_LOGIN_URL, DESKTOP_PATH,
)

logger = setup_logger("pinduoduo_uploader")

RATE_LIMIT_DAILY = 20
OPERATION_DELAY = (30, 60)


async def is_page_closed(page: Page) -> bool:
    try:
        return page.is_closed()
    except Exception:
        return True


async def random_delay():
    import random
    delay = random.uniform(*OPERATION_DELAY)
    logger.info(f"风控间隔 {delay:.0f}s ...")
    await asyncio.sleep(delay)


async def check_and_relogin(page: Page, context):
    try:
        current_url = page.url
        if "login" in current_url or "passport" in current_url:
            logger.warning("检测到登录页，需重新登录")
            await page.goto(PINDUODUO_LOGIN_URL, wait_until="domcontentloaded")
            logger.info("请手动完成拼多多商家后台登录...")
            await page.wait_for_url("**/mms.pinduoduo.com/**", timeout=300000)
            await context.storage_state(path=PINDUODUO_STATE_FILE)
            logger.info("登录状态已保存")
            return True
        return True
    except Exception as e:
        logger.error(f"登录状态检查失败: {e}")
        return False


async def dismiss_overlay(page: Page):
    try:
        close_btns = [
            'xpath=//div[contains(@class, "dialog")]//button[contains(@class, "close")]',
            'xpath=//div[contains(@class, "modal")]//span[contains(@class, "close")]',
            'xpath=//span[contains(text(), "知道了")]',
            'xpath=//span[contains(text(), "跳过")]',
        ]
        for selector in close_btns:
            try:
                btn = page.locator(selector).first
                if await btn.is_visible(timeout=1000):
                    await btn.click()
                    await page.wait_for_timeout(500)
            except Exception:
                pass
    except Exception:
        pass


async def fill_text_input(page: Page, placeholder: str, value: str):
    try:
        inp = page.locator(f'xpath=//input[@placeholder="{placeholder}"]').first
        if await inp.is_visible(timeout=3000):
            await inp.click()
            await inp.fill(str(value))
            logger.info(f"已填写 {placeholder}: {value}")
            return True
    except Exception as e:
        logger.warning(f"填写 {placeholder} 失败: {e}")
    return False


async def fill_select_by_search(page: Page, field_label: str, value: str):
    try:
        trigger = page.locator(f'xpath=//*[contains(text(), "{field_label}")]/following::div[contains(@class, "select")][1]').first
        if not await trigger.is_visible(timeout=2000):
            trigger = page.locator(f'xpath=//*[contains(text(), "{field_label}")]/..//input[1]').first
        await trigger.click()
        await page.wait_for_timeout(500)
        await page.keyboard.type(str(value), delay=50)
        await page.wait_for_timeout(1200)
        option = page.locator(f'xpath=//li[contains(text(), "{value}")]').first
        if await option.is_visible(timeout=2000):
            await option.click()
            logger.info(f"已选择 {field_label}: {value}")
            return True
    except Exception as e:
        logger.warning(f"选择 {field_label}={value} 失败: {e}")
    return False


async def upload_images(page: Page, image_files: list[str], upload_label: str = "上传图片"):
    if await is_page_closed(page) or not image_files:
        return False

    logger.info(f"准备上传 {len(image_files)} 张图片 ({upload_label})...")
    try:
        upload_btn = page.locator(f'xpath=//*[contains(text(), "{upload_label}")]/..//input[@type="file"]').first
        if not await upload_btn.is_visible(timeout=3000):
            upload_btn = page.locator('xpath=//input[@type="file"]').first

        async with page.expect_file_chooser(timeout=10000) as fc_info:
            await upload_btn.click()

        file_chooser = await fc_info.value
        await file_chooser.set_files(image_files)
        logger.info("图片已选择，等待上传...")
        await page.wait_for_timeout(5000)
        return True
    except Exception as e:
        logger.error(f"上传图片失败: {e}")
        return False


async def fill_title(page: Page, title: str):
    return await fill_text_input(page, "请输入商品标题", title)


async def select_category(page: Page, category_path: list[str]):
    for i, cat in enumerate(category_path):
        try:
            level = i + 1
            selector = f'xpath=//*[contains(text(), "第{level}级类目")]/following::input[1]'
            inp = page.locator(selector).first
            if await inp.is_visible(timeout=3000):
                await inp.click()
                await page.wait_for_timeout(500)
                await page.keyboard.type(cat, delay=50)
                await page.wait_for_timeout(1000)
                option = page.locator(f'xpath=//li[contains(text(), "{cat}")]').first
                if await option.is_visible(timeout=2000):
                    await option.click()
                    logger.info(f"已选择第{level}级类目: {cat}")
        except Exception as e:
            logger.warning(f"选择类目 {cat} 失败: {e}")


async def fill_sku_info(page: Page, colors: list[str], sizes: list[str], sale_price: str, stock: int = 10):
    if await is_page_closed(page):
        return False

    logger.info(f"填写 SKU: {len(colors)} 色 × {len(sizes)} 码, 售价 {sale_price}")

    for i, color in enumerate(colors):
        try:
            add_color_btn = page.locator('xpath=//*[contains(text(), "添加颜色")]').first
            color_input = page.locator('xpath=//input[contains(@placeholder, "颜色")]').first

            if await add_color_btn.is_visible(timeout=2000) and i > 0:
                await add_color_btn.click()
                await page.wait_for_timeout(500)

            if await color_input.is_visible(timeout=2000):
                await color_input.fill(color)
                await page.wait_for_timeout(300)
                logger.info(f"已填写颜色: {color}")
        except Exception as e:
            logger.warning(f"填写颜色 {color} 失败: {e}")

    for i, size in enumerate(sizes):
        try:
            add_size_btn = page.locator('xpath=//*[contains(text(), "添加尺码")]').first
            size_input = page.locator('xpath=//input[contains(@placeholder, "尺码")]').first

            if await add_size_btn.is_visible(timeout=2000) and i > 0:
                await add_size_btn.click()
                await page.wait_for_timeout(500)

            if await size_input.is_visible(timeout=2000):
                await size_input.fill(size)
                await page.wait_for_timeout(300)
                logger.info(f"已填写尺码: {size}")
        except Exception as e:
            logger.warning(f"填写尺码 {size} 失败: {e}")

    try:
        price_input = page.locator('xpath=//input[contains(@placeholder, "价格") or contains(@placeholder, "售价")]').first
        if await price_input.is_visible(timeout=3000):
            await price_input.fill(str(sale_price))
            logger.info(f"已填写售价: {sale_price}")

        stock_input = page.locator('xpath=//input[contains(@placeholder, "库存")]').first
        if await stock_input.is_visible(timeout=3000):
            await stock_input.fill(str(stock))
            logger.info(f"已填写库存: {stock}")

        batch_btn = page.locator('xpath=//*[contains(text(), "批量填充") or contains(text(), "统一设置")]').first
        if await batch_btn.is_visible(timeout=3000):
            await batch_btn.click()
            logger.info("已点击批量填充")
            await page.wait_for_timeout(1000)
    except Exception as e:
        logger.warning(f"填写价格库存失败: {e}")

    return True


async def fill_product_attributes(page: Page, item: dict):
    if await is_page_closed(page):
        return False

    logger.info("填写商品属性...")
    await dismiss_overlay(page)

    attr_map = {
        "style": "风格",
        "season": "适用季节",
        "fabric": "面料",
        "safety_level": "安全等级",
        "material": "材质成分",
    }

    for key, label in attr_map.items():
        value = item.get(key)
        if not value:
            continue
        await fill_select_by_search(page, label, str(value))

    return True


async def submit_product(page: Page):
    try:
        submit_btn = page.locator('xpath=//button[contains(text(), "提交") or contains(text(), "发布") or contains(text(), "上架")]').first
        if await submit_btn.is_visible(timeout=5000):
            await submit_btn.click()
            logger.info("已点击提交商品")
            await page.wait_for_timeout(3000)
            return True

        next_btn = page.locator('xpath=//button[contains(text(), "下一步")]').first
        if await next_btn.is_visible(timeout=2000):
            await next_btn.click()
            logger.info("已点击下一步")
            await page.wait_for_timeout(3000)

            submit_btn2 = page.locator('xpath=//button[contains(text(), "提交") or contains(text(), "发布")]').first
            if await submit_btn2.is_visible(timeout=5000):
                await submit_btn2.click()
                logger.info("已点击提交商品")
                await page.wait_for_timeout(3000)
                return True

        return False
    except Exception as e:
        logger.error(f"提交商品失败: {e}")
        return False


def clean_sizes(sizes_text: str) -> list[str]:
    cleaned = re.sub(r"[\[\]'\"]", "", str(sizes_text))
    return re.findall(r'\d+', cleaned)


async def process_single_item(page: Page, item: dict, index: int):
    """处理单个商品上架 — 与其他 uploader 统一签名"""
    logger.info(f"\n{'='*50}")
    logger.info(f"--- 拼多多上架 第 {index} 条 ---")

    image_path = item.get("image_path")
    title = item.get("title")
    color = item.get("color")
    sale_price = item.get("sale_price")
    price = item.get("price")
    color_image_paths = item.get("color_image_paths", "")
    sizes = item.get("sizes", "")

    logger.info(f"标题: {title}, 售价: {sale_price}")

    if await is_page_closed(page):
        return False

    image_files = get_images_from_folder(str(image_path)) if image_path else []
    if image_files:
        await upload_images(page, image_files, "上传主图")
    else:
        logger.warning("无主图可上传")

    if title:
        await fill_title(page, title)

    await select_category(page, ["童装", "套装"])

    if color_image_paths:
        spec_paths = [p.strip() for p in str(color_image_paths).split() if p.strip()]
        all_spec_images = []
        for path in spec_paths:
            all_spec_images.extend(get_images_from_folder(path))
        if all_spec_images:
            await upload_images(page, all_spec_images, "上传规格图")

    colors_list = [c.strip() for c in str(color).split() if c.strip()] if color else []
    sizes_list = clean_sizes(str(sizes)) if sizes else []
    if colors_list or sizes_list:
        sale = sale_price or price or ""
        await fill_sku_info(page, colors_list, sizes_list, str(sale))

    await fill_product_attributes(page, item)

    result = await submit_product(page)
    await page.wait_for_timeout(2000)
    logger.info(f"第 {index} 条处理完成")
    return result


async def run_uploader():
    """拼多多批量上架入口"""
    if not os.path.exists(PINDUODUO_STATE_FILE):
        logger.error(f"未找到登录状态文件: {PINDUODUO_STATE_FILE}")
        logger.error("请先执行登录: python main.py login pinduoduo")
        return

    data = read_upload_data(PINDUODUO_UPLOAD_EXCEL, PINDUODUO_UPLOAD_COLUMNS)
    if not data:
        logger.error("无可用上架数据，请检查 Excel 文件")
        return

    if len(data) > RATE_LIMIT_DAILY:
        logger.warning(f"上架数据 {len(data)} 条超过单日上限 {RATE_LIMIT_DAILY}，仅处理前 {RATE_LIMIT_DAILY} 条")
        data = data[:RATE_LIMIT_DAILY]

    logger.info(f"共 {len(data)} 条商品待上架到拼多多")

    results = []
    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL, use_stealth=True)
        context = await create_context(browser, state_file=PINDUODUO_STATE_FILE, no_viewport=True)
        page = await context.new_page()

        for i, item in enumerate(data, 1):
            try:
                await page.goto(PINDUODUO_GOODS_URL, wait_until="domcontentloaded")
                await asyncio.sleep(3)

                login_ok = await check_and_relogin(page, context)
                if not login_ok:
                    logger.error("登录失败，终止上架")
                    break

                await handle_popups(page)
                await dismiss_overlay(page)

                success = await process_single_item(page, item, i)
                results.append({
                    "index": i,
                    "title": item.get("title", ""),
                    "success": success or False,
                })

                if i < len(data):
                    await random_delay()

            except Exception as e:
                logger.error(f"处理第 {i} 条出错: {e}")
                if await is_page_closed(page):
                    logger.info("浏览器已被关闭，停止执行")
                    results.append({"index": i, "title": item.get("title", ""), "success": False})
                    break
                results.append({"index": i, "title": item.get("title", ""), "success": False})

        success_count = sum(1 for r in results if r.get("success"))
        failed_count = sum(1 for r in results if not r.get("success"))
        logger.info(f"\n拼多多上架完成！成功 {success_count}，失败 {failed_count}")

        result_file = os.path.join(
            DESKTOP_PATH,
            f"pinduoduo_upload_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        )
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump({
                "total": len(data),
                "success": success_count,
                "failed": failed_count,
                "results": results,
            }, f, ensure_ascii=False, indent=2)

        logger.info(f"结果已保存到: {result_file}")
        await page.wait_for_timeout(3000)
        await browser.close()
        logger.info("浏览器已关闭")


if __name__ == "__main__":
    asyncio.run(run_uploader())
