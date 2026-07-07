import asyncio
import os
import sys
import re

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright, Page
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import load_txt33_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    DOUDIAN_STATE_FILE, BROWSER_CHANNEL,
    DEFAULT_SALE_PRICE, DEFAULT_SPOT_STOCK, DEFAULT_PURCHASE_LIMIT,
    DOUDIAN_GOODS_URL,
)

logger = setup_logger("doudian_uploader")


async def find_by_text(page: Page, text: str, tag: str = "", index: int = 0) -> str | None:
    """标记元素 → 按文本匹配 → 返回 data-skyvern-id（XPath 兜底）"""
    return await page.evaluate("""([text, tag, index]) => {
        const isVisible = (el) => {
            const style = window.getComputedStyle(el);
            if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) return false;
            if (el.closest('[aria-hidden="true"]')) return false;
            const rect = el.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0;
        };
        const interactables = ['button', 'a', 'input', 'select', 'span',
            'div[role="button"]', 'div[class*="btn"]', 'div[class*="option"]',
            'div[class*="clickable"]', 'label'];
        const selector = interactables.join(',');
        const all = document.querySelectorAll(selector);
        let matchIdx = 0;
        for (let i = 0; i < all.length; i++) {
            const el = all[i];
            el.setAttribute('data-skyvern-id', 's' + i);
            if (!isVisible(el)) continue;
            if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
            if (tag && el.tagName.toLowerCase() !== tag.toLowerCase()) continue;
            const inner = (el.textContent || '').replace(/\\s+/g, ' ').trim();
            const placeholder = (el.getAttribute('placeholder') || '');
            if (inner.includes(text) || placeholder.includes(text)) {
                if (matchIdx === index) return 's' + i;
                matchIdx++;
            }
        }
        return null;
    }""", [text, tag, index])


async def find_by_text_click(page: Page, text: str, tag: str = "", index: int = 0, **kwargs) -> bool:
    """按文本找元素并点击"""
    sid = await find_by_text(page, text, tag, index)
    if sid:
        locator = page.locator(f'[data-skyvern-id="{sid}"]').first
        try:
            await locator.scroll_into_view_if_needed(timeout=3000)
        except Exception:
            pass
        try:
            await locator.click(timeout=5000, **kwargs)
        except Exception as e:
            logger.warning(f"find_by_text 普通点击失败，尝试强制/JS点击: '{text}' → {sid}: {e}")
            try:
                await locator.click(timeout=5000, force=True)
            except Exception:
                await locator.evaluate("(el) => el.click()")
        logger.info(f"find_by_text 点击: '{text}' → {sid}")
        return True
    return False


async def find_by_text_fill(page: Page, text: str, value: str, tag: str = "", index: int = 0) -> bool:
    """按文本找输入框并填入"""
    sid = await find_by_text(page, text, tag, index)
    if sid:
        inp = page.locator(f'[data-skyvern-id="{sid}"]')
        await inp.click()
        await inp.fill("")
        await page.keyboard.type(value, delay=30)
        logger.info(f"find_by_text 填入: '{text}' ← '{value}'")
        return True
    return False


async def is_page_closed(page: Page) -> bool:
    """检查页面是否已关闭"""
    try:
        return page.is_closed()
    except Exception:
        logger.warning("页面已关闭检查失败")
        return True


async def check_and_relogin(page: Page, context):
    """检查登录状态，失效则触发重新登录"""
    try:
        # 检测是否在登录页（URL 包含 login 或页面有登录按钮）
        current_url = page.url
        if "login" in current_url or "passport" in current_url:
            logger.warning("检测到登录页面，登录状态可能已失效")
            from jvlang.login.doudian_login import login_interactive
            success = await login_interactive(page, context, DOUDIAN_STATE_FILE)
            return success
        return True
    except Exception as e:
        logger.error(f"登录状态检查失败: {e}")
        return False


async def upload_main_images(page: Page, image_files: list[str]):
    """上传主图：点击上传区域 → 上传本地图片 → 点击确认"""
    if await is_page_closed(page):
        return False

    logger.info(f"准备上传 {len(image_files)} 张主图...")
    await page.wait_for_timeout(3000)

    try:
        
        try:
            try:
                select_files_wrapper = page.locator("//div[contains(@class,'material-upload-button') and contains(.,'商品正面图')]").first
                await select_files_wrapper.wait_for(state="visible", timeout=5000)

                async with page.expect_file_chooser(timeout=10000) as fc_info:
                    await select_files_wrapper.click()
            except Exception:
                logger.info("XPath failed for upload area, trying find_by_text...")
                if not await find_by_text_click(page, "商品正面图"):
                    logger.warning("Both XPath and find_by_text failed for upload area")
                    return False
                # Retry file chooser after find_by_text click
                try:
                    async with page.expect_file_chooser(timeout=10000) as fc_info:
                        await find_by_text_click(page, "商品正面图")
                except Exception:
                    logger.error("File chooser not triggered after find_by_text fallback")
                    return False

            file_chooser = await fc_info.value
            await file_chooser.set_files(image_files)
            logger.info("图片已选择，等待上传完成...")

            # 轮询等待图片上传完成（进度条消失 / 缩略图全部出现）
            uploaded = False
            for wait_i in range(30):
                await page.wait_for_timeout(1000)
                try:
                    # 检查是否还有上传中的进度条/loading
                    progress = page.locator('xpath=//div[contains(@class,"material-upload-button")]//div[contains(@class,"progress") or contains(@class,"loading") or contains(@class,"uploading")]')
                    if await progress.count() == 0:
                        uploaded = True
                        logger.info(f"图片上传完成 (等待 {wait_i + 1}s)")
                        break
                except Exception:
                    pass

            if not uploaded:
                logger.info("上传进度检测超时，使用固定等待 8s")
                await page.wait_for_timeout(8000)

        except Exception as e:
            logger.error(f"点击上传区域失败: {e}")
            return False

       
    except Exception as e:
        logger.error(f"主图上传失败: {e}")
        return False


async def generate_title_ai(page: Page):
    """智能生成标题：等待'立即使用'按钮出现并点击"""
    if await is_page_closed(page):
        return False
    try:
        use_btn = page.locator('xpath=//a[normalize-space()="立即使用"]').first
        await use_btn.wait_for(state="visible", timeout=15000)
        await use_btn.click()
        logger.info("已点击'立即使用'，标题已应用")
        return True
    except Exception:
        # XPath 失败，兜底用标记匹配
        logger.info("XPath未找到'立即使用'，尝试标记匹配...")
        try:
            await page.wait_for_timeout(3000)
            if await find_by_text_click(page, "立即使用", tag="a"):
                logger.info("标记匹配: 已点击'立即使用'")
                return True
        except Exception:
            pass
        logger.warning("智能生成标题失败（'立即使用'未出现或点击失败）")
        try:
            ai_ioc = page.locator('xpath=//div[@id="goods-title-wrapper"]//span[@class="ecom-g-input-suffix"]/span/img').first
            await ai_ioc.click()
        except Exception:
            logger.info("XPath failed for AI icon, trying find_by_text...")
            if not await find_by_text_click(page, "更多推荐"):
                logger.warning("Both XPath and find_by_text failed for AI icon")
        await page.wait_for_timeout(2000)
        try:
            first_recommend = page.locator('xpath=//li[1]//span[contains(@style,"rgb(86, 89, 96)")]').first
            await first_recommend.click()
            logger.info("已点击推荐标题")
            return True
        except Exception:
            logger.warning("推荐标题点击失败")
        await page.wait_for_timeout(5000)
        logger.warning("标题输入框不可见，可能未生成标题")
        return False


async def wait_category_ready(page: Page, max_wait: int = 20):
    """等待类目加载"""
    if await is_page_closed(page):
        return False

    for i in range(max_wait):
        try:
            category = page.locator('text=已选类目').first
            if await category.is_visible(timeout=1000):
                logger.info("类目加载完成")
                return True
        except Exception:
            logger.warning("类目可见性检查失败")
        await page.wait_for_timeout(1000)

    logger.warning("类目加载超时")
    return False


async def click_confirm_next(page: Page):
    """点击信息已确认，下一步"""
    if await is_page_closed(page):
        return False

    try:
        next_btn = page.locator('xpath=//span[text()="下一步"]').first

        for attempt in range(30):
            if await is_page_closed(page):
                return False
            try:
                if await next_btn.is_visible() and await next_btn.is_enabled():
                    await next_btn.click()
                    logger.info("已点击下一步")
                    await page.wait_for_timeout(3000)
                    return True
            except Exception:
                logger.warning("下一步按钮状态检查失败")
            await page.wait_for_timeout(500)

        # XPath 超时，兜底标记匹配
        logger.info("'下一步'按钮未就绪，尝试标记匹配...")
        try:
            await page.wait_for_timeout(2000)
            return await find_by_text_click(page, "下一步", tag="span")
        except Exception:
            pass
        return False
    except Exception as e:
        logger.error(f"点击下一步失败: {e}")
        return False


async def switch_to_manual_fill(page: Page):
    """新版抖店详情页需要先点击“切换手动填写”，否则规格图/颜色输入框不渲染。"""
    if await is_page_closed(page):
        return False

    manual_ready = page.locator(
        'xpath=//*[normalize-space()="批量上传规格图"]'
        '|//input[@placeholder="请选择/输入颜色分类"]'
        '|//div[@id="skuValue-尺码大小"]//input'
    ).first

    try:
        if await manual_ready.is_visible(timeout=1500):
            logger.info("已处于手动填写模式")
            return True
    except Exception:
        pass

    switch_btn = page.locator(
        'xpath=//button[contains(@class,"style_switchButton") and contains(normalize-space(),"切换手动填写")]'
    ).first

    try:
        if not await switch_btn.is_visible(timeout=5000):
            logger.info("XPath未找到「切换手动填写」，尝试文本匹配...")
            if not await find_by_text_click(page, "切换手动填写", tag="button", force=True):
                logger.warning("未找到「切换手动填写」按钮，继续后续流程")
                return False
        else:
            await switch_btn.scroll_into_view_if_needed()
            await switch_btn.click()
            logger.info("已点击「切换手动填写」")

        try:
            await manual_ready.wait_for(state="visible", timeout=15000)
            logger.info("手动填写模式已就绪")
            return True
        except Exception:
            logger.warning("点击切换手动填写后，规格/颜色输入区域未及时出现")
            return False
    except Exception as e:
        logger.warning(f"切换手动填写失败: {e}")
        return False


async def fill_title_manual(page: Page, title: str):
    """手动填写商品标题"""
    if await is_page_closed(page):
        return False

    try:
        title_input = page.locator('xpath=//input[@id="pg-title-input"]').first
        await title_input.wait_for(state="visible", timeout=10000)
        await title_input.click()
        await title_input.fill(title)
        logger.info(f"已填写标题: {title}")
        return True
    except Exception:
        logger.info("XPath failed for title input, trying find_by_text...")
        if not await find_by_text_fill(page, "商品标题", title):
            logger.warning("Both XPath and find_by_text failed for title input")
            return False
        return True





async def set_presale_mode(page: Page, days: int = 15):
    """设置预售模式"""
    if await is_page_closed(page):
        return False

    try:
        # 选择 现货预售混合
        try:
            presale_radio = page.locator('xpath=//span[text()="现货预售混合"]').first
            if await presale_radio.is_visible(timeout=5000):
                await presale_radio.click()
                logger.info("已设置预售模式")
                await page.wait_for_timeout(1000)
        except Exception:
            logger.info("XPath failed for '现货预售混合', trying find_by_text...")
            if not await find_by_text_click(page, "现货预售混合"):
                logger.warning("Both XPath and find_by_text failed for '现货预售混合'")
            await page.wait_for_timeout(1000)

        # 点击 48小时
        try:
            hours_48 = page.locator('xpath=//span[text()="48小时"]').first
            if await hours_48.is_visible(timeout=3000):
                await hours_48.click()
                logger.info("已选择48小时")
                await page.wait_for_timeout(500)
        except Exception:
            logger.info("XPath failed for '48小时', trying find_by_text...")
            if not await find_by_text_click(page, "48小时"):
                logger.warning("Both XPath and find_by_text failed for '48小时'")
            await page.wait_for_timeout(500)

        days_input = page.locator('xpath=//div[@attr-field-id="预售发货时间"]//input[@value="15"]').first
        if await days_input.is_visible(timeout=5000):
            await days_input.click()
            # await days_input.fill(str(days))
            logger.info("已选择15天内")

        return True
    except Exception as e:
        logger.error(f"设置预售模式失败: {e}")
        return False





async def handle_size_template(page: Page, size_format: str = "通用"):
    """处理尺码信息模板选择或图片识别上传"""
    if await is_page_closed(page):
        return False

    try:
        template_selector = 'xpath=(//div[text()="模板"]/following::input[@role="combobox"])[1]'
        template_element = page.locator(template_selector)
        

        if not await template_element.is_visible(timeout=3000):
            logger.info("未找到尺码信息模板选择器，跳过")
            return True

        logger.info("找到尺码信息模板选择器")

        # 点击模板选择器打开下拉框
        try:
            await template_element.click()
        except Exception:
            logger.info("XPath failed for '模板' click, trying find_by_text...")
            if not await find_by_text_click(page, "模板"):
                logger.warning("Both XPath and find_by_text failed for '模板'")
        await page.wait_for_timeout(1000)

        # 检查是否存在指定格式的选项
        option_xpath = f'//div[contains(@class,"ecom-g-select-item-option") and contains(text(),"{size_format}")]'
        option = page.locator(f'xpath={option_xpath}')


        if await option.is_visible(timeout=2000):
            await option.click()
            logger.info(f"已选择尺码模板: {size_format}")
            await page.wait_for_timeout(1000)
            return True

        # 不存在选项，使用图片识别上传
        logger.info(f"未找到尺码模板 {size_format}，使用图片识别上传")

        try:
            upload_btn = page.locator('xpath=//div[@id="anchor-尺码信息"]//button[contains(.,"上传图片识别")]')
            await upload_btn.click()
            logger.info("已点击上传图片识别")
        except Exception:
            logger.info("XPath failed for '上传图片识别', trying find_by_text...")
            if not await find_by_text_click(page, "上传图片识别", tag="button"):
                logger.warning("Both XPath and find_by_text failed for '上传图片识别'")
                raise
        await page.wait_for_timeout(2000)

        search_input = page.locator('xpath=//div[@class="combine-search"]//input[@placeholder="输入关键词"]')
        try:
            await search_input.fill("尺码格式")
            logger.info("已输入搜索关键词: 尺码格式")
        except Exception:
            logger.info("XPath failed for search input, trying find_by_text...")
            if not await find_by_text_fill(page, "输入关键词", "尺码格式"):
                logger.warning("Both XPath and find_by_text failed for search input")
        await page.wait_for_timeout(500)

        try:
            search_btn = page.locator('xpath=//div[@class="combine-search"]//button[contains(@class,"combine-button")]//span[text()=" 搜索 "]')
            await search_btn.click()
            logger.info("已点击搜索")
        except Exception:
            logger.info("XPath failed for '搜索', trying find_by_text...")
            if not await find_by_text_click(page, "搜索", tag="button"):
                logger.warning("Both XPath and find_by_text failed for '搜索'")
        await page.wait_for_timeout(2000)

        image = page.locator('xpath=//div[@class="material-images-wrapper"]//img[@class="card-image"]').first
        await image.click()
        logger.info("已选择图片")
        await page.wait_for_timeout(1000)

        try:
            confirm_drawer = page.locator('xpath=//div[@class="d-drawer-footer"]//button[contains(.,"确认")]')
            await confirm_drawer.click()
            logger.info("已点击确认（抽屉）")
        except Exception:
            logger.info("XPath failed for '确认' drawer, trying find_by_text...")
            if not await find_by_text_click(page, "确认", tag="button"):
                logger.warning("Both XPath and find_by_text failed for '确认' drawer")
        await page.wait_for_timeout(1500)

        try:
            confirm_modal = page.locator('xpath=//div[contains(@class,"d-modal-footer")]//button[normalize-space()="确定"]')
            await confirm_modal.click()
            logger.info("已点击确定（弹窗）")
        except Exception:
            logger.info("XPath failed for '确定' modal, trying find_by_text...")
            if not await find_by_text_click(page, "确定", tag="button"):
                logger.warning("Both XPath and find_by_text failed for '确定' modal")
        await page.wait_for_timeout(1000)

        return True

    except Exception as e:
        logger.error(f"处理尺码信息模板失败: {e}")
        return False


async def fill_colors(page: Page, colors: list[str]):
    """填写颜色：按顺序向已生成的输入框填写，点击 → 创建类型 → 输入 → 回车 → 确定"""
    if await is_page_closed(page):
        return False

    logger.info(f"准备填写 {len(colors)} 个颜色: {colors}")

    for i, color in enumerate(colors):
        if await is_page_closed(page):
            return False

        try:
            # 1. 按索引顺序点击对应的颜色输入框（上传规格图后已生成多个）
            try:
                color_inputs = page.locator('xpath=//div[contains(@class,"style_skuValue__")]//input[@placeholder="请选择/输入颜色分类"]')
                count = await color_inputs.count()
            except Exception:
                count = 0
            logger.info(f"当前颜色输入框数量: {count}")

            if count > 0:
                try:
                    await color_inputs.first.click()
                except Exception:
                    logger.info("XPath failed for color input, trying find_by_text...")
                    if not await find_by_text_click(page, "颜色分类"):
                        logger.warning("Both XPath and find_by_text failed for color input")
            else:
                logger.warning(f"第 {i+1} 个颜色输入框不存在")
                continue

            logger.info(f"已点击颜色分类输入框 ({i+1}/{len(colors)})")
            await page.wait_for_timeout(1000)

            # 2. 点击"创建类型"（取最后一个）
            try:
                create_type_btn = page.locator('xpath=(//span[contains(@class,"styles_newSKU")]//a[text()="创建类型"])[last()]').first
                await create_type_btn.wait_for(state="visible", timeout=5000)
                await create_type_btn.click()
                logger.info(f"已点击创建类型 ({i+1}/{len(colors)})")
            except Exception:
                logger.info("XPath failed for '创建类型', trying find_by_text...")
                if not await find_by_text_click(page, "创建类型"):
                    logger.warning("Both XPath and find_by_text failed for '创建类型'")
            await page.wait_for_timeout(1000)

            # 3. 输入颜色并回车
            await page.keyboard.type(color, delay=80)
            await page.keyboard.press('Enter')
            await page.wait_for_timeout(1000)

            # 4. 点击确定按钮（可能不每次都出现，短超时）
            try:
                confirm_btn = page.locator('xpath=//div[contains(@class,"styles_popupFooter")]//button[contains(.,"确定")]')
                if await confirm_btn.is_visible(timeout=2000):
                    await confirm_btn.click()
                    logger.info("已点击确定")
                    await page.wait_for_timeout(1000)
            except Exception:
                logger.info("XPath failed for '确定' popup, trying find_by_text...")
                if not await find_by_text_click(page, "确定", tag="button"):
                    logger.warning("Both XPath and find_by_text failed for '确定' popup")

            logger.info(f"已填写颜色 {i+1}: {color}")
            await page.wait_for_timeout(1500)

        except Exception as e:
            logger.warning(f"填写颜色 {i+1} 失败: {e}")

    return True


async def upload_spec_images(page: Page, image_paths: list[str]):
    """批量上传规格图"""
    if await is_page_closed(page):
        return False

    try:
        

        # 3. 选择文件
        upload_trigger = page.locator('text=批量上传规格图').first
        await upload_trigger.wait_for(state="visible", timeout=10000)

        async with page.expect_file_chooser(timeout=15000) as fc_info:
            await upload_trigger.click()

        file_chooser = await fc_info.value
        await file_chooser.set_files(image_paths)
        logger.info(f"规格图已选择 {len(image_paths)} 张")
        await page.wait_for_timeout(3000)

        # 4. 点击确认
        await page.wait_for_timeout(3000)

        

        await page.wait_for_timeout(3000)
        return True
    except Exception as e:
        logger.error(f"上传规格图失败: {e}")
        return False


async def fill_sizes(page: Page, sizes: list[str]):
    """填写尺码：点击下拉框 → 创建类型 → 输入尺码 → 回车 → 确定"""
    if await is_page_closed(page):
        return False

    logger.info(f"准备填写 {len(sizes)} 个尺码: {sizes}")

    for i, size in enumerate(sizes):
        if await is_page_closed(page):
            return False

        try:
            # 1. 点击尺码下拉框（每次用最后一个空输入框）
            try:
                size_dropdown = page.locator('xpath=//div[@id="skuValue-尺码大小"]//input[contains(@class,"ecom-g-cascader-input-multiple")]').last
                await size_dropdown.wait_for(state="visible", timeout=5000)
                await size_dropdown.click()
                logger.info(f"已点击尺码下拉框 ({i+1}/{len(sizes)})")
            except Exception:
                logger.info("XPath failed for size dropdown, trying find_by_text...")
                if not await find_by_text_click(page, "尺码"):
                    logger.warning("Both XPath and find_by_text failed for size dropdown")
            await page.wait_for_timeout(1000)

            # 2. 点击"创建类型"（取最后一个）
            try:
                create_type_btn = page.locator('xpath=(//span[contains(@class,"styles_newSKU")]//a[text()="创建类型"])[last()]').first
                await create_type_btn.wait_for(state="visible", timeout=5000)
                await create_type_btn.click()
                logger.info(f"已点击创建类型 ({i+1}/{len(sizes)})")
            except Exception:
                logger.info("XPath failed for '创建类型', trying find_by_text...")
                if not await find_by_text_click(page, "创建类型"):
                    logger.warning("Both XPath and find_by_text failed for '创建类型'")
            await page.wait_for_timeout(1000)

            # 3. 输入尺码并回车
            await page.keyboard.type(size, delay=80)
            await page.keyboard.press('Enter')
            await page.wait_for_timeout(1000)

            # 4. 点击确定按钮（可能不每次都出现，短超时）
            try:
                confirm_btn = page.locator('xpath=//div[contains(@class,"styles_popupFooter")]//button[contains(.,"确定")]')
                if await confirm_btn.is_visible(timeout=2000):
                    await confirm_btn.click()
                    logger.info("已点击确定")
                    await page.wait_for_timeout(1000)
            except Exception:
                logger.info("XPath failed for '确定' popup, trying find_by_text...")
                if not await find_by_text_click(page, "确定", tag="button"):
                    logger.warning("Both XPath and find_by_text failed for '确定' popup")

            logger.info(f"已填写尺码 {i+1}: {size}")
            await page.wait_for_timeout(1500)

        except Exception as e:
            logger.warning(f"填写尺码 {i+1} 失败: {e}")

    return True


async def select_brand(page: Page):
    """选择品牌：选择无品牌"""
    if await is_page_closed(page):
        return False

    try:
        await dismiss_guide_overlay(page)

        try:
            brand_input = page.locator('xpath=//div[@attr-field-id="品牌"]//input[contains(@class,"ecom-g-select-selection-search-input")]')
            if await brand_input.is_visible(timeout=3000):
                await brand_input.click(force=True)
                await page.wait_for_timeout(500)
                await page.keyboard.type("无品牌", delay=50)
                await page.wait_for_timeout(1200)

                option = page.locator('xpath=//div[@class="ecom-g-select-item-option-content" and text()="无品牌"]')
                await option.wait_for(state="visible", timeout=3000)
                await option.click()
                logger.info("已选择品牌: 无品牌")
                await page.wait_for_timeout(500)
                return True
            else:
                logger.warning("未找到品牌输入框")
                return False
        except Exception:
            logger.info("XPath failed for brand input, trying find_by_text...")
            if not await find_by_text_fill(page, "品牌", "无品牌"):
                logger.warning("Both XPath and find_by_text failed for brand")
                return False
            await page.wait_for_timeout(1200)
            # Try to select dropdown option by text
            await find_by_text_click(page, "无品牌")
            await page.wait_for_timeout(500)
            return True
    except Exception as e:
        logger.warning(f"选择品牌失败: {e}")
        return False


async def dismiss_guide_overlay(page: Page):
    """关闭引导蒙层（ecom-guide-single-content-wrapper）"""
    try:
        guide_btns = [
            'xpath=//div[contains(@class,"ecom-guide-single-content-wrapper")]//button',
            'xpath=//div[contains(@class,"ecom-guide-single-content-wrapper")]//*[contains(text(),"知道了")]',
            'xpath=//div[contains(@class,"ecom-guide-single-content-wrapper")]//*[contains(text(),"跳过")]',
            'xpath=//div[contains(@class,"ecom-guide-single-content-wrapper")]//*[contains(text(),"我知道了")]',
        ]
        for selector in guide_btns:
            try:
                btn = page.locator(selector).first
                if await btn.is_visible(timeout=1000):
                    await btn.click()
                    logger.info("已关闭引导蒙层")
                    await page.wait_for_timeout(500)
                    return True
            except Exception:
                pass
        overlay = page.locator('xpath=//div[contains(@class,"ecom-guide-single-content-wrapper")]')
        if await overlay.is_visible(timeout=500):
            await overlay.click()
            await page.wait_for_timeout(500)
            return True
    except Exception:
        pass

    # fallback: try find_by_text for common dismiss texts
    for text in ["知道了", "跳过", "我知道了"]:
        if await find_by_text_click(page, text):
            logger.info(f"find_by_text 已关闭引导蒙层: '{text}'")
            await page.wait_for_timeout(500)
            return True

    return False


async def fill_single_attribute(page: Page, attr_name: str, value: str):
    """填写单个属性：搜索下拉 或 tree-checkbox 两种类型自动适配"""
    try:
        await dismiss_guide_overlay(page)

        # 先检测是否搜索输入框类型
        try:
            search_xpath = f'//div[@attr-field-id="{attr_name}"]//input[contains(@class,"ecom-g-select-selection-search-input")]'
            search_input = page.locator(f'xpath={search_xpath}')
            search_visible = await search_input.is_visible(timeout=2000)
        except Exception:
            search_visible = False

        if search_visible:
            # ── 搜索下拉类型 ──
            try:
                await search_input.click(force=True)
                await page.wait_for_timeout(800)
                await search_input.click(force=True)
                await page.keyboard.press("Control+a")
                await page.keyboard.press("Backspace")
                await page.wait_for_timeout(300)
                await page.keyboard.type(str(value), delay=80)
                await page.wait_for_timeout(1500)
            except Exception:
                logger.info(f"XPath failed for '{attr_name}' search input, trying find_by_text...")
                if not await find_by_text_fill(page, attr_name, str(value)):
                    logger.warning(f"Both XPath and find_by_text failed for '{attr_name}' search input")

            # 精确匹配
            option = page.locator(f'xpath=//div[@class="ecom-g-select-item-option-content" and text()="{value}"]')
            if await option.is_visible(timeout=2000):
                await option.click()
                logger.info(f"已选择{attr_name}: {value}")
                return True

            # 模糊匹配
            fuzzy_option = page.locator(
                f'xpath=//div[contains(@class,"ecom-g-select-item-option-content") and contains(text(),"{value}")]'
            ).first
            if await fuzzy_option.is_visible(timeout=1500):
                fuzzy_text = await fuzzy_option.text_content()
                await fuzzy_option.click()
                logger.info(f"模糊匹配选择{attr_name}: {fuzzy_text}（输入: {value}）")
                return True

            # 暂无数据 → 新建
            no_data = page.locator('xpath=//div[contains(@class,"ecom-g-select-dropdown")]//div[text()="暂无数据"]')
            if await no_data.is_visible(timeout=3000):
                logger.info(f"{attr_name} 暂无数据，新建")
                try:
                    new_btn = page.locator(f'xpath=//span[contains(@class,"styles_newSKU") and contains(.,"新建{attr_name}")]')
                    await new_btn.wait_for(state="visible", timeout=5000)
                    await new_btn.click()
                except Exception:
                    logger.info(f"XPath failed for '新建{attr_name}', trying find_by_text...")
                    if not await find_by_text_click(page, f"新建{attr_name}"):
                        logger.warning(f"Both XPath and find_by_text failed for '新建{attr_name}'")
                await page.wait_for_timeout(800)
                await page.keyboard.type(str(value), delay=80)
                await page.wait_for_timeout(800)
                try:
                    confirm_icon = page.locator('xpath=//div[contains(@class,"styles_addSKUNameEditWrapper")]//img[@alt="确认"]')
                    await confirm_icon.wait_for(state="visible", timeout=5000)
                    await confirm_icon.click()
                except Exception:
                    logger.info("XPath failed for confirm icon, trying find_by_text...")
                    if not await find_by_text_click(page, "确认"):
                        logger.warning("Both XPath and find_by_text failed for confirm icon")
                logger.info(f"已新建{attr_name}: {value}")
                return True

            # 搜索下拉没匹配 → 回退到 tree-checkbox
            logger.info(f"搜索下拉未匹配{attr_name}，尝试 tree-checkbox...")

        # ── tree-checkbox 分支（无搜索输入框，或在搜索后回退）──
        # 确保下拉已打开
        try:
            inputs = page.locator(f'xpath=//div[@attr-field-id="{attr_name}"]//input')
            input_count = await inputs.count()
            clicked = False
            for input_idx in range(input_count - 1, -1, -1):
                candidate = inputs.nth(input_idx)
                try:
                    if await candidate.is_visible(timeout=300):
                        await candidate.scroll_into_view_if_needed(timeout=2000)
                        await candidate.click(timeout=3000, force=True)
                        clicked = True
                        break
                except Exception:
                    continue
            if clicked:
                await page.wait_for_timeout(1000)
            else:
                raise RuntimeError(f"{attr_name} 未找到可见输入框")
        except Exception:
            logger.info(f"XPath failed for '{attr_name}' tree input, trying find_by_text...")
            if not await find_by_text_click(page, attr_name):
                logger.warning(f"Both XPath and find_by_text failed for '{attr_name}' tree input")

        # 用 JS 在 tree 中勾选（带滚动）
        for attempt in range(5):
            result = await page.evaluate(f"""
                (() => {{
                    const titles = document.querySelectorAll('.ecom-g-select-tree-title');
                    for (const t of titles) {{
                        if (t.textContent.trim() === '{value}') {{
                            const cb = t.closest('.ecom-g-select-tree-treenode')
                                .querySelector('.ecom-g-select-tree-checkbox');
                            if (cb) {{ cb.click(); return 'exact'; }}
                        }}
                    }}
                    for (const t of titles) {{
                        if (t.textContent.includes('{value}')) {{
                            const cb = t.closest('.ecom-g-select-tree-treenode')
                                .querySelector('.ecom-g-select-tree-checkbox');
                            if (cb) {{ cb.click(); return 'contains:' + t.textContent.trim(); }}
                        }}
                    }}
                    return 'not found';
                }})()
            """)
            if result != 'not found':
                logger.info(f"已勾选{attr_name}: {value} ({result})")
                await page.wait_for_timeout(500)
                return True
            # 滚动 tree
            tree_holder = page.locator('xpath=//div[contains(@class,"ecom-g-select-tree-list-holder")]').first
            if await tree_holder.is_visible(timeout=500):
                await tree_holder.hover()
                await page.mouse.wheel(0, 100)
                await page.wait_for_timeout(500)

        logger.warning(f"填写{attr_name}未匹配到选项: {value}")
        return False

    except Exception as e:
        logger.warning(f"填写属性 {attr_name} 失败: {e}")
        return False


async def fill_age_range(page: Page, age_text: str):
    """适用年龄：tree-select checkbox 多选，固定勾选 3周岁以下 + 3-6 + 6-9"""
    if await is_page_closed(page):
        return False

    target_labels = ["3周岁以下", "3周岁以上", "6周岁以上", "8周岁以上"]
    logger.info(f"适用年龄固定勾选: {target_labels}")

    try:
        # 点击适用年龄输入框打开 tree 下拉
        try:
            age_input = page.locator(
                'xpath=//div[@attr-field-id="适用年龄"]//input'
            ).last
            if await age_input.is_visible(timeout=3000):
                await age_input.click(force=True)
                await page.wait_for_timeout(1500)
            else:
                logger.warning("未找到适用年龄输入框")
                return False
        except Exception:
            logger.info("XPath failed for age input, trying find_by_text...")
            if not await find_by_text_click(page, "适用年龄"):
                logger.warning("Both XPath and find_by_text failed for age input")
                return False
            await page.wait_for_timeout(1500)

        # 虚拟列表渲染，需要滚动让选项进入 DOM
        tree_holder = page.locator('xpath=//div[contains(@class,"ecom-g-select-tree-list-holder")]').first

        # 先滚到顶部
        if await tree_holder.is_visible(timeout=2000):
            await tree_holder.hover()
            await page.mouse.wheel(0, -3000)
            await page.wait_for_timeout(800)

        remaining = list(target_labels)
        for scroll_pass in range(6):  # 最多滚6轮
            if not remaining:
                break
            for label in list(remaining):
                result = await page.evaluate(f"""
                    (() => {{
                        const titles = document.querySelectorAll('.ecom-g-select-tree-title');
                        for (const t of titles) {{
                            if (t.textContent.trim() === '{label}') {{
                                const cb = t.closest('.ecom-g-select-tree-treenode')
                                    .querySelector('.ecom-g-select-tree-checkbox');
                                if (cb) {{ cb.click(); return 'exact'; }}
                            }}
                        }}
                        return 'not found';
                    }})()
                """)
                if result != 'not found':
                    logger.info(f"已勾选适用年龄: {label}")
                    remaining.remove(label)
                    await page.wait_for_timeout(400)

            if remaining:
                # 向下滚动让更多选项渲染
                if await tree_holder.is_visible(timeout=500):
                    await tree_holder.hover()
                    await page.mouse.wheel(0, 120)
                    await page.wait_for_timeout(600)

        if remaining:
            logger.warning(f"适用年龄未勾选: {remaining}")

        # 点击空白处关闭下拉
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(500)
        return True

    except Exception as e:
        logger.warning(f"填写适用年龄失败: {e}")
        return False


def parse_materials(material_str: str) -> list[dict]:
    """解析材质成分字符串，返回 [{name, percent}]

    示例输入: "棉95% 氨纶5%" 或 "聚酯纤维100%" 或 "棉95%氨纶5%"
    """
    materials = []
    # 先在百分号后面插空格，处理 "棉95%氨纶5%" 无空格拼接
    text = re.sub(r'(%)(\S)', r'\1 \2', str(material_str))
    parts = text.split()
    for part in parts:
        part = part.strip()
        if not part:
            continue
        match = re.match(r'([^\d%（()]+?)\s*[（(]?\s*(\d+)\s*[%）)]?', part)
        if match:
            name = match.group(1).strip()
            percent = int(match.group(2))
            materials.append({"name": name, "percent": percent})
        else:
            name = re.sub(r'[\d%()（）]+', '', part).strip()
            if name:
                materials.append({"name": name, "percent": 0})
    # 兜底：只有一个 0% 且总量不到 100 → 补足差额
    known = sum(m["percent"] for m in materials)
    zero_items = [m for m in materials if m["percent"] == 0]
    if known < 100 and len(zero_items) == 1:
        zero_items[0]["percent"] = 100 - known
    return materials


def normalize_material_name(name: str) -> str:
    """Normalize collected material names to Doudian option names."""
    value = str(name or "").strip()
    if value in {"其他材质", "其它材质"} or value.startswith(("其他", "其它")):
        return "其他"
    return value


def normalize_safety_level(value: str) -> str:
    """Doudian only accepts A/B/C safety levels; fallback invalid values to B类."""
    text = re.sub(r"\s+", "", str(value or "").strip().upper())
    if not text:
        return ""
    if text in {"A类", "A"} or "A类" in text or text.startswith("A"):
        return "A类"
    if text in {"B类", "B"} or "B类" in text or text.startswith("B"):
        return "B类"
    if text in {"C类", "C"} or "C类" in text or text.startswith("C"):
        return "C类"
    return "B类"


async def create_material_option(page: Page, material_name: str) -> bool:
    """Create a material option from the currently opened material dropdown."""
    if await is_page_closed(page):
        return False

    async def confirm_new_option_input() -> bool:
        try:
            new_value_input = page.locator(
                'xpath=//div[contains(@class,"ecom-g-select-dropdown") and not(contains(@style,"display: none"))]'
                '//input[contains(@placeholder,"属性值") or contains(@placeholder,"请输入")]'
            ).last
            await new_value_input.wait_for(state="visible", timeout=1500)
            await new_value_input.click()
            await new_value_input.fill("")
            await new_value_input.type(material_name, delay=50)
            await page.wait_for_timeout(300)

            clicked_confirm = await page.evaluate(
                """() => {
                    const visible = (el) => {
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && Number(style.opacity) !== 0
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const dropdowns = [...document.querySelectorAll('.ecom-g-select-dropdown')].filter(visible);
                    const input = dropdowns.flatMap((root) => [...root.querySelectorAll('input')])
                        .filter(visible)
                        .find((el) => (el.placeholder || '').includes('属性值') || (el.placeholder || '').includes('请输入'));
                    if (!input) return false;
                    const inputRect = input.getBoundingClientRect();
                    const root = dropdowns.find((el) => el.contains(input)) || document;
                    const candidates = [...root.querySelectorAll('button, span, i, svg')]
                        .filter(visible)
                        .map((el) => ({ el, rect: el.getBoundingClientRect() }))
                        .filter(({ rect }) => (
                            rect.left >= inputRect.right - 4
                            && rect.top <= inputRect.bottom + 8
                            && rect.bottom >= inputRect.top - 8
                        ))
                        .sort((a, b) => a.rect.left - b.rect.left);
                    const target = candidates[0]?.el;
                    if (!target) return false;
                    target.click();
                    return true;
                }"""
            )
            if clicked_confirm:
                logger.info(f"已填写并确认新建材质: {material_name}")
                await page.wait_for_timeout(1000)
                return True

            await new_value_input.press("Enter")
            logger.info(f"已回车确认新建材质: {material_name}")
            await page.wait_for_timeout(1000)
            return True
        except Exception as e:
            logger.warning(f"确认新建材质失败: {e}")
            return False

    try:
        clicked = await page.evaluate(
            """(materialName) => {
                const visible = (el) => {
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && Number(style.opacity) !== 0
                        && rect.width > 0
                        && rect.height > 0;
                };
                const nodes = [...document.querySelectorAll(
                    '.ecom-g-select-dropdown span, .ecom-g-select-dropdown a, .ecom-g-select-dropdown button, ' +
                    'span[class*="styles_newSKU"], a[class*="styles_newSKU"], button[class*="styles_newSKU"]'
                )].filter(visible);
                const candidates = nodes.filter((el) => {
                    const text = (el.textContent || '').replace(/\\s+/g, '').trim();
                    if (!text) return false;
                    if (!text.includes('新建') && !text.includes('创建')) return false;
                    return text.includes(materialName) || text.includes('选项') || text.includes('材质') || text.length <= 8;
                });
                const target = candidates[candidates.length - 1];
                if (!target) return '';
                target.click();
                return (target.textContent || '').replace(/\\s+/g, ' ').trim();
            }""",
            material_name,
        )
        if clicked:
            logger.info(f"已点击新建材质选项: {clicked}")
            return await confirm_new_option_input()
    except Exception as e:
        logger.warning(f"JS查找新建材质失败: {e}")

    try:
        for text in (f"新建{material_name}", f"创建{material_name}", "新建选项", "创建选项", "新建"):
            if await find_by_text_click(page, text, force=True):
                logger.info(f"已点击新建材质选项: {text}")
                return await confirm_new_option_input()
    except Exception as e:
        logger.warning(f"文本匹配新建材质失败: {e}")

    return False


async def fill_material_composition(page: Page, material_str: str):
    """填写面料材质（材质名称 + 百分比，支持多个）
    
    规则：
    - Excel 的材质成分字段对应抖店的"面料材质"
    - 材质和百分比分开填
    - 多个材质点击"添加材质"
    - 如果材质含'其他'且占比>15%，用聚酯纤维补到<=15%
    """
    if await is_page_closed(page):
        return False

    materials = parse_materials(material_str)
    if not materials:
        logger.warning("无材质数据可填写")
        return False

    logger.info(f"解析到 {len(materials)} 个材质: {materials}")

    # 处理'其他'占比不能超过15%的规则
    processed = []
    polyester_extra = 0
    for m in materials:
        m = {**m, "name": normalize_material_name(m["name"])}
        if "其他" in m["name"] and m["percent"] > 15:
            polyester_extra += m["percent"] - 15
            processed.append({"name": m["name"], "percent": 15})
        else:
            processed.append(m)

    if polyester_extra > 0:
        # 检查是否已有聚酯纤维
        found = False
        for m in processed:
            if m["name"] == "聚酯纤维":
                m["percent"] += polyester_extra
                found = True
                break
        if not found:
            processed.append({"name": "聚酯纤维", "percent": polyester_extra})
        logger.info(f"'其他'超过15%，已用聚酯纤维补充，调整后: {processed}")

    for i, mat in enumerate(processed):
        if await is_page_closed(page):
            return False

        try:
            # 第2个及之后需要点击"添加材质"
            if i > 0:
                try:
                    add_btn = page.locator('xpath=//button[span[text()="添加材质"]]')
                    await add_btn.wait_for(state="visible", timeout=3000)
                    await add_btn.click()
                    logger.info("已点击添加材质")
                except Exception:
                    logger.info("XPath failed for '添加材质', trying find_by_text...")
                    if not await find_by_text_click(page, "添加材质", tag="button"):
                        logger.warning("Both XPath and find_by_text failed for '添加材质'")
                await page.wait_for_timeout(1000)

            # 填写材质名称：按顺序定位第 i+1 个面料材质输入框
            material_selected = False
            try:
                mat_input = page.locator('xpath=//div[@attr-field-id="面料材质"]//input[contains(@class,"ecom-g-select-selection-search-input")]').nth(i)
                await mat_input.wait_for(state="visible", timeout=3000)
                await mat_input.click()
                await page.keyboard.press("Control+a")
                await page.keyboard.press("Backspace")
                await page.wait_for_timeout(500)
                await page.keyboard.type(mat["name"], delay=50)
                await page.wait_for_timeout(1200)
            except Exception:
                logger.info("XPath failed for material input, trying find_by_text...")
                if not await find_by_text_fill(page, "面料材质", mat["name"]):
                    logger.warning("Both XPath and find_by_text failed for material input")

            no_data = page.locator(
                'xpath=//div[contains(@class,"ecom-g-select-dropdown") and not(contains(@style,"display: none"))]//*[normalize-space()="暂无数据"]'
            )
            has_no_data = False
            try:
                has_no_data = await no_data.is_visible(timeout=800)
            except Exception:
                has_no_data = False

            force_create = mat["name"] == "其他" or has_no_data
            if force_create:
                logger.info(f"材质需要新建: {mat['name']} (no_data={has_no_data})")
            else:
                # 尝试从下拉框选择
                option = page.locator(f'xpath=//div[@class="ecom-g-select-item-option-content" and text()="{mat["name"]}"]')
                if await option.is_visible(timeout=1500):
                    await option.click()
                    material_selected = True
                    logger.info(f"已选择材质: {mat['name']}")
                else:
                    fuzzy_option = page.locator(
                        f'xpath=//div[contains(@class,"ecom-g-select-item-option-content") and contains(text(),"{mat["name"]}")]'
                    ).first
                    if await fuzzy_option.is_visible(timeout=1500):
                        fuzzy_text = await fuzzy_option.text_content()
                        await fuzzy_option.click()
                        material_selected = True
                        logger.info(f"模糊匹配选择材质: {fuzzy_text}（输入: {mat['name']}）")

            if not material_selected:
                if not await create_material_option(page, mat["name"]):
                    logger.warning(f"新建材质选项失败，跳过该项百分比: {mat}")
                    continue

                await page.wait_for_timeout(800)
                selected_text = ""
                try:
                    selected_text = (
                        await page.locator(
                            'xpath=//div[@attr-field-id="面料材质"]//span[contains(@class,"ecom-g-select-selection-item")]'
                        ).nth(i).text_content(timeout=2000)
                    ) or ""
                except Exception:
                    selected_text = ""

                if mat["name"] not in selected_text:
                    logger.warning(f"新建材质后未确认选中: 期望={mat['name']} 实际={selected_text}")
                    continue

                material_selected = True
                logger.info(f"已新建并选中材质: {mat['name']}")

            await page.wait_for_timeout(800)

            # 填写百分比
            if mat["percent"] > 0:
                try:
                    percent_input = page.locator('xpath=//div[@attr-field-id="面料材质"]//input[contains(@class,"ecom-g-input") and not(contains(@class,"select"))]').nth(i)
                    await percent_input.wait_for(state="visible", timeout=3000)
                    await percent_input.click()
                    await percent_input.fill(str(mat["percent"]))
                    logger.info(f"已填写百分比: {mat['percent']}%")
                except Exception:
                    logger.info("XPath failed for material percent input, trying find_by_text...")
                    if not await find_by_text_fill(page, "成分含量", str(mat["percent"])):
                        logger.warning("Both XPath and find_by_text failed for material percent")

            await page.wait_for_timeout(500)

        except Exception as e:
            logger.warning(f"填写材质 {i+1} ({mat['name']}) 失败: {e}")

    return True


async def _fill_plain_input(locator, value: str) -> bool:
    try:
        await locator.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass
    try:
        await locator.click(timeout=3000, force=True)
        await locator.fill("")
        await locator.type(value, delay=30)
    except Exception:
        try:
            await locator.fill(value, timeout=3000)
        except Exception:
            pass

    try:
        current = await locator.input_value(timeout=1000)
        if current == value:
            return True
    except Exception:
        pass

    try:
        await locator.evaluate(
            """(el, val) => {
                el.value = val;
                el.dispatchEvent(new Event('input', {bubbles: true}));
                el.dispatchEvent(new Event('change', {bubbles: true}));
                el.dispatchEvent(new Event('blur', {bubbles: true}));
            }""",
            value,
        )
        return await locator.input_value(timeout=1000) == value
    except Exception:
        return False


async def fill_required_text_attribute_fallbacks(page: Page):
    """Fill required free-text attributes such as 里料材质成分含量.

    Douyin sometimes exposes required attributes as plain inputs under
    attr-field-id instead of select widgets. If they are left empty, publish is
    blocked even when the core material selector has already been filled.
    """
    if await is_page_closed(page):
        return False

    handled = 0
    try:
        fields = page.locator('xpath=//div[@attr-field-id]')
        count = await fields.count()
    except Exception as e:
        logger.warning(f"扫描必填文本属性失败: {e}")
        return False

    explicit_names = {"里料材质成分含量"}
    for idx in range(count):
        field = fields.nth(idx)
        try:
            attr_name = (await field.get_attribute("attr-field-id")) or ""
            attr_name = attr_name.strip()
            if not attr_name:
                continue

            required_count = await field.locator('xpath=.//*[contains(@class,"styles_required")]').count()
            is_required = required_count > 0 or attr_name in explicit_names
            if not is_required:
                continue

            input_locators = field.locator(
                'xpath=.//input['
                'not(@disabled) and not(@readonly) '
                'and not(contains(@class,"ecom-g-select-selection-search-input")) '
                'and not(@role="switch")'
                ']'
            )
            input_count = await input_locators.count()
            if input_count == 0:
                continue

            input_box = input_locators.first
            try:
                current = (await input_box.input_value(timeout=1000)).strip()
            except Exception:
                current = ""
            if current:
                logger.info(f"必填文本属性已存在值，跳过: {attr_name}={current}")
                continue

            filled = False
            for value in ("无", "其他"):
                if await _fill_plain_input(input_box, value):
                    logger.info(f"已兜底填写必填文本属性: {attr_name}={value}")
                    filled = True
                    handled += 1
                    break

            if filled:
                continue

            try:
                await input_box.click(timeout=3000, force=True)
                await page.wait_for_timeout(800)
                first_option = page.locator(
                    'xpath=//div[contains(@class,"ecom-g-select-dropdown") '
                    'and not(contains(@style,"display: none"))]'
                    '//*[contains(@class,"ecom-g-select-item-option-content") '
                    'or contains(@class,"ecom-g-select-tree-title")]'
                ).first
                if await first_option.is_visible(timeout=1500):
                    option_text = (await first_option.text_content()) or ""
                    await first_option.click()
                    logger.info(f"已兜底点选必填文本属性首个选项: {attr_name}={option_text.strip()}")
                    handled += 1
            except Exception as e:
                logger.warning(f"必填文本属性兜底失败: {attr_name}: {e}")
        except Exception as e:
            logger.warning(f"处理必填文本属性异常 idx={idx}: {e}")

    return handled > 0


async def fill_product_attributes(page: Page, item: dict):
    """填写商品属性（品牌、风格、季节、面料材质、安全等级）"""
    if await is_page_closed(page):
        return False

    logger.info("开始填写商品属性...")

    # 先关闭可能存在的引导蒙层
    await dismiss_guide_overlay(page)

    # 1. 选择品牌（无品牌）
    await select_brand(page)

    # 2. 填写普通下拉属性
    simple_attrs = {
        "style": "风格",
        "season": "适用季节",
        "safety_level": "安全等级",
    }

    for key, attr_name in simple_attrs.items():
        value = item.get(key)
        if not value:
            continue
        if key == "safety_level":
            normalized = normalize_safety_level(str(value))
            if normalized != str(value).strip():
                logger.info(f"安全等级 {value} 不可用，改填 {normalized}")
            value = normalized
        await fill_single_attribute(page, attr_name, str(value))

    # 3. 填写面料材质（材质成分，含材质名+百分比）
    material_value = item.get("material_composition")
    if material_value:
        await fill_material_composition(page, str(material_value))

    await fill_required_text_attribute_fallbacks(page)

    return True


async def batch_fill_price_stock(page: Page, sale_price: str, market_price: str, stock: int = 10):
    """批量填写价格库存"""
    if await is_page_closed(page):
        return False

    try:

        # 售价
        try:
            sale_price_input = page.locator('xpath=//div[contains(@class,"styles_inputBox__IyUnP")]//input[@placeholder="价格"]')
            if await sale_price_input.is_visible(timeout=5000):
                await sale_price_input.click()
                await sale_price_input.fill(sale_price)
                logger.info(f"已填写售价: {sale_price}")
        except Exception:
            logger.info("XPath failed for price input, trying find_by_text...")
            if not await find_by_text_fill(page, "价格", sale_price):
                logger.warning("Both XPath and find_by_text failed for price input")

        # 现货库存 0
        try:
            spot_stock_input = page.locator('xpath=//div[contains(@class,"styles_inputBox__IyUnP")]//input[@placeholder="现货库存"]')
            if await spot_stock_input.is_visible(timeout=5000):
                await spot_stock_input.click()
                await spot_stock_input.fill(DEFAULT_SPOT_STOCK)
                logger.info(f"已填写现货库存: {DEFAULT_SPOT_STOCK}")
        except Exception:
            logger.info("XPath failed for spot stock input, trying find_by_text...")
            if not await find_by_text_fill(page, "现货库存", DEFAULT_SPOT_STOCK):
                logger.warning("Both XPath and find_by_text failed for spot stock input")

        # 预售库存
        try:
            presale_stock_input = page.locator('xpath=//div[contains(@class,"styles_inputBox__IyUnP")]//input[@placeholder="预售库存"]')
            if await presale_stock_input.is_visible(timeout=5000):
                await presale_stock_input.click()
                await presale_stock_input.fill(str(stock))
                logger.info(f"已填写预售库存: {stock}")
        except Exception:
            logger.info("XPath failed for presale stock input, trying find_by_text...")
            if not await find_by_text_fill(page, "预售库存", str(stock)):
                logger.warning("Both XPath and find_by_text failed for presale stock input")



        # 点击批量设置按钮
        try:
            batch_set_btn = page.locator('xpath=//button[contains(@class,"styles_setting__") and .//span[text()="批量设置"]]').first
            if await batch_set_btn.is_visible(timeout=5000):
                await batch_set_btn.click()
                logger.info("已点击批量设置按钮")
                await page.wait_for_timeout(2000)
        except Exception:
            logger.info("XPath failed for '批量设置', trying find_by_text...")
            if not await find_by_text_click(page, "批量设置", tag="button"):
                logger.warning("Both XPath and find_by_text failed for '批量设置'")

        await page.wait_for_timeout(1000)
        return True
    except Exception as e:
        logger.error(f"批量填写失败: {e}")
        return False


def clean_sizes(sizes_text: str) -> list[str]:
    """清洗尺码数据，只保留数字"""
    cleaned = re.sub(r"[\[\]'\"]", "", str(sizes_text))
    sizes = re.findall(r'\d+', cleaned)
    return sizes


async def process_single_item(page: Page, item: dict, index: int):
    """处理单个商品"""
    logger.info(f"\n{'='*60}")
    logger.info(f"--- 正在处理第 {index} 条商品 ---")

    image_path = item.get("image_path")
    title = item.get("title")
    color = item.get("color")
    sale_price = item.get("sale_price")
    price = item.get("price")
    color_image_paths = item.get("color_image_paths", "")
    sizes = item.get("sizes", "")

    logger.info(f"标题: {title}")
    logger.info(f"采集售价: {sale_price}, 采集原价: {price}, 抖店固定售价: {DEFAULT_SALE_PRICE}")

    if await is_page_closed(page):
        return False

    # 1. 上传主图
    image_files = get_images_from_folder(str(image_path)) if image_path else []
    if image_files:
        await upload_main_images(page, image_files)
    else:
        logger.warning("无主图可上传")

    # 2. 点击"立即使用"
    title_generated = await generate_title_ai(page)

    # 3. 等待"更多推荐"元素出现（判断页面是否正常加载）
    try:
        more_btn = page.locator('xpath=//button[contains(@class,"ecom-g-btn-link") and .//span[text()="更多推荐"]]')
        await more_btn.wait_for(state="visible", timeout=15000)
        logger.info("已检测到'更多推荐'元素，页面加载正常")
    except Exception:
        logger.info("XPath failed for '更多推荐', trying find_by_text...")
        # Try find_by_text as fallback for page load detection
        more_found = await find_by_text(page, "更多推荐")
        if not more_found:
            logger.warning("未检测到'更多推荐'元素，继续执行")
            # 检查是否跳到了登录页（真正异常才重试）
            current_url = page.url
            if "login" in current_url or "passport" in current_url:
                logger.error("页面跳转到登录页，需要重新登录")
                return None
        else:
            logger.info("find_by_text 已检测到'更多推荐'元素，页面加载正常")

    # 4. 点击下一步
    await click_confirm_next(page)

    # 4b. 新版页面需要切换手动填写，才会出现规格图、颜色、尺码输入区域
    await switch_to_manual_fill(page)

    # 5. 如果智能生成失败，手动填写标题
    if not title_generated and title:
        await fill_title_manual(page, title)

    # 6. 生成导购短标题
    # await generate_short_title_ai(page)

    # 7. 设置预售
    await set_presale_mode(page, 15)

    # 8. 选择尺码规格
    # await select_size_spec(page)

    # 9. 处理尺码信息模板
    await handle_size_template(page, "通用")

    # 10. 上传规格图
    if color_image_paths:
        spec_image_paths = [p.strip() for p in str(color_image_paths).split() if p.strip()]
        if spec_image_paths:
            all_spec_images = []
            for path in spec_image_paths:
                images = get_images_from_folder(path)
                all_spec_images.extend(images)

            if all_spec_images:
                await upload_spec_images(page, all_spec_images)
            else:
                logger.warning(f"规格图路径无有效图片: {spec_image_paths}")
    else:
        logger.warning("无规格图路径(color_image_paths为空)")

    # 11. 填写颜色
    if color:
        colors = [c.strip() for c in str(color).split() if c.strip()]
        await fill_colors(page, colors)

    # 12. 填写尺码
    if sizes:
        size_list = clean_sizes(str(sizes))
        if size_list:
            await fill_sizes(page, size_list)

    # 13. 填写商品属性（风格、季节、材质成分、面料、安全等级）
    await fill_product_attributes(page, item)

    # 14. 批量填写价格库存：抖店上架使用固定售价，不读取采集价格文本
    await batch_fill_price_stock(
        page,
        str(DEFAULT_SALE_PRICE),
        str(DEFAULT_SALE_PRICE),
        int(DEFAULT_PURCHASE_LIMIT),
    )

    if os.getenv("DOUDIAN_DRY_RUN", "").lower() in {"1", "true", "yes"}:
        logger.info("DOUDIAN_DRY_RUN=1，测试模式已停在发布商品前")
        return True

    # 15. 提交商品
    try:
        submit_btn = page.locator('xpath=//button[span[text()="发布商品"]]').first
        await submit_btn.click(timeout=5000)
        logger.info("已点击提交商品")
        await page.wait_for_timeout(3000)
    except Exception:
        logger.info("XPath未找到'发布商品'，尝试标记匹配...")
        if not await find_by_text_click(page, "发布商品", tag="button", force=True):
            logger.error("提交商品失败：XPath和标记匹配均未找到")

    await page.wait_for_timeout(2000)
    logger.info(f"第 {index} 条处理完成")
    return True


async def run_uploader():
    """抖店批量上架入口"""

    # 检查登录状态文件
    if not os.path.exists(DOUDIAN_STATE_FILE):
        logger.error(f"未找到登录状态文件: {DOUDIAN_STATE_FILE}")
        logger.error("请先执行: python main.py login doudian")
        return

    # 读取上架数据
    data = load_txt33_data()
    if not data:
        logger.error("无可用上架数据，请检查 txt33_products.json 文件")
        return

    logger.info(f"共 {len(data)} 条商品待上架到抖店")

    results = []

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, state_file=DOUDIAN_STATE_FILE, no_viewport=True)
        page = await context.new_page()

        for i, item in enumerate(data, 1):
            max_retries = 2
            success = False

            for retry in range(max_retries + 1):
                try:
                    # 导航到商品发布页
                    await page.goto(DOUDIAN_GOODS_URL, wait_until="domcontentloaded")
                    await asyncio.sleep(3)

                    # 检查登录状态
                    login_ok = await check_and_relogin(page, context)
                    if not login_ok:
                        logger.error("登录失败，终止上架")
                        break

                    await handle_popups(page)

                    result = await process_single_item(page, item, i)

                    if result is None:
                        # 仅"更多推荐"元素未出现时，重启浏览器重试
                        if retry < max_retries:
                            logger.warning(f"第 {i} 条第 {retry+1} 次未检测到'更多推荐'，重启浏览器重试...")
                            await browser.close()
                            browser = await launch_browser(p, channel=BROWSER_CHANNEL)
                            context = await create_context(browser, state_file=DOUDIAN_STATE_FILE, no_viewport=True)
                            page = await context.new_page()
                            continue
                        else:
                            logger.error(f"第 {i} 条重试 {max_retries} 次仍失败，跳过")
                            success = False
                    else:
                        success = result
                    break

                except Exception as e:
                    # 手动关闭浏览器或其他异常，不重试直接退出
                    logger.error(f"处理第 {i} 条出错: {e}")
                    if await is_page_closed(page):
                        logger.info("浏览器已被手动关闭，停止执行")
                        results.append({"index": i, "title": item.get("title", ""), "success": False})
                        # 直接跳出整个循环
                        break
                    success = False
                    break
            else:
                results.append({
                    "index": i,
                    "title": item.get("title", ""),
                    "success": success,
                })
                if i < len(data):
                    await page.wait_for_timeout(2000)
                continue

            # 如果是 break 出来的（手动关闭或登录失败），添加结果并退出
            if await is_page_closed(page):
                results.append({"index": i, "title": item.get("title", ""), "success": False})
                break

            results.append({
                "index": i,
                "title": item.get("title", ""),
                "success": success,
            })

            if i < len(data):
                await page.wait_for_timeout(2000)

        # 汇总
        success_count = sum(1 for r in results if r.get("success"))
        failed_count = sum(1 for r in results if not r.get("success"))
        logger.info(f"\n{'='*60}")
        logger.info(f"全部完成！共处理 {len(data)} 条，成功 {success_count}，失败 {failed_count}")

        await page.wait_for_timeout(5000)
        await browser.close()
        logger.info("浏览器已关闭")


if __name__ == "__main__":
    asyncio.run(run_uploader())
