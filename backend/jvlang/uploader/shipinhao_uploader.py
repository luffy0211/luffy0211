import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.utils.excel import load_txt33_data
from jvlang.utils.image import get_images_from_folder
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    SHIPINHAO_STATE_FILE, BROWSER_CHANNEL,
    SHIPINHAO_GOODS_URL, SHIPINHAO_MICRO_APP,
    DEFAULT_SALE_PRICE, DEFAULT_SKU_FIRST_PRICE, DEFAULT_STOCK,
)

logger = setup_logger("shipinhao_uploader")
SHIPINHAO_DEFAULT_STOCK = os.getenv("SHIPINHAO_DEFAULT_STOCK", "100")
SHIPINHAO_POST_SUBMIT_SETTLE_MS = 25000
SHIPINHAO_DEFAULT_SAFETY_LEVEL = os.getenv("SHIPINHAO_DEFAULT_SAFETY_LEVEL", "B类")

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


def _parse_raw_attrs(raw_attrs) -> dict[str, str]:
    attrs: dict[str, str] = {}
    if not isinstance(raw_attrs, list):
        return attrs
    for raw in raw_attrs:
        text = str(raw or "").strip()
        if not text:
            continue
        text = text.replace("：", ":").replace("锛?", ":")
        if ":" not in text:
            continue
        key, value = text.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key and value:
            attrs[key] = value
    return attrs


def _first_attr(attrs: dict, *names: str) -> str:
    for name in names:
        value = attrs.get(name)
        if value:
            return str(value).strip()
    return ""


def _as_existing_files(value) -> list[str]:
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = value
    else:
        values = []
    return [str(path) for path in values if path and os.path.isfile(str(path))]


def _normalize_item_for_shipinhao(item: dict) -> dict:
    """Accept both old Excel-shaped items and crawler/RPC product payloads."""
    raw_attrs = _parse_raw_attrs(item.get("raw_attributes"))
    attrs = {}
    if isinstance(item.get("attrs"), dict):
        attrs.update(item.get("attrs") or {})
    attrs.update({k: v for k, v in raw_attrs.items() if v})

    main_image_paths = _as_existing_files(item.get("main_image_paths"))
    if not item.get("image_path") and main_image_paths:
        item["image_path"] = os.path.dirname(main_image_paths[0])

    sku_paths = _as_existing_files(item.get("sku_image_paths"))
    if sku_paths:
        item["sku_image_paths"] = sku_paths
        if not item.get("color_image_paths"):
            item["color_image_paths"] = os.path.dirname(sku_paths[0])

    if not item.get("color"):
        item["color"] = _first_attr(attrs, "颜色分类", "颜色", "棰滆壊鍒嗙被")
    if not item.get("style"):
        item["style"] = _first_attr(attrs, "风格", "款式", "椋庢牸")
    if not item.get("season"):
        item["season"] = _first_attr(attrs, "适用季节", "上市季节", "閫傜敤瀛ｈ妭")
    if not item.get("material"):
        item["material"] = _first_attr(
            attrs,
            "面料",
            "材质成分",
            "材质",
            "闈㈡枡",
            "鏉愯川鎴愬垎",
        )
    if not item.get("safety_level"):
        item["safety_level"] = _first_attr(attrs, "安全等级", "瀹夊叏绛夌骇")
    if not item.get("safety_level"):
        item["safety_level"] = SHIPINHAO_DEFAULT_SAFETY_LEVEL
    if not item.get("sizes"):
        item["sizes"] = _first_attr(attrs, "身高", "尺码", "韬珮")
    item["attrs"] = attrs
    return item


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


async def _first_visible(page, selectors: list[str], timeout: int = 3000):
    for selector in selectors:
        locator = page.locator(selector)
        try:
            count = await locator.count()
        except Exception:
            count = 0
        for index in range(min(count, 20)):
            candidate = locator.nth(index)
            try:
                if await candidate.is_visible(timeout=timeout):
                    return candidate
            except Exception:
                continue
    return None


async def _human_type(page, locator, value: str, *, press_enter: bool = False) -> None:
    await locator.scroll_into_view_if_needed(timeout=5000)
    try:
        handle = await locator.element_handle(timeout=1000)
        if handle:
            await page.evaluate(
                "(el) => el.scrollIntoView({block: 'center', inline: 'nearest'})",
                handle,
            )
            await page.wait_for_timeout(120)
    except Exception:
        pass
    await locator.click(timeout=5000)
    await page.wait_for_timeout(120)
    await page.keyboard.press("Control+a")
    await page.wait_for_timeout(80)
    await page.keyboard.type(str(value), delay=50)
    await page.wait_for_timeout(120)
    if press_enter:
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(150)
    else:
        await page.keyboard.press("Tab")
        await page.wait_for_timeout(150)


async def _click_title_recommend_use(page) -> bool:
    selectors = [
        'micro-app[name="goods"] [data-eleid="ai-recommend"] a',
        'micro-app[name="goods"] [data-eleid="ai-recommend"] button',
        'micro-app[name="goods"] a',
        'micro-app[name="goods"] button',
    ]
    for selector in selectors:
        locator = page.locator(selector)
        try:
            count = await locator.count()
        except Exception:
            count = 0
        for index in range(min(count, 20)):
            candidate = locator.nth(index)
            try:
                text = (await candidate.inner_text(timeout=800)).strip()
                if "使用" in text and await candidate.is_visible(timeout=800):
                    await candidate.click(timeout=3000)
                    logger.info("已点击标题推荐「使用」")
                    await page.wait_for_timeout(500)
                    return True
            except Exception:
                continue
    logger.info("标题推荐「使用」未出现，继续手动填写标题")
    return False


async def read_shipinhao_title_value(page) -> str:
    """Read current title input after AI recommendation may have replaced it."""
    try:
        value = await page.evaluate(
            """() => {
                const roots = [document];
                for (const app of document.querySelectorAll('micro-app')) {
                    if (app.shadowRoot) roots.push(app.shadowRoot);
                }
                const selectors = [
                    'input[data-eleid="product_title"]',
                    'input[placeholder*="商品名称"]',
                    'input[placeholder*="关键词"]',
                    'input[placeholder*="商品标题"]',
                    'input[placeholder*="标题"]'
                ];
                for (const root of roots) {
                    for (const selector of selectors) {
                        const input = root.querySelector(selector);
                        const value = String(input?.value || '').trim();
                        if (value) return value;
                    }
                }
                return '';
            }"""
        )
        return str(value or "").strip()
    except Exception:
        return ""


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


async def upload_detail_images(page, image_files: list[str]) -> bool:
    """Upload product detail images into the detail_img field."""
    if not image_files:
        return False
    logger.info(f"准备上传 {len(image_files)} 张详情图...")
    await page.wait_for_timeout(800)

    input_selectors = [
        'micro-app[name="goods"] [data-eleid="detail_img"] input[type="file"]',
        'micro-app[name="goods"] .weui-desktop-new-upload__wrp[data-eleid="detail_img"] input[type="file"]',
    ]
    for selector in input_selectors:
        locator = page.locator(selector).first
        try:
            await locator.wait_for(state="attached", timeout=3000)
            await locator.set_input_files(image_files)
            logger.info("详情图上传指令已发送")
            await page.wait_for_timeout(5000)
            return True
        except Exception:
            continue

    try:
        async with page.expect_file_chooser(timeout=10000) as fc_info:
            await page.evaluate(_shadow_js("""
                const detail = shadowRoot.querySelector('[data-eleid="detail_img"]');
                if (!detail) return { success: false, reason: 'detail_img not found' };
                const targets = detail.querySelectorAll('.picture_add_content, .icon_add, .content_add, input[type="file"]');
                for (const el of targets) {
                    if (el.offsetWidth > 0 && el.offsetHeight > 0) {
                        el.click();
                        return { success: true };
                    }
                }
                const input = detail.querySelector('input[type="file"]');
                if (input) {
                    input.click();
                    return { success: true };
                }
                return { success: false, reason: 'detail upload target not found' };
            """))
        file_chooser = await fc_info.value
        await file_chooser.set_files(image_files)
        logger.info("详情图上传指令已发送")
        await page.wait_for_timeout(5000)
        return True
    except Exception as e:
        logger.error(f"详情图上传失败: {e}")
        return False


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
        if mn <= 90:
            targets.append("3周岁以下")
        if mx >= 90:
            targets.append("3周岁以上")
        if mx >= 110:
            targets.append("6周岁以上")
        if mx >= 130:
            targets.append("8周岁以上")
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
                logger.info(f"适用年龄已选择: {result[1]}")
            else:
                logger.warning(f"适用年龄未找到: {target}")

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


async def fill_title(page, title: str):
    try:
        locator = await _first_visible(page, [
            'micro-app[name="goods"] input[data-eleid="product_title"]',
            'micro-app[name="goods"] input[placeholder*="商品名称"]',
            'micro-app[name="goods"] input[placeholder*="关键词"]',
            'micro-app[name="goods"] input[placeholder*="商品标题"]',
            'micro-app[name="goods"] input[placeholder*="标题"]',
        ])
        if not locator:
            logger.warning("标题填写失败: title input not found")
            return title
        await _human_type(page, locator, title)
        logger.info(f"标题已模拟键盘填写: {title}")
        await _click_title_recommend_use(page)
        current_title = await read_shipinhao_title_value(page)
        if current_title and current_title != title:
            logger.info(f"标题最终使用平台推荐值: {current_title}")
            return current_title
        return current_title or title
    except Exception as e:
        logger.error(f"标题填写异常: {e}")
        return title


async def fill_input_field(page, placeholder_keyword: str, value: str, field_name: str):
    try:
        locator = await _first_visible(page, [
            f'micro-app[name="goods"] input[placeholder*="{placeholder_keyword}"]',
            f'micro-app[name="goods"] textarea[placeholder*="{placeholder_keyword}"]',
            f'micro-app[name="goods"] .main-option input[placeholder*="{placeholder_keyword}"]',
        ])
        if not locator:
            logger.warning(f"{field_name}填写失败: input not found")
            return
        await _human_type(page, locator, value)
        logger.info(f"{field_name}已模拟键盘填写: {value}")
    except Exception as e:
        logger.error(f"{field_name}填写异常: {e}")


async def select_dropdown(page, placeholder: str, value: str, field_name: str):
    try:
        trigger = await _first_visible(page, [
            f'micro-app[name="goods"] input[placeholder*="{placeholder}"]',
            f'micro-app[name="goods"] dt:has-text("{placeholder}")',
            f'micro-app[name="goods"] div:has-text("{field_name}") input',
        ])
        if not trigger:
            logger.warning(f"{field_name}选择失败: dropdown not found")
            return
        try:
            current_value = (await trigger.input_value(timeout=500)).strip()
            target_value = str(value).strip()
            if current_value and (target_value in current_value or current_value in target_value):
                logger.info(f"{field_name}已有匹配值: {current_value}")
                return
        except Exception:
            pass
        await trigger.scroll_into_view_if_needed(timeout=5000)
        await trigger.click(timeout=5000)
        await page.wait_for_timeout(1000)

        choices = [str(value)]
        if len(str(value)) > 1:
            choices.extend([str(value)[:2], str(value)[:1]])
        if field_name == "安全等级":
            choices.extend(["B类", "B", "C类", "A类"])
        if field_name not in {"适用季节", "安全等级"}:
            choices.append("其他")

        option_selectors = [
            'micro-app[name="goods"] .weui-desktop-dropdown__list-ele',
            'micro-app[name="goods"] .weui-desktop-dropdown__list-ele__text',
            'micro-app[name="goods"] label',
            'micro-app[name="goods"] li',
            '.weui-desktop-dropdown__list-ele',
            '.weui-desktop-dropdown__list-ele__text',
            '[role="option"]',
            'li',
        ]
        for choice in choices:
            for selector in option_selectors:
                options = page.locator(selector)
                try:
                    count = await options.count()
                except Exception:
                    count = 0
                for index in range(min(count, 80)):
                    option = options.nth(index)
                    try:
                        text = (await option.inner_text(timeout=500)).strip()
                        if choice and choice in text and await option.is_visible(timeout=500):
                            await option.scroll_into_view_if_needed(timeout=3000)
                            await option.click(timeout=3000)
                            logger.info(f"{field_name}已真实点击选择: {text}")
                            await page.wait_for_timeout(500)
                            return
                    except Exception:
                        continue

        search = await _first_visible(page, [
            'micro-app[name="goods"] input[placeholder*="搜索"]',
            'micro-app[name="goods"] input[placeholder*="输入"]',
            'micro-app[name="goods"] input[placeholder*="查找"]',
        ], timeout=800)
        if search:
            await _human_type(page, search, str(value)[:1] or str(value))
            await page.wait_for_timeout(800)
            for choice in choices:
                if not choice:
                    continue
                for selector in option_selectors:
                    options = page.locator(selector)
                    count = await options.count()
                    for index in range(min(count, 80)):
                        option = options.nth(index)
                        try:
                            text = (await option.inner_text(timeout=500)).strip()
                            if choice in text and await option.is_visible(timeout=500):
                                await option.scroll_into_view_if_needed(timeout=3000)
                                await option.click(timeout=3000)
                                logger.info(f"{field_name} searched and clicked matched option: {text}")
                                await page.wait_for_timeout(500)
                                return
                        except Exception:
                            continue

        logger.warning(f"{field_name}选择失败: no matching option")
    except Exception as e:
        logger.error(f"{field_name}选择异常: {e}")


async def fill_sku_prices_like_human(page, first_price: str, default_price: str) -> None:
    selectors = [
        'micro-app[name="goods"] input[placeholder*="销售价格"]',
        'micro-app[name="goods"] input[placeholder*="售价"]',
        'micro-app[name="goods"] input[placeholder*="价格"]',
        'micro-app[name="goods"] input[placeholder*="閿€鍞"]',
        'micro-app[name="goods"] input[placeholder*="浠锋牸"]',
    ]
    prices = None
    count = 0
    for selector in selectors:
        candidate = page.locator(selector)
        try:
            candidate_count = await candidate.count()
        except Exception:
            candidate_count = 0
        visible_count = 0
        for index in range(min(candidate_count, 80)):
            try:
                if await candidate.nth(index).is_visible(timeout=300):
                    visible_count += 1
            except Exception:
                continue
        if visible_count > 0:
            prices = candidate
            count = candidate_count
            break

    if not prices or count <= 0:
        logger.warning("SKU price inputs not found; batch price may already have been applied")
        return

    filled = 0
    for index in range(count):
        price = first_price if filled % 8 == 0 else default_price
        locator = prices.nth(index)
        try:
            if not await locator.is_visible(timeout=300):
                continue
            await _human_type(page, locator, price)
            filled += 1
        except Exception as e:
            logger.warning(f"SKU price {index + 1} fill failed: {e}")
    logger.info(f"SKU prices typed like human: filled={filled}, first={first_price}, default={default_price}")


async def choose_spot_sale_if_visible(page) -> bool:
    for text in ("按商品现货", "现货", "普通发货"):
        locator = page.locator(f'micro-app[name="goods"] >> text={text}').first
        try:
            if await locator.is_visible(timeout=1200):
                await locator.click(timeout=3000)
                logger.info(f"已选择非预售发货方式: {text}")
                await page.wait_for_timeout(800)
                return True
        except Exception:
            continue
    logger.info("未找到现货发货方式，跳过预售选择")
    return False


async def click_upload_button(page) -> bool:
    """点击最终的上架/发布按钮"""
    try:
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(500)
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


async def click_shipinhao_confirm_if_visible(page) -> bool:
    """Choose Shipinhao post-submit background audit when the review dialog appears."""
    deadline = asyncio.get_running_loop().time() + 12
    while asyncio.get_running_loop().time() < deadline:
        try:
            result = await page.evaluate(
                """() => {
                    const roots = [document];
                    for (const app of document.querySelectorAll('micro-app')) {
                        if (app.shadowRoot) roots.push(app.shadowRoot);
                    }
                    const visible = (el) => {
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && Number(style.opacity) !== 0
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const disabled = (el) => {
                        const className = String(el.className || '').toLowerCase();
                        return el.disabled
                            || el.getAttribute('aria-disabled') === 'true'
                            || className.includes('disabled');
                    };
                    const skipCheckWords = [
                        '\\u8df3\\u8fc7\\u68c0\\u67e5',
                        '\\u76f4\\u63a5\\u4e0a\\u67b6',
                        '\\u8df3\\u8fc7\\u68c0\\u67e5\\uff0c\\u76f4\\u63a5\\u4e0a\\u67b6',
                        '\\u8df3\\u8fc7\\u68c0\\u67e5\\uff0c\\u76f4\\u63a5\\u53d1\\u5e03'
                    ];
                    const confirmWords = [
                        '\\u786e\\u8ba4',
                        '\\u786e\\u5b9a',
                        '\\u7ee7\\u7eed',
                        '\\u7ee7\\u7eed\\u63d0\\u4ea4',
                        '\\u63d0\\u4ea4'
                    ];
                    const busyWords = [
                        '\\u6b63\\u5728\\u68c0\\u67e5',
                        '\\u6b63\\u5728\\u63d0\\u4ea4',
                        'loading'
                    ];
                    const findAndClick = (words, selector) => {
                        for (const root of roots) {
                            const dialogs = Array.from(root.querySelectorAll([
                                '.weui-desktop-dialog',
                                '.weui-desktop-popover',
                                '.weui-desktop-modal',
                                '[role="dialog"]',
                                '[class*="dialog"]',
                                '[class*="modal"]',
                                '[class*="popover"]'
                            ].join(','))).filter(visible);
                            for (const dialog of dialogs) {
                                const nodes = Array.from(dialog.querySelectorAll(selector));
                                for (const node of nodes) {
                                    const text = (node.innerText || node.textContent || '').trim();
                                    if (!text || !visible(node) || disabled(node)) continue;
                                    if (busyWords.some((word) => text.includes(word))) continue;
                                    if (words.some((word) => text.includes(word))) {
                                        node.scrollIntoView({block: 'center', inline: 'center'});
                                        node.click();
                                        return { success: true, text };
                                    }
                                }
                            }
                        }
                        return { success: false };
                    };
                    const skip = findAndClick(skipCheckWords, 'button, a, [role="button"], div, span');
                    if (skip.success) return {...skip, kind: 'skip_check_direct_publish'};
                    const confirm = findAndClick(confirmWords, 'button, a, [role="button"]');
                    if (confirm.success) return {...confirm, kind: 'confirm'};
                    return { success: false };
                }"""
            )
            if result.get("success"):
                logger.info(f"已处理视频号提交弹窗: {result.get('kind')} {result.get('text')}")
                await page.wait_for_timeout(1200)
                return True
        except Exception as e:
            logger.info(f"视频号二次确认检查跳过: {e}")
            return False
        await page.wait_for_timeout(800)
    return False


async def wait_for_shipinhao_submit_result(page, timeout: int = 30000) -> bool:
    """Wait until Shipinhao shows a publish result instead of treating form fill as success."""
    deadline = asyncio.get_running_loop().time() + timeout / 1000
    last_state = {}

    while asyncio.get_running_loop().time() < deadline:
        try:
            last_state = await page.evaluate(
                """() => {
                    const roots = [document];
                    for (const app of document.querySelectorAll('micro-app')) {
                        if (app.shadowRoot) roots.push(app.shadowRoot);
                    }
                    const visible = (el) => {
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && Number(style.opacity) !== 0
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const text = roots.map((root) => root.body?.innerText || root.textContent || '').join('\\n');
                    const resultPageReady =
                        (text.includes('\\u68c0\\u67e5\\u5b8c\\u6210') && text.includes('\\u5ba1\\u6838\\u4e2d'))
                        || (text.includes('\\u8fd4\\u56de\\u5217\\u8868') && text.includes('\\u7ee7\\u7eed\\u4e0a\\u67b6'))
                        || text.includes('\\u4e0a\\u67b6\\u6210\\u529f')
                        || text.includes('\\u53d1\\u5e03\\u6210\\u529f')
                        || text.includes('\\u63d0\\u4ea4\\u6210\\u529f');
                    const errorWords = [
                        '\\u5fc5\\u586b',
                        '\\u4e0d\\u80fd\\u4e3a\\u7a7a',
                        '\\u8bf7\\u5b8c\\u5584',
                        '\\u8bf7\\u586b\\u5199',
                        '\\u8bf7\\u9009\\u62e9',
                        '\\u53d1\\u5e03\\u5931\\u8d25',
                        '\\u63d0\\u4ea4\\u5931\\u8d25',
                        '\\u4e0a\\u67b6\\u5931\\u8d25'
                    ];
                    let errorText = '';
                    for (const root of roots) {
                        const nodes = Array.from(root.querySelectorAll([
                            '.weui-desktop-tips_warn',
                            '.weui-desktop-form__tips',
                            '.weui-desktop-dialog',
                            '.weui-desktop-toast',
                            '.weui-desktop-msg',
                            '[class*="error"]',
                            '[class*="Error"]',
                            '[class*="warn"]',
                            '[class*="Warn"]'
                        ].join(',')));
                        for (const node of nodes) {
                            const nodeText = (node.innerText || node.textContent || '').trim();
                            if (nodeText && visible(node) && errorWords.some((word) => nodeText.includes(word))) {
                                errorText = nodeText.slice(0, 200);
                                break;
                            }
                        }
                        if (errorText) break;
                    }
                    const url = location.href;
                    const success = resultPageReady;
                    return { success, errorText, url };
                }"""
            )
            if last_state.get("success"):
                logger.info(f"视频号提交结果已确认: {last_state.get('url')}")
                try:
                    settle_ms = int(os.getenv("SHIPINHAO_POST_SUBMIT_SETTLE_MS", str(SHIPINHAO_POST_SUBMIT_SETTLE_MS)))
                except ValueError:
                    settle_ms = SHIPINHAO_POST_SUBMIT_SETTLE_MS
                settle_ms = max(0, settle_ms)
                if settle_ms:
                    logger.info(f"视频号提交后等待后台同步: {settle_ms}ms")
                    await page.wait_for_timeout(settle_ms)
                return True
            if last_state.get("errorText"):
                logger.warning(f"视频号提交后出现校验错误: {last_state.get('errorText')}")
                return False
        except Exception as e:
            logger.warning(f"读取视频号提交结果失败: {e}")
        await page.wait_for_timeout(1000)

    logger.warning(f"等待视频号提交结果超时: {last_state}")
    return False


async def upload_sku_images(page, colors: list[str], sku_files: list[str], fallback_dir: str = ""):
    """为每个颜色上传对应的 SKU 图片（按索引一对一，不足时从目录补）"""
    if not colors:
        return
    if not sku_files and not fallback_dir:
        return

    # 文件不够时从目录补全（去重：文件已占的跳过同名）
    _fallback = fallback_dir.split()[0].strip() if fallback_dir else ""
    if _fallback and os.path.isdir(_fallback):
        existing_names = {os.path.basename(f) for f in sku_files}
        raw_dir = sorted(get_images_from_folder(_fallback))
        dir_files = [f for f in raw_dir if os.path.basename(f) not in existing_names]
    else:
        dir_files = []

    # 合并：先 sku_files 再 dir_files
    all_files = list(sku_files) + dir_files

    logger.info(f"准备为 {len(colors)} 个颜色上传 SKU 图片（共 {len(all_files)} 张）")

    for i, color_name in enumerate(colors):
        img_file = all_files[i] if i < len(all_files) else ""

        if not img_file or not os.path.isfile(img_file):
            logger.warning(f"SKU 图片不足：颜色 {i+1}「{color_name}」无对应图片")
            continue
        try:
            # 用 .first 而非 .nth(i)：上传完一个图标就变成 img，
            # 下一个空图标自动成为新的 .first
            trigger = page.locator(".property_entry_item_upload_icon.content").first
            await trigger.wait_for(state="attached", timeout=5000)
            async with page.expect_file_chooser(timeout=10000) as fc:
                await trigger.click(force=True)
            file_chooser = await fc.value
            await file_chooser.set_files(img_file)
            logger.info(f"SKU「{color_name}」← {os.path.basename(img_file)}")
            await page.wait_for_timeout(2000)
        except Exception as e:
            logger.warning(f"SKU「{color_name}」上传异常: {e}")


async def process_single_item(page, item: dict, index: int) -> bool:
    """处理单个商品上架，返回是否成功"""
    item = _normalize_item_for_shipinhao(dict(item))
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
    sku_image_paths = item.get("sku_image_paths", [])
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

    # 1.5 AI 生成标题
    ai_title = None
    try:
        from jvlang.ai.title_optimizer import optimize_title_from_dict
        ai_title = await optimize_title_from_dict(item, platform_code="weixin")
        if ai_title:
            ai_title = re.sub(
                r'[^一-鿿\w]',
                '', ai_title
            )
            logger.info(f"AI标题: {ai_title}")
    except Exception as e:
        logger.warning(f"AI标题生成失败，用原标题: {e}")

    # 2. 填写标题
    final_title = ai_title or title
    if final_title:
        final_title = await fill_title(page, final_title) or final_title
        item["_published_title"] = final_title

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

        # 9b. 详情图是独立必填项，主图上传不会自动填充这里。
        if image_files:
            await upload_detail_images(page, image_files)

        # 10. 点击下一步 → 进入规格库存页
        await page.wait_for_timeout(2000)
        await click_next_button(page)
        await page.wait_for_timeout(3000)

        # ── 规格库存页 ──
        # 规格库存页：店铺评分不足时不能使用全款预售，优先保持/选择现货发货。
        await choose_spot_sale_if_visible(page)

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

        # 15. 删除多余的空颜色卡片（只保留有填值的）
        await page.evaluate("""() => {
            const sr = document.querySelector('micro-app[name="goods"]').shadowRoot;
            const inputs = sr.querySelectorAll('input[placeholder="请输入颜色"]');
            for (let i = inputs.length - 1; i >= 0; i--) {
                if (!inputs[i].value.trim()) {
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

        # 16. 上传 SKU 图片（删空色卡后，每色对应一张）
        if color and sku_image_paths:
            await upload_sku_images(page, colors, sku_image_paths, color_image_paths)

        # 17. 批量填写售价和库存
        batch_price = page.locator("input[placeholder='填写售卖价']").first
        if await batch_price.is_visible(timeout=3000):
            await batch_price.click()
            await page.keyboard.press("Control+a")
            await page.keyboard.type(DEFAULT_SALE_PRICE, delay=20)
            logger.info(f"批量售价已填写: {DEFAULT_SALE_PRICE}")
        batch_stock = page.locator("input[placeholder='输入库存']").first
        if await batch_stock.is_visible(timeout=3000):
            await batch_stock.click()
            await page.keyboard.press("Control+a")
            await page.keyboard.type(SHIPINHAO_DEFAULT_STOCK, delay=20)
            logger.info(f"批量库存已填写: {SHIPINHAO_DEFAULT_STOCK}")
        set_btn = page.locator("button.weui-desktop-btn_default:has-text('设置')").first
        if await set_btn.is_visible(timeout=5000):
            await set_btn.click()
            logger.info("已点击设置按钮")
            await page.wait_for_timeout(1000)
        # 每8个价格一组，每组第一个填首价，其余默认价，逐个输入框模拟键盘填写。
        sp = DEFAULT_SKU_FIRST_PRICE
        dp = DEFAULT_SALE_PRICE
        await fill_sku_prices_like_human(page, sp, dp)

    await page.wait_for_timeout(3000)
    if os.getenv("SHIPINHAO_DRY_RUN", "").lower() in {"1", "true", "yes"}:
        logger.info("SHIPINHAO_DRY_RUN=1，测试模式已停在提交前")
        return True
    if os.getenv("SHIPINHAO_AUTO_SUBMIT", "1").lower() in {"0", "false", "no", "off"}:
        logger.info("SHIPINHAO_AUTO_SUBMIT=0，已填写完成并停在提交前")
        return True

    logger.info("视频号填写完成，自动点击最终上架/发布按钮")
    if not await click_upload_button(page):
        logger.warning("视频号最终上架/发布按钮点击失败")
        return False
    await page.wait_for_timeout(800)
    await click_shipinhao_confirm_if_visible(page)
    if not await wait_for_shipinhao_submit_result(page, timeout=60000):
        logger.warning("视频号提交后未确认上架成功")
        return False

    logger.info(f"第 {index} 条已提交上架")
    return {"published_title": item.get("_published_title") or final_title or title}


async def run_uploader():
    if not os.path.exists(SHIPINHAO_STATE_FILE):
        logger.error(f"未找到 {SHIPINHAO_STATE_FILE}，请先运行登录")
        return

    data = load_txt33_data()
    if not data:
        logger.error("无可用上架数据，请检查 txt33_products.json")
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
