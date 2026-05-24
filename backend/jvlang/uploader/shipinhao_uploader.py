import asyncio
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import read_upload_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    SHIPINHAO_STATE_FILE, BROWSER_CHANNEL,
    SHIPINHAO_UPLOAD_EXCEL, UPLOAD_COLUMNS,
    SHIPINHAO_GOODS_URL, SHIPINHAO_MICRO_APP,
)

logger = setup_logger("shipinhao_uploader")

# ── 登录态判断的选择器 ──
_LOGIN_PAGE_INDICATORS = [
    ".qrcode", "#qrcode", "canvas",  # 二维码
    "input[placeholder*='账号']", "input[placeholder*='密码']",
    ".login-btn", "#login_btn", "button[class*='login']",
    'a[href*="login"]', "[class*='login']",
]
_ADMIN_PAGE_INDICATORS = [
    ".sidebar", ".menu", ".goods-list", ".product-list",
    ".weui-desktop-account__nickname", ".shop-header",
    "[class*='goods']", "[class*='header']", "[class*='nav']",
    "[class*='tab']", "[class*='shop-name']",
]


async def check_and_relogin(page, context) -> bool:
    """检测微信小店/视频号后台登录状态，失效时等待用户扫码重登录。

    由 rpc_upload_batch.py 在每次上架前调用。
    返回 True = 登录有效 / 重登录成功，False = 登录失败。
    """
    try:
        current_url = page.url
    except Exception:
        current_url = ""

    # 检查当前页面是否有 admin 特征（已登录）
    for sel in _ADMIN_PAGE_INDICATORS:
        try:
            el = await page.query_selector(sel)
            if el:
                logger.info("[check_and_relogin] 登录状态有效")
                return True
        except Exception:
            continue

    logger.warning("[check_and_relogin] 登录已过期或未登录，等待扫码重登录（最长 120 秒）...")

    # 导航到登录页（如已在登录页则不重复跳转）
    try:
        is_login_page = any(
            indicator in current_url.lower()
            for indicator in ["login", "qrcode", "scan"]
        )
        if not is_login_page:
            await page.goto("https://store.weixin.qq.com/shop", wait_until="domcontentloaded", timeout=30000)
    except Exception:
        pass  # 忽略导航失败，仍然尝试等待 admin 元素

    # 等 login 页面消失、admin 页面出现（用户扫码后自动跳转）
    for sel in _ADMIN_PAGE_INDICATORS:
        try:
            await page.wait_for_selector(sel, timeout=120000, state="attached")
            logger.info("[check_and_relogin] ✓ 检测到登录成功")
            await asyncio.sleep(3)
            try:
                await context.storage_state(path=SHIPINHAO_STATE_FILE)
                logger.info(f"[check_and_relogin] ✓ 登录状态已保存到 {SHIPINHAO_STATE_FILE}")
            except Exception as e:
                logger.warning(f"[check_and_relogin] 保存状态失败: {e}")
            return True
        except Exception:
            continue

    # 如果所有 selectors 都超时 — 以标题/URL 再兜底检查一次
    try:
        title = await page.title()
        if any(kw in title.lower() for kw in ["商品", "goods", "shop", "管理"]):
            logger.info(f"[check_and_relogin] ✓ 页面标题表明已登录: {title}")
            return True
    except Exception:
        pass

    logger.error("[check_and_relogin] ✗ 登录超时，120 秒内未检测到登录成功")
    return False


def _shadow_js(script: str) -> str:
    return f"""
    () => {{
        const microApp = document.querySelector('micro-app[name="goods"]');
        if (!microApp || !microApp.shadowRoot) return {{ success: false, reason: 'no shadow root' }};
        const shadowRoot = microApp.shadowRoot;
        {script}
    }}
    """


def _shadow_js_with_arg(script: str) -> str:
    return f"""
    (arg) => {{
        const microApp = document.querySelector('micro-app[name="goods"]');
        if (!microApp || !microApp.shadowRoot) return {{ success: false, reason: 'no shadow root' }};
        const shadowRoot = microApp.shadowRoot;
        {script}
    }}
    """


async def upload_images(page, image_files: list[str]):
    logger.info(f"准备上传 {len(image_files)} 张图片...")
    await page.wait_for_timeout(3000)

    try:
        async with page.expect_file_chooser(timeout=15000) as fc_info:
            await page.evaluate(_shadow_js("""
                const selectors = [
                    '.picture_add_content', '.icon_add',
                    '.goods-image-upload', '[class*="upload"]',
                    '[class*="picture"]', '[class*="add"]'
                ];
                for (const sel of selectors) {
                    const elements = shadowRoot.querySelectorAll(sel);
                    for (const el of elements) {
                        if (el.offsetWidth > 0 && el.offsetHeight > 0) {
                            el.click();
                            return { success: true };
                        }
                    }
                }
                return { success: false, reason: 'no upload area found' };
            """))

        file_chooser = await fc_info.value
        await file_chooser.set_files(image_files)
        logger.info("图片上传指令已发送")
        await page.wait_for_timeout(5000)
    except Exception as e:
        logger.error(f"图片上传失败: {e}")


async def fill_title(page, title: str):
    try:
        result = await page.evaluate(_shadow_js_with_arg("""
            const selectors = [
                'input[placeholder*="商品名称"]',
                'input[placeholder*="关键字"]',
                'input[placeholder*="商品标题"]',
                'input[placeholder*="标题"]',
                'input[data-eleid="product_title"]',
                '.weui-desktop-form__input'
            ];
            for (const sel of selectors) {
                const input = shadowRoot.querySelector(sel);
                if (input) {
                    input.value = arg;
                    input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                    return { success: true, selector: sel };
                }
            }
            return { success: false, reason: 'title input not found' };
        """), title)

        if result.get("success"):
            logger.info(f"标题已填写: {title}")
        else:
            logger.warning(f"标题填写失败: {result.get('reason')}")
    except Exception as e:
        logger.error(f"标题填写异常: {e}")


async def _wait_recommend_reason(page) -> bool:
    """检测推荐理由弹窗是否出现（移植自 WX.py）"""
    for i in range(10):
        found = await page.evaluate(_shadow_js("""
            const elements = shadowRoot.querySelectorAll('.recommend-reason, [class*="recommend"]');
            for (const el of elements) {
                const text = el.textContent || el.innerText || '';
                if (text.includes('推荐理由')) return true;
            }
            const allDivs = shadowRoot.querySelectorAll('div');
            for (const el of allDivs) {
                if ((el.textContent || '').includes('推荐理由')) return true;
            }
            return false;
        """))
        if found:
            logger.info("推荐理由已出现")
            return True
        logger.info(f"等待推荐理由出现... ({i+1}/10)")
        await page.wait_for_timeout(2000)
    logger.info("未找到推荐理由，继续执行")
    return False


async def click_next_button(page):
    await page.wait_for_timeout(2000)

    # 先检查推荐理由
    await _wait_recommend_reason(page)

    try:
        for attempt in range(30):
            result = await page.evaluate(_shadow_js("""
                const selectors = [
                    'button.weui-desktop-btn_primary',
                    '.button_content button',
                    '.weui-desktop-btn_wrp button',
                    '.fix_box button'
                ];
                for (const sel of selectors) {
                    const buttons = shadowRoot.querySelectorAll(sel);
                    for (const btn of buttons) {
                        const text = btn.textContent || btn.innerText || '';
                        if (text.includes('下一步') && !btn.className.includes('weui-desktop-btn_disabled')) {
                            btn.click();
                            return { success: true };
                        }
                    }
                }
                return { success: false, reason: 'button not ready' };
            """))

            if result.get("success"):
                logger.info("已点击下一步按钮")
                return
            await page.wait_for_timeout(500)

        logger.warning("下一步按钮未就绪")
    except Exception as e:
        logger.error(f"点击下一步失败: {e}")


async def fill_input_field(page, placeholder_keyword: str, value: str, field_name: str):
    try:
        result = await page.evaluate(_shadow_js_with_arg(f"""
            const selectors = [
                'input[placeholder*="{placeholder_keyword}"]',
                '.main-option input[placeholder*="{placeholder_keyword}"]',
                '.weui-desktop-form__input'
            ];
            for (const sel of selectors) {{
                const inputs = shadowRoot.querySelectorAll(sel);
                for (const input of inputs) {{
                    const ph = input.placeholder || '';
                    if (ph.includes('{placeholder_keyword}')) {{
                        input.value = arg;
                        input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        input.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        return {{ success: true, selector: sel }};
                    }}
                }}
            }}
            return {{ success: false, reason: 'input not found' }};
        """), value)

        if result.get("success"):
            logger.info(f"{field_name}已填写: {value}")
        else:
            logger.warning(f"{field_name}填写失败: {result.get('reason')}")
    except Exception as e:
        logger.error(f"{field_name}填写异常: {e}")


async def select_dropdown(page, placeholder: str, value: str, field_name: str):
    """通用下拉框选择 — 精确→模糊→搜首字→输入其他"""
    try:
        # ── 1. 点击触发下拉 ──
        await page.evaluate(_shadow_js_with_arg(f"""
            const dropdown = shadowRoot.querySelector('input[placeholder*="{placeholder}"]');
            if (dropdown) dropdown.click();
        """), "")
        await page.wait_for_timeout(1000)

        # ── 2. 精确 + 模糊匹配 ──
        result = await page.evaluate(_shadow_js_with_arg("""
            const options = document.querySelector('micro-app[name="goods"]').shadowRoot
                .querySelectorAll('.weui-desktop-dropdown__list-ele');
            for (const opt of options) {
                const text = (opt.textContent || '').trim();
                if (text.includes(arg)) { opt.click(); return [true, text]; }
            }
            const short = arg.length > 1 ? arg.slice(0, 2) : arg;
            for (const opt of options) {
                const text = (opt.textContent || '').trim();
                if (text.includes(short)) { opt.click(); return [true, text]; }
            }
            return [false, ''];
        """), value)
        if result[0]:
            logger.info(f"{field_name}已选择: {result[1]}")
            return

        # ── 3. 搜索框输入首字 → 再匹配 ──
        await page.evaluate(_shadow_js_with_arg("""
            const inp = shadowRoot.querySelector(
                'input[placeholder*="搜索"], input[placeholder*="输入"], input[placeholder*="查找"]'
            );
            if (inp) { inp.value = arg.slice(0,1); inp.dispatchEvent(new Event('input', {})); }
        """), value)
        await page.wait_for_timeout(800)
        result = await page.evaluate(_shadow_js_with_arg("""
            const opts = shadowRoot.querySelectorAll('.weui-desktop-dropdown__list-ele');
            for (const opt of opts) {
                if ((opt.textContent||'').includes(arg.slice(0,1))) { opt.click(); return [true, opt.textContent.trim()]; }
            }
            return [false, ''];
        """), value)
        if result[0]:
            logger.info(f"{field_name}搜索后选择: {result[1]}")
            return

        # ── 4. 输入"其他" ──
        await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const inp = sr.querySelector('input[placeholder*="搜索"], input[placeholder*="输入"]');
            if (inp) { inp.value='其他'; inp.dispatchEvent(new Event('input',{})); }
        }""")
        await page.wait_for_timeout(800)
        result = await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const opts = sr.querySelectorAll('.weui-desktop-dropdown__list-ele');
            if (opts.length>0) { opts[0].click(); return [true,'其他']; }
            return [false,''];
        }""")
        if result[0]:
            logger.info(f"{field_name}已选择: 其他")
            return

        # ── 5. 兜底选第一个 ──
        result = await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const opts = sr.querySelectorAll('.weui-desktop-dropdown__list-ele');
            if (opts.length>0) { opts[0].click(); return [true,'first']; }
            return [false,'no options'];
        }""")
        if result[0]:
            logger.info(f"{field_name}已选择: first_option")
        else:
            logger.warning(f"{field_name}选择失败: {result[1]}")

    except Exception as e:
        logger.error(f"{field_name}选择异常: {e}")


async def select_style(page, style_text: str):
    await select_dropdown(page, "风格", style_text, "风格")


async def select_age_multiple(page, sizes: str):
    """适用年龄多选下拉：根据尺码范围逐一点击所有匹配的年龄标签"""
    try:
        nums = [int(n) for n in re.findall(r'\d+', str(sizes))]
        if not nums:
            return
        mn, mx = min(nums), max(nums)
        # 匹配合适的年龄段标签
        targets = []
        if mn < 80:
            targets.append("3周岁以下")
        if mn < 120 and mx >= 80:
            targets.append("3周岁以上")
        if mn < 140 and mx >= 100:
            targets.append("6周岁以上")
        if mx >= 120:
            targets.append("8周岁以上")
        if mx >= 140:
            targets.append("14周岁以上")
        if not targets:
            return

        logger.info(f"适用年龄: 尺码{mn}-{mx} → 选择 {targets}")

        # ── 1. 点击触发器 ──
        await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const trigger = sr.querySelector('dt.placeholder.multiple');
            if (trigger) trigger.click();
        }""")
        await page.wait_for_timeout(800)

        # ── 2. 逐一点击每个匹配的 label ──
        for target in targets:
            await page.wait_for_timeout(300)
            result = await page.evaluate("""(val) => {
                const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
                const labels = sr.querySelectorAll('.weui-desktop-dropdown__list label');
                for (const lb of labels) {
                    const t = (lb.textContent||'').trim();
                    if (t.includes(val) && !t.includes('全选')) {
                        lb.click();
                        return [true, t];
                    }
                }
                return [false, ''];
            }""", target)
            if result[0]:
                logger.info(f"适用年龄 ✓ {result[1]}")
            else:
                logger.warning(f"适用年龄 ✗ {target} 未找到")

        # ── 3. 关闭下拉 ──
        await page.keyboard.press("Escape")

    except Exception as e:
        logger.error(f"适用年龄选择异常: {e}")


async def fill_colors(page, colors: list[str]):
    """模拟真人逐字填入颜色（点击→全选→键盘输入）"""
    if not colors:
        return

    logger.info(f"准备填写 {len(colors)} 个颜色: {colors}")

    for i, color in enumerate(colors):
        try:
            sel = f".goods-attr-item input[placeholder='请输入颜色'] >> nth={i}"
            inp = page.locator(sel)
            if await inp.is_visible(timeout=5000):
                await inp.click()
                await page.wait_for_timeout(100)
                await page.keyboard.press("Control+a")
                await page.wait_for_timeout(50)
                await page.keyboard.type(color, delay=50)
                await page.keyboard.press("Enter")
                logger.info(f"颜色 {i+1} 已填写: {color}")
            else:
                logger.warning(f"颜色 {i+1} 输入框未找到")
        except Exception as e:
            logger.error(f"颜色 {i+1} 填写异常: {e}")


async def fill_sizes(page, sizes: list[str]):
    """模拟真人逐字填入尺码（点击→全选→键盘输入→回车）"""
    if not sizes:
        return

    logger.info(f"准备填写 {len(sizes)} 个尺码: {sizes}")

    for i, size in enumerate(sizes):
        try:
            sel = f".goods-attr-item input[placeholder='请输入尺码'] >> nth={i}"
            inp = page.locator(sel)
            if await inp.is_visible(timeout=5000):
                await inp.click()
                await page.wait_for_timeout(100)
                await page.keyboard.press("Control+a")
                await page.wait_for_timeout(50)
                await page.keyboard.type(size, delay=50)
                await page.keyboard.press("Enter")
                logger.info(f"尺码 {i+1} 已填写: {size}")
            else:
                logger.warning(f"尺码 {i+1} 输入框未找到")
        except Exception as e:
            logger.error(f"尺码 {i+1} 填写异常: {e}")


async def fill_price(page, price: float):
    if not price:
        return

    try:
        result = await page.evaluate(_shadow_js_with_arg("""
            const inputs = shadowRoot.querySelectorAll('input[placeholder*="售卖价"], input[placeholder*="填写"]');
            const node = inputs.length > 0 ? inputs[0] : null;
            if (node) {
                node.value = arg;
                node.dispatchEvent(new Event('input', { bubbles: true }));
                node.dispatchEvent(new Event('change', { bubbles: true }));
                return { success: true };
            }
            return { success: false, reason: 'price input not found' };
        """), str(price))

        if result.get("success"):
            logger.info(f"售卖价已填写: {price}")
        else:
            logger.warning(f"售卖价填写失败: {result.get('reason')}")
    except Exception as e:
        logger.error(f"售卖价填写异常: {e}")


async def fill_stock(page, stock: int = 10):
    try:
        result = await page.evaluate(_shadow_js_with_arg("""
            const inputs = shadowRoot.querySelectorAll('input[placeholder*="库存"], input[placeholder*="输入库存"]');
            const node = inputs.length > 0 ? inputs[0] : null;
            if (node) {
                node.value = arg;
                node.dispatchEvent(new Event('input', { bubbles: true }));
                node.dispatchEvent(new Event('change', { bubbles: true }));
                return { success: true };
            }
            return { success: false, reason: 'stock input not found' };
        """), str(stock))

        if result.get("success"):
            logger.info(f"库存已填写: {stock}")
        else:
            logger.warning(f"库存填写失败: {result.get('reason')}")
    except Exception as e:
        logger.error(f"库存填写异常: {e}")


async def click_upload_button(page) -> bool:
    """点击最终的上架/发布按钮"""
    try:
        result = await page.evaluate(_shadow_js("""
            const selectors = [
                'button.weui-desktop-btn_primary',
                '.button_content button',
                '.fix_box button'
            ];
            for (const sel of selectors) {
                const buttons = shadowRoot.querySelectorAll(sel);
                for (const btn of buttons) {
                    const text = btn.textContent || btn.innerText || '';
                    if ((text.includes('上架') || text.includes('发布') || text.includes('提交'))
                        && !btn.className.includes('weui-desktop-btn_disabled')) {
                        btn.click();
                        return { success: true, text: text.trim() };
                    }
                }
            }
            return { success: false, reason: 'upload button not found' };
        """))

        if result.get("success"):
            logger.info(f"已点击上架按钮: {result.get('text')}")
            return True
        else:
            logger.warning(f"未找到上架按钮: {result.get('reason')}")
            return False
    except Exception as e:
        logger.error(f"点击上架按钮异常: {e}")
        return False


async def upload_sku_images(page, colors: list[str], color_image_paths: str):
    """为每个颜色上传 SKU 图片（共用 SKU 目录）"""
    if not colors or not color_image_paths:
        return
    sku_dir = color_image_paths.split()[0].strip() if color_image_paths else ""
    image_files = get_images_from_folder(sku_dir) if sku_dir else []
    if not image_files:
        logger.warning(f"SKU 目录 {sku_dir} 无图片")
        return
    logger.info(f"准备为 {len(colors)} 个颜色上传 SKU 图片: {sku_dir}")
    for color_name in colors:
        try:
            # 按颜色值定位卡片 → 取里面的占位图标
            trigger = page.locator(
                f".attr-value:has(input[value='{color_name}']) .property_entry_item_upload_icon"
            ).first
            if await trigger.count() == 0:
                # 兜底：找所有占位图标中的第 n 个
                trigger = page.locator(".property_entry_item_upload_icon").first
            await trigger.wait_for(state="visible", timeout=5000)
            async with page.expect_file_chooser(timeout=10000) as fc:
                await trigger.click()
            file_chooser = await fc.value
            await file_chooser.set_files(image_files)
            logger.info(f"SKU {color_name} 已上传 {len(image_files)} 张图")
            await page.wait_for_timeout(2000)
        except Exception as e:
            logger.warning(f"SKU {color_name} 上传异常: {e}")


async def process_single_item(page, item: dict, index: int) -> bool:
    """处理单个商品上架，返回是否成功"""
    logger.info(f"\n--- 正在处理第 {index} 条 ---")
    image_path = item.get("image_path")
    title = item.get("title")
    material = item.get("material")
    color = item.get("color")
    style = item.get("style")
    price = item.get("price")
    sizes = item.get("sizes")
    safety_level = item.get("safety_level", "")
    season = item.get("season", "")
    color_image_paths = item.get("color_image_paths", "")
    attrs = item.get("attrs", {})

    logger.info(f"标题: {title} | 图片: {image_path}")
    logger.info(f"面料: {material} | 颜色: {color} | 风格: {style}")
    logger.info(f"价格: {price} | 尺码: {sizes} | 安全等级: {safety_level} | 季节: {season}")

    # 1. 上传图片
    image_files = get_images_from_folder(str(image_path)) if image_path else []
    if image_files:
        await upload_images(page, image_files)
    else:
        logger.warning(f"路径 {image_path} 下未找到图片")

    # 2. 填写标题
    if title:
        await fill_title(page, title)

    # 3. 点击下一步 → 进入属性填写页
    if title or image_files:
        await click_next_button(page)
        await page.wait_for_timeout(3000)

        # 4. 填写面料材质
        if material:
            await fill_input_field(page, "面料材质", str(material), "面料材质")

        # 4b. 填写商品属性颜色（全部填在一起）
        if color:
            await fill_input_field(page, "颜色", str(color), "颜色")

        # 5. 选择风格
        if style:
            await select_style(page, str(style))

        # 6. 填写安全等级（下拉框选择）
        if safety_level:
            await select_dropdown(page, "安全", str(safety_level), "安全等级")

        # 7. 填写适用季节（下拉框选择）
        if season:
            await select_dropdown(page, "季节", str(season), "适用季节")

        # 8. 填写适用年龄（多选全选，根据尺码范围）
        if sizes:
            await select_age_multiple(page, sizes)

        # 9. 面料材质成分含量（和面料材质填同样的值）
        if material:
            await fill_input_field(page, "含量", str(material), "材质成分含量")

        # 10. 点击下一步 → 进入规格库存页
        await page.wait_for_timeout(2000)
        await click_next_button(page)
        await page.wait_for_timeout(3000)

        # ── 规格库存页 ──
        # 11. 点击"按商品预售" + 发货天数 15
        await page.locator("text=按商品预售").first.click(timeout=5000)
        await page.wait_for_timeout(800)
        await page.locator("input[placeholder='输入天数']").fill("15")
        logger.info("已点击按商品预售，发货天数=15")

        # 12. Ctrl+G 一次 → 改第一个规格为颜色 → Ctrl+G 再一次
        await page.wait_for_timeout(500)
        await page.keyboard.press("Control+g")
        logger.info("Ctrl+G 第1次 → 创建默认规格")
        await page.wait_for_timeout(1500)

        # 点击 dt 下拉触发器打开菜单
        await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const dt = sr.querySelector('dt.weui-desktop-form__dropdown__dt');
            if (dt) dt.click();
        }""")
        await page.wait_for_timeout(800)

        # 在下拉里选"颜色"
        await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const items = sr.querySelectorAll('.weui-desktop-dropdown__list-ele__text');
            for (const el of items) {
                if (el.textContent.trim() === '颜色') { el.click(); return; }
            }
        }""")
        logger.info("已选择颜色规格")
        await page.wait_for_timeout(1000)

        # Ctrl+G 第二次
        await page.keyboard.press("Control+g")
        logger.info("Ctrl+G 第2次")
        await page.wait_for_timeout(1500)

        # 13. 填写颜色
        if color:
            colors = [c.strip() for c in str(color).split() if c.strip()]
            await fill_colors(page, colors)

        # 14. 填写尺码
        if sizes:
            size_list = [s.strip() for s in str(sizes).split() if s.strip()]
            await fill_sizes(page, size_list)

        # 15. 删除尺码规格项（保留颜色）
        try:
            delete_btn = page.locator(".goods-attr-item .delete, .goods-attr-item a.delete").first
            if await delete_btn.is_visible(timeout=3000):
                await delete_btn.click()
                logger.info("已点击删除尺码规格")
                await page.wait_for_timeout(800)
        except Exception as e:
            logger.warning(f"删除尺码异常: {e}")

        # 16. 全部售价填39、库存0 → 再单独改每个颜色第一个为29
        price_inputs = page.locator("input[placeholder='输入售卖价格']")
        count = await price_inputs.count()
        for i in range(count):
            inp = price_inputs.nth(i)
            if await inp.is_visible(timeout=2000):
                await inp.click()
                await page.keyboard.press("Control+a")
                await page.keyboard.type("39", delay=20)
        logger.info(f"全部 {count} 个售价已填写: 39")
        # 每个颜色的第一个价格改为 29
        first_prices = page.locator("input[placeholder='输入售卖价格'][value='39']")
        fc = await first_prices.count()
        for i in range(0, fc, 2):  # 每隔一行（尺码行跳过）
            inp = first_prices.nth(i)
            if await inp.is_visible(timeout=2000):
                await inp.click()
                await page.keyboard.press("Control+a")
                await page.keyboard.type("29", delay=20)
        logger.info(f"每个颜色首个价格已改为: 29")
        # 库存全部填0
        stock_inputs = page.locator("input[placeholder='输入库存']")
        sc = await stock_inputs.count()
        for i in range(sc):
            inp = stock_inputs.nth(i)
            if await inp.is_visible(timeout=2000):
                await inp.click()
                await page.keyboard.press("Control+a")
                await page.keyboard.type("0", delay=20)
        logger.info(f"全部 {sc} 个库存已填写: 0")
        # 17. 点击设置按钮（批量应用到所有 SKU）
        try:
            set_btn = page.locator("button.weui-desktop-btn_default:has-text('设置')").first
            if await set_btn.is_visible(timeout=5000):
                await set_btn.click()
                logger.info("已点击设置按钮")
                await page.wait_for_timeout(500)
            else:
                logger.warning("设置按钮未找到")
        except Exception as e:
            logger.warning(f"点击设置异常: {e}")

        # 18. 删除多余的空颜色卡片（只保留有填值的）
        await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const inputs = sr.querySelectorAll('input[placeholder="请输入颜色"]');
            const icons = sr.querySelectorAll('.iconItem img');
            for (let i = inputs.length - 1; i >= 0; i--) {
                if (!inputs[i].value.trim()) {
                    // 找同级的删除按钮
                    const card = inputs[i].closest('.attr-value') || inputs[i].closest('[class*="attr"]');
                    if (card) {
                        const dels = card.querySelectorAll('.iconItem img, [class*="delete"], [class*="trash"]');
                        for (const d of dels) { d.click(); break; }
                    }
                }
            }
        }""")
        logger.info("已删除空白颜色卡")
        await page.wait_for_timeout(1000)

        # 19. 上传 SKU 图片（每个颜色都要上传）
        if color:
            colors = [c.strip() for c in str(color).split() if c.strip()]
            await upload_sku_images(page, colors, color_image_paths)

    await page.wait_for_timeout(3000)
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

        # 尺码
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
            "material": attrs.get("材质成分", ""),
            "fabric": attrs.get("面料", ""),
            "safety_level": attrs.get("安全等级", ""),
            "material_composition": attrs.get("材质成分", ""),
            "price": item.get("price", ""),
            "sale_price": str(item.get("min_price", item.get("price", ""))),
            "stock": 100,
            "attrs": attrs,
        })

    logger.info(f"从 {json_path} 加载 {len(result)} 条上架数据")
    return result


async def run_uploader():
    if not os.path.exists(SHIPINHAO_STATE_FILE):
        logger.error(f"未找到 {SHIPINHAO_STATE_FILE}，请先运行登录")
        return

    data = _load_txt33_data() or read_upload_data(SHIPINHAO_UPLOAD_EXCEL, UPLOAD_COLUMNS)
    if not data:
        logger.error("无可用上架数据，请检查 txt33_products.json 或 Excel 文件")
        return

    logger.info(f"共 {len(data)} 条商品待上架")

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(
            browser, state_file=SHIPINHAO_STATE_FILE, no_viewport=True
        )
        page = await context.new_page()

        await page.goto(SHIPINHAO_GOODS_URL)
        logger.info("等待页面及微应用加载...")
        await asyncio.sleep(5)
        await handle_popups(page)

        try:
            await page.wait_for_selector(SHIPINHAO_MICRO_APP, timeout=20000)
            logger.info("微应用已就绪")
        except Exception:
            logger.error("微应用加载超时，请检查登录状态")
            await browser.close()
            return

        for i, item in enumerate(data, 1):
            await process_single_item(page, item, i)

            if i < len(data):
                await page.goto(SHIPINHAO_GOODS_URL)
                await asyncio.sleep(3)
                await handle_popups(page)

        logger.info(f"\n全部填写完成！共处理 {len(data)} 条商品，浏览器保持打开以便手动检查")
        logger.info("请手动检查后关闭浏览器窗口...")
        await asyncio.sleep(999999)  # 不自动关，等用户手动关


if __name__ == "__main__":
    asyncio.run(run_uploader())
