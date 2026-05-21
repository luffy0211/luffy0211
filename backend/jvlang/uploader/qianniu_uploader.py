import asyncio
import json
import os
import re
import random
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright, Page
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import read_upload_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    QIANNIU_STATE_FILE, BROWSER_CHANNEL,
    QIANNIU_UPLOAD_EXCEL, QIANNIU_UPLOAD_COLUMNS,
    QIANNIU_GOODS_URL, DESKTOP_PATH,
)

logger = setup_logger("qianniu_uploader")


async def is_page_closed(page: Page) -> bool:
    """检查页面是否已关闭"""
    try:
        return page.is_closed()
    except:
        return True


async def check_and_relogin(page: Page, context):
    """检查登录状态，失效则触发重新登录"""
    try:
        current_url = page.url
        if "login" in current_url or "passport" in current_url:
            logger.warning("检测到登录页面，登录状态可能已失效")
            from jvlang.login.qianniu_login import login_interactive
            success = await login_interactive(page, context, QIANNIU_STATE_FILE)
            return success
        return True
    except Exception as e:
        logger.error(f"登录状态检查失败: {e}")
        return False


# ==================== 滑块验证码处理 ====================
async def _drag_slider_at(page: Page, iframe_box: dict, y_pct: float):
    """在 iframe 坐标框内以指定 Y 百分比模拟滑块拖动。

    NC 滑块标准结构（跨域 iframe 无法直接 DOM 访问，靠坐标估算）：
    - 轨道距 iframe 左边 ~11%，距右边 ~11%
    - 手柄宽 ~38px，轨道高 ~38px
    - 手柄在轨道内可拖距离 ≈ iframe_width * 0.78
    """
    w = iframe_box["width"]
    h = iframe_box["height"]
    base_x = iframe_box["x"]
    base_y = iframe_box["y"]

    # 滑块手柄起始中心（精确到淘宝 NC 组件的典型位置）
    start_x = base_x + w * 0.11
    start_y = base_y + h * y_pct
    # 滑块可拖距离（轨道宽 78% − 手柄半宽 ≈ 76%）
    drag_distance = w * 0.76
    end_x = start_x + drag_distance

    # ── 1) 鼠标移到 iframe 内先点一下激活（跨域 iframe 需要父页面转发事件） ──
    await page.mouse.click(start_x, start_y, delay=random.randint(30, 80))
    await asyncio.sleep(random.uniform(0.08, 0.15))

    # ── 2) 慢速移动到滑块起始位置（带随机偏移） ──
    for _ in range(random.randint(3, 5)):
        await page.mouse.move(
            start_x + random.uniform(-6, 6),
            start_y + random.uniform(-5, 5),
            steps=random.randint(8, 14),
        )
        await asyncio.sleep(random.uniform(0.03, 0.10))

    # ── 3) 精确对准并按下 ──
    await page.mouse.move(start_x, start_y, steps=random.randint(3, 6))
    await asyncio.sleep(random.uniform(0.05, 0.12))
    await page.mouse.down()
    await asyncio.sleep(random.uniform(0.08, 0.2))

    # ── 4) 缓出拖动 + 上下抖动 ──
    steps = random.randint(42, 62)
    for i in range(steps + 1):
        progress = i / steps
        eased = 1 - (1 - progress) * (1 - progress)  # ease-out
        x = start_x + drag_distance * eased + random.uniform(-1.5, 1.5)
        y = start_y + random.uniform(-3.0, 3.0)
        await page.mouse.move(x, y, steps=1)
        delay = 0.006 + 0.018 * eased
        await asyncio.sleep(delay + random.uniform(-0.003, 0.003))

    # ── 5) 松手 ──
    await asyncio.sleep(random.uniform(0.12, 0.28))
    await page.mouse.up()

    logger.info(f"滑块拖动完成 (y_pct={y_pct:.0%}, start_x={start_x:.0f}, "
                f"end_x={end_x:.0f}, drag={drag_distance:.0f}px)")
    return True


async def detect_and_solve_captcha(page: Page, max_retries: int = 3) -> bool:
    """检测千牛滑块验证码并尝试自动拖动。

    验证码在跨域 iframe (#baxia-dialog-content) 内，只能通过坐标级鼠标事件操作。
    NC 滑块结构 (从 iframe 内部 HTML 确认)：
      #nc_1_n1z 手柄 + #nc_1_n1t 轨道
    坐标准则：水平 ~11%–87%，垂直在 ~68%–80% 之间扫描。
    """
    try:
        dialog_div = page.locator("div.baxia-dialog.auto")
        if not await dialog_div.is_visible(timeout=500):
            return True  # 无验证码

        logger.warning("=" * 60)
        logger.warning("检测到滑块验证码 (iframe baxia-dialog)，尝试自动处理...")

        # ── 先试 X 关闭 ──
        try:
            close_btn = page.locator(".baxia-dialog-close")
            if await close_btn.is_visible(timeout=400):
                await close_btn.click()
                await page.wait_for_timeout(2000)
                if not await dialog_div.is_visible(timeout=1500):
                    logger.info("已通过 X 按钮关闭验证码弹窗")
                    return True
        except Exception:
            pass

        iframe_el = page.locator("#baxia-dialog-content")
        box = await iframe_el.bounding_box()
        if not box:
            logger.error("无法获取验证码 iframe 位置")
            return False

        # Y 轴扫描：NC 滑块通常在 iframe 垂直 68%-80% 范围
        y_sweep = [0.74, 0.71, 0.77, 0.68, 0.80]

        for attempt in range(1, max_retries + 1):
            y_pct = y_sweep[(attempt - 1) % len(y_sweep)]
            logger.info(f"验证码第 {attempt}/{max_retries} 次尝试 (Y={y_pct:.0%})")

            await _drag_slider_at(page, box, y_pct)
            await page.wait_for_timeout(3000)

            if not await dialog_div.is_visible(timeout=2000):
                logger.info("✓ 滑块验证码自动通过！")
                return True

            # 失败 → ESC + 等待重置
            logger.warning(f"[attempt {attempt}] 滑块未通过，重置...")
            try:
                await page.keyboard.press("Escape")
                await page.wait_for_timeout(1500)
            except Exception:
                pass

        # ── 全部自动失败 → 等用户手动 ──
        logger.error("滑块验证码自动处理失败，等待用户手动（最长 120 秒）...")
        try:
            await page.wait_for_selector("div.baxia-dialog.auto", state="hidden", timeout=120000)
            logger.info("✓ 用户已手动完成验证码")
            return True
        except Exception:
            logger.error("✗ 用户未在 120 秒内完成验证码")
            return False

    except Exception as e:
        logger.warning(f"验证码处理异常: {e}")
        return False

        # ── 自动全部失败 → 等用户手动 ──
        selector_to_wait = "#baxia-punish" if is_full_page else "div.baxia-dialog.auto"
        logger.error(f"滑块验证码自动处理失败，等待用户手动处理（最长 120 秒）...")
        logger.error("请在浏览器中手动拖动滑块完成验证")
        try:
            await page.wait_for_selector(selector_to_wait, state="hidden", timeout=120000)
            logger.info("✓ 用户已手动完成验证码")
            if is_full_page:
                try:
                    await page.wait_for_load_state("networkidle", timeout=30000)
                except Exception:
                    await asyncio.sleep(3)
            return True
        except Exception:
            logger.error("✗ 用户未在 120 秒内完成验证码")
            return False

    except Exception as e:
        logger.warning(f"验证码处理异常: {e}")
        return False


# ==================== 人工模拟工具函数 ====================
async def human_type(page: Page, text: str, min_delay: int = 50, max_delay: int = 150):
    """模拟人工逐字输入，每个字符间有随机延迟（毫秒）"""
    for char in str(text):
        await page.keyboard.type(char, delay=random.randint(min_delay, max_delay))
        # 偶尔加一个稍长的停顿，模拟人思考
        if random.random() < 0.1:
            await page.wait_for_timeout(random.randint(200, 500))


async def human_clear_and_type(page: Page, locator, text: str):
    """模拟人工清空输入框并输入文本：三击全选 → 删除 → 逐字输入"""
    await locator.click()
    await page.wait_for_timeout(random.randint(200, 400))
    # 三击全选
    await locator.click(click_count=3)
    await page.wait_for_timeout(random.randint(100, 300))
    await page.keyboard.press("Backspace")
    await page.wait_for_timeout(random.randint(200, 400))
    await human_type(page, text)


async def wait_and_click_enabled(page: Page, locator, timeout: int = 10000, desc: str = "按钮"):
    """等待按钮可见且可用（非 disabled）后再点击"""
    await locator.wait_for(state="visible", timeout=timeout)
    # 轮询等待 enabled
    deadline = asyncio.get_event_loop().time() + timeout / 1000
    while asyncio.get_event_loop().time() < deadline:
        if await is_page_closed(page):
            return False
        try:
            is_disabled = await locator.is_disabled()
            if not is_disabled:
                # 点击前加一个小随机延迟
                await page.wait_for_timeout(random.randint(200, 600))
                await locator.click()
                logger.info(f"已点击{desc}")
                return True
        except:
            pass
        await page.wait_for_timeout(500)

    logger.warning(f"{desc}在 {timeout}ms 内未变为可用状态，尝试强制点击")
    await locator.click(force=True)
    return True


async def random_pause(page: Page, min_ms: int = 100, max_ms: int = 500):
    """随机等待，模拟人工操作间隔"""
    await page.wait_for_timeout(random.randint(min_ms, max_ms))


# ==================== 步骤 1: 关闭弹窗 ====================
async def dismiss_modal_popup(page: Page):
    """关闭页面上可能存在的模态弹窗"""
    if await is_page_closed(page):
        return False

    try:
        popup_btn = page.locator("xpath=(//button[contains(@class,'model-button')])[2]")
        if await popup_btn.count() > 0 and await popup_btn.is_visible(timeout=5000):
            await popup_btn.click()
            logger.info("已关闭模态弹窗")
            await page.wait_for_timeout(1000)
            return True
        else:
            logger.info("未检测到模态弹窗，继续")
            return True
    except Exception as e:
        logger.info(f"弹窗检测完成（无弹窗或已处理）: {e}")
        return True


# ==================== 步骤 2: 上传主图 ====================
async def upload_main_images(page: Page, image_files: list[str]):
    """上传主图：点击'从本地上传' → 选择文件 → 点击确认"""
    if await is_page_closed(page):
        return False

    logger.info(f"准备上传 {len(image_files)} 张主图...")

    try:
        upload_btn = page.locator("xpath=//button[@type='button' and contains(@class,'localUploadBtn')]//span[text()='从本地上传']").first
        await upload_btn.wait_for(state="visible", timeout=15000)

        async with page.expect_file_chooser(timeout=10000) as fc_info:
            await upload_btn.click()

        file_chooser = await fc_info.value
        await file_chooser.set_files(image_files)
        logger.info(f"已选择 {len(image_files)} 张图片，等待上传完成...")

        # 等待上传完成（轮询检测进度条消失）
        for wait_i in range(30):
            await page.wait_for_timeout(1000)
            try:
                progress = page.locator('xpath=//div[contains(@class,"progress") or contains(@class,"loading") or contains(@class,"uploading")]')
                if await progress.count() == 0:
                    logger.info(f"图片上传完成 (等待 {wait_i + 1}s)")
                    break
            except:
                pass
        else:
            logger.info("上传进度检测超时，使用固定等待 5s")
            await page.wait_for_timeout(5000)

        # 点击确认按钮
        confirm_btn = page.locator('xpath=//div[@class="ai-category-image-mode-footer"]//button[contains(@class,"next-btn-primary")]')
        await wait_and_click_enabled(page, confirm_btn, timeout=15000, desc="图片确认按钮")
        await random_pause(page, 2000, 4000)

        return True
    except Exception as e:
        logger.error(f"主图上传失败: {e}")
        return False


# ==================== 步骤 3: 选择品牌 ====================
async def select_brand(page: Page):
    """选择品牌：点击品牌输入框 → 搜索'无品牌' → 选择 → 确认"""
    if await is_page_closed(page):
        return False

    try:
        brand_input = page.locator(
            "xpath=//span[text()='品牌' or @title='品牌']"
            "/ancestor::div[contains(@class,'sell-component-info-wrapper-wrap')]"
            "//*[self::input or self::select]"
        ).first
        await brand_input.wait_for(state="visible", timeout=10000)
        await brand_input.click()
        logger.info("已点击品牌输入框")
        await random_pause(page, 800, 1500)

        # 在搜索框输入"无品牌"
        search_input = page.locator('xpath=//div[contains(@class,"options-search")]/span/input').first
        await search_input.wait_for(state="visible", timeout=5000)
        await search_input.click()
        await random_pause(page, 300, 600)
        await human_type(page, "无品牌")
        logger.info("已输入'无品牌'")
        await random_pause(page, 1000, 2000)

        # 点击"无品牌"选项
        option = page.locator('xpath=//div[text()="无品牌"]/ancestor::div[@class="options-item"]').first
        await option.wait_for(state="visible", timeout=5000)
        await random_pause(page, 300, 800)
        await option.click()
        logger.info("已选择'无品牌'")
        await random_pause(page, 1000, 2000)

        # 点击"确认，下一步"
        try:
            next_btn = page.locator("xpath=//span[text()='确认，下一步']/parent::button")
            if await next_btn.count() > 0 and await next_btn.is_visible(timeout=2000):
                await next_btn.click()
                logger.info("已点击'确认，下一步'")
                await random_pause(page, 500, 1000)
        except:
            pass

        return True
    except Exception as e:
        logger.error(f"选择品牌失败: {e}")
        return False


# ==================== 步骤 4: 属性名称填写 ====================
async def fill_attribute_fields(page: Page, item: dict):
    """遍历所有属性名称字段，判断是否已填写，未填写则输入"""
    if await is_page_closed(page):
        return False

    logger.info("开始填写属性字段...")

    # 映射 Excel 字段到淘宝属性名称
    attr_mapping = {
        "style": "风格",
        "season": "适用季节",
        "fabric": "面料",
        "safety_level": "安全等级",
    }

    for key, attr_name in attr_mapping.items():
        value = item.get(key)
        if not value:
            continue

        try:
            await fill_single_attribute(page, attr_name, str(value))
        except Exception as e:
            logger.warning(f"填写属性 {attr_name} 失败: {e}")

    # 材质成分单独处理
    material_str = item.get("material_composition", "")
    if material_str:
        await fill_material_qianniu(page, material_str)

    return True


async def _find_attr_container(page: Page, attr_name: str):
    """用多策略定位属性容器，返回容器 locator 或 None"""
    strategies = [
        # 策略1：原版 id 前缀 + span title
        f'//div[contains(@id,"sell-field-p-") and .//span[@title="{attr_name}"]]',
        # 策略2：id 前缀 + span/label 文本包含
        f'//div[contains(@id,"sell-field-p-") and (.//span[contains(text(),"{attr_name}")] or .//label[contains(text(),"{attr_name}")])]',
        # 策略3：任意包含属性名的 label 所在的 field 容器
        f'//div[contains(@class,"sell-field") and (.//span[contains(text(),"{attr_name}")] or .//label[contains(text(),"{attr_name}")])]',
        # 策略4：selector 中包含"属性名"的容器
        f'//div[contains(@class,"field") and (.//span[contains(text(),"{attr_name}")] or .//label[contains(text(),"{attr_name}")])]',
        # 策略5：直接通过 aria-label 或 placeholder 找 input
        f'//input[@placeholder="*{attr_name}*" or @aria-label="{attr_name}"]/ancestor::div[contains(@class,"field")]',
    ]
    for idx, xpath in enumerate(strategies, 1):
        try:
            loc = page.locator(f"xpath={xpath}").first
            if await loc.is_visible(timeout=1500):
                logger.info(f"属性 {attr_name} 容器定位成功（策略{idx}）")
                return loc
        except Exception:
            continue
    return None


async def fill_single_attribute(page: Page, attr_name: str, attr_value: str):
    """填写单个属性字段 — 多策略容器定位 + 双模式值输入"""
    if await is_page_closed(page):
        return False

    try:
        container = await _find_attr_container(page, attr_name)
        if container is None:
            logger.info(f"未找到属性字段容器: {attr_name}，跳过")
            return True

        # 检测是否已有 em 标签或 input 已有值（表示已填写）
        try:
            em_tag = container.locator("xpath=.//em").first
            if await em_tag.is_visible(timeout=800):
                logger.info(f"属性 {attr_name} 已填写（em 标签），跳过")
                return True
        except Exception:
            pass
        try:
            inp = container.locator("xpath=.//input").first
            cur_val = await inp.input_value()
            if cur_val and cur_val.strip():
                logger.info(f"属性 {attr_name} 已有值 '{cur_val}'，跳过")
                return True
        except Exception:
            pass

        # 点击 input
        input_field = container.locator("xpath=.//input").first
        await input_field.wait_for(state="visible", timeout=5000)
        await input_field.click()
        logger.info(f"已点击属性 {attr_name} 输入框")
        await random_pause(page, 800, 1500)

        # 检测是否出现搜索下拉框（多选择器）
        search_input = page.locator(
            'xpath=//div[contains(@class,"options-search")]//input | '
            '//div[contains(@class,"search")]//input | '
            '//input[@placeholder="搜索" or @placeholder="请输入"]'
        ).first

        if await search_input.is_visible(timeout=2000):
            # 模式A：有搜索下拉框 → 搜索 + 选择
            await search_input.click()
            await random_pause(page, 200, 500)
            await human_type(page, attr_value)
            logger.info(f"已在搜索框输入: {attr_value}")
            await random_pause(page, 1500, 2500)

            # 尝试精确匹配 → 模糊匹配 → "其他/输入其他" → 直接输入
            for sel_text in [attr_value, attr_value.replace(" ", ""), attr_value[:2]]:
                opt = page.locator(
                    f'xpath=//div[contains(@class,"option") and contains(.,"{sel_text}")]'
                ).first
                if await opt.is_visible(timeout=1000):
                    await random_pause(page, 300, 800)
                    await opt.click()
                    logger.info(f"已选择属性值: {sel_text}")
                    break
            else:
                # 无匹配 → 找"输入其他" / "其他" / "其它"
                other_opt = page.locator(
                    'xpath=//div[contains(@class,"option") and '
                    '(contains(.,"输入其他") or contains(.,"其他") or contains(.,"其它"))]'
                ).first
                if await other_opt.is_visible(timeout=1000):
                    await random_pause(page, 300, 800)
                    await other_opt.click()
                    logger.info(f"无匹配项，选择'其他'，后续输入: {attr_value}")
                    await random_pause(page, 500, 1000)
                    # 选择"其他"后可能弹出输入框，填值
                    other_input = page.locator(
                        'xpath=//div[contains(@class,"option") and '
                        '(contains(.,"输入其他") or contains(.,"其他") or contains(.,"其它"))]'
                        '//following::input[1] | '
                        '//input[@placeholder="请输入" or @placeholder="输入其他"]'
                    ).first
                    if await other_input.is_visible(timeout=3000):
                        await human_type(page, attr_value)
                        logger.info(f"已在'其他'输入框输入: {attr_value}")
                else:
                    first_opt = page.locator('xpath=//div[contains(@class,"option")]').first
                    if await first_opt.is_visible(timeout=1000):
                        await first_opt.click()
                        logger.info(f"模糊选择第一个可用选项")
                    else:
                        logger.warning(f"未找到任何匹配选项，尝试直接输入: {attr_value}")
                        await human_clear_and_type(page, input_field, attr_value)
        else:
            # 模式B：无搜索下拉框 → 直接在 input 中输入
            await human_clear_and_type(page, input_field, attr_value)
            logger.info(f"已直接输入属性值: {attr_value}")

        await random_pause(page, 800, 1500)
        return True

    except Exception as e:
        logger.warning(f"填写属性 {attr_name}={attr_value} 失败: {e}")
        return False


async def fill_material_qianniu(page: Page, material_str: str):
    """填写千牛材质成分: 点击请选择材质→输入→选选项→输入含量"""
    if await is_page_closed(page):
        return False

    materials = []
    for part in material_str.split():
        part = part.strip()
        if not part:
            continue
        match = re.match(r'(.+?)(\d+)%?$', part)
        if match:
            materials.append({"name": match.group(1).strip(), "percent": int(match.group(2))})
        else:
            materials.append({"name": part, "percent": 0})

    if not materials:
        return False

    logger.info(f"准备填写 {len(materials)} 个材质: {materials}")

    for i, mat in enumerate(materials):
        # 第2+个材质：点击添加材质按钮
        if i > 0:
            add_btn = page.locator(
                "xpath=//button[contains(.,'添加材质')] | "
                "//span[contains(.,'添加材质')]/.. | "
                "//a[contains(.,'添加材质')]"
            ).first
            if await add_btn.is_visible(timeout=3000):
                await add_btn.click()
                logger.info(f"已点击添加材质按钮 (第{i+1}个)")
                await random_pause(page, 500, 1000)

        # 点击材质选择框 → 输入 → 选选项
        mat_input = page.locator(f"xpath=(//input[@placeholder='请选择材质'])[{i+1}]").first
        if await mat_input.is_visible(timeout=5000):
            await mat_input.click()
            await random_pause(page, 300, 500)
            await human_type(page, mat["name"])
            await random_pause(page, 1000, 2000)

            # 精确匹配 → 包含匹配 → "其他" → 第一个选项
            for sel_text in [mat["name"], mat["name"][:2]]:
                opt = page.locator(
                    f'xpath=//div[contains(@class,"option") and contains(.,"{sel_text}")]'
                ).first
                if await opt.is_visible(timeout=1000):
                    await random_pause(page, 300, 800)
                    await opt.click()
                    logger.info(f"已选择材质: {sel_text}")
                    break
            else:
                # 无匹配 → 找"其他" / "输入其他"
                other_opt = page.locator(
                    'xpath=//div[contains(@class,"option") and '
                    '(contains(.,"其他") or contains(.,"输入其他") or contains(.,"其它"))]'
                ).first
                if await other_opt.is_visible(timeout=1000):
                    await other_opt.click()
                    logger.info(f"无匹配项，选择'其他'材质")
                else:
                    first_opt = page.locator('xpath=//div[contains(@class,"option")]').first
                    if await first_opt.is_visible(timeout=1000):
                        await first_opt.click()
                        logger.info(f"模糊选择第一个材质选项")
                    else:
                        logger.warning(f"未找到任何材质选项: {mat['name']}")
            await random_pause(page, 300, 500)

        # 输入含量百分比
        if mat["percent"] > 0:
            pct_input = page.locator(f"xpath=(//input[@placeholder='输入含量'])[{i+1}]")
            if await pct_input.count() > 0:
                await pct_input.click()
                await human_type(page, str(mat["percent"]))
                logger.info(f"已填写含量: {mat['percent']}%")
                await random_pause(page, 300, 500)

    return True


# ==================== 步骤 5: 输入标题 + AI 优化 ====================
async def fill_title(page: Page, title: str):
    """不手动输入标题，直接点击 AI 推荐图标：
    1. 点击宝贝标题 AI 图标 → 等待"立即使用"→ 点击
    2. 点击卖点标题 AI 图标 → 等待"立即使用"→ 点击
    """
    if await is_page_closed(page):
        return False

    try:
        # 5a) 宝贝标题 AI 推荐（不手动输入）
        await _ai_optimize_title(page, "sell-field-title", "宝贝标题 AI 推荐")

        # 5b) 卖点标题（副标题）AI 推荐
        await _ai_optimize_title(page, "sell-field-shopping_title", "卖点标题 AI 推荐")

        await random_pause(page, 800, 1500)
        return True
    except Exception as e:
        logger.error(f"标题 AI 推荐失败: {e}")
        return False


async def _ai_optimize_title(page: Page, field_id: str, desc: str):
    """通用 AI 标题优化：点击 AI 图标 → 等待"立即使用"→ 点击"""
    if await is_page_closed(page):
        return False

    try:
        # 1) 点击 AI 图标
        ai_icon = page.locator(
            f'xpath=//div[@id="{field_id}"]//span[@class="ai-icon"]'
        ).first
        if not await ai_icon.is_visible(timeout=5000):
            logger.info(f"{desc}: 未找到 AI 图标，跳过")
            return False
        await ai_icon.click()
        logger.info(f"{desc}: 已点击 AI 图标")
        await random_pause(page, 1500, 3000)

        # 2) 等待"立即使用"按钮出现并点击
        adopt_btn = page.locator(
            f'xpath=//div[@id="{field_id}"]//span[@class="adopt-btn" and text()="立即使用"]'
        ).first
        await adopt_btn.wait_for(state="visible", timeout=15000)
        await random_pause(page, 500, 1000)
        await adopt_btn.click()
        logger.info(f"{desc}: 已点击'立即使用'")
        await random_pause(page, 1000, 2000)
        return True
    except Exception as e:
        logger.warning(f"{desc}: AI 优化失败: {e}")
        return False


# ==================== 步骤 6: 填写颜色 + 上传颜色图片 ====================
async def fill_colors_and_images(page: Page, colors: list[str], color_image_paths: list[str]):
    """填写颜色分类并上传对应颜色图片

    流程：
    1. 第一个颜色填入 //input[@placeholder="主色(必选)"]
    2. 后续颜色点击添加按钮新增输入框后填写
    3. 上传颜色图片：逐个点击空图片区域 → 本地上传
    """
    if await is_page_closed(page):
        return False

    logger.info(f"准备填写 {len(colors)} 个颜色: {colors}")

    for i, color in enumerate(colors):
        if await is_page_closed(page):
            return False

        try:
            if i == 0:
                # 第一个颜色填入主色输入框
                color_input = page.locator('xpath=//input[@placeholder="主色(必选)"]').first
                await color_input.wait_for(state="visible", timeout=10000)
                await color_input.click()
                await random_pause(page, 200, 500)
                await human_type(page, color)
                logger.info(f"已填写主色: {color}")
                # 点击备注框失去焦点，启用添加按钮
                remark = page.locator('xpath=//input[@placeholder="备注(可选)"]').first
                if await remark.count() > 0:
                    await remark.click()
                await random_pause(page, 500, 800)
            else:
                # 点击添加颜色按钮
                add_btn = page.locator(
                    "xpath=//span[text()='颜色分类']/following::button[contains(@class,'add')][1]"
                )
                await add_btn.wait_for(state="visible", timeout=5000)
                await random_pause(page, 300, 800)
                await add_btn.click()
                logger.info(f"已点击添加颜色按钮 ({i+1}/{len(colors)})")
                await random_pause(page, 500, 1000)

                # 找到最后一个 placeholder='主色(必选)' 输入框（即新增的颜色槽）
                all_inputs = page.locator("xpath=//input[@placeholder='主色(必选)']")
                count = await all_inputs.count()
                if count > 0:
                    await all_inputs.nth(count - 1).click()
                    await random_pause(page, 200, 500)
                    await human_type(page, color)
                    logger.info(f"已填写颜色 {i+1}: {color}")
                    # 点击备注框失去焦点
                    remark = page.locator('xpath=//input[@placeholder="备注(可选)"]').first
                    if await remark.count() > 0:
                        await remark.click()
                else:
                    logger.warning(f"未找到第 {i+1} 个颜色输入框")

                await random_pause(page, 300, 800)

        except Exception as e:
            logger.warning(f"填写颜色 {i+1} ({color}) 失败: {e}")

    # 上传颜色图片
    await page.wait_for_timeout(2000)
    await upload_color_images(page, color_image_paths)

    return True


async def upload_color_images(page: Page, color_image_paths: list[str]):
    """一次性上传所有 SKU 图片，再按顺序给每个颜色选中对应图片"""
    if await is_page_closed(page):
        return False

    if not color_image_paths:
        logger.info("无颜色图片需要上传")
        return True

    # 收集所有 SKU 文件夹里的全部图片
    all_images = []
    for img_path in color_image_paths:
        images = get_images_from_folder(img_path)
        all_images.extend(images)

    if not all_images:
        logger.warning("无有效SKU图片")
        return True

    n_colors = len(all_images)
    logger.info(f"准备上传 {n_colors} 张SKU图片: {[os.path.basename(f) for f in all_images]}")

    empty_slot = page.locator(
        "xpath=//span[text()='颜色分类']/following::div[contains(@class,'sell-color-option-image-empty')][1]"
    )

    def _get_uframe():
        for frame in page.frames:
            if "sucai-selector-ng" in frame.url:
                return frame
        return None

    # ═══ 步骤A: 一次性上传全部图片 ═══
    await empty_slot.wait_for(state="visible", timeout=5000)
    await empty_slot.scroll_into_view_if_needed()
    await empty_slot.click(force=True)
    await page.wait_for_timeout(300)
    await empty_slot.click(force=True)
    await page.wait_for_timeout(1500)

    uf = None
    for _ in range(20):
        uf = _get_uframe()
        if uf:
            break
        await page.wait_for_timeout(500)

    if uf:
        upload_btn = uf.locator("xpath=//button[span[text()='本地上传']]").first
        await upload_btn.wait_for(state="visible", timeout=10000)
        async with page.expect_file_chooser(timeout=10000) as fc_info:
            await upload_btn.click()
        file_chooser = await fc_info.value
        await file_chooser.set_files(all_images)
        logger.info(f"步骤A: 已上传 {n_colors} 张图片")
        await page.wait_for_timeout(2000)

        done_btn = uf.locator("xpath=//button[contains(@class,'footerBtn') and span[text()='完成']]").first
        await done_btn.wait_for(state="visible", timeout=30000)
        await done_btn.click()
        logger.info("步骤A: 已完成")

    await page.wait_for_timeout(500)
    confirm_btn = page.locator("xpath=//button[span[text()='确定']]").first
    if await confirm_btn.count() > 0 and await confirm_btn.is_visible(timeout=5000):
        await confirm_btn.click()
        logger.info("步骤A: 主页确定")
    await page.wait_for_timeout(800)

    # ═══ 步骤B: 按顺序给每个颜色选中对应图片 ═══
    for i in range(n_colors):
        if await is_page_closed(page):
            return False

        # 双击空图区打开 iframe
        await empty_slot.wait_for(state="visible", timeout=5000)
        await empty_slot.scroll_into_view_if_needed()
        await empty_slot.click(force=True)
        await page.wait_for_timeout(300)
        await empty_slot.click(force=True)
        await page.wait_for_timeout(1500)

        uf = None
        for _ in range(20):
            uf = _get_uframe()
            if uf:
                break
            await page.wait_for_timeout(500)

        if uf:
            # 选择第 i+1 张图片
            nth_pic = uf.locator(f"xpath=(//div[@class='PicList_PicturesShow_main-show__QVvZn'])[{i+1}]//img")
            if await nth_pic.count() > 0 and await nth_pic.is_visible(timeout=8000):
                await nth_pic.click()
                logger.info(f"步骤B: 已选择第 {i+1} 张图片")
                await page.wait_for_timeout(500)

            # iframe 内确定
            confirm_iframe = uf.locator("xpath=//button[span[text()='确定']]").first
            if await confirm_iframe.count() > 0 and await confirm_iframe.is_visible(timeout=5000):
                await confirm_iframe.click()
                logger.info(f"步骤B[{i+1}]: iframe内确定")
                await page.wait_for_timeout(500)

        # 主页面确定
        confirm2 = page.locator("xpath=//button[span[text()='确定']]").first
        if await confirm2.count() > 0 and await confirm2.is_visible(timeout=5000):
            await confirm2.click()
            logger.info(f"步骤B[{i+1}]: 主页确定")
            await page.wait_for_timeout(500)

    return True
# ==================== 步骤 7: 选择尺码 ====================
def clean_sizes(sizes_text: str) -> list[str]:
    """清洗尺码数据，只保留数字"""
    cleaned = re.sub(r"[\[\]'\"]", "", str(sizes_text))
    sizes = re.findall(r'\d+', cleaned)
    return sizes


async def select_sizes(page: Page, sizes: list[str]):
    """选择尺码：点击尺码输入框 → 逐个勾选 checkbox → 确定

    sizes: 只包含数字的列表，如 ['90', '100', '110', '120']
    """
    if await is_page_closed(page):
        return False

    logger.info(f"准备选择 {len(sizes)} 个尺码: {sizes}")

    try:
        # 点击尺码输入框打开选择面板
        size_input = page.locator(
            'xpath=//div[contains(@id,"struct-p-")]//input[@placeholder="请选择尺码"]'
        ).first
        await size_input.wait_for(state="visible", timeout=10000)
        await size_input.click()
        logger.info("已打开尺码选择面板")
        await random_pause(page, 1000, 2000)

        # 逐个勾选尺码 checkbox
        for size in sizes:
            try:
                checkbox_label = page.locator(
                    f'xpath=//label[span[@class="next-checkbox-label" and text()="{size}cm"]]'
                )
                if await checkbox_label.is_visible(timeout=2000):
                    await random_pause(page, 300, 800)
                    await checkbox_label.click()
                    logger.info(f"已勾选尺码: {size}cm")
                    await random_pause(page, 400, 900)
                else:
                    logger.warning(f"未找到尺码选项: {size}cm")
            except Exception as e:
                logger.warning(f"勾选尺码 {size}cm 失败: {e}")

        # 点击确定（等待可用）
        confirm_btn = page.locator('xpath=//button[span[text()="确定"]]').first
        await wait_and_click_enabled(page, confirm_btn, timeout=10000, desc="尺码确定按钮")
        await random_pause(page, 1000, 2000)

        return True
    except Exception as e:
        logger.error(f"选择尺码失败: {e}")
        return False


# ==================== 步骤 8: 尺码映射 ====================
async def select_size_mapping(page: Page):
    """选择尺码映射：点击下拉框 → 选择'童装通用'"""
    if await is_page_closed(page):
        return False

    try:
        mapping_input = page.locator(
            'xpath=//div[@id="sell-field-sizeMapping"]//input[@role="combobox" and @placeholder="请选择"]'
        ).first
        await mapping_input.wait_for(state="visible", timeout=10000)
        await mapping_input.click()
        logger.info("已点击尺码映射下拉框")
        await random_pause(page, 1000, 2000)

        option = page.locator('xpath=//div[text()="童装通用"]').first
        await option.wait_for(state="visible", timeout=5000)
        await random_pause(page, 300, 800)
        await option.click()
        logger.info("已选择尺码映射: 童装通用")
        await random_pause(page, 800, 1500)

        return True
    except Exception as e:
        logger.error(f"选择尺码映射失败: {e}")
        return False


# ==================== 步骤 9: 价格库存批量填写 ====================
async def fill_price_stock(page: Page, price: str, stock: int = 10):
    """填写价格和库存，然后点击批量填写"""
    if await is_page_closed(page):
        return False

    try:
        # 填写价格
        price_input = page.locator('xpath=//input[@id="skuPrice"]').first
        await price_input.wait_for(state="visible", timeout=10000)
        await human_clear_and_type(page, price_input, str(price))
        logger.info(f"已填写价格: {price}")
        await random_pause(page, 500, 1000)

        # 填写库存
        stock_input = page.locator('xpath=//input[@id="skuStock"]').first
        await stock_input.wait_for(state="visible", timeout=5000)
        await human_clear_and_type(page, stock_input, str(stock))
        logger.info(f"已填写库存: {stock}")
        await random_pause(page, 500, 1000)

        # 点击批量填写（等待可用）
        batch_btn = page.locator('xpath=//button[span[text()="批量填写"]]').first
        await wait_and_click_enabled(page, batch_btn, timeout=10000, desc="批量填写按钮")
        await random_pause(page, 1500, 3000)

        return True
    except Exception as e:
        logger.error(f"填写价格库存失败: {e}")
        return False


# ==================== 主处理流程 ====================
SELLER_HOME_URL = "https://myseller.taobao.com/home.htm/QnworkbenchHome/%E9%A6%96%E9%A1%B5"


async def _navigate_via_seller_home(page: Page):
    """从千牛卖家中心首页 → 悬停"商品"→ 点击"发布商品" → 到达上传页。

    绕过直接跳 upload 链接触发风控，模拟真人操作路径。
    如果当前已在商品发布页则跳过。
    """
    if await is_page_closed(page):
        return
    current_url = page.url
    if "sell/ai/category" in current_url or "publish" in current_url.lower():
        logger.info("[navigate] 已在商品发布页，跳过导航")
        return

    try:
        logger.info("[navigate] 打开卖家中心首页...")
        await page.goto(SELLER_HOME_URL, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(random.uniform(2, 4))

        # 悬停"商品"菜单
        goods_menu = page.locator("//span[text()='商品']").first
        await goods_menu.wait_for(state="visible", timeout=15000)
        await goods_menu.hover()
        logger.info("[navigate] 已悬停'商品'菜单")
        await asyncio.sleep(random.uniform(0.8, 1.5))

        # 点击"发布商品"
        publish_link = page.locator("//a[text()='发布商品']").first
        await publish_link.wait_for(state="visible", timeout=10000)
        await publish_link.click()
        logger.info("[navigate] 已点击'发布商品'")
        await asyncio.sleep(random.uniform(3, 5))
    except Exception as e:
        logger.warning(f"[navigate] 卖家中心导航异常，回退直接跳转: {e}")
        from jvlang.config import QIANNIU_GOODS_URL
        try:
            await page.goto(QIANNIU_GOODS_URL, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(3)
        except Exception:
            pass


async def process_single_item(page: Page, item: dict, index: int):
    """处理单个商品上架（完整10步流程）"""
    logger.info(f"\n{'='*60}")
    logger.info(f"--- 正在处理第 {index} 条商品 ---")

    title = item.get("title")
    sale_price = item.get("sale_price")
    color = item.get("color")
    image_path = item.get("image_path")
    color_image_paths = item.get("color_image_paths", "")
    sizes = item.get("sizes", "")

    logger.info(f"标题: {title}")
    logger.info(f"售价: {sale_price}")
    logger.info(f"颜色: {color}")
    logger.info(f"尺码: {sizes}")

    if await is_page_closed(page):
        return False

    # 步骤 0: 从卖家中心首页导航到发布页（降低风控触发率）
    await _navigate_via_seller_home(page)

    # 步骤 1: 检测登录态 + 滑块验证码
    await detect_and_solve_captcha(page)

    # 步骤 2: 关闭弹窗
    await dismiss_modal_popup(page)

    # 步骤 3: 上传主图
    image_files = get_images_from_folder(str(image_path)) if image_path else []
    if image_files:
        result = await upload_main_images(page, image_files)
        if not result:
            logger.error("主图上传失败")
            return False
    else:
        logger.warning("无主图可上传")
        return False

    # 等待页面加载完成（图片识别类目等）
    await random_pause(page, 4000, 7000)

    # 图片上传后常触发风控，检测一次
    await detect_and_solve_captcha(page)

    # 步骤 4: 选择品牌
    await select_brand(page)
    await random_pause(page, 1000, 2000)

    # 步骤 5: 填写属性字段
    await fill_attribute_fields(page, item)
    await random_pause(page, 1000, 2000)

    # 属性填写也是高危操作，检测一次
    await detect_and_solve_captcha(page)

    # 步骤 6: 填写标题
    if title:
        await fill_title(page, title)
        await random_pause(page, 1000, 2000)

    # 步骤 7: 填写颜色 + 上传颜色图片
    if color:
        colors = [c.strip() for c in str(color).split() if c.strip()]
        spec_image_paths = []
        if color_image_paths:
            spec_image_paths = [p.strip() for p in str(color_image_paths).split() if p.strip()]
        await fill_colors_and_images(page, colors, spec_image_paths)
        await random_pause(page, 1000, 2000)

    # SKU 图片上传也是高危操作
    await detect_and_solve_captcha(page)

    # 步骤 8: 选择尺码
    if sizes:
        size_list = clean_sizes(str(sizes))
        if size_list:
            await select_sizes(page, size_list)
            await random_pause(page, 1000, 2000)

    # 步骤 9: 尺码映射
    await select_size_mapping(page)
    await random_pause(page, 1000, 2000)

    # 步骤 10: 价格库存批量填写（售价39，库存0）
    await fill_price_stock(page, "39", 0)

    # 步骤 10b: 按颜色改第一个 SKU 价格为 29
    if colors:
        n_colors = len(colors)
        for c in range(n_colors):
            try:
                color_name = colors[c]
                price_input = page.locator(
                    f'xpath=//tr[.//td[contains(@class,"sell-sku-cell-newColorSelect") and not(contains(@class,"hide"))]//span[@title="{color_name}"]]/td[contains(@class,"sell-sku-cell-money")]//input'
                ).first
                if await price_input.count() > 0:
                    await price_input.click()
                    await price_input.fill("29")
                    logger.info(f"颜色{c+1}({color_name}) 价格 → 29")
            except Exception as e:
                logger.warning(f"颜色{c+1} SKU调价失败: {e}")

    # 步骤 11: 等待手动检查（不自动提交）
    logger.info(f"第 {index} 条商品填写完成，等待手动检查...")
    await page.wait_for_timeout(2000)
    logger.info(f"第 {index} 条处理完成")
    return True


def _load_txt33_data() -> list[dict]:
    """从 txt33_products.json 读取采集数据，转换为上架格式"""
    json_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "txt33_products.json")
    if not os.path.exists(json_path):
        return []

    with open(json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    items = raw.get("items", [])
    if not items:
        return []

    def _parse_attrs(raw_attrs):
        attrs = {}
        for text in raw_attrs:
            if "：" in text:
                k, v = text.split("：", 1)
                attrs[k.strip()] = v.strip()
        return attrs

    result = []
    for item in items:
        attrs = _parse_attrs(item.get("raw_attributes", []))
        main_paths = item.get("main_image_paths", [])
        sku_paths = item.get("sku_image_paths", [])

        image_path = os.path.dirname(main_paths[0]) if main_paths else ""
        sku_dirs = set()
        for p in sku_paths:
            d = os.path.dirname(p)
            if d:
                sku_dirs.add(d)
        color_image_paths = " ".join(sorted(sku_dirs))

        # 尺码：优先用 item.sizes，否则从身高属性提取
        sizes = item.get("sizes", "")
        if not sizes:
            height_attr = attrs.get("身高", "")
            if height_attr:
                nums = re.findall(r'\d+', height_attr)
                sizes = " ".join(nums)

        result.append({
            "title": item.get("title", ""),
            "image_path": image_path,
            "color": attrs.get("颜色分类", ""),
            "color_image_paths": color_image_paths,
            "sizes": sizes,
            "style": attrs.get("风格", ""),
            "season": attrs.get("适用季节", ""),
            "fabric": attrs.get("面料", ""),
            "safety_level": attrs.get("安全等级", ""),
            "material_composition": attrs.get("材质成分", ""),
            "price": item.get("price", ""),
            "sale_price": str(item.get("min_price", item.get("price", ""))),
            "attrs": attrs,
        })

    logger.info(f"从 {json_path} 加载 {len(result)} 条上架数据")
    return result


async def run_uploader():
    """千牛批量上架入口"""

    # 检查登录状态文件
    if not os.path.exists(QIANNIU_STATE_FILE):
        logger.error(f"未找到登录状态文件: {QIANNIU_STATE_FILE}")
        logger.error("请先执行: python main.py login qianniu")
        return

    # 读取上架数据（优先 JSON，否则 Excel）
    data = _load_txt33_data() or read_upload_data(QIANNIU_UPLOAD_EXCEL, QIANNIU_UPLOAD_COLUMNS)
    if not data:
        logger.error("无可用上架数据，请检查 txt33_products.json 或 Excel 文件")
        return

    logger.info(f"共 {len(data)} 条商品待上架到千牛")

    results = []

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, state_file=QIANNIU_STATE_FILE, no_viewport=True)
        page = await context.new_page()

        for i, item in enumerate(data, 1):
            max_retries = 2
            success = False

            for retry in range(max_retries + 1):
                try:
                    # 导航到发品页
                    await page.goto(QIANNIU_GOODS_URL, wait_until="domcontentloaded")
                    await asyncio.sleep(3)

                    # 检查登录状态
                    login_ok = await check_and_relogin(page, context)
                    if not login_ok:
                        logger.error("登录失败，终止上架")
                        break

                    await handle_popups(page)

                    result = await process_single_item(page, item, i)

                    if result is None:
                        if retry < max_retries:
                            logger.warning(f"第 {i} 条第 {retry+1} 次异常，重启浏览器重试...")
                            await browser.close()
                            browser = await launch_browser(p, channel=BROWSER_CHANNEL)
                            context = await create_context(browser, state_file=QIANNIU_STATE_FILE, no_viewport=True)
                            page = await context.new_page()
                            continue
                        else:
                            logger.error(f"第 {i} 条重试 {max_retries} 次仍失败，跳过")
                            success = False
                    else:
                        success = result
                    break

                except Exception as e:
                    logger.error(f"处理第 {i} 条出错: {e}")
                    if await is_page_closed(page):
                        logger.info("浏览器已被手动关闭，停止执行")
                        results.append({"index": i, "title": item.get("title", ""), "success": False})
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

            # break 出来的情况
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

        # 保存结果 JSON
        result_file = os.path.join(
            DESKTOP_PATH,
            f"qianniu_upload_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        )
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "total": len(data),
                    "success": success_count,
                    "failed": failed_count,
                    "results": results,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

        logger.info(f"结果已保存到: {result_file}")
        await page.wait_for_timeout(50000000)
        await browser.close()
        logger.info("浏览器已关闭")


if __name__ == "__main__":
    asyncio.run(run_uploader())
