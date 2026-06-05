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
    XHS_STATE_FILE, BROWSER_CHANNEL,
    DEFAULT_SALE_PRICE, DEFAULT_SKU_FIRST_PRICE,
    XHS_GOODS_URL,
)

logger = setup_logger("xhs_uploader")
XHS_DEFAULT_STOCK = int(os.getenv("XHS_DEFAULT_STOCK", "100"))


async def is_page_closed(page: Page) -> bool:
    """检查页面是否已关闭"""
    try:
        return page.is_closed()
    except:
        return True


async def upload_main_images(page: Page, image_files: list[str]):
    """上传主图：点击上传区域 → 上传本地图片 → 点击遮挡层触发上传"""
    if await is_page_closed(page):
        return False
    
    logger.info(f"准备上传 {len(image_files)} 张主图...")
    await page.wait_for_timeout(3000)
    
    try:
        # 1. 点击上传区域
        upload_area = page.locator('.upload-trigger, .upload-anchor').first
        await upload_area.wait_for(state="visible", timeout=10000)
        await upload_area.click()
        logger.info("已点击上传区域")
        await page.wait_for_timeout(2000)
        
        # 2. 点击"上传本地图片"
        upload_btn = page.locator('button:has-text("上传本地图片")').first
        await upload_btn.wait_for(state="visible", timeout=10000)
        await upload_btn.click()
        logger.info("已点击上传本地图片")
        await page.wait_for_timeout(2000)
        
        # 3. 点击遮挡层 select-files-wrapper（这是真正触发上传的元素）
        try:
            select_files_wrapper = page.locator('.select-files-wrapper').first
            await select_files_wrapper.wait_for(state="visible", timeout=5000)
            
            async with page.expect_file_chooser(timeout=10000) as fc_info:
                await select_files_wrapper.click()
            
            file_chooser = await fc_info.value
            await file_chooser.set_files(image_files)
            logger.info("图片已选择")
            await page.wait_for_timeout(3000)
        except Exception as e:
            logger.error(f"点击上传区域失败: {e}")
            return False
        
        # 4. 点击确认按钮（使用force=True强制点击，因为可能被遮挡）
        await page.wait_for_timeout(3000)
        
        try:
            confirm_btn = page.locator('.d-drawer-footer button:has-text("确认")').first 
            await confirm_btn.wait_for(state="visible", timeout=5000)
            await confirm_btn.click(force=True)
            logger.info("主图上传完成")
        except Exception as e:
            logger.error(f"点击确认按钮失败: {e}")
            return False
        
        await page.wait_for_timeout(3000)
        return True
    except Exception as e:
        logger.error(f"主图上传失败: {e}")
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
        except:
            pass
        await page.wait_for_timeout(1000)
    
    logger.warning("类目加载超时")
    return False


async def click_confirm_next(page: Page):
    """点击信息已确认，下一步"""
    if await is_page_closed(page):
        return False
    
    try:
        next_btn = page.locator('button:has-text("信息已确认"), button:has-text("下一步")').first
        
        for attempt in range(30):
            if await is_page_closed(page):
                return False
            try:
                if await next_btn.is_visible() and await next_btn.is_enabled():
                    await next_btn.click()
                    logger.info("已点击下一步")
                    await page.wait_for_timeout(3000)
                    return True
            except:
                pass
            await page.wait_for_timeout(500)
        
        return False
    except Exception as e:
        logger.error(f"点击下一步失败: {e}")
        return False


async def fill_title_manual(page: Page, title: str):
    """填写商品标题（XPath: //*[@id="anchor-cell-itemName"]/div[2]/div[1]）"""
    if await is_page_closed(page):
        return False
    
    try:
        title_input = page.locator('xpath=//*[@id="anchor-cell-itemName"]/div[2]/div[1]//input').first
        await title_input.wait_for(state="visible", timeout=10000)
        await title_input.click()
        await title_input.fill(title)
        logger.info(f"已填写标题: {title}")
        return True
    except Exception as e:
        logger.error(f"填写标题失败: {e}")
        return False



async def set_presale_mode(page: Page, days: int = 15):
    """设置预售模式（XPath: //*[@id="anchor-cell-itemDelivery"]/div[2]/div[3]/div/div[2]/div）"""
    if await is_page_closed(page):
        return False
    
    try:
        presale_radio = page.locator('text=全款预售').first
        if await presale_radio.is_visible(timeout=5000):
            await presale_radio.click()
            logger.info("已设置全款预售")
            await page.wait_for_timeout(1000)
        
        # XPath: //*[@id="anchor-cell-itemDelivery"]/div[2]/div[3]/div/div[2]/div
        days_input = page.locator('xpath=//*[@id="anchor-cell-itemDelivery"]/div[2]/div[3]/div/div[2]/div//input')
        if await days_input.is_visible(timeout=5000):
            await days_input.click()
            await days_input.fill(str(days))
            logger.info(f"已设置发货天数: {days}天")
        
        return True
    except Exception as e:
        logger.error(f"设置预售模式失败: {e}")
        return False


async def set_hot_workflow_presale_mode(page: Page, days: int = 15):
    """爆品小红书专用：全款预售模式，付款后 N 天内发货。"""
    if await is_page_closed(page):
        return False

    try:
        delivery = page.locator('xpath=//*[@id="anchor-cell-itemDelivery"]')
        await delivery.scroll_into_view_if_needed(timeout=5000)
        mode_candidates = [
            delivery.locator('xpath=.//div[contains(@class, "radio") and contains(normalize-space(.), "全款预售")]').first,
            delivery.locator('xpath=.//*[contains(normalize-space(.), "全款预售模式")]/ancestor::*[contains(@class, "radio")][1]').first,
            delivery.get_by_text("全款预售模式", exact=True),
            delivery.locator('xpath=.//*[contains(normalize-space(.), "全款预售模式")]').first,
            delivery.locator('xpath=.//*[contains(normalize-space(.), "全款预售")]').first,
            page.get_by_text("全款预售模式", exact=True),
        ]
        mode_clicked = False
        for candidate in mode_candidates:
            try:
                if await candidate.is_visible(timeout=3000):
                    await candidate.click()
                    logger.info("爆品流程：已选择全款预售模式")
                    mode_clicked = True
                    break
            except Exception:
                continue
        if not mode_clicked:
            logger.warning("爆品流程：未找到全款预售模式选项")
        await page.wait_for_timeout(1000)

        input_candidates = [
            delivery.locator('xpath=.//*[contains(normalize-space(.), "全款预售发货时间")]/following::input[1]'),
            delivery.locator('xpath=.//*[contains(normalize-space(.), "付款后")]/following::input[1]'),
            delivery.locator('xpath=.//input[not(@disabled) and not(@readonly)]').last,
            delivery.locator('xpath=.//input[@type="number"]').first,
            delivery.locator('xpath=.//input').first,
        ]
        for candidate in input_candidates:
            try:
                if await candidate.is_visible(timeout=3000):
                    if await _fill_and_verify_input(candidate, str(days)):
                        logger.info(f"爆品流程：全款预售发货时间已设置为 {days} 天")
                        return True
            except Exception:
                continue

        logger.warning("爆品流程：未找到全款预售发货时间输入框")
        return False
    except Exception as e:
        logger.error(f"爆品流程：设置全款预售失败: {e}")
        return False


async def _fill_and_verify_input(locator, value: str) -> bool:
    try:
        await locator.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass
    await locator.click(timeout=5000)
    await locator.fill("")
    await locator.type(value, delay=30)
    try:
        current = await locator.input_value(timeout=2000)
        if current == value:
            return True
    except Exception:
        pass
    await locator.evaluate(
        """(el, val) => {
            el.value = val;
            el.dispatchEvent(new Event('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
        }""",
        value,
    )
    try:
        return await locator.input_value(timeout=2000) == value
    except Exception:
        return False


async def select_size_spec(page: Page):
    """选择尺码规格：点击含有'尺码'的选项""" 
    if await is_page_closed(page):
        return False
    
    try:
        # 等待页面加载

        await page.wait_for_timeout(2000)
        
       # 点击含有'尺码'的复选框选项 
        size_option_selectors = [
            'xpath=//span[contains(@class,"d-checkbox-label") and contains(text(),"尺码")]',
            'xpath=//div[contains(@class,"d-checkbox")]//span[contains(@class,"d-checkbox-label") and contains(text(),"尺码")]',
            'xpath=//div[contains(@class,"d-checkbox") and contains(.,"尺码")]', 
            'text=尺码',
        ]
        
        size_option_clicked = False
        for selector in size_option_selectors:
            try:
                size_option = page.locator(selector).first
                if await size_option.is_visible(timeout=5000):
                    await size_option.click()
                    logger.info("已选择尺码规格")
                    await page.wait_for_timeout(2000)
                    size_option_clicked = True
                    break
            except:
                continue
        
        if not size_option_clicked:
            logger.error("未找到尺码选项")
            return False
        
        # 等待尺码输入框出现
        size_input = page.locator('xpath=//span[contains(normalize-space(),"尺码")]/ancestor::div[contains(@class,"variant-info")]//input[@placeholder="请选择或输入规格值"]').first
        await size_input.wait_for(state="visible", timeout=5000)
        logger.info("尺码输入框已加载")
        return True
        
    except Exception as e:
        logger.error(f"选择尺码失败: {e}")
    return False


async def handle_size_template(page: Page, size_format: str = "90-140"):
    """处理尺码信息模板选择或图片识别上传
    
    Args:
        size_format: 尺码格式，如 "90-140"，用于匹配下拉选项
    """
    if await is_page_closed(page):
        return False
    
    try:
        # 直接走图片识别上传
        logger.info("开始图片识别上传尺码模板...")

        # 点击"上传图片识别"按钮
        upload_btn = page.locator('xpath=//div[@id="anchor-尺码信息"]//button[contains(.,"上传图片识别")]')
        await upload_btn.click()
        logger.info("已点击上传图片识别")
        await page.wait_for_timeout(2000)

        # 在搜索框输入"尺码格式"
        search_input = page.locator('xpath=//div[@class="combine-search"]//input[@placeholder="输入关键词"]')
        await search_input.fill("尺码格式")
        logger.info("已输入搜索关键词: 尺码格式")
        await page.wait_for_timeout(500)

        # 点击搜索按钮
        search_btn = page.locator('xpath=//div[@class="combine-search"]//button[contains(@class,"combine-button")]//span[text()=" 搜索 "]')
        await search_btn.click()
        logger.info("已点击搜索")
        await page.wait_for_timeout(2000)

        # 选择第一张图片（如果素材库有），否则从 OSS 下载上传
        image = page.locator('xpath=//div[@class="material-images-wrapper"]//img[@class="card-image"]').first
        if await image.count() > 0:
            await image.click()
            logger.info("已选择图片")
            await page.wait_for_timeout(1000)
        else:
            # 素材库为空，从OSS下载尺码图上传
            logger.info("素材库无图片，从OSS获取尺码图...")
            SIZE_CHART_OSS = "https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/assets/size-chart.png"
            import tempfile
            import urllib.request
            tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            tmp.close()
            try:
                urllib.request.urlretrieve(SIZE_CHART_OSS, tmp.name)
                size_chart = tmp.name
                logger.info(f"OSS尺码图已下载: {os.path.getsize(size_chart)} bytes")
            except Exception as e:
                logger.warning(f"OSS下载失败: {e}")
                return False
            try:
                upload_local_btn = page.locator('button:has-text("上传本地图片")').first
                await upload_local_btn.wait_for(state="visible", timeout=10000)
                await upload_local_btn.click()
                logger.info("已点击上传本地图片")
                await page.wait_for_timeout(1500)

                upload_trigger = page.locator('.select-files-wrapper').first
                await upload_trigger.wait_for(state="visible", timeout=10000)
                async with page.expect_file_chooser(timeout=15000) as fc:
                    await upload_trigger.click()
                chooser = await fc.value
                await chooser.set_files(size_chart)
                logger.info("本地尺码图已上传")
                await page.wait_for_timeout(3000)
            except Exception as e:
                logger.warning(f"本地尺码图上传失败: {e}")
                try:
                    await page.keyboard.press("Escape")
                    await page.wait_for_timeout(500)
                except Exception:
                    pass
                return False

        # 点击确认按钮（抽屉底部），关闭抽屉
        confirm_drawer = page.locator('xpath=//div[contains(@class,"d-drawer-footer")]//button[contains(.,"确认")]').last
        if await confirm_drawer.count() > 0:
            await confirm_drawer.click(force=True, timeout=5000)
            logger.info("已点击确认（抽屉）")
            await page.wait_for_timeout(1500)
        else:
            logger.info("未找到确认按钮，按Escape关闭")
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(500)

        # 点击确定按钮（弹窗，可能不出）
        confirm_modal = page.locator('xpath=//div[contains(@class,"d-modal-footer")]//button[normalize-space()="确定"]').first
        if await confirm_modal.count() > 0:
            await confirm_modal.click(force=True, timeout=5000)
            logger.info("已点击确定（弹窗）")
            await page.wait_for_timeout(1000)

        # 确保遮罩已消失
        for _ in range(5):
            mask = page.locator('xpath=//div[contains(@class,"d-drawer-mask")]')
            if await mask.count() == 0:
                break
            await page.wait_for_timeout(300)
        else:
            await page.keyboard.press("Escape")
            logger.info("已按Escape清理遮罩")

        return True
        
    except Exception as e:
        logger.error(f"处理尺码信息模板失败: {e}")
        return False


async def fill_colors(page: Page, colors: list[str]):
    """填写颜色（动态输入框，基础XPath: //*[@id="anchor-cell-variantId-60404e0de85df80001991224"]）"""
    if await is_page_closed(page):
        return False
    
    logger.info(f"准备填写 {len(colors)} 个颜色: {colors}")
    
    for i, color in enumerate(colors):
        if await is_page_closed(page):
            return False
        
        try:
            # 查找所有颜色输入框，取最后一个（最新生成的）
            color_inputs = page.locator('xpath=//*[@id="anchor-cell-variantId-60404e0de85df80001991224"]//input')
            count = await color_inputs.count()
            
            if count > 0:
                color_input = color_inputs.nth(count - 1)
                await color_input.wait_for(state="visible", timeout=3000)
                await color_input.click()
                await page.keyboard.type(color, delay=80)
                await page.keyboard.press('Enter')
                logger.info(f"已填写颜色 {i+1}: {color}")
                await page.wait_for_timeout(1500)
            else:
                logger.warning(f"未找到颜色输入框 {i+1}")
        except Exception as e:
            logger.warning(f"填写颜色 {i+1} 失败: {e}")
    
    return True


async def upload_spec_images(page: Page, image_paths: list[str]):
    """批量上传规格图（使用XPath）"""
    if await is_page_closed(page):
        return False
    
    try:
        # 1. 点击批量上传规格图（使用.first避免多个匹配）
        batch_upload_btn = page.locator('text=批量上传规格图').first
        await batch_upload_btn.wait_for(state="visible", timeout=10000)
        await batch_upload_btn.click()
        logger.info("已点击批量上传规格图")
        await page.wait_for_timeout(1500)
        
        # 2. 点击上传本地图片
        local_upload_btn = page.locator('button:has-text("上传本地图片")').first
        await local_upload_btn.wait_for(state="visible", timeout=10000)
        await local_upload_btn.click()
        logger.info("已点击上传本地图片")
        await page.wait_for_timeout(1500)
        
        # 3. 点击上传区域（XPath: /html/body/div[24]/div/div[2]/div/div[1]/div[1]/div）
        upload_trigger = page.locator('.select-files-wrapper').first
        await upload_trigger.wait_for(state="visible", timeout=10000)
        
        async with page.expect_file_chooser(timeout=15000) as fc_info:
            await upload_trigger.click()
        
        file_chooser = await fc_info.value
        await file_chooser.set_files(image_paths)
        logger.info(f"规格图已选择 {len(image_paths)} 张")
        await page.wait_for_timeout(3000)
        
        # 4. 点击确定（XPath: /html/body/div[24]/div/div[3]/div/button[2]）
        await page.wait_for_timeout(3000)
        
        try:
            confirm_btn = page.locator('.d-drawer-footer button:has-text("确认")').first 
            await confirm_btn.wait_for(state="visible", timeout=5000)
            await confirm_btn.click(force=True)
            logger.info("主图上传完成")
        except Exception as e:
            logger.error(f"点击确认按钮失败: {e}")
            return False
        await page.wait_for_timeout(3000)
        return True
    except Exception as e:
        logger.error(f"上传规格图失败: {e}")
        return False


async def fill_sizes(page: Page, sizes: list[str]):
    """填写尺码（动态输入框，与颜色输入框类似，填写一个会弹出下一个）"""
    if await is_page_closed(page):
        return False
    
    logger.info(f"准备填写 {len(sizes)} 个尺码: {sizes}")
    
    for i, size in enumerate(sizes):
        if await is_page_closed(page):
            return False
        
        try:
            # 使用精确的 XPath 定位尺码输入框
            size_input_selector = 'xpath=//span[contains(normalize-space(),"尺码")]/ancestor::div[contains(@class,"variant-info")]//input[@placeholder="请选择或输入规格值"]'
            
            size_inputs = page.locator(size_input_selector)
            count = await size_inputs.count()
            
            if count > 0:
                # 取最后一个输入框（最新生成的）
                size_input = size_inputs.nth(count - 1)
                await size_input.wait_for(state="visible", timeout=3000)
                await size_input.click()
                await page.keyboard.type(size, delay=80)
                await page.keyboard.press('Enter')
                logger.info(f"已填写尺码 {i+1}: {size}")
                await page.wait_for_timeout(1500)
            else:
                logger.warning(f"未找到尺码输入框 {i+1}")
        except Exception as e:
            logger.warning(f"填写尺码 {i+1} 失败: {e}")
    
    return True


async def fill_product_attributes(page: Page, item: dict):
    """填写商品属性（关键属性和其他属性）
    
    Args:
        item: 商品数据字典，包含以下字段：
            - style (F列): 风格
            - season (H列): 适应季节
            - material_composition (I列): 材质成分（可能多个，空格分割，只提取文字部分）
            - fabric (J列): 面料
            - safety_level (K列): 安全等级
    """
    if await is_page_closed(page):
        return False
    
    logger.info("开始填写商品属性...")
    
    # 属性映射：Excel列 -> 属性名称
    attributes = {
        "style": "风格",
        "season": "适应季节", 
        "material_composition": "材质成分",
        "fabric": "面料",
        "safety_level": "安全等级"
    }
    
    for key, attr_name in attributes.items():
        value = item.get(key)
        # 面料没有值时默认填"其他"
        if not value and key == "fabric":
            value = "其他"
        if not value:
            continue
        
        try:
            # 构造 XPath 定位输入框
            xpath = f'(//span[normalize-space()="{attr_name}"]/following::div[@data-v-e28b1bfa and @tabindex="1"])[1]'
            input_field = page.locator(f'xpath={xpath}')
            
            if await input_field.is_visible(timeout=3000):
                # 材质成分可能有多个值（空格分割），只提取文字部分
                if key == "material_composition":
                    materials = [m.strip() for m in str(value).split() if m.strip()]
                    for material in materials:
                        # 只提取文字部分，去除数字、百分号和括号
                        material_text = re.sub(r'[\d%()（）]+', '', material).strip() 
                        if not material_text:
                            continue
                        
                        await input_field.click()
                        await page.wait_for_timeout(500)
                        await page.keyboard.type(material_text, delay=50)
                        await page.wait_for_timeout(1200)
                        
                        # 检查是否显示"暂无数据"
                        no_data_xpath = "//div[contains(@class,'d-popover') and contains(@style,'transform')]//div[text()='暂无数据']"
                        no_data = page.locator(f'xpath={no_data_xpath}').first

                        if await no_data.count() > 0 and await no_data.is_visible(timeout=800):
                            # 暂无数据，清空并输入"其他"
                            logger.info(f"{attr_name} 暂无数据，改为填写'其他'")
                            await input_field.click()
                            await page.keyboard.press('Control+A')
                            await page.keyboard.press('Backspace')
                            await page.wait_for_timeout(300)
                            await page.keyboard.type("其他", delay=50)
                            await page.wait_for_timeout(1000)
                            
                            # 尝试点击所有"其他"选项，直到成功
                            other_options_xpath = "//div[contains(@style,'translate3d') and contains(@class,'d-popover')]//span[normalize-space()='其他']"
                            other_options = page.locator(f'xpath={other_options_xpath}')
                            count = await other_options.count()
                            
                            for i in range(count):
                                try:
                                    await other_options.nth(i).click(timeout=1000)
                                    logger.info(f"已填写{attr_name}: 其他 (尝试第{i+1}个)")
                                    await page.wait_for_timeout(500)
                                    break
                                except:
                                    continue
                        else:
                            # 精确匹配 → 模糊匹配 → 第一个选项
                            exact = page.locator(f'xpath=//div[contains(@class,"d-popover") and not(contains(@style,"display: none"))]//span[normalize-space()="{material_text}"]').first
                            if await exact.count() > 0 and await exact.is_visible(timeout=1000):
                                await exact.click(timeout=2000)
                                logger.info(f"已填写{attr_name}: {material_text}")
                            else:
                                fuzzy = page.locator(f'xpath=//div[contains(@class,"d-popover") and not(contains(@style,"display: none"))]//span[contains(normalize-space(),"{material_text}")]').first
                                if await fuzzy.count() > 0 and await fuzzy.is_visible(timeout=1000):
                                    await fuzzy.click(timeout=2000)
                                    logger.info(f"已模糊填写{attr_name}: {material_text}")
                                else:
                                    first = page.locator("//div[contains(@style,'translate3d') and contains(@class,'d-popover')]//span").first
                                    if await first.count() > 0 and await first.is_visible(timeout=1000):
                                        await first.click(force=True, timeout=2000)
                                        logger.info(f"已填写{attr_name}: 第一个选项")
                            await page.wait_for_timeout(500)
                else:
                    # 其他属性直接输入
                    await input_field.click()
                    await page.wait_for_timeout(500)
                    await page.keyboard.type(str(value), delay=50)
                    await page.wait_for_timeout(1200)

                    # 检查是否显示"暂无数据"
                    no_data_xpath = "//div[contains(@class,'d-popover') and contains(@style,'transform')]//div[text()='暂无数据']"
                    no_data = page.locator(f'xpath={no_data_xpath}').first

                    if await no_data.count() > 0 and await no_data.is_visible(timeout=800):
                        # 暂无数据，清空并输入"其他"
                        logger.info(f"{attr_name} 暂无数据，改为填写'其他'")
                        await input_field.click()
                        await page.keyboard.press('Control+A')
                        await page.keyboard.press('Backspace')
                        await page.wait_for_timeout(300)
                        await page.keyboard.type("其他", delay=50)
                        await page.wait_for_timeout(1000)
                        
                        # 尝试点击所有"其他"选项，直到成功
                        other_options_xpath = "//div[contains(@style,'translate3d') and contains(@class,'d-popover')]//span[normalize-space()='其他']"
                        other_options = page.locator(f'xpath={other_options_xpath}')
                        count = await other_options.count()
                        
                        for i in range(count):
                            try:
                                await other_options.nth(i).click(timeout=1000)
                                logger.info(f"已填写{attr_name}: 其他 (尝试第{i+1}个)")
                                await page.wait_for_timeout(500)
                                break
                            except:
                                continue
                    else:
                        # 1) 精确匹配 → 2) 模糊匹配 → 3) 第一个选项
                        exact = page.locator(f'xpath=//div[contains(@class,"d-popover") and not(contains(@style,"display: none"))]//span[normalize-space()="{value}"]').first
                        if await exact.count() > 0 and await exact.is_visible(timeout=1000):
                            await exact.click(timeout=2000)
                            logger.info(f"已填写{attr_name}: {value}")
                            await page.wait_for_timeout(500)
                        else:
                            fuzzy = page.locator(f'xpath=//div[contains(@class,"d-popover") and not(contains(@style,"display: none"))]//span[contains(normalize-space(),"{value}")]').first
                            if await fuzzy.count() > 0 and await fuzzy.is_visible(timeout=1000):
                                await fuzzy.click(timeout=2000)
                                logger.info(f"已模糊填写{attr_name}: {value}")
                                await page.wait_for_timeout(500)
                            else:
                                first = page.locator("//div[contains(@style,'translate3d') and contains(@class,'d-popover')]//span").first
                                if await first.count() > 0 and await first.is_visible(timeout=1000):
                                    await first.click(force=True, timeout=2000)
                                    logger.info(f"已填写{attr_name}: 第一个选项")
                                    await page.wait_for_timeout(500)
            else:
                logger.warning(f"未找到属性输入框: {attr_name}")
        except Exception as e:
            logger.warning(f"填写属性 {attr_name} 失败: {e}")
    
    return True


async def batch_fill_price_stock(page: Page, sale_price: str, market_price: str, stock: int = 10):
    """批量填写价格库存（使用XPath）"""
    if await is_page_closed(page):
        return False
    
    try:
        batch_btn = page.locator('button:has-text("批量填写")').first
        await batch_btn.wait_for(state="visible", timeout=10000)
        await batch_btn.click()
        logger.info("已打开批量填写弹窗")
        await page.wait_for_timeout(1000)
        
        # 售价（XPath: //*[@id="sku-batch-setting"]/div[2]/div[2]/div/div/div[1]/input）
        sale_price_input = page.locator('xpath=//*[@id="sku-batch-setting"]/div[2]/div[2]/div/div/div[1]/input')
        if await sale_price_input.is_visible(timeout=5000):
            await sale_price_input.click()
            await sale_price_input.fill(sale_price)
            logger.info(f"已填写售价: {sale_price}")
        
        # 库存（XPath: //*[@id="sku-batch-setting"]/div[2]/div[3]/div/div/div[1]/input）
        stock_input = page.locator('xpath=//*[@id="sku-batch-setting"]/div[2]/div[3]/div/div/div[1]/input')
        if await stock_input.is_visible(timeout=5000):
            await stock_input.click()
            await stock_input.fill(str(stock))
            logger.info(f"已填写库存: {stock}")
        
        # 市场价（XPath: //*[@id="sku-batch-setting"]/div[2]/div[4]/div/div/div[1]/input）
        market_price_input = page.locator('xpath=//*[@id="sku-batch-setting"]/div[2]/div[4]/div/div/div[1]/input')
        if await market_price_input.is_visible(timeout=5000):
            await market_price_input.click()
            await market_price_input.fill(market_price)
            logger.info(f"已填写市场价: {market_price}")
        
        # 点击确定按钮（使用更灵活的选择器）
        confirm_btn_selectors = [
            '.d-drawer-footer button:has-text("确定")',
            'button:has-text("确定")',
            'xpath=//button[contains(text(),"确定")]',
        ]
        
        confirm_clicked = False
        for selector in confirm_btn_selectors:
            try:
                confirm_btn = page.locator(selector).first
                if await confirm_btn.is_visible(timeout=3000):
                    await confirm_btn.click()
                    logger.info("价格库存填写完成")
                    confirm_clicked = True
                    break
            except:
                continue
        
        if not confirm_clicked:
            logger.warning("未找到确定按钮，尝试按 Enter 键")
            await page.keyboard.press('Enter')
        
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
    logger.info(f"\n--- 正在处理第 {index} 条 ---")
    
    image_path = item.get("image_path")
    title = item.get("title")
    color = item.get("color")
    sale_price = item.get("sale_price")
    color_image_paths = item.get("color_image_paths", "")
    sizes = "80 90 100 110 120 130 140 150"
    
    logger.info(f"标题: {title}")
    
    if await is_page_closed(page):
        return False
    
    # 1. 上传主图（先裁切到 3:4 1080×1440）
    image_files = get_images_from_folder(str(image_path)) if image_path else []
    if image_files:
        try:
            from jvlang.ai.image_utils import crop_to_3x4, resize_for_xhs
        except ImportError:
            from ai.image_utils import crop_to_3x4, resize_for_xhs
        image_files = [resize_for_xhs(crop_to_3x4(p)) for p in image_files]
        await upload_main_images(page, image_files)

        # 点击AI生成按钮
        ai_btn = page.locator('xpath=//*[@id="anchor-cell-itemName"]/div[2]/div[1]/button')
        if await ai_btn.count() > 0 and await ai_btn.is_visible(timeout=5000):
            await ai_btn.click()
            logger.info("已点击AI生成按钮")

        # 点击"立即使用"
        use_btn = page.locator('xpath=//*[@id="anchor-cell-itemName"]/div[2]/div[2]/div/a')
        if await use_btn.count() > 0 and await use_btn.is_visible(timeout=5000):
            await use_btn.click()
            logger.info("已点击'立即使用'")

    # 2. 等待类目加载
    await wait_category_ready(page)

    # 3. 点击下一步
    await click_confirm_next(page)

    # 4. 设置预售
    if item.get("_hot_workflow"):
        if not await set_hot_workflow_presale_mode(page, 15):
            logger.error("爆品流程：全款预售 15 天未设置成功，终止上架")
            return False
    else:
        await set_presale_mode(page, 15)

    # 6. 选择尺码规格
    await select_size_spec(page)

    # 7. 处理尺码信息模板（如果存在）
    await handle_size_template(page, "90-140")

    # 8. 填写颜色
    if color:
        colors = [c.strip() for c in str(color).split() if c.strip()]
        await fill_colors(page, colors)
    
    # 11. 上传规格图
    if color_image_paths:
        spec_image_paths = [p.strip() for p in str(color_image_paths).split() if p.strip()]
        if spec_image_paths:
            all_spec_images = []
            for path in spec_image_paths:
                images = get_images_from_folder(path)
                all_spec_images.extend(images)
            
            if all_spec_images:
                try:
                    from jvlang.ai.image_utils import crop_to_3x4, resize_for_xhs
                except ImportError:
                    from ai.image_utils import crop_to_3x4, resize_for_xhs
                all_spec_images = [resize_for_xhs(crop_to_3x4(p)) for p in all_spec_images]
                await upload_spec_images(page, all_spec_images)
    
    # 12. 填写尺码
    if sizes:
        size_list = clean_sizes(str(sizes))
        if size_list:
            await fill_sizes(page, size_list)
    
    # 12. 填写商品属性（风格、季节、材质成分、面料、安全等级）
    await fill_product_attributes(page, item)

    # 13. 点击"智能生成"，等待"立即使用"出现并点击
    try:
        gen_btn = page.locator('xpath=//div[@id="anchor-cell-itemName"]//button[normalize-space(.)="智能生成"]')
        if await gen_btn.count() > 0 and await gen_btn.is_visible(timeout=3000):
            await gen_btn.click()
            logger.info("已点击'智能生成'")
            use_btn = page.locator('xpath=//div[@id="anchor-cell-itemName"]//a[normalize-space()="立即使用"]')
            await use_btn.wait_for(state="visible", timeout=10000)
            await use_btn.click()
            logger.info("已点击'立即使用'")
    except Exception as e:
        logger.warning(f"智能生成/立即使用失败: {e}")

    # 14. 批量填写价格库存
    if sale_price:
        await batch_fill_price_stock(page, DEFAULT_SALE_PRICE, DEFAULT_SALE_PRICE, XHS_DEFAULT_STOCK)

    # 13. 按颜色逐个SKU调价：第1个→29，其他不变
    if colors:
        n_colors = len(colors)
        for c in range(n_colors):
            try:
                first_idx = 1 + c * 8
                first_input = page.locator(f'xpath=(//div[contains(@id,"singleSku") and contains(@id,"price")])[{first_idx}]//input')
                if await first_input.count() > 0:
                    await first_input.click()
                    await first_input.fill(DEFAULT_SKU_FIRST_PRICE)
                    logger.info(f"颜色{c+1} 第1个SKU → {DEFAULT_SKU_FIRST_PRICE}")
            except Exception as e:
                logger.warning(f"颜色{c+1} SKU调价失败: {e}")

    # 14. 等待3分钟（防机器人检测）；爆品工作流要求填完后直接提交。
    if item.get("_hot_workflow"):
        logger.info("爆品流程：填写完成，跳过3分钟等待，直接提交")
    else:
        logger.info("填写完成，等待3分钟后提交...")
        await page.wait_for_timeout(180000)

    # 15. 提交商品
    try:
        submit_btn = page.locator('xpath=//div[@class="action-bar"]//button[normalize-space()="提交商品"]')
        await submit_btn.click()
        logger.info("已点击提交商品")
        await page.wait_for_timeout(3000)
    except Exception as e:
        logger.error(f"提交商品失败: {e}")
        return False
    
    await page.wait_for_timeout(2000)
    logger.info(f"第 {index} 条处理完成")
    return True



async def run_uploader():
    """批量上架"""
    if not os.path.exists(XHS_STATE_FILE):
        logger.error(f"未找到 {XHS_STATE_FILE}，请先登录")
        return
    
    data = load_txt33_data()
    if not data:
        logger.error("无可用数据，请检查 txt33_products.json")
        return
    
    logger.info(f"共 {len(data)} 条商品待上架")
    
    results = []
    
    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, state_file=XHS_STATE_FILE, no_viewport=True)
        page = await context.new_page()
        
        for i, item in enumerate(data, 1):
            try:
                await page.goto(XHS_GOODS_URL, wait_until="domcontentloaded")
                await asyncio.sleep(3)
                await handle_popups(page)
                
                success = await process_single_item(page, item, i)
                results.append({
                    "index": i,
                    "title": item.get("title", ""),
                    "success": success
                })
            except Exception as e:
                logger.error(f"处理第 {i} 条出错: {e}")
                results.append({
                    "index": i,
                    "title": item.get("title", ""),
                    "success": False,
                    "error": str(e)
                })
            
            if i < len(data):
                await page.wait_for_timeout(2000)
        
        logger.info(f"\n全部完成！共处理 {len(data)} 条")
        
        # 关闭浏览器
        await browser.close()
        logger.info("浏览器已关闭")


if __name__ == "__main__":
    asyncio.run(run_uploader())
