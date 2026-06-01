"""拼多多商家后台商品上架 — Playwright 自动化

风控规则（SOP 第十一节）：
  - 同设备不超过 3 个店铺
  - 上架频率 ≤ 20 款/天/店
  - 价格不要频繁变动
  - 操作间隔 ≥ 30 秒
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright, Page
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import load_txt33_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    PINDUODUO_STATE_FILE, BROWSER_CHANNEL,
    PINDUODUO_GOODS_URL, PINDUODUO_LOGIN_URL, DEFAULT_SALE_PRICE, DEFAULT_SKU_FIRST_PRICE,
    DEFAULT_STOCK,
)

logger = setup_logger("pinduoduo_uploader")

RATE_LIMIT_DAILY = 20
OPERATION_DELAY = (30, 60)
FIXED_PDD_SIZES = ["80", "90", "100", "110", "120", "130", "140", "150"]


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


# ─── 辅助函数 ──────────────────────────────────────────────

async def upload_main_images(page: Page, image_files: list[str]):
    """步骤2：上传主图。拼多多新版把本地上传按钮藏在 hover 面板里，直接设置 file input 更稳定。"""
    if not image_files:
        return False
    logger.info(f"准备上传 {len(image_files)} 张主图...")
    try:
        upload_area = page.locator(
            'xpath=//section[contains(@class,"goodsCarousel_uploadImgEnter")]'
        ).first
        await upload_area.wait_for(state="attached", timeout=8000)
        await upload_area.hover()
        await page.wait_for_timeout(500)

        file_input = page.locator('input[type="file"][accept*="image"]').first
        await file_input.wait_for(state="attached", timeout=8000)
        await file_input.set_input_files(image_files)
        logger.info(f"主图已选择 {len(image_files)} 张，等待上传...")
        await page.wait_for_timeout(5000)
        return True
    except Exception as e:
        logger.error(f"上传主图失败: {e}")
        return False


async def fill_product_title(page: Page, title: str):
    """步骤2.1：填写商品标题。"""
    title = (title or "").strip()
    if not title:
        return False
    try:
        inp = page.locator('input[placeholder*="商品标题"]').first
        await inp.wait_for(state="visible", timeout=5000)
        await inp.fill("")
        await inp.type(title[:60], delay=20)
        logger.info(f"已填写商品标题: {title[:60]}")
        return True
    except Exception as e:
        logger.warning(f"填写商品标题失败: {e}")
        return False


async def click_ai_use_immediately(page: Page):
    """步骤3：等待 AI 生成完成 → 点击"立即使用" """
    try:
        btn = page.locator('xpath=//span[normalize-space(text())="立即使用"]').first
        await btn.wait_for(state="visible", timeout=30000)
        await btn.click()
        logger.info("已点击「立即使用」")
        await page.wait_for_timeout(2000)
        return True
    except Exception as e:
        logger.warning(f"「立即使用」未出现: {e}")
        return False


async def click_next_step(page: Page):
    """步骤4：点击「下一步, 完善商品信息」"""
    try:
        btn = page.locator('xpath=//span[normalize-space(text())="下一步, 完善商品信息"]').first
        await btn.wait_for(state="visible", timeout=15000)
        await btn.scroll_into_view_if_needed()
        await page.wait_for_timeout(500)
        # 强制点击防止遮挡
        try:
            await btn.click(timeout=5000)
        except Exception:
            await btn.click(force=True, timeout=5000)
        logger.info("已点击「下一步, 完善商品信息」")
        # 等待页面跳转 — URL 变化或关键元素出现
        try:
            await page.wait_for_url("**/goods/**", timeout=8000)
        except Exception:
            pass
        await page.wait_for_timeout(3000)
        return True
    except Exception as e:
        logger.warning(f"「下一步」未找到: {e}")
        try:
            btn2 = page.locator('xpath=//span[contains(text(),"下一步")]').first
            if await btn2.is_visible(timeout=3000):
                await btn2.click(force=True, timeout=5000)
                logger.info("已点击兜底「下一步」")
                await page.wait_for_timeout(5000)
                return True
        except Exception:
            pass
        return False


async def try_one_key_reuse(page: Page):
    """步骤5：等待5秒后检测「一键复用」按钮，存在则点击"""
    await page.wait_for_timeout(5000)
    try:
        btn = page.locator('xpath=//span[normalize-space(text())="一键复用"]').first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            logger.info("已点击「一键复用」")
            await page.wait_for_timeout(3000)
            return True
    except Exception:
        pass
    return False


async def fill_attributes_fuzzy(page: Page, attrs: dict):
    """步骤6：Form_item 模糊匹配 label → 点击输入框 → 逐字键入 → 回车选中"""
    if not attrs:
        return

    # 等待属性表单出现（页面可能还在渲染）
    any_form = page.locator('xpath=//*[contains(@class,"Form_item") or contains(@class,"form_item")]').first
    for _ in range(8):
        if await any_form.count() > 0:
            break
        await page.wait_for_timeout(1000)
    else:
        logger.info("未检测到属性表单（可能已被一键复用预填充），跳过属性填写")
        return

    logger.info(f"填写商品属性: {list(attrs.keys())}")
    for attr_name, attr_value in attrs.items():
        if not attr_value:
            continue
        try:
            # 先按 label 模糊匹配，再找 input
            row = None
            for sel in [
                f'xpath=//*[contains(@class,"Form_item") or contains(@class,"form_item")][.//label[contains(.,"{attr_name}")]]//input[@data-testid]',
                f'xpath=//label[contains(.,"{attr_name}")]/following::input[@data-testid][1]',
                f'xpath=//*[contains(.,"{attr_name}")]/following::input[1]',
            ]:
                el = page.locator(sel).first
                if await el.count() > 0:
                    row = el
                    break
            if not row:
                logger.warning(f"  属性「{attr_name}」输入框未找到，跳过")
                continue

            # 点击输入框（force=True 防下拉弹窗遮挡）
            try:
                await row.click(timeout=3000)
            except Exception:
                try:
                    await row.click(force=True, timeout=3000)
                except Exception:
                    await row.evaluate("el => el.click()")

            await page.wait_for_timeout(300)
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.wait_for_timeout(100)
            await page.keyboard.type(str(attr_value), delay=50)
            await page.wait_for_timeout(300)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(200)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(200)
            logger.info(f"  属性「{attr_name}」= {attr_value}")
            await page.wait_for_timeout(400)
        except Exception as e:
            logger.warning(f"  属性「{attr_name}」填写失败: {e}")


async def fill_colors_pdd(page: Page, colors: list[str]):
    """步骤7：填入颜色 — 优先找已存在的颜色输入框，找不到则尝试添加"""
    if not colors:
        return
    logger.info(f"填写 {len(colors)} 个颜色: {colors}")

    # 尝试多种选择器找颜色输入框
    for i, color_name in enumerate(colors):
        try:
            inp = None
            for sel in [
                f'xpath=(//div[contains(@class,"new-color-standard")]//input[@placeholder="选择或输入主色"])[{i+1}]',
                f'xpath=(//div[contains(@class,"color")]//input[contains(@placeholder,"颜色")])[{i+1}]',
                'xpath=//input[@placeholder="选择或输入主色"]',
                'xpath=//input[contains(@placeholder,"颜色")]',
            ]:
                el = page.locator(sel).first
                if await el.count() > 0:
                    inp = el
                    break

            if not inp:
                # 尝试点击添加颜色按钮
                add_btn = page.locator('xpath=//span[contains(text(),"添加颜色") or contains(text(),"添加")]').first
                if await add_btn.count() > 0 and await add_btn.is_visible(timeout=2000):
                    await add_btn.click()
                    await page.wait_for_timeout(1000)
                    inp = page.locator(
                        'xpath=(//div[contains(@class,"new-color-standard")]//input[@placeholder="选择或输入主色"])[last()]'
                    ).first

            if not inp:
                logger.warning(f"  颜色 {i+1}「{color_name}」输入框未找到")
                continue

            await inp.click(force=True)
            await page.wait_for_timeout(200)
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.keyboard.type(color_name, delay=40)
            await page.keyboard.press("Enter")
            logger.info(f"  颜色 {i+1}: {color_name}")
            await page.wait_for_timeout(800)
        except Exception as e:
            logger.warning(f"  颜色 {i+1}「{color_name}」填入失败: {e}")


async def upload_sku_images_pdd(page: Page, colors: list[str], sku_files: list[str]):
    """步骤8：悬停色块 → 点击「本地上传」→ 上传对应 SKU 图片（用 .first 因上传后图标变化）"""
    if not colors or not sku_files:
        return
    logger.info(f"上传 SKU 图片: {len(colors)} 色, {len(sku_files)} 张")
    for i, color_name in enumerate(colors):
        if i >= len(sku_files):
            logger.warning(f"  SKU 图片不足: 颜色「{color_name}」无对应图片")
            continue
        img_file = sku_files[i]
        if not os.path.isfile(img_file):
            logger.warning(f"  SKU 图片不存在: {img_file}")
            continue
        try:
            # 用 .first：上传后图标变成 img，下一个空图标自动成为新的 .first
            preview = page.locator(
                'xpath=//div[contains(@class,"new-color-standard")]//span[contains(@class,"sku-preview-img")]'
            ).first
            await preview.wait_for(state="visible", timeout=5000)
            await preview.hover()
            await page.wait_for_timeout(800)

            upload_btn = page.locator(
                'xpath=//*[contains(@class,"PP_popoverContent")]//button[.//span[text()="本地上传"]]'
            ).first
            await upload_btn.wait_for(state="visible", timeout=5000)
            async with page.expect_file_chooser(timeout=10000) as fc:
                await upload_btn.click()
            chooser = await fc.value
            await chooser.set_files(img_file)
            logger.info(f"  SKU「{color_name}」← {os.path.basename(img_file)}")
            await page.wait_for_timeout(2000)
        except Exception as e:
            logger.warning(f"  SKU「{color_name}」上传异常: {e}")


async def select_sizes_checkbox(page: Page, sizes: list[str]):
    """步骤9：点选 80-150 尺码 checkbox"""
    if not sizes:
        return
    logger.info(f"点选尺码: {sizes}")
    for size in sizes:
        try:
            cb = page.locator(
                f'xpath=//div[contains(@class,"package-item-container")]//label[.//div[@class="check-wrapper" and normalize-space()="{size}"]]'
            ).first
            if await cb.is_visible(timeout=3000):
                await cb.click()
                logger.info(f"  已点选: {size}")
                await page.wait_for_timeout(300)
            else:
                # 兜底：直接点文字
                label = page.locator(
                    f'xpath=//div[contains(@class,"package-item-container")]//*[normalize-space()="{size}"]'
                ).first
                if await label.is_visible(timeout=2000):
                    await label.click()
                    logger.info(f"  已点选(兜底): {size}")
                    await page.wait_for_timeout(300)
        except Exception as e:
            logger.warning(f"  尺码 {size} 点选失败: {e}")


async def fill_price_stock_pdd(page: Page):
    """步骤10：库存0、拼单价39、单买价40"""
    logger.info("填写价格库存...")
    try:
        stock_inp = page.locator('xpath=//input[@placeholder="库存"]').first
        if await stock_inp.is_visible(timeout=3000):
            await stock_inp.click()
            await stock_inp.fill("")
            await page.keyboard.type(DEFAULT_STOCK, delay=30)
            logger.info(f"  库存: {DEFAULT_STOCK}")
            await page.wait_for_timeout(300)

        group_price = page.locator('xpath=//input[@placeholder="拼单价"]').first
        if await group_price.is_visible(timeout=3000):
            await group_price.click()
            await group_price.fill("")
            await page.keyboard.type(DEFAULT_SALE_PRICE, delay=30)
            logger.info(f"  拼单价: {DEFAULT_SALE_PRICE}")
            await page.wait_for_timeout(300)

        single_price = page.locator('xpath=//input[@placeholder="单买价"]').first
        if await single_price.is_visible(timeout=3000):
            await single_price.click()
            await single_price.fill("")
            await page.keyboard.type("40", delay=30)
            logger.info("  单买价: 40")
            await page.wait_for_timeout(300)

        # 点击批量设置按钮（应用到所有SKU）
        set_btn = page.locator('xpath=//button[.//span[text()="批量设置"]]').first
        if await set_btn.is_visible(timeout=3000):
            await set_btn.click()
            logger.info("  已点击设置按钮")
            await page.wait_for_timeout(1000)
    except Exception as e:
        logger.warning(f"价格库存填写异常: {e}")


async def patch_table_prices(page: Page, colors_count: int, sizes_count: int):
    """步骤11：每个颜色第一个尺码行 — td[4]=29, td[5]=30（每 sizes_count 行一组颜色）"""
    logger.info("修改表格中各颜色首行价格...")
    try:
        rows = page.locator('xpath=//tr[td[1]//span[text()]]')
        total = await rows.count()
        step = max(sizes_count, 1)
        color_idx = 0
        for i in range(0, total, step):
            if color_idx >= colors_count:
                break
            try:
                cell4 = rows.nth(i).locator('xpath=.//td[4]//input').first
                if await cell4.is_visible(timeout=2000):
                    await cell4.click()
                    await cell4.fill("")
                    await page.keyboard.type(DEFAULT_SKU_FIRST_PRICE, delay=30)
                    await page.wait_for_timeout(200)

                cell5 = rows.nth(i).locator('xpath=.//td[5]//input').first
                if await cell5.is_visible(timeout=2000):
                    await cell5.click()
                    await cell5.fill("")
                    await page.keyboard.type("30", delay=30)
                    await page.wait_for_timeout(200)

                logger.info(f"  颜色{color_idx+1} 首行 → td[4]={DEFAULT_SKU_FIRST_PRICE}, td[5]=30")
                color_idx += 1
            except Exception as e:
                logger.warning(f"  颜色{color_idx+1} 首行改价失败: {e}")
                color_idx += 1
    except Exception as e:
        logger.warning(f"表格改价异常: {e}")


# ─── 主流程 ──────────────────────────────────────────────

async def process_single_item(page: Page, item: dict, index: int):
    """按文档流程处理单个商品上架"""
    logger.info(f"\n{'='*50}")
    logger.info(f"--- 拼多多上架 第 {index} 条 ---")

    image_path = item.get("image_path")
    title = item.get("title")
    color = item.get("color")
    sizes = item.get("sizes", "")
    sku_image_paths = item.get("sku_image_paths", [])
    color_image_paths = item.get("color_image_paths", "")
    attrs = item.get("attrs", {})

    logger.info(f"标题: {title} | 颜色: {color} | 尺码: {sizes}")

    if await is_page_closed(page):
        return False

    # 步骤1: 已在 run_uploader 中 goto(category 页)

    # 步骤2: 上传主图
    image_files = get_images_from_folder(str(image_path)) if image_path else []
    if image_files:
        uploaded = await upload_main_images(page, image_files)
        if not uploaded:
            return False

    await fill_product_title(page, str(title or ""))

    # 步骤3: 等待 AI 生成 → 点击「立即使用」
    await click_ai_use_immediately(page)

    # 步骤4: 点击「下一步, 完善商品信息」
    await click_next_step(page)

    # 步骤5: 「一键复用」— 成功则跳过属性填写
    reused = await try_one_key_reuse(page)

    # 步骤6: 填写商品属性（一键复用成功则跳过）
    if not reused:
        await fill_attributes_fuzzy(page, attrs)
    else:
        logger.info("一键复用已预填属性，跳过属性填写")

    # 步骤7: 填写颜色
    if color:
        colors_list = [c.strip() for c in str(color).split() if c.strip()]
        await fill_colors_pdd(page, colors_list)
    else:
        colors_list = []

    # 步骤8: 上传 SKU 图片 — 先文件后目录去重合并
    if colors_list:
        all_sku = list(sku_image_paths) if sku_image_paths else []
        fallback_dir = color_image_paths.split()[0].strip() if color_image_paths else ""
        if fallback_dir and os.path.isdir(fallback_dir):
            existing = {os.path.basename(f) for f in all_sku}
            for f in sorted(get_images_from_folder(fallback_dir)):
                if os.path.basename(f) not in existing:
                    all_sku.append(f)
        if all_sku:
            await upload_sku_images_pdd(page, colors_list, all_sku)

    # 步骤9: 点选尺码。按拼多多上架流程固定点选 80-150，不跟随采集尺码。
    size_list = FIXED_PDD_SIZES
    await select_sizes_checkbox(page, size_list)

    # 步骤10: 填写库存和价格
    await fill_price_stock_pdd(page)

    # 步骤11: 表格内按颜色改价
    n_colors = len(colors_list) if colors_list else 1
    n_sizes = len(size_list) if size_list else 8
    await patch_table_prices(page, n_colors, n_sizes)

    if os.getenv("PDD_DRY_RUN", "").lower() in {"1", "true", "yes"}:
        logger.info("PDD_DRY_RUN=1，测试模式已停在提交前")
        return True

    # 提交并上架
    try:
        submit_btn = page.locator('#submit_button').first
        if await submit_btn.count() == 0:
            submit_btn = page.locator('button:has-text("提交并上架")').first
        if await submit_btn.count() == 0:
            submit_btn = page.locator('[data-testid="beast-core-button"]:has-text("提交并上架")').first
        await submit_btn.wait_for(state="visible", timeout=5000)
        await submit_btn.click()
        logger.info("已点击「提交并上架」")
        await page.wait_for_timeout(3000)
    except Exception as e:
        logger.warning(f"点击提交按钮失败: {e}")

    return True


async def run_uploader():
    """拼多多批量上架入口"""
    if not os.path.exists(PINDUODUO_STATE_FILE):
        logger.error(f"未找到登录状态文件: {PINDUODUO_STATE_FILE}")
        logger.error("请先执行登录: python main.py login pinduoduo")
        return

    data = load_txt33_data()
    if not data:
        logger.error("无可用上架数据，请检查 txt33_products.json 文件")
        return

    if len(data) > RATE_LIMIT_DAILY:
        logger.warning(f"上架数据 {len(data)} 条超过单日上限 {RATE_LIMIT_DAILY}，仅处理前 {RATE_LIMIT_DAILY} 条")
        data = data[:RATE_LIMIT_DAILY]

    logger.info(f"共 {len(data)} 条商品待上架到拼多多")

    results = []
    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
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

                # 登录后可能跳到首页，重新导航到分类页
                if "category" not in page.url:
                    await page.goto(PINDUODUO_GOODS_URL, wait_until="domcontentloaded")
                    await asyncio.sleep(3)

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

        keep_open = os.getenv("PDD_KEEP_OPEN", "").lower() in {"1", "true", "yes"}
        if keep_open and not await is_page_closed(page):
            keep_open_ms = int(os.getenv("PDD_KEEP_OPEN_MS", "60000"))
            logger.info(f"PDD_KEEP_OPEN=1，浏览器保留 {keep_open_ms // 1000} 秒便于检查")
            await page.wait_for_timeout(keep_open_ms)
            return

        try:
            await page.wait_for_timeout(1000)
            if not await is_page_closed(page):
                await browser.close()
        except Exception:
            pass
        logger.info("浏览器已关闭")


if __name__ == "__main__":
    asyncio.run(run_uploader())
