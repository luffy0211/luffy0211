import asyncio
import json
import os
import re
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright, Page
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import load_txt33_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    QIANNIU_STATE_FILE, BROWSER_CHANNEL,
    DEFAULT_SALE_PRICE, DEFAULT_SKU_FIRST_PRICE,
    DEFAULT_PRESALE_DAYS,
    QIANNIU_GOODS_URL,
)

logger = setup_logger("qianniu_uploader")

FIXED_QIANNIU_SIZES = ["80", "90", "100", "110", "120", "130", "140", "150"]
QIANNIU_DELIVERY_TEMPLATE_NAME = "Jvlang物流模板15天"
QIANNIU_DEFAULT_DELIVERY_WEIGHT = "1"
QIANNIU_DEFAULT_STOCK = 100


def _order_qianniu_main_images(image_files: list[str]) -> list[str]:
    """Place img_06.jpg at the 5th upload slot while preserving other image order."""
    img_06: list[str] = []
    others: list[str] = []
    for image_file in image_files:
        if os.path.basename(str(image_file)).lower() == "img_06.jpg":
            img_06.append(image_file)
        else:
            others.append(image_file)
    if not img_06:
        return image_files
    return others[:4] + img_06[:1] + others[4:] + img_06[1:]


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
        logger.error("滑块验证码自动处理失败，等待用户手动处理（最长 120 秒）...")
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


async def wait_for_qianniu_idle(page: Page, timeout: int = 10000):
    """等待页面完成一轮网络/渲染；失败不阻塞主流程。"""
    try:
        await page.wait_for_load_state("networkidle", timeout=timeout)
    except Exception:
        pass


async def wait_for_main_upload_ready(page: Page, timeout: int = 30000):
    """等待以图发品主图上传弹窗进入可确认状态。"""
    try:
        await page.wait_for_function(
            """() => {
                const loading = [...document.querySelectorAll('*')]
                    .some(el => /progress|loading|uploading/i.test(el.className || ''));
                const confirm = [...document.querySelectorAll('button')]
                    .find(btn => (btn.innerText || '').includes('确认') && !btn.disabled);
                return !loading && !!confirm;
            }""",
            timeout=timeout,
        )
        logger.info("主图上传状态已就绪")
        return True
    except Exception as e:
        logger.warning(f"等待主图上传状态超时，继续尝试确认: {e}")
        return False


async def wait_for_qianniu_form_ready(page: Page, timeout: int = 30000):
    """等待商品发布表单关键字段出现。"""
    try:
        await page.wait_for_function(
            """() => {
                const text = document.body?.innerText || '';
                return text.includes('品牌')
                    || text.includes('颜色分类')
                    || document.querySelector('#sell-field-title')
                    || document.querySelector('[id^="sell-field-p-"] input');
            }""",
            timeout=timeout,
        )
        return True
    except Exception as e:
        logger.warning(f"等待千牛发布表单就绪超时: {e}")
        return False


async def wait_for_qianniu_entry_ready(page: Page, timeout: int = 30000):
    """等待发品入口页或发布表单就绪。"""
    try:
        await page.wait_for_function(
            """() => {
                const text = document.body?.innerText || '';
                return text.includes('以图发品')
                    || text.includes('从本地上传')
                    || text.includes('品牌')
                    || text.includes('颜色分类')
                    || document.querySelector('button.localUploadBtn')
                    || document.querySelector('#sell-field-title');
            }""",
            timeout=timeout,
        )
        return True
    except Exception as e:
        logger.warning(f"等待千牛发品入口就绪超时: {e}")
        return False


async def wait_for_color_input_count(page: Page, expected: int, timeout: int = 10000):
    """等待颜色输入框数量达到预期。"""
    try:
        await page.wait_for_function(
            """(expected) => document.querySelectorAll('input[placeholder="主色(必选)"]').length >= expected""",
            arg=expected,
            timeout=timeout,
        )
        return True
    except Exception as e:
        logger.warning(f"等待颜色输入框数量到 {expected} 超时: {e}")
        return False


async def wait_for_sucai_frame(page: Page, timeout: int = 10000):
    """等待千牛素材选择 iframe 出现并返回 frame。"""
    deadline = asyncio.get_event_loop().time() + timeout / 1000
    while asyncio.get_event_loop().time() < deadline:
        for frame in page.frames:
            if "sucai-selector-ng" in frame.url:
                return frame
        await page.wait_for_timeout(300)
    return None


async def wait_for_frame_picture_count(frame, expected: int, timeout: int = 30000):
    """等待素材 iframe 图片列表至少出现 expected 张图片。"""
    if not frame or expected <= 0:
        return False
    deadline = asyncio.get_event_loop().time() + timeout / 1000
    last_count = 0
    while asyncio.get_event_loop().time() < deadline:
        try:
            last_count = await frame.evaluate(
                """() => {
                    const imgs = [...document.querySelectorAll('.PicList_PicturesShow_main-show__QVvZn img, img')]
                        .filter(img => (img.currentSrc || img.src || '').trim());
                    return imgs.length;
                }"""
            )
            if int(last_count) >= expected:
                return True
        except Exception as e:
            logger.debug(f"读取素材图片数量失败: {e}")
        await asyncio.sleep(0.5)

    logger.warning(f"等待素材图片数量到 {expected} 超时，当前 {last_count}")
    return False


async def wait_for_sku_table_rows(page: Page, expected_rows: int, timeout: int = 30000):
    """等待颜色/尺码生成 SKU 表格行。"""
    if expected_rows <= 0:
        return True
    try:
        await page.wait_for_function(
            """(expected) => {
                const rows = [...document.querySelectorAll('tr')].filter(tr => {
                    const text = tr.innerText || '';
                    return tr.querySelector('input') && /80|90|100|110|120|130|140|150/.test(text);
                });
                return rows.length >= expected;
            }""",
            arg=expected_rows,
            timeout=timeout,
        )
        logger.info(f"SKU 表格已生成: {expected_rows} 行")
        return True
    except Exception as e:
        logger.warning(f"等待 SKU 表格生成超时，继续后续流程: {e}")
        return False


async def wait_for_batch_fill_applied(page: Page, timeout: int = 10000):
    """批量填写后等待表格价格/库存输入框出现或页面空闲。"""
    try:
        await page.wait_for_function(
            """() => document.querySelectorAll('td input, .sell-sku-table input').length > 0""",
            timeout=timeout,
        )
        return True
    except Exception:
        await wait_for_qianniu_idle(page, timeout=5000)
        return False


# ==================== 步骤 1: 关闭弹窗 ====================
async def click_qianniu_option(page: Page, locator, desc: str, timeout: int = 3000) -> bool:
    """Click a Qianniu radio/checkbox option, with overlay and JS fallbacks."""
    async def is_checked() -> bool:
        try:
            return bool(await locator.evaluate(
                """(el) => {
                    const root = el.closest('label')
                        || el.closest('[role="radio"]')
                        || el.closest('[role="checkbox"]')
                        || el;
                    const nodes = [root, ...Array.from(root.querySelectorAll(
                        'input, [aria-checked], .next-radio-wrapper, .next-checkbox-wrapper, .next-radio, .next-checkbox'
                    ))];
                    return nodes.some((node) => {
                        if (!node) return false;
                        if (node.checked === true) return true;
                        if (node.getAttribute?.('aria-checked') === 'true') return true;
                        return /\\bchecked\\b/.test(String(node.className || ''));
                    });
                }"""
            ))
        except Exception:
            return False

    async def wait_checked(delay_ms: int = 300) -> bool:
        await page.wait_for_timeout(delay_ms)
        checked = await is_checked()
        if checked:
            logger.info(f"{desc} 已选中")
        return checked

    if await is_checked():
        logger.info(f"{desc} 已经是选中状态")
        return True

    try:
        await locator.scroll_into_view_if_needed(timeout=timeout)
        await locator.click(timeout=timeout)
        if await wait_checked():
            return True
        logger.warning(f"{desc} 普通点击完成但未选中，继续兜底")
    except Exception as first_error:
        logger.warning(f"{desc} 普通点击失败，尝试清理浮层后兜底点击: {first_error}")

    try:
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(300)
    except Exception:
        pass

    try:
        await locator.click(timeout=timeout, force=True)
        if await wait_checked():
            return True
        logger.warning(f"{desc} force 点击完成但未选中，尝试 JS 点击")
    except Exception as force_error:
        logger.warning(f"{desc} force 点击失败，尝试 JS 点击: {force_error}")

    try:
        await locator.evaluate(
            """(el) => {
                const roots = [
                    el.closest('label.next-radio-wrapper'),
                    el.closest('label.next-checkbox-wrapper'),
                    el.closest('label'),
                    el.closest('[role="radio"]'),
                    el.closest('[role="checkbox"]'),
                    el,
                ].filter(Boolean);
                const seen = new Set();
                for (const target of roots) {
                    if (seen.has(target)) continue;
                    seen.add(target);
                    target.scrollIntoView({block: 'center', inline: 'center'});
                    target.click();
                    const input = target.querySelector?.('input');
                    if (input && input.checked !== true) {
                        input.click();
                    }
                    const checked = target.getAttribute?.('aria-checked') === 'true'
                        || /\\bchecked\\b/.test(String(target.className || ''))
                        || input?.checked === true;
                    if (checked) break;
                }
            }"""
        )
        if await wait_checked():
            return True
        logger.warning(f"{desc} JS 点击完成但仍未选中")
        return False
    except Exception as js_error:
        logger.warning(f"{desc} JS 点击失败: {js_error}")
        return False


async def dismiss_modal_popup(page: Page):
    """关闭页面上可能存在的模态弹窗"""
    if await is_page_closed(page):
        return False

    try:
        popup_btn = page.locator("xpath=(//button[contains(@class,'model-button')])[2]")
        if await popup_btn.count() > 0 and await popup_btn.is_visible(timeout=5000):
            await popup_btn.click()
            logger.info("已关闭模态弹窗")
            await wait_for_qianniu_idle(page, timeout=5000)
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
        logger.info(f"已选择 {len(image_files)} 张图片，等待上传完成状态...")
        await wait_for_main_upload_ready(page)

        # 点击确认按钮
        confirm_btn = page.locator('xpath=//div[@class="ai-category-image-mode-footer"]//button[contains(@class,"next-btn-primary")]')
        await wait_and_click_enabled(page, confirm_btn, timeout=15000, desc="图片确认按钮")
        await wait_for_qianniu_form_ready(page)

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

    # 先等属性区域渲染完成（上传图片后类目识别可能需要时间）
    await _wait_attributes_ready(page)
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
    else:
        await fill_material_qianniu(page, "其他100%")

    await fill_important_attributes_fallback(page, item)

    return True


def _important_attr_value(attr_name: str, item: dict) -> str:
    """从采集数据推导重要属性值；没有明确数据时兜底为“其他”。"""
    attrs = item.get("attrs", {}) or {}
    value = attrs.get(attr_name, "")

    if attr_name == "适用性别":
        text = str(value or attrs.get("适用性别", ""))
        if "女" in text:
            return "女"
        if "男" in text:
            return "男"

    if attr_name == "适用季节":
        return str(item.get("season") or value or "其他")

    if attr_name == "内衣质地":
        return str(value or "其他")

    return str(value or "其他")


async def _get_important_attribute_states(page: Page) -> list[dict]:
    """读取当前页面所有带“重要”标签的商品属性及是否已有值。"""
    try:
        return await page.evaluate(
            """() => {
                const important = '重要';
                const tags = [...document.querySelectorAll('span[class*="tagItem"]')]
                    .filter(el => (el.innerText || '').trim() === important);
                const ignored = new Set(['*', '已填写', '50%', '上传吊牌', '删除']);

                return tags.map((tag) => {
                    const card = tag.closest('.sell-component-item-prop-card, [class*="item-prop-card"], [id^="sell-field-p-"]') || tag.parentElement;
                    const lines = card ? (card.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean) : [];
                    const pos = lines.indexOf(important);
                    let label = '';
                    for (let i = pos - 1; i >= 0; i--) {
                        if (!ignored.has(lines[i]) && !lines[i].includes('属性/属性值')) {
                            label = lines[i];
                            break;
                        }
                    }
                    const inputs = card ? [...card.querySelectorAll('input, textarea')] : [];
                    const hasInputValue = inputs.some(input => (input.value || '').trim());
                    const triggerTexts = card ? [...card.querySelectorAll('span.next-select-trigger, span[class*="select-trigger"]')]
                        .map(el => (el.innerText || '').trim())
                        .filter(text => text && text !== label && text !== important) : [];
                    const hasTextValue = triggerTexts.length > 0;
                    const text = card ? (card.innerText || '') : '';
                    const empty = text.includes('不能为空') || (!hasInputValue && !hasTextValue);
                    return {
                        label,
                        cardId: card ? card.id : '',
                        text: text.slice(0, 500),
                        hasInputValue,
                        triggerTexts,
                        empty,
                    };
                }).filter(item => item.label);
            }"""
        )
    except Exception as e:
        logger.warning(f"读取重要属性状态失败: {e}")
        return []


async def fill_important_attributes_fallback(page: Page, item: dict):
    """带“重要”标签的商品属性必须填写；缺数据时选择“其他”。"""
    if await is_page_closed(page):
        return False

    states = await _get_important_attribute_states(page)
    if not states:
        return True

    skip = {"材质成分", "品牌"}
    for state in states:
        attr_name = state.get("label", "")
        if not attr_name or attr_name in skip:
            continue
        if not state.get("empty"):
            logger.info(f"重要属性已填写，跳过: {attr_name}")
            continue

        value = _important_attr_value(attr_name, item)
        logger.info(f"重要属性未填，准备兜底填写: {attr_name}={value}")
        try:
            await fill_single_attribute(page, attr_name, value)
            await random_pause(page, 500, 1000)
        except Exception as e:
            logger.warning(f"重要属性兜底填写失败: {attr_name}={value}: {e}")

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
        # 策略4：任意含"field"类 + 文本包含
        f'//div[contains(@class,"field") and (.//span[contains(text(),"{attr_name}")] or .//label[contains(text(),"{attr_name}")])]',
        # 策略5：通过 aria-label / placeholder
        f'//input[@placeholder="*{attr_name}*" or @aria-label="{attr_name}"]/ancestor::div[contains(@class,"field")]',
        # 策略6：直接找 label 或 span 包含属性文本，再往上找可交互容器
        f'//label[contains(text(),"{attr_name}")]/ancestor::div[contains(@class,"item") or contains(@class,"field") or contains(@class,"row")]',
        # 策略7：找 dt 或 div.title + 相邻 dd/div.content 结构
        f'//*[self::dt or self::span or self::label][contains(text(),"{attr_name}")]/following-sibling::*//input',
        # 策略8：找"属性名"附近的任意 input（flex/grid 布局常见）
        f'//span[contains(text(),"{attr_name}")]/parent::*/following-sibling::*//input',
        # 策略9：千牛新版 — title 属性标签 + 后面紧跟的 next-select 下拉触发器
        f'//*[@title="{attr_name}"]/following::span[contains(@class,"next-select-trigger")][1]',
    ]
    for idx, xpath in enumerate(strategies, 1):
        try:
            loc = page.locator(f"xpath={xpath}").first
            if await loc.is_visible(timeout=1200):
                logger.info(f"属性 {attr_name} 容器定位成功（策略{idx}）")
                return loc
        except Exception:
            continue

    # 全失败 → dump 页面关键区域到日志帮助调试
    try:
        snippet = await page.evaluate("""() => {
            const els = document.querySelectorAll('[class*="field"],[class*="attr"],[class*="prop"]');
            return Array.from(els).slice(0,8).map(e => ({
                tag: e.tagName,
                id: e.id,
                cls: e.className?.slice(0,60),
                text: (e.textContent||'').trim().slice(0,40),
            }));
        }""")
        logger.info(f"页面 field 元素预览: {json.dumps(snippet, ensure_ascii=False)}")
    except Exception:
        pass

    return None


async def _wait_attributes_ready(page: Page, timeout: int = 30):
    """等待页面属性区域加载完成（图片识别类目后渲染）。"""
    logger.info("等待属性字段加载（图片识别类目中）...")
    try:
        await page.locator(
            'xpath=//div[contains(@id,"sell-field-p-") or '
            'contains(@class,"sell-field") or '
            'contains(@class,"field")]'
            '//input'
        ).first.wait_for(state="visible", timeout=timeout * 1000)
        logger.info("属性字段已就绪")
        return True
    except Exception:
        logger.warning("属性字段加载超时，继续执行")
    return True


def _attribute_option_candidates(attr_name: str, attr_value: str) -> list[str]:
    value = str(attr_value or "").strip()
    candidates = [value] if value else []

    if attr_name == "适用季节":
        if "夏" in value:
            candidates.extend(["夏季", "夏", "夏天", "春夏", "四季", "四季通用", "不限", "其他"])
        elif "冬" in value:
            candidates.extend(["冬季", "冬", "秋冬", "四季", "四季通用", "不限", "其他"])
        elif "春" in value:
            candidates.extend(["春季", "春", "春夏", "四季", "四季通用", "不限", "其他"])
        elif "秋" in value:
            candidates.extend(["秋季", "秋", "秋冬", "四季", "四季通用", "不限", "其他"])
        else:
            candidates.extend(["四季", "四季通用", "不限", "其他"])
    elif attr_name == "适用性别":
        if "女" in value:
            candidates.extend(["女", "女童", "通用", "男女通用", "其他"])
        elif "男" in value:
            candidates.extend(["男", "男童", "通用", "男女通用", "其他"])
        else:
            candidates.extend(["通用", "男女通用", "其他"])
    else:
        candidates.extend(["其他", "通用", "无"])

    result = []
    for item in candidates:
        item = str(item or "").strip()
        if item and item not in result:
            result.append(item)
    return result


async def _clear_attribute_search(page: Page, search_input) -> None:
    try:
        if await search_input.is_visible(timeout=500):
            await search_input.click()
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.wait_for_timeout(800)
    except Exception:
        pass


async def _choose_visible_attribute_option(page: Page, candidates: list[str], desc: str) -> bool:
    try:
        picked = await page.evaluate(
            """(candidates) => {
                const normalize = (s) => String(s || '').replace(/\\s+/g, '').trim();
                const isVisible = (el) => {
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0
                        && !/disabled/.test(String(el.className || ''));
                };
                const items = Array.from(document.querySelectorAll(
                    'div[class*="sell-o-select-options"] div[class*="options-item"]'
                )).filter(isVisible);
                const data = items.map((el) => ({
                    el,
                    text: normalize(el.innerText || el.textContent || ''),
                    title: normalize(el.getAttribute('title') || ''),
                })).filter((item) => item.text || item.title);
                const keys = candidates.map(normalize).filter(Boolean);

                for (const key of keys) {
                    const exact = data.find((item) => item.title === key || item.text === key);
                    if (exact) {
                        exact.el.click();
                        return exact.title || exact.text;
                    }
                }
                for (const key of keys) {
                    const fuzzy = data.find((item) => item.title.includes(key) || item.text.includes(key));
                    if (fuzzy) {
                        fuzzy.el.click();
                        return fuzzy.title || fuzzy.text;
                    }
                }
                return '';
            }""",
            candidates,
        )
        picked = str(picked or "").strip()
        if picked:
            logger.info(f"{desc}: 兜底选择属性选项 {picked}")
            await random_pause(page, 500, 1000)
            return True
    except Exception as e:
        logger.warning(f"{desc}: 可见属性选项兜底失败: {e}")
    return False


async def fill_single_attribute(page: Page, attr_name: str, attr_value: str):
    """填写单个属性字段 — 千牛新版 next-select 触发 + sell-o-select-options 下拉"""
    if await is_page_closed(page):
        return False

    trigger_xpath = f'//*[@title="{attr_name}"]/following::span[contains(@class,"next-select-trigger")][1]'
    opts_container = '//div[contains(@class,"sell-o-select-options")]'
    search_xpath = f'{opts_container}//div[contains(@class,"options-search")]//input'
    candidates = _attribute_option_candidates(attr_name, attr_value)

    try:
        # ── 1) 点触发器打开下拉 ──
        trigger = page.locator(f"xpath={trigger_xpath}").first
        if not await trigger.is_visible(timeout=5000):
            logger.info(f"未找到属性触发元素: {attr_name}，跳过")
            return True
        await trigger.click()
        logger.info(f"已点击属性 {attr_name} 下拉触发器")
        await random_pause(page, 800, 1500)

        # ── 2) 尝试精确匹配 option title ──
        exact_opt = page.locator(
            f'xpath={opts_container}//div[contains(@class,"options-item") and @title="{attr_value}"]'
        ).first
        if await exact_opt.is_visible(timeout=2000):
            await random_pause(page, 200, 500)
            await exact_opt.click()
            logger.info(f"已选择属性值: {attr_value} (精确匹配 title)")
            await random_pause(page, 500, 1000)
            return True

        # ── 2b) 模糊匹配 option title 包含 attr_value ──
        fuzzy_opt = page.locator(
            f'xpath={opts_container}//div[contains(@class,"options-item") and contains(@title,"{attr_value}")]'
        ).first
        if await fuzzy_opt.is_visible(timeout=2000):
            await random_pause(page, 200, 500)
            await fuzzy_opt.click()
            logger.info(f"已选择属性值: {attr_value} (模糊匹配 title)")
            await random_pause(page, 500, 1000)
            return True

        # ── 3) 没匹配 → 在搜索框输入 ──
        search_input = page.locator(f"xpath={search_xpath}").first
        if await search_input.is_visible(timeout=2000):
            await search_input.click()
            await random_pause(page, 200, 500)
            await human_type(page, attr_value)
            logger.info(f"已在搜索框输入: {attr_value}")
            await random_pause(page, 1500, 2500)

            # 再次尝试精确 title 匹配
            exact2 = page.locator(
                f'xpath={opts_container}//div[contains(@class,"options-item") and @title="{attr_value}"]'
            ).first
            if await exact2.is_visible(timeout=1000):
                await random_pause(page, 200, 500)
                await exact2.click()
                logger.info(f"搜索后精确匹配: {attr_value}")
                return True

            # ── 3b) 模糊匹配 title 包含 attr_value ──
            fuzzy_opt = page.locator(
                f'xpath={opts_container}//div[contains(@class,"options-item") and contains(@title,"{attr_value}")]'
            ).first
            if await fuzzy_opt.is_visible(timeout=1000):
                await random_pause(page, 200, 500)
                await fuzzy_opt.click()
                logger.info(f"搜索后模糊匹配: {attr_value}")
                return True

            # ── 4) 检测是否"无选项" → 搜索"其他" ──
            empty_div = page.locator(
                f'xpath={opts_container}//div[@class="empty-content" and text()="无选项"]'
            ).first
            if await empty_div.is_visible(timeout=1000):
                logger.info("无匹配选项，搜索'其他'")
                await search_input.click()
                await random_pause(page, 100, 300)
                await page.keyboard.press("Control+a")  # 全选
                await human_type(page, "其他")
                await random_pause(page, 1000, 2000)
                other_opt = page.locator(
                    f'xpath={opts_container}//div[contains(@class,"options-item")]'
                ).first
                if await other_opt.is_visible(timeout=2000):
                    await other_opt.click()
                    logger.info("已选择'其他'选项")
                    return True

            await _clear_attribute_search(page, search_input)
            if await _choose_visible_attribute_option(page, candidates, f"属性 {attr_name}={attr_value}"):
                return True

            logger.warning(f"搜索后仍未找到任何选项: {attr_value}")
        else:
            if await _choose_visible_attribute_option(page, candidates, f"属性 {attr_name}={attr_value}"):
                return True
            logger.warning(f"属性 {attr_name} 未出现下拉框")

        await random_pause(page, 500, 1000)
        return True

    except Exception as e:
        logger.warning(f"填写属性 {attr_name}={attr_value} 失败: {e}")
        return False


async def fill_material_qianniu(page: Page, material_str: str):
    """填写千牛材质成分 — 与通用属性流程一致，额外填含量百分比"""
    if await is_page_closed(page):
        return False

    materials = []
    for part in material_str.split():
        part = part.strip()
        if not part:
            continue
        part = part.replace("（", "(").replace("）", ")")
        match = re.match(r'^(.+?)[(]?\s*(\d+)\s*%?\s*[)]?$', part)
        if match:
            name = match.group(1).strip()
            name = re.sub(r"[\s(（]+$", "", name).strip()
            materials.append({"name": name, "percent": int(match.group(2))})
        else:
            materials.append({"name": part, "percent": 0})

    if not materials:
        return False

    logger.info(f"准备填写 {len(materials)} 个材质: {materials}")

    # 记录开始时已有的 material-item 数量（可能上次测试留了一行带 em 的）
    try:
        existing_count = await page.locator(".material-item").count()
    except Exception:
        existing_count = 0
    logger.info(f"当前已有 {existing_count} 个 material-item")

    for i, mat in enumerate(materials):
        # ── 1) 点"添加材质成分"按钮 → 等新行出现 ──
        add_btn = page.locator(
            "xpath=//button[contains(@class,'add-new') and contains(.,'添加材质')]"
        ).first
        if await add_btn.is_visible(timeout=5000):
            await add_btn.scroll_into_view_if_needed()
            await random_pause(page, 200, 400)
            await add_btn.click()
            logger.info(f"已点击添加材质按钮 (第{i+1}个)")
        else:
            logger.warning("未找到添加材质按钮")
            continue

        # 等 material-item 数量 +1
        target_count = existing_count + i + 1
        try:
            await page.wait_for_function(
                f"document.querySelectorAll('.material-item').length >= {target_count}",
                timeout=15000,
            )
            logger.info(f"第{i+1}个材质行已出现（总 {target_count} 行）")
        except Exception:
            logger.warning(f"等材质行数量到 {target_count} 超时，当前 "
                          f"{await page.locator('.material-item').count()} 行")
            continue

        # ── 2) 操作新增的那行（.material-item 的最后一个） ──
        row = page.locator(".material-item").last
        # 点下拉触发器（span.next-select-trigger-search）
        trigger = row.locator("span.next-select-trigger-search").first
        if not await trigger.is_visible(timeout=5000):
            trigger = row.locator("input[placeholder='请选择材质']").first
            if not await trigger.is_visible(timeout=3000):
                logger.warning(f"未找到第{i+1}个材质下拉触发器")
                continue
        await trigger.click()
        logger.info(f"已点击第{i+1}个材质下拉")
        await random_pause(page, 800, 1500)

        # ── 3) 搜索 + 选择材质选项 ──
        opts_container = '//div[contains(@class,"sell-o-select-options")]'
        search_xpath = f'{opts_container}//div[contains(@class,"options-search")]//input'

        # 精确匹配：title 或 text 等于材质名（不用 contains，避免"棉"匹配到"彩棉"）
        exact = page.locator(
            f'xpath={opts_container}//div[contains(@class,"options-item") and '
            f'(@title="{mat["name"]}" or normalize-space(text())="{mat["name"]}")]'
        ).first
        if await exact.is_visible(timeout=2000):
            await exact.click()
            logger.info(f"已选择材质: {mat['name']}")
        else:
            search_input = page.locator(f"xpath={search_xpath}").first
            if await search_input.is_visible(timeout=2000):
                await search_input.click()
                await human_type(page, mat["name"])
                await random_pause(page, 1500, 2500)
                exact2 = page.locator(
                    f'xpath={opts_container}//div[contains(@class,"options-item") and '
                    f'(@title="{mat["name"]}" or normalize-space(text())="{mat["name"]}")]'
                ).first
                if await exact2.is_visible(timeout=1000):
                    await exact2.click()
                    logger.info(f"搜索后精确匹配材质: {mat['name']}")
                else:
                    # 兜底：模糊匹配，但选了之后还要验证
                    fuzzy = page.locator(
                        f'xpath={opts_container}//div[contains(@class,"options-item") and '
                        f'contains(@title,"{mat["name"]}")]'
                    ).first
                    if await fuzzy.is_visible(timeout=1000):
                        await fuzzy.click()
                        logger.info(f"模糊匹配材质: {mat['name']}")
                    else:
                        logger.warning(f"未找到材质选项: {mat['name']}")
            else:
                logger.warning("材质下拉框未出现搜索输入")
        await random_pause(page, 1000, 2000)

        # ── 4) 填写含量百分比（选完材质后动态渲染） ──
        if mat["percent"] > 0:
            pct = row.locator("input[placeholder='输入含量']").first
            try:
                await pct.wait_for(state="visible", timeout=10000)
                await pct.click()
                await random_pause(page, 200, 500)
                await page.keyboard.press("Control+a")
                await human_type(page, str(mat["percent"]))
                logger.info(f"已填写含量: {mat['percent']}%")
                await random_pause(page, 300, 500)
            except Exception:
                logger.warning(f"第{i+1}个百分比输入框未出现 ({mat['name']})")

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


async def read_current_qianniu_title(page: Page) -> str:
    """Return the actual title currently present in the Qianniu publish form."""
    if await is_page_closed(page):
        return ""

    try:
        title = await page.evaluate(
            """() => {
                const clean = (value) => String(value || '').replace(/\\s+/g, ' ').trim();
                const root = document.querySelector('#sell-field-title') || document;
                const controls = Array.from(root.querySelectorAll('input, textarea'));
                for (const control of controls) {
                    const value = clean(control.value || control.getAttribute('value') || '');
                    if (value) return value;
                }
                const editable = root.querySelector('[contenteditable="true"]');
                if (editable) {
                    const value = clean(editable.innerText || editable.textContent || '');
                    if (value) return value;
                }
                const titleLike = root.querySelector('[title], [class*=input], [class*=Input]');
                if (titleLike) {
                    const value = clean(titleLike.getAttribute('title') || titleLike.innerText || titleLike.textContent || '');
                    if (value) return value;
                }
                return '';
            }"""
        )
        return (title or "").strip()
    except Exception as e:
        logger.warning(f"读取千牛实际发布标题失败: {e}")
        return ""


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

        # 2) 等待"立即使用"按钮出现并点击
        adopt_btn = page.locator(
            f'xpath=//div[@id="{field_id}"]//span[@class="adopt-btn" and text()="立即使用"]'
        ).first
        await adopt_btn.wait_for(state="visible", timeout=15000)
        await random_pause(page, 500, 1000)
        await adopt_btn.click()
        logger.info(f"{desc}: 已点击'立即使用'")
        await wait_for_qianniu_idle(page, timeout=8000)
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
                await wait_for_color_input_count(page, i + 1)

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
    await upload_color_images(page, color_image_paths)

    return True


async def upload_color_images(page: Page, color_image_paths: list[str]):
    """逐个颜色槽上传并绑定 SKU 图片。"""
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

    async def color_slot(index: int):
        slots = page.locator(
            "xpath=//span[text()='颜色分类']/following::div[contains(@class,'sell-color-option-image') or contains(@class,'color-option-image')]"
        )
        count = await slots.count()
        if count > index:
            return slots.nth(index)
        return page.locator(
            f"xpath=(//span[text()='颜色分类']/following::div[contains(@class,'sell-color-option-image-empty')])[{index + 1}]"
        )

    async def color_image_count() -> int:
        try:
            return int(await page.evaluate(
                """() => {
                    const colorLabel = [...document.querySelectorAll('span')]
                        .find(el => (el.innerText || '').trim() === '颜色分类');
                    const root = colorLabel?.closest('[class*="struct"], [id^="sell-field"], .com-struct')
                        || colorLabel?.parentElement
                        || document.body;
                    return [...root.querySelectorAll('img')]
                        .filter(img => (img.currentSrc || img.src || '').trim()).length;
                }"""
            ))
        except Exception:
            return 0

    async def click_frame_confirm(frame, idx: int) -> bool:
        selectors = [
            "xpath=//button[span[text()='确定']]",
            "xpath=//button[contains(@class,'footerBtn') and span[text()='完成']]",
            "xpath=//button[span[text()='完成']]",
        ]
        for selector in selectors:
            btn = frame.locator(selector).first
            try:
                if await btn.count() > 0 and await btn.is_visible(timeout=3000):
                    await btn.click()
                    logger.info(f"SKU图片[{idx}]: iframe确认")
                    await page.wait_for_timeout(700)
                    return True
            except Exception:
                continue
        return False

    async def click_page_confirm(idx: int) -> bool:
        btn = page.locator("xpath=//button[span[text()='确定']]").first
        try:
            if await btn.count() > 0 and await btn.is_visible(timeout=5000):
                await btn.click()
                logger.info(f"SKU图片[{idx}]: 主页确定")
                await wait_for_qianniu_idle(page, timeout=5000)
                return True
        except Exception as e:
                logger.warning(f"SKU图片[{idx}]: 主页确定失败: {e}")
        return False

    async def click_upload_result_done(frame, idx: int) -> bool:
        selectors = [
            'xpath=//button[span[normalize-space()="完成"]]',
            'xpath=//button[contains(.,"完成")]',
        ]
        for selector in selectors:
            btn = frame.locator(selector).first
            try:
                if await btn.count() > 0 and await btn.is_visible(timeout=5000):
                    await btn.click(force=True)
                    logger.info(f"SKU图片[{idx}]: 上传结果完成")
                    await page.wait_for_timeout(1000)
                    return True
            except Exception:
                continue
        return False

    async def select_batch_sku_item(index: int) -> bool:
        try:
            item = page.locator(".batch-fill-sku-image-dialog .sku-item").nth(index)
            await item.wait_for(state="visible", timeout=5000)
            await item.click(force=True)
            await page.wait_for_timeout(300)
            return True
        except Exception as e:
            logger.warning(f"SKU图片[{index+1}]: 选择右侧颜色项失败: {e}")
            return False

    async def click_batch_uploaded_image(frame, idx: int) -> bool:
        try:
            clicked = await frame.evaluate(
                """() => {
                    const visible = (el) => {
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && rect.width >= 40
                            && rect.height >= 40;
                    };
                    const imageEls = Array.from(document.querySelectorAll('img'))
                        .filter((el) => visible(el))
                        .filter((el) => {
                            const src = el.currentSrc || el.src || '';
                            return src
                                && !/\\.svg(?:$|\\?)/i.test(src)
                                && /alicdn\\.com|taobao/i.test(src);
                        });
                    const bgEls = Array.from(document.querySelectorAll('*'))
                        .filter((el) => visible(el))
                        .filter((el) => {
                            const bg = window.getComputedStyle(el).backgroundImage || '';
                            return bg.includes('url(')
                                && !/\\.svg(?:$|\\?)/i.test(bg)
                                && /alicdn\\.com|taobao/i.test(bg);
                        });
                    const candidates = [...imageEls, ...bgEls];
                    const target = candidates[0];
                    if (!target) return '';
                    const clickable = target.closest('[class*="image"], [class*="pic"], [class*="item"], [role="button"]') || target;
                    clickable.scrollIntoView({block: 'center', inline: 'center'});
                    clickable.click();
                    return clickable.className || target.src || 'clicked';
                }"""
            )
            if clicked:
                logger.info(f"SKU图片[{idx}]: 已点击左侧已上传图片")
                await page.wait_for_timeout(700)
                return True
        except Exception as e:
            logger.warning(f"SKU图片[{idx}]: 点击左侧已上传图片失败: {e}")
        return False

    async def frame_picture_count(frame) -> int:
        try:
            return int(await frame.evaluate(
                """() => [...document.querySelectorAll('.PicList_PicturesShow_main-show__QVvZn img, img')]
                    .filter(img => (img.currentSrc || img.src || '').trim()).length"""
            ))
        except Exception:
            return 0

    for i, image in enumerate(all_images):
        if await is_page_closed(page):
            return False

        before_count = await color_image_count()
        slot = await color_slot(i)
        await slot.wait_for(state="visible", timeout=8000)
        await slot.scroll_into_view_if_needed()
        await slot.click(force=True)
        await page.wait_for_timeout(300)
        await slot.click(force=True)

        uf = await wait_for_sucai_frame(page, timeout=12000)
        if not uf:
            logger.warning(f"SKU图片[{i+1}]: 未打开素材选择弹窗")
            continue

        upload_btn = uf.locator("xpath=//button[span[text()='本地上传']]").first
        before_frame_count = await frame_picture_count(uf)
        try:
            await upload_btn.wait_for(state="visible", timeout=10000)
            async with page.expect_file_chooser(timeout=10000) as fc_info:
                await upload_btn.click()
            file_chooser = await fc_info.value
            await file_chooser.set_files([image])
            logger.info(f"SKU图片[{i+1}]: 已上传 {os.path.basename(image)}")
            if not await wait_for_frame_picture_count(uf, before_frame_count + 1):
                logger.warning(f"SKU图片[{i+1}]: 上传后素材图片数量未增加，跳过选择")
                continue
        except Exception as e:
            logger.warning(f"SKU图片[{i+1}]: 本地上传失败: {e}")
            continue

        await click_upload_result_done(uf, i + 1)
        await select_batch_sku_item(i)
        if not await click_batch_uploaded_image(uf, i + 1):
            logger.warning(f"SKU图片[{i+1}]: 未能选择左侧上传图片")
            continue

        await click_page_confirm(i + 1)

        try:
            await page.wait_for_function(
                """(before) => {
                    const colorLabel = [...document.querySelectorAll('span')]
                        .find(el => (el.innerText || '').trim() === '颜色分类');
                    const root = colorLabel?.closest('[class*="struct"], [id^="sell-field"], .com-struct')
                        || colorLabel?.parentElement
                        || document.body;
                    const imgs = [...root.querySelectorAll('img')]
                        .filter(img => (img.currentSrc || img.src || '').trim());
                    return imgs.length > before;
                }""",
                arg=before_count,
                timeout=10000,
            )
            logger.info(f"SKU图片[{i+1}]: 已绑定到颜色图片位")
        except Exception:
            after_count = await color_image_count()
            logger.warning(f"SKU图片[{i+1}]: 未确认绑定成功，颜色区图片数 {before_count} -> {after_count}")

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
        await wait_for_sku_table_rows(page, len(sizes))

        return True
    except Exception as e:
        logger.error(f"选择尺码失败: {e}")
        return False


# ==================== 步骤 8: 尺码映射 ====================
async def select_size_mapping(page: Page):
    """千牛不需要选择尺码模板，已选尺码会直接生成商品尺寸表。"""
    if await is_page_closed(page):
        return False

    try:
        size_mapping_field = page.locator('xpath=//div[@id="sell-field-sizeMapping"]').first
        if await size_mapping_field.count() > 0:
            logger.info("千牛尺码模板无需选择，已跳过商品尺寸表模板下拉")
            return True

        logger.info("未检测到商品尺寸表字段，跳过尺码模板步骤")
        return True
    except Exception as e:
        logger.warning(f"跳过尺码模板步骤时异常，继续后续流程: {e}")
        return True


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
        await wait_for_batch_fill_applied(page)

        return True
    except Exception as e:
        logger.error(f"填写价格库存失败: {e}")
        return False


async def set_delivery_time(page: Page, days: str = DEFAULT_PRESALE_DAYS):
    """设置发货时间：大于48小时发货，付款后 N 天内发货。"""
    if await is_page_closed(page):
        return False

    try:
        await open_delivery_section(page)

        gt48_text = "\u5927\u4e8e48\u5c0f\u65f6\u53d1\u8d27"
        selected_gt48 = await page.evaluate(
            """(text) => {
                const normalize = (s) => String(s || '').replace(/\\s+/g, '').trim();
                const field = document.querySelector('#sell-field-tmDeliveryTime') || document.body;
                const items = Array.from(field.querySelectorAll('label, .radio-item, [role="radio"]'));
                const target = items.find((el) => normalize(el.innerText || el.textContent || '').includes(text));
                if (!target) return false;
                const input = target.querySelector('input[type="radio"]')
                    || target.closest('label')?.querySelector('input[type="radio"]');
                const clickable = input?.closest('label') || target.closest('label') || target;
                clickable.scrollIntoView({block: 'center', inline: 'center'});
                clickable.click();
                if (input && !input.checked) input.click();
                return Boolean(input?.checked)
                    || target.getAttribute('aria-checked') === 'true'
                    || /\\bchecked\\b/.test(String(target.className || ''));
            }""",
            gt48_text,
        )
        if selected_gt48:
            await page.wait_for_timeout(800)
            day_inputs = [
                page.locator('xpath=//div[@id="sell-field-tmDeliveryTime"]//input[contains(@placeholder,"最长30天")]').first,
                page.locator('xpath=//div[@id="sell-field-tmDeliveryTime"]//input[not(@type="radio") and not(@type="checkbox") and not(@readonly)]').last,
            ]
            for days_input in day_inputs:
                try:
                    if await days_input.count() > 0 and await days_input.is_visible(timeout=2000):
                        await days_input.scroll_into_view_if_needed()
                        await human_clear_and_type(page, days_input, str(days))
                        await days_input.evaluate(
                            """(el) => {
                                el.dispatchEvent(new Event('input', {bubbles: true}));
                                el.dispatchEvent(new Event('change', {bubbles: true}));
                                el.blur();
                            }"""
                        )
                        await page.wait_for_timeout(500)
                        value = (await days_input.input_value()).strip()
                        if value == str(days):
                            logger.info(f"已选择发货时间: 大于48小时发货，付款后 {days} 天内发货")
                            return True
                except Exception:
                    continue
            logger.warning("已点击大于48小时发货，但未找到/未写入15天输入框，继续旧选择器兜底")

        radio_item = page.locator(
            'xpath=//span[contains(@class,"radio-item") and .//span[normalize-space()="大于48小时发货"]]'
        ).first
        if await radio_item.count() == 0:
            await page.evaluate(
                """() => {
                    const el = [...document.querySelectorAll('*')]
                        .find(node => (node.innerText || '').trim() === '大于48小时发货');
                    if (el) el.scrollIntoView({block: 'center'});
                }"""
            )
            await random_pause(page, 800, 1500)

        await radio_item.wait_for(state="visible", timeout=10000)
        await radio_item.scroll_into_view_if_needed()
        await random_pause(page, 300, 800)
        try:
            await radio_item.click(timeout=3000)
        except Exception:
            await radio_item.locator('input[type="radio"]').first.click(force=True)
        logger.info("已选择发货时间: 大于48小时发货")
        await random_pause(page, 500, 1000)

        days_input = page.locator(
            'xpath=//span[normalize-space()="付款后"]/following::input[@placeholder="最长30天"][1]'
        ).first
        await days_input.wait_for(state="visible", timeout=10000)
        await days_input.scroll_into_view_if_needed()
        await human_clear_and_type(page, days_input, str(days))
        logger.info(f"已填写发货时效: 付款后 {days} 天内发货")
        await random_pause(page, 500, 1000)

        return True
    except Exception as e:
        logger.warning(f"设置发货时间失败，继续后续流程: {e}")
        return False


async def open_delivery_section(page: Page):
    """打开/滚动到物流服务模块。"""
    if await is_page_closed(page):
        return False

    try:
        card = page.locator("#deliver-card").first
        if await card.count() > 0:
            await card.scroll_into_view_if_needed(timeout=3000)
            await random_pause(page, 300, 800)
            return True

        logistics_entry = page.locator(
            'xpath=//*[normalize-space()="物流服务" or @title="物流服务"]'
        ).first
        if await logistics_entry.count() > 0:
            await logistics_entry.scroll_into_view_if_needed(timeout=3000)
            await logistics_entry.click(timeout=3000)
            await random_pause(page, 800, 1500)
            return True
    except Exception as e:
        logger.warning(f"打开物流服务模块失败: {e}")
    return False


async def try_use_delivery_template(page: Page, template_name: str = QIANNIU_DELIVERY_TEMPLATE_NAME):
    """有物流服务模板时优先使用。"""
    if await is_page_closed(page):
        return False

    try:
        await open_delivery_section(page)
        trigger = page.locator(
            'xpath=//div[@id="template-deliver"]//span[contains(@class,"next-select-trigger")]'
        ).first
        if await trigger.count() == 0:
            logger.info("未检测到物流服务模板下拉")
            return False

        current_text = (await page.locator("#template-deliver").first.inner_text()).strip()
        if template_name in current_text:
            logger.info(f"已选中物流服务模板: {template_name}")
            return True

        await trigger.click(force=True)
        await random_pause(page, 800, 1500)

        overlay = page.locator(
            'xpath=//div[contains(@class,"next-overlay-wrapper") and contains(@class,"opened")]'
            '//ul[contains(@class,"sell-component-block-template-overlay-content")]'
        ).last
        if await overlay.count() == 0:
            logger.info("物流服务模板下拉未出现")
            return False

        preferred = overlay.locator(
            f'xpath=.//*[normalize-space()="{template_name}" and not(ancestor::button[@disabled])]'
        ).first
        if await preferred.count() > 0 and await preferred.is_visible(timeout=1000):
            await preferred.click()
            logger.info(f"已使用物流服务模板: {template_name}")
            await random_pause(page, 1000, 2000)
            return True

        candidates = overlay.locator(
            'xpath=.//button[not(@disabled)]//*[normalize-space() '
            'and normalize-space()!="存为新模板" '
            'and normalize-space()!="保存新模板" '
            'and normalize-space()!="更新"]'
        )
        count = await candidates.count()
        if count > 0:
            text = (await candidates.first.inner_text()).strip()
            await candidates.first.click()
            logger.info(f"已使用现有物流服务模板: {text}")
            await random_pause(page, 1000, 2000)
            return True

        await page.keyboard.press("Escape")
        logger.info("未找到可用物流服务模板，改为手动填写")
        return False
    except Exception as e:
        logger.warning(f"使用物流服务模板失败: {e}")
        return False


async def ensure_sf_shipping_service(page: Page) -> bool:
    """Ensure the SF free-shipping checkbox inside tbExtractWay is selected."""
    try:
        result = await page.evaluate(
            """() => {
                const field = document.querySelector('#sell-field-tbExtractWay');
                if (!field) return {found: false, checked: false, disabled: false};

                const normalize = (s) => String(s || '').replace(/\\s+/g, '').trim();
                const candidates = Array.from(field.querySelectorAll('input[type="checkbox"]'))
                    .filter((input) => {
                        const label = input.closest('label');
                        const text = normalize(label?.innerText || label?.textContent || '');
                        return input.value === '1'
                            || /\\u987a\\u4e30|\\u5feb\\u9012\\u5305\\u90ae/.test(text)
                            || label?.querySelector('[class*="sfDescription"]');
                    });
                const input = candidates.find((node) => !node.disabled) || candidates[0];
                if (!input) return {found: false, checked: false, disabled: false};

                const label = input.closest('label');
                const isChecked = () => input.checked === true
                    || input.getAttribute('aria-checked') === 'true'
                    || /\\bchecked\\b/.test(String(label?.className || ''));
                if (!isChecked() && !input.disabled) {
                    (label || input).scrollIntoView({block: 'center', inline: 'center'});
                    (label || input).click();
                    if (!input.checked) input.click();
                }
                return {found: true, checked: isChecked(), disabled: input.disabled === true};
            }"""
        )
        if not result.get("found"):
            logger.info("未检测到顺丰包邮服务复选框")
            return True
        if result.get("disabled"):
            logger.info("顺丰包邮服务复选框不可选，跳过")
            return True
        if result.get("checked"):
            logger.info("已确认顺丰包邮服务")
            await random_pause(page, 300, 800)
            return True
        logger.warning("顺丰包邮服务未能选中")
    except Exception as e:
        logger.warning(f"设置顺丰包邮服务失败: {e}")
    return False


async def read_delivery_errors(page: Page) -> list[str]:
    try:
        return await page.evaluate(
            """() => {
                const card = document.querySelector('#deliver-card') || document.body;
                const visible = (el) => {
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                return Array.from(card.querySelectorAll('.error, [class*="error"], .sell-o-message'))
                    .filter(visible)
                    .map((el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim())
                    .filter(Boolean);
            }"""
        )
    except Exception:
        return []


async def ensure_delivery_base_fields(page: Page):
    """按固定物流服务配置填写页面字段。"""
    if await is_page_closed(page):
        return False

    await open_delivery_section(page)
    delivery_time_ok = await set_delivery_time(page, DEFAULT_PRESALE_DAYS)
    try:
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(300)
    except Exception:
        pass

    try:
        mainland = page.locator(
            'xpath=//div[@id="sell-field-shippingArea"]//span[normalize-space()="大陆及港澳台"]'
        ).first
        if await mainland.count() > 0 and await mainland.is_visible(timeout=2000):
            await click_qianniu_option(page, mainland, "选择发货区域")
            logger.info("已选择发货区域: 大陆及港澳台")
            await random_pause(page, 300, 800)
    except Exception as e:
        logger.warning(f"选择发货区域失败: {e}")

    try:
        single = page.locator(
            'xpath=//div[@id="sell-field-shippingArea"]//span[normalize-space()="单一发货地"]'
        ).first
        if await single.count() > 0 and await single.is_visible(timeout=2000):
            await click_qianniu_option(page, single, "选择单一发货地")
            logger.info("已选择单一发货地")
            await random_pause(page, 300, 800)
    except Exception as e:
        logger.warning(f"选择单一发货地失败: {e}")

    try:
        logistics = page.locator(
            'xpath=//div[@id="sell-field-tbExtractWay"]//span[normalize-space()="使用物流配送"]'
        ).first
        if await logistics.count() > 0 and await logistics.is_visible(timeout=2000):
            wrapper = logistics.locator('xpath=ancestor::label[contains(@class,"next-checkbox-wrapper")][1]').first
            checked = await wrapper.evaluate("(el) => el.className.includes('checked')")
            if not checked:
                await click_qianniu_option(page, logistics, "选择物流配送")
            logger.info("已确认提取方式: 使用物流配送")
            await random_pause(page, 300, 800)
    except Exception as e:
        logger.warning(f"选择提取方式失败: {e}")

    try:
        freight = page.locator(
            'xpath=//div[@id="sell-field-tbExtractWay"]//*[contains(@class,"templateRight")]'
            '//span[contains(@class,"next-select-trigger")]'
        ).first
        if await freight.count() > 0:
            current_text = (await freight.inner_text()).strip()
            if "淘宝童匠运费模板" not in current_text:
                await freight.click()
                await random_pause(page, 800, 1500)
                option = page.locator(
                    'xpath=//li[@role="option" and @title="淘宝童匠运费模板"]'
                ).first
                if await option.count() == 0 or not await option.is_visible(timeout=1000):
                    option = page.locator('xpath=//li[@role="option" and not(contains(@class,"disabled"))]').first
                await option.click()
            logger.info("已确认运费模板: 淘宝童匠运费模板")
            await random_pause(page, 500, 1000)
    except Exception as e:
        logger.warning(f"选择运费模板失败: {e}")

    try:
        sf = page.locator(
            'xpath=//span[contains(normalize-space(),"顺丰包邮")]/ancestor::label[contains(@class,"next-checkbox-wrapper")][1]'
        ).first
        if await sf.count() > 0 and await sf.is_visible(timeout=2000):
            checked = await sf.evaluate("(el) => el.className.includes('checked')")
            if not checked:
                await click_qianniu_option(page, sf, "选择顺丰包邮服务")
            logger.info("已确认顺丰包邮服务")
            await random_pause(page, 300, 800)
    except Exception as e:
        logger.warning(f"设置顺丰包邮失败: {e}")

    sf_ok = await ensure_sf_shipping_service(page)

    try:
        weight = page.locator('xpath=//div[@id="sell-field-deliverWeight"]//input').first
        await weight.wait_for(state="visible", timeout=10000)
        await weight.scroll_into_view_if_needed()
        value = (await weight.input_value()).strip()
        if not value:
            await human_clear_and_type(page, weight, QIANNIU_DEFAULT_DELIVERY_WEIGHT)
        logger.info(f"已填写物流重量: {QIANNIU_DEFAULT_DELIVERY_WEIGHT} kg")
        await random_pause(page, 500, 1000)
    except Exception as e:
        logger.warning(f"填写物流重量失败: {e}")

    errors = await read_delivery_errors(page)
    if errors:
        logger.warning(f"物流服务仍有页面错误: {errors}")
        return False
    if not delivery_time_ok:
        logger.warning("物流服务发货时间未确认写入")
        return False
    if not sf_ok:
        logger.warning("物流服务顺丰包邮必选项未确认")
        return False
    return True


async def apply_delivery_template_or_fill(page: Page):
    """优先使用物流服务模板；没有模板则只填写固定物流服务。"""
    await try_use_delivery_template(page, QIANNIU_DELIVERY_TEMPLATE_NAME)

    ok = await ensure_delivery_base_fields(page)
    if not ok:
        return False
    return True


async def read_qianniu_submit_errors(page: Page) -> list[str]:
    """读取提交后页面上可见的必填/校验错误。"""
    try:
        return await page.evaluate(
            """() => {
                const patterns = /(必填|请填写|请选择|不能为空|未填写|缺少|required|校验|错误|失败|不完整|未通过)/i;
                const visible = (el) => {
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && Number(style.opacity) !== 0
                        && rect.width > 0
                        && rect.height > 0;
                };
                const selectors = [
                    '.error',
                    '[class*="error"]',
                    '.sell-o-message',
                    '.next-form-item-help',
                    '.next-feedback',
                    '[role="alert"]',
                    '[aria-live]'
                ];
                const seen = new Set();
                const messages = [];
                for (const el of document.querySelectorAll(selectors.join(','))) {
                    if (!visible(el)) continue;
                    const text = String(el.innerText || el.textContent || '')
                        .replace(/\\s+/g, ' ')
                        .trim();
                    if (!text || !patterns.test(text) || seen.has(text)) continue;
                    seen.add(text);
                    messages.push(text);
                    if (messages.length >= 8) break;
                }
                return messages;
            }"""
        )
    except Exception:
        return []


async def wait_for_qianniu_submit_result(page: Page, timeout: int = 30000) -> bool:
    """提交后等待成功、审核中或离开发品页等结果信号。"""
    try:
        await page.wait_for_function(
            """() => {
                const text = document.body?.innerText || '';
                const url = location.href;
                const successTexts = [
                    '提交成功',
                    '发布成功',
                    '发布宝贝成功',
                    '商品发布成功',
                    '已提交',
                    '审核中'
                ];
                if (successTexts.some((item) => text.includes(item))) return true;

                const stillUploadUrl = url.includes('item.upload.taobao.com/sell/ai/category')
                    || url.toLowerCase().includes('publish');
                const stillForm = document.querySelector('#sell-field-title')
                    || text.includes('颜色分类')
                    || text.includes('物流服务');
                return !stillUploadUrl && !stillForm;
            }""",
            timeout=timeout,
        )
        return True
    except Exception as e:
        logger.warning(f"等待千牛提交结果超时: {e}")
        return False


async def click_qianniu_submit_and_wait(page: Page) -> bool:
    """点击千牛最终提交/上架按钮，并确认提交动作真实触发。"""
    async def click_confirm_if_visible() -> bool:
        confirm_selectors = [
            'button:has-text("确认提交")',
            'button:has-text("继续提交")',
            'button:has-text("确定")',
            'button:has-text("确认")',
            'xpath=//button[span[normalize-space()="确认提交" or normalize-space()="继续提交" or normalize-space()="确定" or normalize-space()="确认"]]',
        ]
        for selector in confirm_selectors:
            try:
                btn = page.locator(selector).last
                if await btn.count() > 0 and await btn.is_visible(timeout=1000):
                    await btn.click(timeout=3000)
                    logger.info(f"已点击千牛提交确认弹窗: {selector}")
                    await page.wait_for_timeout(1000)
                    return True
            except Exception:
                continue
        return False

    submit_selectors = [
        'button:has-text("发布商品")',
        'button:has-text("提交商品")',
        'button:has-text("提交并上架")',
        'button:has-text("立即上架")',
        'button:has-text("上架商品")',
        'button:has-text("发布宝贝")',
        'button:has-text("提交宝贝")',
        'button:has-text("保存并发布")',
        'button:has-text("确认发布")',
    ]

    try:
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(800)

        submit_btn = None
        for selector in submit_selectors:
            try:
                btn = page.locator(selector).last
                if await btn.count() > 0 and await btn.is_visible(timeout=1500):
                    submit_btn = btn
                    logger.info(f"找到千牛提交按钮: {selector}")
                    break
            except Exception:
                continue

        if submit_btn:
            button_state = await submit_btn.evaluate(
                """(btn) => {
                    const rect = btn.getBoundingClientRect();
                    const style = window.getComputedStyle(btn);
                    return {
                        text: (btn.innerText || btn.textContent || '').replace(/\\s+/g, ' ').trim(),
                        disabled: Boolean(btn.disabled),
                        ariaDisabled: btn.getAttribute('aria-disabled'),
                        className: btn.className || '',
                        visible: style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && Number(style.opacity) !== 0
                            && rect.width > 0
                            && rect.height > 0,
                    };
                }"""
            )
            logger.info(f"千牛提交按钮状态: {button_state}")
            if (
                button_state.get("disabled")
                or str(button_state.get("ariaDisabled") or "").lower() == "true"
                or "disabled" in str(button_state.get("className") or "").lower()
            ):
                logger.warning("千牛提交按钮当前不可点击，停止提交")
                return False

        click_methods = []
        if submit_btn:
            try:
                await submit_btn.scroll_into_view_if_needed(timeout=3000)
            except Exception:
                pass
            try:
                await submit_btn.click(timeout=5000)
                click_methods.append("playwright")
                logger.info("已点击千牛提交按钮")
                await click_confirm_if_visible()
            except Exception as e:
                logger.warning(f"普通点击千牛提交按钮失败，尝试 JS 点击: {e}")

        if not await wait_for_qianniu_submit_result(page, timeout=8000):
            try:
                clicked = await page.evaluate(
                    """() => {
                        const patterns = [
                            /^发布商品$/,
                            /^提交商品$/,
                            /^提交并上架$/,
                            /^立即上架$/,
                            /^上架商品$/,
                            /^发布宝贝$/,
                            /^提交宝贝/,
                            /保存并发布/,
                            /^确认发布$/
                        ];
                        const visible = (el) => {
                            const style = window.getComputedStyle(el);
                            const rect = el.getBoundingClientRect();
                            return style.display !== 'none'
                                && style.visibility !== 'hidden'
                                && Number(style.opacity) !== 0
                                && rect.width > 0
                                && rect.height > 0;
                        };
                        const candidates = [...document.querySelectorAll('button')]
                            .filter((btn) => {
                                const text = String(btn.innerText || btn.textContent || '').replace(/\\s+/g, ' ').trim();
                                const disabled = btn.disabled
                                    || btn.getAttribute('aria-disabled') === 'true'
                                    || /disabled/.test(String(btn.className || ''));
                                return visible(btn) && !disabled && patterns.some((pattern) => pattern.test(text));
                            })
                            .map((btn) => {
                                const rect = btn.getBoundingClientRect();
                                const primary = /primary|next-btn-primary/.test(String(btn.className || '')) ? 10000 : 0;
                                return { btn, score: primary + rect.bottom };
                            })
                            .sort((a, b) => b.score - a.score);
                        const target = candidates[0]?.btn;
                        if (!target) return false;
                        target.scrollIntoView({ block: 'center', inline: 'center' });
                        for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                            target.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                        }
                        return true;
                    }"""
                )
                if clicked:
                    click_methods.append("js-dispatch")
                    logger.info("已通过 JS 触发千牛提交按钮")
                    await click_confirm_if_visible()
            except Exception as e:
                logger.warning(f"JS 点击千牛提交按钮失败: {e}")

        if submit_btn and not await wait_for_qianniu_submit_result(page, timeout=10000):
            try:
                rect = await submit_btn.bounding_box()
                if rect:
                    await page.mouse.click(rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
                    click_methods.append("mouse")
                    logger.info("已通过坐标重新点击千牛提交按钮")
                    await click_confirm_if_visible()
            except Exception as e:
                logger.warning(f"坐标点击千牛提交按钮失败: {e}")

        if await wait_for_qianniu_submit_result(page, timeout=20000):
            logger.info(f"千牛提交已触发并检测到提交结果: {click_methods}")
            return True

        errors = await read_qianniu_submit_errors(page)
        if errors:
            logger.error(f"千牛提交未成功，存在必填/校验错误: {errors}")
        else:
            logger.warning(f"点击千牛提交按钮后未检测到提交结果，点击方式: {click_methods}")
        return False
    except Exception as e:
        logger.warning(f"点击千牛提交按钮失败: {e}")
        return False


# ==================== 主处理流程 ====================
SELLER_HOME_URL = "https://myseller.taobao.com/home.htm/QnworkbenchHome/%E9%A6%96%E9%A1%B5"


async def _navigate_via_seller_home(page: Page):
    """先开千牛卖家中心首页建立会话，等 5s 后再跳发布页。

    避免直接跳 upload 页面触发的风控拦截，模拟正常的页间跳转链。
    如果当前已在商品发布页则跳过。
    """
    if await is_page_closed(page):
        return
    from jvlang.config import QIANNIU_GOODS_URL

    current_url = page.url
    if "sell/ai/category" in current_url or "publish" in current_url.lower():
        logger.info("[navigate] 已在商品发布页，跳过导航")
        return

    try:
        logger.info("[navigate] 打开千牛卖家中心首页...")
        await page.goto(SELLER_HOME_URL, wait_until="domcontentloaded", timeout=30000)
        logger.info("[navigate] 卖家中心首页已加载，等待会话就绪...")
        await wait_for_qianniu_idle(page, timeout=15000)

        # 保存当前 cookie 到 state（降低浏览器重启后登录失效概率）
        try:
            from jvlang.config import QIANNIU_STATE_FILE
            # 通过 compat context 获取 storage_state
            if hasattr(page.context, 'storage_state'):
                await page.context.storage_state(path=QIANNIU_STATE_FILE)
                logger.info("[navigate] 已更新千牛登录态到本地")
        except Exception as e:
            logger.debug(f"[navigate] 保存 state 跳过: {e}")

        logger.info("[navigate] 跳转到商品发布页...")
        await page.goto(QIANNIU_GOODS_URL, wait_until="domcontentloaded", timeout=30000)
        await wait_for_qianniu_entry_ready(page, timeout=20000)
    except Exception as e:
        logger.warning(f"[navigate] 卖家中心导航异常，回退直接跳转: {e}")
        try:
            await page.goto(QIANNIU_GOODS_URL, wait_until="domcontentloaded", timeout=30000)
            await wait_for_qianniu_entry_ready(page, timeout=20000)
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
    collected_sizes = item.get("sizes", "")
    sizes = FIXED_QIANNIU_SIZES

    logger.info(f"标题: {title}")
    logger.info(f"售价: {sale_price}")
    logger.info(f"颜色: {color}")
    logger.info(f"采集尺码: {collected_sizes}")
    logger.info(f"千牛固定尺码: {sizes}")

    if await is_page_closed(page):
        return False

    # 步骤 0: 从卖家中心首页导航到发布页（降低风控触发率）
    await _navigate_via_seller_home(page)

    # 步骤 1: 检测登录态 + 滑块验证码
    await detect_and_solve_captcha(page)

    # 步骤 2: 关闭弹窗
    await dismiss_modal_popup(page)

    # 步骤 2b: 点击"以图发品"切换模式
    try:
        tab_btn = page.locator('.item-tab .text:has-text("以图发品")').first
        if await tab_btn.is_visible(timeout=3000):
            await tab_btn.click()
            logger.info("已点击「以图发品」")
            await page.locator(
                "xpath=//button[@type='button' and contains(@class,'localUploadBtn')]"
            ).first.wait_for(state="visible", timeout=10000)
    except Exception as e:
        logger.warning(f"点击以图发品失败: {e}")

    # 步骤 3: 上传主图（白底图 img_06.jpg 放在第5张）
    image_files = get_images_from_folder(str(image_path)) if image_path else []
    image_files = _order_qianniu_main_images(image_files)
    if image_files:
        result = await upload_main_images(page, image_files)
        if not result:
            logger.error("主图上传失败")
            return False
    else:
        logger.warning("无主图可上传")
        return False

    # 等待页面加载完成（图片识别类目等）
    await _wait_attributes_ready(page)

    # 图片上传后常触发风控，检测一次
    await detect_and_solve_captcha(page)

    # 步骤 4: 选择品牌
    await select_brand(page)
    await wait_for_qianniu_form_ready(page, timeout=10000)

    # 步骤 5: 填写属性字段
    await fill_attribute_fields(page, item)
    await wait_for_qianniu_idle(page, timeout=8000)

    # 属性填写也是高危操作，检测一次
    await detect_and_solve_captcha(page)

    # 步骤 6: 填写标题
    if title:
        await fill_title(page, title)
        await wait_for_qianniu_idle(page, timeout=8000)
    published_title = await read_current_qianniu_title(page) or (title or "")
    if published_title:
        item["_published_title"] = published_title
        logger.info(f"千牛实际发布标题: {published_title}")

    # 步骤 7: 填写颜色 + 上传颜色图片
    if color:
        colors = [c.strip() for c in str(color).split() if c.strip()]
        spec_image_paths = []
        if color_image_paths:
            spec_image_paths = [p.strip() for p in str(color_image_paths).split() if p.strip()]
        await fill_colors_and_images(page, colors, spec_image_paths)
        await wait_for_qianniu_idle(page, timeout=8000)
    else:
        colors = []

    # SKU 图片上传也是高危操作
    await detect_and_solve_captcha(page)

    # 步骤 8: 选择尺码。千牛固定使用 80-150，不跟随采集尺码。
    await select_sizes(page, sizes)
    await wait_for_sku_table_rows(page, max(len(colors), 1) * len(sizes))

    # 步骤 9: 尺码映射
    await select_size_mapping(page)
    await wait_for_qianniu_idle(page, timeout=5000)

    # 步骤 10: 价格库存批量填写
    await fill_price_stock(page, DEFAULT_SALE_PRICE, QIANNIU_DEFAULT_STOCK)

    # 步骤 10b: 按颜色改第一个 SKU 价格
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
                    await price_input.fill(DEFAULT_SKU_FIRST_PRICE)
                    logger.info(f"颜色{c+1}({color_name}) 价格 → {DEFAULT_SKU_FIRST_PRICE}")
            except Exception as e:
                logger.warning(f"颜色{c+1} SKU调价失败: {e}")

    # 步骤 11: 物流服务，优先使用模板；无模板则只填写页面字段
    delivery_ok = await apply_delivery_template_or_fill(page)
    if not delivery_ok:
        logger.error("物流服务必填项未完整填写，当前商品处理失败")
        return False

    # 步骤 12: 自动提交
    logger.info(f"第 {index} 条商品填写完成，开始自动提交...")
    submit_ok = await click_qianniu_submit_and_wait(page)
    if not submit_ok:
        logger.error("千牛自动提交失败")
        return False

    logger.info(f"第 {index} 条处理完成")
    return {"ok": True, "published_title": published_title}


async def run_uploader():
    """千牛批量上架入口"""

    # 检查登录状态文件
    if not os.path.exists(QIANNIU_STATE_FILE):
        logger.error(f"未找到登录状态文件: {QIANNIU_STATE_FILE}")
        logger.error("请先执行: python main.py login qianniu")
        return

    # 读取上架数据
    data = load_txt33_data()
    if not data:
        logger.error("无可用上架数据，请检查 txt33_products.json 文件")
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
                    await wait_for_qianniu_entry_ready(page, timeout=20000)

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
                        success = bool(result.get("ok", True)) if isinstance(result, dict) else bool(result)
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
                    "published_title": item.get("_published_title", ""),
                    "success": success,
                })
                if i < len(data):
                    await wait_for_qianniu_idle(page, timeout=5000)
                continue

            # break 出来的情况
            if await is_page_closed(page):
                results.append({"index": i, "title": item.get("title", ""), "success": False})
                break

            results.append({
                "index": i,
                "title": item.get("title", ""),
                "published_title": item.get("_published_title", ""),
                "success": success,
            })

            if i < len(data):
                await wait_for_qianniu_idle(page, timeout=5000)

        # 汇总
        success_count = sum(1 for r in results if r.get("success"))
        failed_count = sum(1 for r in results if not r.get("success"))
        logger.info(f"\n{'='*60}")
        logger.info(f"全部完成！共处理 {len(data)} 条，成功 {success_count}，失败 {failed_count}")

        await page.wait_for_timeout(50000000)
        await browser.close()
        logger.info("浏览器已关闭")


if __name__ == "__main__":
    asyncio.run(run_uploader())
