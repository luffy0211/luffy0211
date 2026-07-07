"""拼多多商家后台商品上架 — Playwright 自动化

风控规则（SOP 第十一节）：
  - 同设备不超过 3 个店铺
  - 上架频率 ≤ 20 款/天/店
  - 价格不要频繁变动
  - 操作间隔 ≥ 30 秒
"""
import asyncio
import hashlib
import os
import random
import re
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
)
from jvlang.login import pinduoduo_login as pinduoduo_login_module

logger = setup_logger("pinduoduo_uploader")

RATE_LIMIT_DAILY = 20
OPERATION_DELAY = (30, 60)
FIXED_PDD_SIZES = ["80", "90", "100", "110", "120", "130", "140", "150"]
PINDUODUO_DEFAULT_STOCK = "100"
PINDUODUO_DEFAULT_CATEGORY = "童装/婴儿装/亲子装>套装>套装"
PINDUODUO_DEFAULT_CATEGORY_KEYWORDS = ["童装", "婴儿装", "亲子装"]
PINDUODUO_DIRECT_GOODS_ADD_URL = os.getenv(
    "PDD_DIRECT_GOODS_ADD_URL",
    "https://mms.pinduoduo.com/goods/goods_add/index?type=add&from=category&id=194461608724&msfrom=mms_sidenav",
)
PDD_SIZE_CHART_TEMPLATE_FILE = r"C:\Users\郭雷A\Desktop\新建 文本文档 (6).txt"
PDD_SIZE_CHART_DEFAULT_RANGES = {
    "80": ("75", "85"),
    "90": ("85", "95"),
    "100": ("95", "105"),
    "110": ("105", "115"),
    "120": ("115", "125"),
    "130": ("125", "135"),
    "140": ("135", "145"),
    "150": ("145", "155"),
}
PDD_CAPTCHA_ERROR = "拼多多出现滑块验证码，已保留浏览器等待人工处理"


def extract_pdd_goods_id_from_url(url: str) -> str:
    if not url:
        return ""
    patterns = [
        r"[?&](?:goods_id|goodsId)=([A-Za-z0-9_-]{5,})",
        r"[?&](?:product_id|productId|spu_id|spuId)=([A-Za-z0-9_-]{5,})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url, flags=re.I)
        if match:
            return match.group(1)
    return ""


PDD_ATTR_NAME_ALIASES = {
    "适用季节": ["上市时节", "上市季节", "适用季节"],
    "材质成分": ["材质", "材质成分", "面料成分"],
    "面料": ["面料俗称", "面料", "材质"],
    "风格": ["风格", "服装风格", "款式"],
}


def _dedupe_keep_order(values: list[str]) -> list[str]:
    seen = set()
    result: list[str] = []
    for value in values:
        value = str(value or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _pdd_attr_label_candidates(attr_name: str) -> list[str]:
    """Return Pinduoduo page label candidates for a collected attribute name."""
    return _dedupe_keep_order([attr_name, *PDD_ATTR_NAME_ALIASES.get(attr_name, [])])


def _pdd_material_candidates(value: str) -> list[str]:
    text = str(value or "")
    candidates: list[str] = []
    material_map = [
        ("棉", "棉"),
        ("聚酯", "涤纶（聚酯纤维）"),
        ("涤纶", "涤纶（聚酯纤维）"),
        ("氨纶", "氨纶"),
        ("腈纶", "腈纶"),
        ("粘胶", "粘胶纤维"),
        ("莫代尔", "莫代尔纤维"),
        ("麻", "麻"),
    ]
    for key, candidate in material_map:
        if key in text:
            candidates.append(candidate)
    return _dedupe_keep_order([*candidates, text, "其它", "其他"])


def _pdd_season_candidates(value: str) -> list[str]:
    text = str(value or "")
    candidates: list[str] = []
    if "春" in text:
        candidates.append("春季")
    if "夏" in text:
        candidates.append("夏季")
    if "秋" in text:
        candidates.append("秋季")
    if "冬" in text:
        candidates.append("冬季")
    return _dedupe_keep_order([*candidates, text, "四季通用", "其他", "其它"])


def _pdd_attr_value_candidates(attr_name: str, label_name: str, attr_value: str) -> list[str]:
    """Return candidate values adjusted for Pinduoduo's select option names."""
    label_text = f"{attr_name} {label_name}"
    if any(key in label_text for key in ["材质", "面料"]):
        return _pdd_material_candidates(attr_value)
    if any(key in label_text for key in ["季节", "时节"]):
        return _pdd_season_candidates(attr_value)
    return _dedupe_keep_order([str(attr_value), "其他", "其它"])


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


def get_pdd_state_file() -> str:
    desktop_22_state = os.path.join(os.path.expanduser("~"), "Desktop", "state", "pinduoduo_22_state.json")
    local_22_state = os.path.join(os.path.dirname(PINDUODUO_STATE_FILE), "pinduoduo_22_state.json")
    return (
        os.getenv("PDD_STATE_FILE")
        or os.getenv("PINDUODUO_STATE_FILE_OVERRIDE")
        or (desktop_22_state if os.path.exists(desktop_22_state) else "")
        or (local_22_state if os.path.exists(local_22_state) else "")
        or PINDUODUO_STATE_FILE
    )


async def check_and_relogin(page: Page, context):
    try:
        current_url = page.url
        if "login" in current_url or "passport" in current_url:
            logger.warning("检测到登录页，需重新登录")
            await page.goto(PINDUODUO_LOGIN_URL, wait_until="domcontentloaded")
            logger.info("请手动完成拼多多商家后台登录...")
            await page.wait_for_function(
                """() => {
                    const url = location.href;
                    const text = document.body?.innerText || "";
                    return url.includes("mms.pinduoduo.com")
                        && !url.includes("/login")
                        && !url.includes("passport")
                        && !text.includes("扫码登录")
                        && !text.includes("账号登录");
                }""",
                timeout=300000,
            )
            await context.storage_state(path=get_pdd_state_file())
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


async def wait_for_pdd_idle(page: Page, timeout: int = 10000):
    """等待页面完成一轮渲染；失败不阻塞主流程。"""
    try:
        await page.wait_for_load_state("networkidle", timeout=timeout)
    except Exception:
        pass


async def detect_pdd_captcha(page: Page) -> dict:
    """Detect Pinduoduo slider captcha without trying to solve it."""
    try:
        if await is_page_closed(page):
            return {"found": False}
        return await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && Number(style.opacity || 1) !== 0
                        && rect.width > 0
                        && rect.height > 0;
                };
                const selectors = [
                    '#slide-captcha-dialog',
                    '.captcha-wrapper__slider',
                    '.captcha-source.slider-img',
                    '#slide-button',
                    '.slide-bg',
                ];
                for (const selector of selectors) {
                    const el = document.querySelector(selector);
                    if (visible(el)) {
                        const root = el.closest('[data-testid="beast-core-modal-body"], .captcha-wrapper, body') || el;
                        const text = String(root.innerText || root.textContent || '').replace(/\\s+/g, ' ').trim();
                        return {found: true, type: 'slider', selector, text: text.slice(0, 160)};
                    }
                }
                const bodyText = String(document.body?.innerText || '').replace(/\\s+/g, ' ').trim();
                const captchaWords = ['请向右滑块完成拼图', '滑块完成拼图', '安全验证', '验证码'];
                const word = captchaWords.find((item) => bodyText.includes(item));
                if (word) return {found: true, type: 'slider', selector: 'text', text: word};
                return {found: false};
            }"""
        )
    except Exception as e:
        logger.debug(f"检测拼多多验证码失败: {e}")
        return {"found": False}


async def pause_on_pdd_captcha(page: Page, stage: str) -> dict | None:
    info = await detect_pdd_captcha(page)
    if not info.get("found"):
        return None
    try:
        if await pinduoduo_login_module.solve_pdd_slider_captcha(page, info):
            return None
    except Exception as e:
        logger.debug(f"pdd uploader: solve_pdd_slider_captcha failed: {e}")
    try:
        await page.bring_to_front()
    except Exception:
        pass
    manual_timeout = int(os.getenv("PDD_CAPTCHA_MANUAL_TIMEOUT_MS", "180000"))
    if manual_timeout > 0:
        logger.warning(
            f"{PDD_CAPTCHA_ERROR} auto solve failed; waiting for manual solve "
            f"stage={stage} timeout={manual_timeout}ms"
        )
        try:
            await page.wait_for_function(
                """() => {
                    const text = document.body?.innerText || '';
                    const hasWords = text.includes('请向右滑块完成拼图')
                        || text.includes('滑块完成拼图')
                        || text.includes('安全验证')
                        || text.includes('验证码');
                    const hasSlider = [...document.querySelectorAll(
                        '#slide-captcha-dialog, .captcha-wrapper__slider, .captcha-source.slider-img'
                    )].some((el) => {
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && rect.width > 0
                            && rect.height > 0;
                    });
                    return !hasWords && !hasSlider;
                }""",
                timeout=manual_timeout,
            )
            await page.wait_for_timeout(1000)
            return None
        except Exception:
            info = await detect_pdd_captcha(page)
    logger.warning(
        f"{PDD_CAPTCHA_ERROR} stage={stage} selector={info.get('selector')} text={info.get('text', '')}"
    )
    return {
        "ok": False,
        "error": PDD_CAPTCHA_ERROR,
        "keep_browser_open": True,
        "leave_page_open": True,
        "captcha": info,
    }


async def _gentle_pdd_human_motion(page: Page):
    try:
        await page.evaluate(
            """() => {
                const maxY = Math.max(0, Math.min(260, document.body.scrollHeight - innerHeight));
                window.scrollBy({top: Math.floor(Math.random() * maxY / 3), behavior: 'smooth'});
            }"""
        )
    except Exception:
        pass
    try:
        await page.mouse.move(
            random.randint(180, 680),
            random.randint(180, 520),
            steps=random.randint(10, 24),
        )
    except Exception:
        pass


async def pdd_human_pause(page: Page, stage: str, min_ms: int, max_ms: int) -> dict | None:
    captcha_result = await pause_on_pdd_captcha(page, stage)
    if captcha_result:
        return captcha_result
    await _gentle_pdd_human_motion(page)
    delay_ms = random.randint(min_ms, max_ms)
    logger.info(f"{stage} 真人节奏等待 {delay_ms / 1000:.1f}s")
    await page.wait_for_timeout(delay_ms)
    return await pause_on_pdd_captcha(page, f"{stage}后")


async def wait_for_upload_ready(
    page: Page,
    root_selector: str,
    expected_count: int,
    label: str,
    timeout: int = 30000,
):
    """等待上传区域计数或图片预览达到预期数量。"""
    if expected_count <= 0:
        return True

    try:
        await page.wait_for_function(
            """({selector, expected}) => {
                const root = document.querySelector(selector);
                if (!root) return false;

                const text = root.innerText || "";
                if (text.includes("上传失败")) return false;
                const counters = [...text.matchAll(/已上传\\s*(\\d+)\\s*\\/\\s*\\d+\\s*张/g)]
                    .map(match => Number(match[1]));
                if (counters.some(count => count >= expected)) return true;

                const imgs = [...root.querySelectorAll("img")].filter((img) => {
                    const src = img.currentSrc || img.src || "";
                    const rect = img.getBoundingClientRect();
                    const holderText = img.closest("div")?.innerText || "";
                    return src && rect.width > 20 && rect.height > 20
                        && !holderText.includes("上传失败");
                });
                return imgs.length >= expected;
            }""",
            arg={"selector": root_selector, "expected": expected_count},
            timeout=timeout,
        )
        failed_count = await get_pdd_upload_failure_count(page, root_selector)
        if failed_count:
            logger.warning(f"{label}检测到 {failed_count} 张上传失败")
            return False
        logger.info(f"{label}上传完成: {expected_count} 张")
        return True
    except Exception as e:
        failed_count = await get_pdd_upload_failure_count(page, root_selector)
        if failed_count:
            logger.warning(f"{label}检测到 {failed_count} 张上传失败，停止后续流程")
        else:
            logger.warning(f"{label}上传完成状态等待超时，继续后续流程: {e}")
        return False


async def get_pdd_upload_failure_count(page: Page, root_selector: str) -> int:
    """读取上传区域红色失败占位数量。"""
    try:
        return int(
            await page.evaluate(
                """(selector) => {
                    const root = document.querySelector(selector);
                    if (!root) return 0;
                    const text = root.innerText || "";
                    let count = (text.match(/上传失败/g) || []).length;
                    count += [...root.querySelectorAll('[class*="red"], [style*="255, 84, 84"]')]
                        .filter((el) => (el.innerText || el.textContent || '').includes('上传失败'))
                        .length;
                    return count;
                }""",
                root_selector,
            )
            or 0
        )
    except Exception:
        return 0


async def get_pdd_uploaded_image_count(page: Page, root_selector: str) -> int:
    """读取上传区域当前已上传图片数量；失败时返回 0。"""
    try:
        return int(
            await page.evaluate(
                """(selector) => {
                    const root = document.querySelector(selector);
                    if (!root) return 0;

                    const text = root.innerText || "";
                    const counters = [...text.matchAll(/已上传\\s*(\\d+)\\s*\\/\\s*\\d+\\s*张/g)]
                        .map(match => Number(match[1]))
                        .filter(Number.isFinite);
                    if (counters.length) return Math.max(...counters);

                    const imgs = [...root.querySelectorAll("img")].filter((img) => {
                        const src = img.currentSrc || img.src || "";
                        const rect = img.getBoundingClientRect();
                        return src && rect.width > 20 && rect.height > 20;
                    });
                    return imgs.length;
                }""",
                root_selector,
            )
            or 0
        )
    except Exception:
        return 0


async def wait_for_goods_form_ready(page: Page, timeout: int = 20000):
    """等待进入完善商品信息页后的关键表单出现。"""
    try:
        await page.wait_for_function(
            """() => {
                const text = document.body?.innerText || "";
                return text.includes("快捷编辑")
                    || text.includes("一键复用")
                    || text.includes("立即复用")
                    || document.querySelector('[data-testid="beast-core-form-item"], [class*="Form_item"], [class*="form_item"]')
                    || document.querySelector('input[placeholder="选择或输入主色"]')
                    || document.querySelector('input[placeholder*="请选择"], input[placeholder*="选择或输入"], input[placeholder*="请输入"]');
            }""",
            timeout=timeout,
        )
        return True
    except Exception as e:
        logger.warning(f"等待商品信息表单出现超时: {e}")
        return False


async def wait_for_pdd_property_rows_ready(page: Page, timeout: int = 15000) -> bool:
    """等待拼多多商品属性区渲染完成，避免把标题/规格区域误当成属性表单。"""
    try:
        await page.wait_for_function(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el?.innerText || el?.textContent || '').replace(/\\s+/g, '').trim();
                const root = document.querySelector('.goods-propertys')
                    || [...document.querySelectorAll('[class*="propertys"], [class*="property"]')]
                        .find((el) => visible(el) && textOf(el).includes('填写率'));
                if (!root || !visible(root)) return false;
                const rows = [...root.querySelectorAll('[data-testid="beast-core-form-item"], [attr-field-id]')]
                    .filter((row) => visible(row) && row.querySelector('input:not([type="hidden"]), textarea'));
                if (rows.length >= 5) return true;
                const text = textOf(root);
                return text.includes('面料俗称') || text.includes('适用性别') || text.includes('安全等级');
            }""",
            timeout=timeout,
        )
        return True
    except Exception as e:
        logger.warning(f"等待拼多多商品属性区出现超时: {e}")
        return False


async def _find_pdd_property_control(page: Page, label_candidates: list[str]):
    """在商品属性区按字段名找可编辑控件；拼多多属性行结构比普通 Form_item XPath 更深。"""
    try:
        handle = await page.evaluate_handle(
            """(labels) => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const normalize = (text) => String(text || '')
                    .replace(/\\s+/g, '')
                    .replace(/\\*/g, '')
                    .replace(/重要/g, '')
                    .trim();
                const textOf = (el) => normalize(el?.innerText || el?.textContent || '');
                const root = document.querySelector('.goods-propertys')
                    || [...document.querySelectorAll('[class*="propertys"], [class*="property"]')]
                        .find((el) => visible(el) && textOf(el).includes('填写率'));
                if (!root) return null;
                const rows = [...root.querySelectorAll('[data-testid="beast-core-form-item"], [attr-field-id]')]
                    .filter(visible);
                const normalizedLabels = labels.map(normalize).filter(Boolean);
                for (const label of normalizedLabels) {
                    for (const row of rows) {
                        const attrId = normalize(row.getAttribute('attr-field-id') || '');
                        const labelNode = row.querySelector('[class*="Form_itemLabelContent"], [class*="Form_itemLabel"], label');
                        const labelText = normalize(labelNode ? (labelNode.innerText || labelNode.textContent || '') : '');
                        const rowText = textOf(row);
                        const matched = attrId.includes(label)
                            || labelText.includes(label)
                            || rowText.startsWith(label)
                            || rowText.includes(label);
                        if (!matched) continue;
                        const controls = [...row.querySelectorAll('input:not([type="hidden"]), textarea')]
                            .filter((el) => visible(el) && !el.disabled && !el.readOnly);
                        if (controls.length) return controls[0];
                    }
                }
                return null;
            }""",
            label_candidates,
        )
        return handle.as_element()
    except Exception:
        return None


async def wait_for_sku_image_count(page: Page, expected_count: int, timeout: int = 15000):
    """等待 SKU 色块图片预览数量达到预期。"""
    try:
        await page.wait_for_function(
            """(expected) => {
                const imgs = [...document.querySelectorAll('[class*="new-color-standard"] img')].filter((img) => {
                    const src = img.currentSrc || img.src || "";
                    const rect = img.getBoundingClientRect();
                    return src && rect.width > 12 && rect.height > 12;
                });
                return imgs.length >= expected;
            }""",
            arg=expected_count,
            timeout=timeout,
        )
        return True
    except Exception:
        return False


async def wait_for_sku_table_rows(page: Page, expected_rows: int, timeout: int = 30000):
    """等待尺码点选后 SKU 表格生成到足够行数。"""
    if expected_rows <= 0:
        return True

    try:
        await page.wait_for_function(
            """(expected) => {
                const rows = [...document.querySelectorAll("tr")].filter((tr) => {
                    const text = tr.innerText || "";
                    return tr.querySelector("td input") && /80|90|100|110|120|130|140|150/.test(text);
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


def _split_img_06_last(image_files: list[str]) -> tuple[list[str], list[str]]:
    """Return upload batches with img_06.jpg isolated as the final batch."""
    regular: list[str] = []
    tail: list[str] = []
    for image_file in image_files:
        basename = os.path.basename(str(image_file)).lower()
        if basename == "img_06.jpg":
            tail.append(image_file)
        else:
            regular.append(image_file)
    return regular, tail


def _ordered_pdd_image_files(image_files: list[str]) -> list[str]:
    regular, tail = _split_img_06_last(image_files)
    return regular + tail


def _dedupe_pdd_image_files(image_files: list[str], label: str) -> list[str]:
    """按文件内容去重，避免拼多多图片上传区把重复图片标记为上传失败。"""
    result: list[str] = []
    seen_hashes: dict[str, str] = {}
    for image_file in image_files:
        try:
            with open(image_file, "rb") as f:
                digest = hashlib.md5(f.read()).hexdigest()
        except Exception:
            result.append(image_file)
            continue
        duplicate_of = seen_hashes.get(digest)
        if duplicate_of:
            logger.warning(
                f"{label}跳过重复图片: {os.path.basename(str(image_file))} "
                f"与 {os.path.basename(duplicate_of)} 内容相同"
            )
            continue
        seen_hashes[digest] = str(image_file)
        result.append(image_file)
    return result


async def _set_pdd_image_files_in_order(
    page: Page,
    file_input,
    image_files: list[str],
    root_selector: str,
    label: str,
    initial_count: int = 0,
) -> bool:
    """Upload images once, keeping img_06.jpg as the last selected file."""
    ordered_files = _ordered_pdd_image_files(image_files)
    if not ordered_files:
        return False

    await file_input.set_input_files(ordered_files)
    uploaded_count = initial_count + len(ordered_files)
    logger.info(f"{label}已按顺序选择 {len(ordered_files)} 张，img_06.jpg 保持最后")
    if not await wait_for_upload_ready(page, root_selector, uploaded_count, label):
        return False

    return uploaded_count > initial_count


async def _human_pause_ms(min_ms: int = 500, max_ms: int = 1500):
    import random

    await asyncio.sleep(random.uniform(min_ms, max_ms) / 1000)


async def _hover_like_user(page: Page, locator):
    import random

    try:
        await locator.scroll_into_view_if_needed(timeout=5000)
    except Exception:
        pass

    try:
        box = await locator.bounding_box()
        if box:
            await page.mouse.move(
                box["x"] + box["width"] * random.uniform(0.25, 0.75),
                box["y"] + box["height"] * random.uniform(0.25, 0.75),
                steps=random.randint(8, 18),
            )
            await _human_pause_ms(300, 900)
    except Exception:
        pass

    await locator.hover(timeout=5000)
    await _human_pause_ms(700, 1600)


async def _choose_files_from_pdd_upload_button(page: Page, upload_area, files: list[str], label: str) -> bool:
    upload_button_selectors = [
        'xpath=//*[contains(@class,"PP_popoverContent")]//button[.//span[normalize-space()="本地上传"]]',
        'xpath=//button[.//span[normalize-space()="本地上传"]]',
        'button:has-text("本地上传")',
        '[data-tracking-click-viewid*="localfile_upload"]',
    ]

    await _hover_like_user(page, upload_area)

    for selector in upload_button_selectors:
        try:
            upload_btn = page.locator(selector).first
            if await upload_btn.count() == 0:
                continue
            if not await upload_btn.is_visible(timeout=1200):
                continue
            await upload_btn.scroll_into_view_if_needed(timeout=2000)
            await _human_pause_ms(300, 900)
            async with page.expect_file_chooser(timeout=8000) as fc:
                await upload_btn.click(timeout=4000)
            chooser = await fc.value
            await _human_pause_ms(300, 900)
            await chooser.set_files(files)
            logger.info(f"{label}已通过点击「本地上传」选择 {len(files)} 张")
            return True
        except Exception as e:
            logger.debug(f"{label}点击上传入口失败，继续尝试下一个入口: {selector} ({e})")

    try:
        async with page.expect_file_chooser(timeout=5000) as fc:
            await upload_area.click(timeout=3000)
        chooser = await fc.value
        await _human_pause_ms(300, 900)
        await chooser.set_files(files)
        logger.info(f"{label}已通过点击主图区域选择 {len(files)} 张")
        return True
    except Exception as e:
        logger.warning(f"{label}未能通过 file chooser 选择图片，将使用 input 兜底: {e}")
        return False


async def _upload_pdd_main_images_like_user(page: Page, upload_area, image_files: list[str]) -> bool:
    root_selector = 'section[class*="goodsCarousel_uploadImgEnter"], section[class*="goodsCarousel"]'
    ordered_files = _ordered_pdd_image_files(image_files)
    if not ordered_files:
        return False

    if not await _choose_files_from_pdd_upload_button(page, upload_area, ordered_files, "主图"):
        return False

    uploaded_count = len(ordered_files)
    if not await wait_for_upload_ready(page, root_selector, uploaded_count, "主图"):
        failed_count = await get_pdd_upload_failure_count(page, root_selector)
        if failed_count:
            return False
        current_count = await get_pdd_uploaded_image_count(page, root_selector)
        if current_count >= uploaded_count:
            logger.info(f"主图已检测到 {current_count} 张，继续后续流程")
        else:
            logger.warning(
                f"主图已选择 {uploaded_count} 张但完成状态未确认，"
                "为避免重复上传，不再回退 input 重传"
            )

    return True


def _remaining_pdd_upload_files(image_files: list[str], uploaded_delta: int) -> list[str]:
    ordered = _ordered_pdd_image_files(image_files)
    if uploaded_delta <= 0:
        return ordered
    if uploaded_delta >= len(ordered):
        return []
    return ordered[uploaded_delta:]


async def wait_for_submit_result(page: Page, timeout: int = 30000):
    """提交后等待成功/审核/列表跳转等结果信号。"""
    try:
        await page.wait_for_function(
            """() => {
                const href = location.href || "";
                if (href.includes("goods_list")) return true;

                const visible = (el) => {
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== "none"
                        && style.visibility !== "hidden"
                        && rect.width > 0
                        && rect.height > 0;
                };

                const successPage = document.querySelector(".submit-success-tip");
                if (successPage && visible(successPage)) {
                    const text = successPage.innerText || successPage.textContent || "";
                    const title = successPage.querySelector(".success-title");
                    const titleText = title ? (title.innerText || title.textContent || "") : "";
                    const hasSuccessTitle = titleText.includes("\\u63d0\\u4ea4\\u6210\\u529f")
                        || text.includes("\\u63d0\\u4ea4\\u6210\\u529f");
                    const hasSuccessActions = [
                        "\\u53d1\\u5e03\\u65b0\\u5546\\u54c1",
                        "\\u67e5\\u770b\\u5546\\u54c1\\u8be6\\u60c5",
                        "\\u67e5\\u770b\\u5546\\u54c1\\u5217\\u8868"
                    ].some((word) => text.includes(word));
                    if (hasSuccessTitle && hasSuccessActions) return true;
                }
                return false;
            }""",
            timeout=timeout,
        )
        return True
    except Exception as e:
        logger.warning(f"等待提交结果超时: {e}")
        return False


async def click_submit_and_wait_pdd(page: Page) -> bool:
    """点击拼多多底部「提交并上架」按钮，并确认提交动作真实触发。"""
    async def click_confirm_if_visible() -> bool:
        confirm_selectors = [
            'button:has-text("确认提交")',
            'button:has-text("继续提交")',
            'button:has-text("确定")',
            'button:has-text("确认")',
            '[data-testid="beast-core-button"]:has-text("确认")',
            '[data-testid="beast-core-button"]:has-text("确定")',
        ]
        for selector in confirm_selectors:
            try:
                btn = page.locator(selector).last
                if await btn.count() > 0 and await btn.is_visible(timeout=1000):
                    await btn.click(timeout=3000)
                    logger.info(f"已点击提交确认弹窗: {selector}")
                    await page.wait_for_timeout(800)
                    return True
            except Exception:
                continue
        return False

    try:
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(500)

        submit_btn = page.locator('#submit_button').first
        if await submit_btn.count() == 0:
            submit_btn = page.locator('button[data-testid="beast-core-button"]:has-text("提交并上架")').first
        if await submit_btn.count() == 0:
            submit_btn = page.locator('button:has-text("提交并上架")').first

        await submit_btn.wait_for(state="visible", timeout=8000)
        try:
            await submit_btn.scroll_into_view_if_needed(timeout=3000)
        except Exception:
            pass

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
                    rect: { x: rect.x, y: rect.y, width: rect.width, height: rect.height },
                };
            }"""
        )
        logger.info(f"提交按钮状态: {button_state}")
        if (
            button_state.get("disabled")
            or str(button_state.get("ariaDisabled") or "").lower() == "true"
            or "disabled" in str(button_state.get("className") or "").lower()
        ):
            logger.warning("「提交并上架」按钮当前不可点击，停止提交")
            return False

        click_methods = []
        try:
            await submit_btn.click(timeout=5000)
            click_methods.append("playwright")
            await click_confirm_if_visible()
        except Exception as e:
            logger.warning(f"普通点击「提交并上架」失败，尝试 JS 点击: {e}")

        if not await wait_for_submit_result(page, timeout=8000):
            try:
                clicked = await page.evaluate(
                    """() => {
                        const btn = document.querySelector('#submit_button')
                            || [...document.querySelectorAll('button')]
                                .find((el) => (el.innerText || el.textContent || '').includes('提交并上架'));
                        if (!btn) return false;
                        btn.scrollIntoView({ block: 'center', inline: 'center' });
                        for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                            btn.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                        }
                        return true;
                    }"""
                )
                if clicked:
                    click_methods.append("js-dispatch")
                    logger.info("已通过 JS 重新触发「提交并上架」")
                    await click_confirm_if_visible()
            except Exception as e:
                logger.warning(f"JS 点击「提交并上架」失败: {e}")

        if not await wait_for_submit_result(page, timeout=12000):
            try:
                rect = await submit_btn.bounding_box()
                if rect:
                    await page.mouse.click(rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
                    click_methods.append("mouse")
                    logger.info("已通过坐标重新点击「提交并上架」")
                    await click_confirm_if_visible()
            except Exception as e:
                logger.warning(f"坐标点击「提交并上架」失败: {e}")

        if await wait_for_submit_result(page, timeout=15000):
            logger.info(f"「提交并上架」已触发，平台已返回提交/审核结果: {click_methods}")
            return True

        logger.warning(f"点击「提交并上架」后未检测到提交结果，点击方式: {click_methods}")
        return False
    except Exception as e:
        logger.warning(f"点击提交按钮失败: {e}")
        return False


# ─── 辅助函数 ──────────────────────────────────────────────

async def upload_main_images(page: Page, image_files: list[str]):
    """步骤2：上传主图。优先模拟人工点击「本地上传」，失败再回退到 file input。"""
    if not image_files:
        return False
    image_files = _dedupe_pdd_image_files(image_files, "主图")
    if not image_files:
        return False
    logger.info(f"准备上传 {len(image_files)} 张主图...")
    try:
        direct_input = page.locator('input[type="file"][accept*="image"]').first
        if await direct_input.count() > 0:
            await direct_input.wait_for(state="attached", timeout=8000)
            await direct_input.set_input_files(image_files[:10])
            await page.wait_for_timeout(5000)
            logger.info(f"主图已通过直接 input 上传 {len(image_files[:10])} 张")
            return True

        upload_area = page.locator(
            'xpath=//section[contains(@class,"goodsCarousel_uploadImgEnter")]'
        ).first
        await upload_area.wait_for(state="attached", timeout=8000)
        root_selector = 'section[class*="goodsCarousel_uploadImgEnter"], section[class*="goodsCarousel"]'
        before_count = await get_pdd_uploaded_image_count(page, root_selector)

        if await _upload_pdd_main_images_like_user(page, upload_area, image_files):
            return True

        current_count = await get_pdd_uploaded_image_count(page, root_selector)
        uploaded_delta = max(0, current_count - before_count)
        remaining_files = _remaining_pdd_upload_files(image_files, uploaded_delta)
        if not remaining_files:
            logger.info(f"主图点击式上传已检测到 {current_count} 张，无需 input 兜底重传")
            return True
        if uploaded_delta > 0:
            logger.warning(f"主图点击式上传已成功 {uploaded_delta} 张，仅用 input 方式重试剩余 {len(remaining_files)} 张")
        else:
            logger.warning("主图点击式上传未成功，回退到 input 方式")

        file_input = page.locator('input[type="file"][accept*="image"]').first
        await file_input.wait_for(state="attached", timeout=8000)
        await _set_pdd_image_files_in_order(
            page,
            file_input,
            remaining_files,
            root_selector,
            "主图",
            initial_count=current_count,
        )
        return True
    except Exception as e:
        logger.error(f"上传主图失败: {e}")
        return False


async def upload_detail_images_pdd(page: Page, image_files: list[str]):
    """上传详情图：快捷编辑区点击/定位“本地上传”，使用和主图相同的图片。"""
    if not image_files:
        return False
    image_files = _dedupe_pdd_image_files(image_files, "详情图")
    if not image_files:
        return False

    try:
        quick_edit = page.locator('xpath=//*[normalize-space(text())="快捷编辑"]').first
        if await quick_edit.count() > 0:
            await quick_edit.scroll_into_view_if_needed(timeout=5000)
            await page.wait_for_timeout(500)

        file_input = page.locator(
            'input[type="file"][data-tracking-click-viewid="detail_img_localfile_upload"]'
        ).first
        if await file_input.count() == 0:
            file_input = page.locator(
                'xpath=//button[.//span[normalize-space()="本地上传"]]'
                '/descendant::input[@type="file" and contains(@accept,"image")]'
            ).first

        await file_input.wait_for(state="attached", timeout=10000)
        return await _set_pdd_image_files_in_order(
            page,
            file_input,
            image_files,
            '[class*="quick_decoration_v2_operateContainer"]',
            "详情图",
        )
    except Exception as e:
        logger.warning(f"上传详情图失败: {e}")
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


def _load_pdd_size_chart_ranges() -> dict[str, tuple[str, str]]:
    """从指定桌面 txt 读取固定尺码表，读取失败时使用同等默认值。"""
    try:
        with open(PDD_SIZE_CHART_TEMPLATE_FILE, "r", encoding="utf-8") as f:
            html = f.read()
    except Exception as e:
        logger.warning(f"读取拼多多尺码表模板失败，使用默认尺码表: {e}")
        return dict(PDD_SIZE_CHART_DEFAULT_RANGES)

    ranges: dict[str, tuple[str, str]] = {}
    row_pattern = re.compile(
        r"<tr\b[^>]*>.*?<td\b[^>]*>\s*(80|90|100|110|120|130|140|150)\s*</td>"
        r".*?<input\b[^>]*\bvalue=\"([^\"]*)\"[^>]*>"
        r".*?<input\b[^>]*\bvalue=\"([^\"]*)\"[^>]*>",
        re.S,
    )
    for size, start, end in row_pattern.findall(html):
        ranges[size] = (start, end)

    missing = [size for size in FIXED_PDD_SIZES if size not in ranges]
    if missing:
        logger.warning(f"尺码表模板缺少 {missing}，使用默认尺码表补齐")
        for size in missing:
            ranges[size] = PDD_SIZE_CHART_DEFAULT_RANGES[size]
    return {size: ranges[size] for size in FIXED_PDD_SIZES}


async def fill_size_chart_from_template(page: Page) -> bool:
    """按桌面 txt 中的尺码表 HTML，把拼多多尺码表填写成同样的身高区间。"""
    ranges = _load_pdd_size_chart_ranges()
    try:
        await page.evaluate(
            """() => {
                const target = document.querySelector('#sizeTable')
                    || [...document.querySelectorAll('*')].find((el) => {
                        const text = el.innerText || '';
                        return text.includes('尺码表') && text.includes('尺码参数');
                    });
                if (target) target.scrollIntoView({ block: 'center', inline: 'nearest' });
            }"""
        )
        await page.wait_for_timeout(500)

        await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el?.innerText || el?.textContent || '').replace(/\\s+/g, '').trim();
                const clickElement = (target) => {
                    target.scrollIntoView({ block: 'center', inline: 'nearest' });
                    for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                        target.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                    }
                };
                const textWrappers = [...document.querySelectorAll('.CBX_textWrapper_5-188-0, [class*="CBX_textWrapper"]')]
                    .filter(visible);
                const isWrapperChecked = (wrapper) => {
                    const label = wrapper.closest('label[data-testid="beast-core-checkbox"]');
                    const input = label?.querySelector('input');
                    return label?.getAttribute('data-checked') === 'true'
                        || input?.checked === true
                        || /\\bactive\\b/.test(String(label?.className || ''));
                };
                const clickWrapperIfNeeded = (text, checked = true) => {
                    const freshWrappers = [...document.querySelectorAll('.CBX_textWrapper_5-188-0, [class*="CBX_textWrapper"]')]
                        .filter(visible);
                    const wrapper = freshWrappers.find((el) => textOf(el) === text)
                        || freshWrappers.find((el) => textOf(el).includes(text));
                    if (!wrapper) return false;
                    if (isWrapperChecked(wrapper) !== checked) {
                        clickElement(wrapper);
                    }
                    return true;
                };

                clickWrapperIfNeeded('身高(cm)', true);
                for (const text of ['体重(kg)', '衣长(cm)', '肩宽(cm)', '胸围(cm)', '袖长(cm)', '裤长(cm)', '臀围(cm)', '腰围(cm)']) {
                    clickWrapperIfNeeded(text, false);
                }
                clickWrapperIfNeeded('区间值', true);
                const syncWrapper = textWrappers.find((el) => textOf(el).includes('同步添加至') || textOf(el).includes('商品详情'));
                if (syncWrapper && !isWrapperChecked(syncWrapper)) {
                    clickElement(syncWrapper);
                }

                const root = document.querySelector('#sizeTable')
                    || [...document.querySelectorAll('*')].find((el) => {
                        const text = el.innerText || '';
                        return visible(el) && text.includes('尺码表') && text.includes('尺码参数');
                    });
                const scrollRoots = [
                    root,
                    ...(root ? [...root.querySelectorAll('*')] : []),
                ].filter((el) => el && el.scrollHeight > el.clientHeight + 5);
                for (const el of scrollRoots) {
                    el.scrollTop = 0;
                }
            }"""
        )
        await page.wait_for_timeout(1000)
        await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el?.innerText || el?.textContent || '').replace(/\\s+/g, '').trim();
                const wrapper = [...document.querySelectorAll('.CBX_textWrapper_5-188-0, [class*="CBX_textWrapper"]')]
                    .filter(visible)
                    .find((el) => textOf(el) === '区间值' || textOf(el).includes('区间值'));
                if (!wrapper) return false;
                const label = wrapper.closest('label[data-testid="beast-core-checkbox"]');
                const input = label?.querySelector('input');
                const checked = label?.getAttribute('data-checked') === 'true'
                    || input?.checked === true
                    || /\bactive\b/.test(String(label?.className || ''));
                if (!checked) {
                    wrapper.scrollIntoView({ block: 'center', inline: 'nearest' });
                    for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                        wrapper.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                    }
                }
                return true;
            }"""
        )
        await page.wait_for_timeout(800)
        try:
            await page.wait_for_function(
                """() => {
                    const groups = [...document.querySelectorAll('[class*="MmsUiInputGroup___outerWrapper"]')];
                    return groups.some((group) => {
                        const inputs = [...group.querySelectorAll('input[data-testid="beast-core-inputNumber-htmlInput"]')]
                            .filter((input) => !input.disabled);
                        return inputs.length >= 2;
                    });
                }""",
                timeout=5000,
            )
        except Exception as e:
            logger.warning(f"等待尺码表区间输入框出现超时: {e}")

        result = await page.evaluate(
            """({ranges}) => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el?.innerText || el?.textContent || '').replace(/\\s+/g, '').trim();
                const root = document.querySelector('#sizeTable')
                    || [...document.querySelectorAll('*')].find((el) => {
                        const text = el.innerText || '';
                        return visible(el) && text.includes('尺码表') && text.includes('尺码参数');
                    });
                if (!root) return { ok: false, reason: 'size table root not found' };

                const setValue = (input, value) => {
                    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
                    if (setter) setter.call(input, String(value));
                    else input.value = String(value);
                    input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                    input.dispatchEvent(new Event('blur', { bubbles: true }));
                };

                const sizeOfRow = (row) => {
                    const firstCell = row.querySelector('td');
                    const firstText = textOf(firstCell);
                    if (ranges[firstText]) return firstText;
                    const rowText = textOf(row);
                    const match = rowText.match(/^(80|90|100|110|120|130|140|150)(?!\\d)/);
                    return match ? match[1] : '';
                };

                const filled = new Set();
                const rows = [...root.querySelectorAll('tbody tr'), ...document.querySelectorAll('tbody tr')];
                for (const row of rows) {
                    const size = sizeOfRow(row);
                    if (!ranges[size]) continue;
                    const inputs = [...row.querySelectorAll(
                        '[class*="MmsUiInputGroup___outerWrapper"] input[data-testid="beast-core-inputNumber-htmlInput"]'
                    )].filter((input) => input.type !== 'checkbox' && !input.disabled);
                    if (inputs.length < 2) continue;
                    setValue(inputs[0], ranges[size][0]);
                    setValue(inputs[1], ranges[size][1]);
                    filled.add(`${size}:${ranges[size][0]}-${ranges[size][1]}`);
                }

                const groups = [...root.querySelectorAll('[class*="MmsUiInputGroup___outerWrapper"]')]
                    .filter(visible);
                const orderedSizes = Object.keys(ranges);
                groups.forEach((group, idx) => {
                    const size = orderedSizes[idx];
                    if (!size || [...filled].some((item) => item.startsWith(`${size}:`))) return;
                    const inputs = [...group.querySelectorAll('input[data-testid="beast-core-inputNumber-htmlInput"]')]
                        .filter((input) => !input.disabled);
                    if (inputs.length >= 2) {
                        setValue(inputs[0], ranges[size][0]);
                        setValue(inputs[1], ranges[size][1]);
                        filled.add(`${size}:${ranges[size][0]}-${ranges[size][1]}`);
                    }
                });

                const missing = Object.keys(ranges).filter((size) => {
                    return ![...filled].some((item) => item.startsWith(`${size}:`));
                });
                return { ok: missing.length === 0, filled: [...filled], missing };
            }""",
            arg={"ranges": ranges},
        )
        if result.get("ok"):
            logger.info(f"尺码表已按模板填写: {result.get('filled')}")
            return True
        logger.warning(f"尺码表填写不完整: {result}")
        return False
    except Exception as e:
        logger.warning(f"填写拼多多尺码表失败: {e}")
        return False


async def click_ai_use_immediately(page: Page):
    """步骤3：等待 AI 生成完成 → 点击"立即使用" """
    try:
        try:
            await page.wait_for_function(
                """() => (document.body?.innerText || '').includes('立即使用')""",
                timeout=30000,
            )
        except Exception:
            pass

        selectors = [
            'button:has-text("立即使用")',
            '[data-testid="beast-core-button"]:has-text("立即使用")',
            'xpath=//span[normalize-space(text())="立即使用"]',
            'xpath=//*[normalize-space(text())="立即使用"]',
        ]
        for selector in selectors:
            try:
                btn = page.locator(selector).first
                if await btn.count() > 0 and await btn.is_visible(timeout=1200):
                    await _hover_like_user(page, btn)
                    await btn.click(timeout=3000)
                    logger.info("已点击「立即使用」")
                    await wait_for_pdd_idle(page, timeout=8000)
                    return True
            except Exception:
                continue

        clicked = await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const target = [...document.querySelectorAll('button, span, div, a')]
                    .find((el) => visible(el) && (el.innerText || el.textContent || '').trim() === '立即使用');
                if (!target) return false;
                const clickable = target.closest('button, a, [role="button"]') || target;
                clickable.scrollIntoView({ block: 'center', inline: 'center' });
                for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                    clickable.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                }
                return true;
            }"""
        )
        if clicked:
            logger.info("已通过 DOM 兜底点击「立即使用」")
            await wait_for_pdd_idle(page, timeout=8000)
            return True
    except Exception as e:
        logger.warning(f"「立即使用」未出现: {e}")
    return False


async def click_next_step(page: Page):
    """步骤4：点击「下一步, 完善商品信息」，返回进入后的商品编辑页。"""

    async def wait_for_goods_edit_page(before_pages: list[Page]) -> Page | None:
        before_ids = {id(p) for p in before_pages}
        deadline = asyncio.get_running_loop().time() + 12000 / 1000
        while asyncio.get_running_loop().time() < deadline:
            pages = list(page.context.pages)
            new_pages = [p for p in pages if id(p) not in before_ids]
            candidates = new_pages + [page]
            for candidate in candidates:
                try:
                    url = candidate.url or ""
                    if "mms.pinduoduo.com/goods/goods_add" in url or (
                        "mms.pinduoduo.com/goods/" in url and "category" not in url
                    ):
                        await candidate.bring_to_front()
                        await wait_for_goods_form_ready(candidate)
                        logger.info(f"已进入拼多多商品编辑页: {url}")
                        return candidate
                except Exception:
                    continue
            await page.wait_for_timeout(500)
        return None

    try:
        selectors = [
            'button:has-text("下一步, 完善商品信息")',
            '[data-testid="beast-core-button"]:has-text("下一步, 完善商品信息")',
            'xpath=//span[normalize-space(text())="下一步, 完善商品信息"]',
            'xpath=//*[contains(normalize-space(.),"下一步") and contains(normalize-space(.),"完善商品信息")]',
        ]
        for selector in selectors:
            try:
                btn = page.locator(selector).first
                if await btn.count() == 0:
                    continue
                await btn.wait_for(state="visible", timeout=5000)
                await _hover_like_user(page, btn)
                before_pages = list(page.context.pages)
                try:
                    await btn.click(timeout=5000)
                except Exception:
                    await btn.click(force=True, timeout=5000)
                logger.info("已点击「下一步, 完善商品信息」")
                edit_page = await wait_for_goods_edit_page(before_pages)
                if edit_page:
                    return edit_page
                if "category" in page.url:
                    logger.warning("点击「下一步」后仍停留在分类页，也未检测到新商品编辑页")
                    return None
                return page
            except Exception:
                continue

        before_pages = list(page.context.pages)
        clicked = await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
                const target = [...document.querySelectorAll('button, span, div, a')]
                    .find((el) => visible(el) && textOf(el).includes('下一步') && textOf(el).includes('完善商品信息'))
                    || [...document.querySelectorAll('button, span, div, a')]
                        .find((el) => visible(el) && textOf(el).includes('下一步'));
                if (!target) return false;
                const clickable = target.closest('button, a, [role="button"]') || target;
                clickable.scrollIntoView({ block: 'center', inline: 'center' });
                for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                    clickable.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                }
                return true;
            }"""
        )
        if clicked:
            logger.info("已通过 DOM 兜底点击「下一步, 完善商品信息」")
            edit_page = await wait_for_goods_edit_page(before_pages)
            if edit_page:
                return edit_page
            if "category" in page.url:
                logger.warning("DOM 兜底点击「下一步」后仍停留在分类页，也未检测到新商品编辑页")
                return None
            return page
    except Exception as e:
        logger.warning(f"「下一步」未找到: {e}")
    return None


async def click_next_to_reveal_pdd_category(page: Page) -> Page | None:
    """分类区未渲染时先点一次下一步；有时拼多多会因此显示 AI 类目。"""
    before_pages = list(page.context.pages)
    selectors = [
        'button:has-text("下一步, 完善商品信息")',
        '[data-testid="beast-core-button"]:has-text("下一步, 完善商品信息")',
        'xpath=//span[normalize-space(text())="下一步, 完善商品信息"]',
        'xpath=//*[contains(normalize-space(.),"下一步") and contains(normalize-space(.),"完善商品信息")]',
    ]
    clicked = False
    for selector in selectors:
        try:
            btn = page.locator(selector).first
            if await btn.count() == 0 or not await btn.is_visible(timeout=1200):
                continue
            await _hover_like_user(page, btn)
            try:
                await btn.click(timeout=3000)
            except Exception:
                await btn.click(force=True, timeout=3000)
            clicked = True
            logger.info("分类未显示，已点击「下一步, 完善商品信息」触发类目渲染")
            break
        except Exception:
            continue

    if not clicked:
        try:
            clicked = bool(await page.evaluate(
                """() => {
                    const visible = (el) => {
                        if (!el) return false;
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
                    const target = [...document.querySelectorAll('button, span, div, a')]
                        .find((el) => visible(el) && textOf(el).includes('下一步') && textOf(el).includes('完善商品信息'))
                        || [...document.querySelectorAll('button, span, div, a')]
                            .find((el) => visible(el) && textOf(el).includes('下一步'));
                    if (!target) return false;
                    const clickable = target.closest('button, a, [role="button"]') || target;
                    clickable.scrollIntoView({ block: 'center', inline: 'center' });
                    for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                        clickable.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                    }
                    return true;
                }"""
            ))
            if clicked:
                logger.info("分类未显示，已通过 DOM 兜底点击「下一步」触发类目渲染")
        except Exception as e:
            logger.info(f"分类未显示时点击「下一步」触发失败: {e}")

    if not clicked:
        return None

    await page.wait_for_timeout(1800)
    candidates = [p for p in page.context.pages if id(p) not in {id(old) for old in before_pages}] + [page]
    for candidate in candidates:
        try:
            url = candidate.url or ""
            if "mms.pinduoduo.com/goods/goods_add" in url or (
                "mms.pinduoduo.com/goods/" in url and "category" not in url
            ):
                await candidate.bring_to_front()
                await wait_for_goods_form_ready(candidate)
                logger.info(f"点击下一步后已直接进入拼多多商品编辑页: {url}")
                return candidate
        except Exception:
            continue
    return None


async def confirm_pdd_category_selection(page: Page) -> bool:
    """确认拼多多分类弹窗里的当前选择。"""
    for selector in [
        '[data-tracking-click-viewid="cate_confirm"]',
        'button:has-text("确认")',
        'xpath=//button[.//span[normalize-space()="确认"]]',
    ]:
        try:
            btn = page.locator(selector).first
            if await btn.count() == 0 or not await btn.is_visible(timeout=1500):
                continue
            await btn.scroll_into_view_if_needed(timeout=3000)
            await btn.click(timeout=5000)
            logger.info("已点击分类「确认」")
            await wait_for_pdd_idle(page, timeout=8000)
            await page.wait_for_timeout(800)
            return True
        except Exception:
            continue

    try:
        clicked = await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                const target = [...document.querySelectorAll('button, [role="button"]')]
                    .find((el) => visible(el) && textOf(el) === '确认');
                if (!target) return false;
                target.scrollIntoView({ block: 'center', inline: 'center' });
                for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                    target.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                }
                return true;
            }"""
        )
        if clicked:
            logger.info("已通过 DOM 兜底点击分类「确认」")
            await wait_for_pdd_idle(page, timeout=8000)
            await page.wait_for_timeout(800)
            return True
    except Exception as e:
        logger.warning(f"DOM 兜底点击分类「确认」失败: {e}")

    logger.warning("分类「确认」按钮未找到")
    return False


async def search_and_select_pdd_category(page: Page, category_text: str = PINDUODUO_DEFAULT_CATEGORY) -> bool:
    """最近使用分类不存在时，通过关键词搜索并选择分类。"""
    try:
        search_input = page.locator(
            'input[data-tracking-viewid="key_words_search"], input[placeholder="请输入关键词搜索分类"]'
        ).first
        await search_input.wait_for(state="visible", timeout=8000)
        await search_input.click(timeout=3000)
        await search_input.fill("")
        await search_input.fill(category_text)
        logger.info(f"已搜索分类: {category_text}")

        await page.wait_for_function(
            """(target) => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                const normalizedTarget = target.replace(/\\s+/g, '');
                return [...document.querySelectorAll('li[class*="SPP_searchItem"], [class*="SPP_searchItem"]')]
                    .some((el) => visible(el) && textOf(el).includes(normalizedTarget));
            }""",
            arg=category_text,
            timeout=8000,
        )

        clicked = await page.evaluate(
            """(target) => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                const normalizedTarget = target.replace(/\\s+/g, '');
                const candidates = [...document.querySelectorAll('li[class*="SPP_searchItem"], [class*="SPP_searchItem"]')]
                    .filter((el) => visible(el));
                const targetEl = candidates.find((el) => textOf(el).includes(normalizedTarget)) || candidates[0];
                if (!targetEl) return false;
                targetEl.scrollIntoView({ block: 'center', inline: 'center' });
                for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                    targetEl.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                }
                return true;
            }""",
            category_text,
        )
        if not clicked:
            logger.warning(f"搜索分类结果未点击成功: {category_text}")
            return False

        logger.info(f"已选择搜索分类: {category_text}")
        return await confirm_pdd_category_selection(page)
    except Exception as e:
        logger.warning(f"搜索选择分类失败: {e}")
        return False


async def get_pdd_category_state(page: Page, category_text: str = PINDUODUO_DEFAULT_CATEGORY) -> dict:
    """读取拼多多分类页当前选中状态。"""
    if "category" not in page.url:
        return {"ok": True, "selectedText": "", "notCategoryPage": True}
    try:
        return await page.evaluate(
            """(targetCategory) => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                const selectedRoot = document.querySelector('#selectedCateId');
                const checked = selectedRoot?.querySelector('[class*="checked"], [data-tracking-viewid="choose_cate"]');
                const selectedText = checked
                    ? textOf(checked)
                    : (selectedRoot && visible(selectedRoot) ? textOf(selectedRoot) : "");
                const normalizeCategory = (text) => String(text || '')
                    .replace(/[\\s>＞/／\\\\]+/g, '')
                    .trim();
                const normalizedSelected = normalizeCategory(selectedText);
                const normalizedTarget = normalizeCategory(targetCategory);
                const ok = normalizedSelected.includes(normalizedTarget);
                const chooseButton = [...document.querySelectorAll('button, [role="button"]')]
                    .some((el) => visible(el) && textOf(el).includes('选择分类'));
                const manualButton = [...document.querySelectorAll('button, [role="button"]')]
                    .some((el) => visible(el) && textOf(el).includes('手动选择商品分类'));
                const viewMoreButton = [...document.querySelectorAll('button, [role="button"]')]
                    .some((el) => visible(el) && textOf(el).includes('查看更多推荐'));
                return { ok, selectedText, normalizedSelected, normalizedTarget, chooseButton, manualButton, viewMoreButton };
            }""",
            category_text,
        )
    except Exception as e:
        logger.warning(f"读取拼多多分类状态失败: {e}")
        return {"ok": False, "selectedText": ""}


async def select_pdd_recent_category(page: Page, category_text: str = PINDUODUO_DEFAULT_CATEGORY) -> bool:
    """校验/修正拼多多分类：必须命中默认童装套装类目，避免 AI 误判到汉服等类目。"""
    try:
        if "category" not in page.url:
            return True

        captcha_result = await pause_on_pdd_captcha(page, "选择类目前")
        if captcha_result:
            return False
        try:
            await page.wait_for_function(
                """() => {
                    const text = document.body?.innerText || '';
                    const hasConfirmText = text.includes('确认发布该类商品');
                    const hasPrimaryButton = [...document.querySelectorAll('button')].some((button) => {
                        const className = String(button.className || '');
                        const rect = button.getBoundingClientRect();
                        return className.includes('BTN_primary_5-188') && rect.width > 0 && rect.height > 0;
                    });
                    return hasConfirmText || hasPrimaryButton;
                }""",
                timeout=10000,
            )
        except Exception:
            pass

        direct_clicked = await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el.innerText || el.textContent || '')
                    .replace(/\\s+/g, ' ')
                    .trim();
                const clickElement = (el) => {
                    el.scrollIntoView({block: 'center', inline: 'nearest'});
                    const rect = el.getBoundingClientRect();
                    for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                        el.dispatchEvent(new MouseEvent(type, {
                            bubbles: true,
                            cancelable: true,
                            clientX: rect.x + rect.width / 2,
                            clientY: rect.y + rect.height / 2,
                            view: window,
                        }));
                    }
                };
                const recent = [...document.querySelectorAll('div,span,button,a,li')]
                    .filter(visible)
                    .find((el) => {
                        const text = textOf(el);
                        return text.includes('童装/婴儿装/亲子装')
                            && text.includes('套装')
                            && !text.includes('请选择');
                    });
                if (recent) clickElement(recent);
                const button = [...document.querySelectorAll('button,a,[role="button"],span')]
                    .filter(visible)
                    .find((el) => {
                        const text = textOf(el).replace(/\\s+/g, '');
                        return text.includes('确认发布该类商品') || text === '下一步';
                    }) || [...document.querySelectorAll('button')]
                    .filter(visible)
                    .find((el) => {
                        const className = String(el.className || '');
                        const rect = el.getBoundingClientRect();
                        return className.includes('BTN_primary_5-188') && rect.y > 400;
                    });
                if (!button) return false;
                clickElement(button.closest('button,a,[role="button"]') || button);
                return true;
            }"""
        )
        if direct_clicked:
            logger.info("已按最近使用类目直接确认发布该类商品")
            captcha_result = await pause_on_pdd_captcha(page, "确认发布该类商品后")
            if captcha_result:
                return False
            await wait_for_pdd_idle(page, timeout=8000)
            await page.wait_for_timeout(1200)
            for candidate in reversed(page.context.pages):
                if not candidate.is_closed() and "goods_add/index" in (candidate.url or ""):
                    await candidate.bring_to_front()
                    return True
            return True

        category_state = await get_pdd_category_state(page, category_text)

        selected_text = str(category_state.get("selectedText") or "")
        if category_state.get("ok"):
            logger.info(f"平台分类已是目标童装套装类目，无需修改: {selected_text}")
            return True

        if selected_text:
            logger.info(f"平台当前分类不是目标童装套装类目，准备手动修正: {selected_text[:120]}")

        opened_modal = False
        choose_btn = page.locator('[data-tracking-viewid="choose_cate_new"], button:has-text("选择分类")').first
        if await choose_btn.count() > 0:
            try:
                if await choose_btn.is_visible(timeout=1200):
                    await choose_btn.scroll_into_view_if_needed(timeout=3000)
                    await choose_btn.click(timeout=5000)
                    logger.info("已点击「选择分类」")
                    opened_modal = True
            except Exception as e:
                logger.info(f"「选择分类」按钮不可用，改走推荐分类修正: {e}")

        if not opened_modal:
            view_more = page.locator('[data-tracking-viewid="view_more_recommendations"], button:has-text("查看更多推荐")').first
            try:
                if await view_more.count() > 0 and await view_more.is_visible(timeout=2000):
                    await view_more.scroll_into_view_if_needed(timeout=3000)
                    await view_more.click(timeout=5000)
                    logger.info("已点击「查看更多推荐」")
                    await page.wait_for_timeout(500)
            except Exception as e:
                logger.info(f"「查看更多推荐」点击失败或不存在: {e}")

            manual_btn = page.locator(
                '[data-tracking-viewid="manually_select_product_category"], button:has-text("手动选择商品分类")'
            ).first
            try:
                await manual_btn.wait_for(state="visible", timeout=8000)
                await manual_btn.scroll_into_view_if_needed(timeout=3000)
                await manual_btn.click(timeout=5000)
                logger.info("已点击「手动选择商品分类」")
                opened_modal = True
            except Exception as e:
                logger.warning(f"未能打开手动分类弹窗: {e}")
                return False

        try:
            await page.wait_for_function(
                """(target) => {
                    const visible = (el) => {
                        if (!el) return false;
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                    return [...document.querySelectorAll('.always-use-v3 .choose-category, [data-tracking-viewid="alwaysuse"]')]
                        .some((el) => visible(el) && textOf(el).includes(target.replace(/\\s+/g, '')));
                }""",
                arg=category_text,
                timeout=3000,
            )

            clicked = await page.evaluate(
                """(target) => {
                    const visible = (el) => {
                        if (!el) return false;
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                    const normalizedTarget = target.replace(/\\s+/g, '');
                    const candidates = [...document.querySelectorAll('.always-use-v3 .choose-category, [data-tracking-viewid="alwaysuse"]')]
                        .filter((el) => visible(el));
                    const targetEl = candidates.find((el) => textOf(el).includes(normalizedTarget)) || candidates[0];
                    if (!targetEl) return false;
                    targetEl.scrollIntoView({ block: 'center', inline: 'center' });
                    for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                        targetEl.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                    }
                    return true;
                }""",
                category_text,
            )
            if clicked:
                logger.info(f"已选择最近使用分类: {category_text}")
                return await confirm_pdd_category_selection(page)
        except Exception:
            logger.info("最近使用分类不存在，改用关键词搜索分类")

        return await search_and_select_pdd_category(page, category_text)
    except Exception as e:
        logger.warning(f"选择最近使用分类失败: {e}")
        return False


async def wait_for_one_key_reuse_applied(page: Page, timeout: int = 45000) -> bool:
    """Wait until PDD one-key reuse has visibly finished applying attributes."""
    try:
        await page.wait_for_timeout(2500)
        await page.wait_for_function(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                const nodes = [...document.querySelectorAll('button, a, [role="button"], span, div')]
                    .filter(visible);
                const bodyText = textOf(document.body);

                const loadingWords = ['复用中', '加载中', '保存中', '处理中', '请稍候'];
                const stillLoading = nodes.some((el) => loadingWords.some((word) => textOf(el).includes(word)));
                if (stillLoading) return false;

                const successWords = ['复用成功', '已复用', '应用成功', '预填成功', '填充成功'];
                if (successWords.some((word) => bodyText.includes(word))) return true;

                const reuseButtons = nodes.filter((el) => {
                    const text = textOf(el);
                    return text === '一键复用'
                        || text === '立即复用'
                        || text === '复用'
                        || text.includes('一键复用')
                        || text.includes('立即复用');
                });
                const activeReuseButton = reuseButtons.some((el) => {
                    const clickable = el.closest('button,a,[role="button"]') || el;
                    const className = String(clickable.className || '');
                    const disabled = Boolean(clickable.disabled)
                        || clickable.getAttribute('aria-disabled') === 'true'
                        || /disabled|loading/.test(className.toLowerCase());
                    return visible(clickable) && !disabled;
                });

                const formItems = [...document.querySelectorAll(
                    '[data-testid="beast-core-form-item"], [class*="Form_item"], [class*="form_item"]'
                )].filter(visible);
                const filledControls = [...document.querySelectorAll('input:not([type="hidden"]), textarea')]
                    .filter((el) => visible(el) && String(el.value || '').trim().length > 0);

                if (!activeReuseButton && formItems.length >= 3) return true;
                if (filledControls.length >= 3) return true;
                return false;
            }""",
            timeout=timeout,
        )
        logger.info("一键复用结果已生效")
        return True
    except Exception as e:
        logger.warning(f"等待一键复用结果生效超时，改走手动属性兜底: {e}")
        return False


async def try_one_key_reuse(page: Page):
    """步骤5：等待复用按钮出现，存在则点击。"""
    await wait_for_goods_form_ready(page, timeout=30000)
    reuse_texts = ["一键复用", "立即复用", "复用"]
    try:
        await page.wait_for_function(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const nodes = [...document.querySelectorAll('button, a, span, div')].filter(visible);
                return nodes.some((el) => {
                    const text = (el.innerText || el.textContent || '').replace(/\\s+/g, '').trim();
                    return text === '一键复用'
                        || text === '立即复用'
                        || text === '复用'
                        || text.includes('一键复用')
                        || text.includes('立即复用');
                });
            }""",
            timeout=90000,
        )
    except Exception as e:
        logger.warning(f"等待「一键复用/立即复用」按钮超时，进入手动属性填写: {e}")

    for text in reuse_texts:
        for selector in [
            f'button:has-text("{text}")',
            f'[data-testid="beast-core-button"]:has-text("{text}")',
            f'xpath=//span[normalize-space(text())="{text}"]',
            f'xpath=//*[normalize-space(text())="{text}"]',
        ]:
            try:
                btn = page.locator(selector).first
                if await btn.count() == 0 or not await btn.is_visible(timeout=1200):
                    continue
                await btn.scroll_into_view_if_needed(timeout=3000)
                await btn.click(timeout=3000)
                logger.info(f"已点击「{text}」")
                await wait_for_pdd_idle(page, timeout=8000)
                return await wait_for_one_key_reuse_applied(page)
            except Exception:
                continue

    try:
        clicked_text = await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const targets = ['一键复用', '立即复用', '复用'];
                const nodes = [...document.querySelectorAll('button, a, span, div')].filter(visible);
                for (const node of nodes) {
                    const text = (node.innerText || node.textContent || '').replace(/\\s+/g, '').trim();
                    if (!targets.some((target) => text === target || text.includes(target))) continue;
                    const clickable = node.closest('button,a,[role=button]') || node;
                    clickable.scrollIntoView({block: 'center', inline: 'center'});
                    for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
                        clickable.dispatchEvent(new MouseEvent(type, {bubbles: true, cancelable: true, view: window}));
                    }
                    return text;
                }
                return '';
            }"""
        )
        if clicked_text:
            logger.info(f"已通过 JS 点击「{clicked_text}」")
            await wait_for_pdd_idle(page, timeout=8000)
            return await wait_for_one_key_reuse_applied(page)
    except Exception as e:
        logger.info(f"JS 点击「一键复用/立即复用」失败: {e}")

    logger.info("未找到「一键复用/立即复用」按钮，进入手动属性填写")
    return False


async def fill_attributes_fuzzy(page: Page, attrs: dict):
    """步骤6：Form_item 模糊匹配 label → 点击输入框 → 逐字键入 → 回车选中"""
    if not attrs:
        return 0

    if not await wait_for_pdd_property_rows_ready(page, timeout=15000):
        logger.info("未检测到拼多多商品属性区，跳过普通属性填写")
        return 0

    logger.info(f"填写商品属性: {list(attrs.keys())}")
    filled_count = 0
    for attr_name, attr_value in attrs.items():
        if not attr_value:
            continue
        try:
            # 先按采集字段和拼多多页面字段对照表匹配 label，再找 input。
            row = None
            matched_label = ""
            for label_name in _pdd_attr_label_candidates(str(attr_name)):
                row = await _find_pdd_property_control(page, [label_name])
                if row:
                    matched_label = label_name
                    break
            if not row:
                logger.warning(f"  属性「{attr_name}」输入框未找到，已尝试: {_pdd_attr_label_candidates(str(attr_name))}")
                continue

            filled = False
            for value in _pdd_attr_value_candidates(str(attr_name), matched_label, str(attr_value)):
                try:
                    await row.scroll_into_view_if_needed(timeout=3000)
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
                    await page.keyboard.type(str(value), delay=50)
                    await page.wait_for_timeout(400)

                    exact = page.locator(
                        f'xpath=//li[@role="option" and not(@data-disabled="true")][.//div[normalize-space()="{value}"]]'
                    ).first
                    if await exact.is_visible(timeout=1000):
                        await exact.click()
                        filled = True
                    else:
                        fuzzy = page.locator(
                            f'xpath=//li[@role="option" and not(@data-disabled="true")][.//div[contains(normalize-space(),"{value}")]]'
                        ).first
                        if await fuzzy.is_visible(timeout=800):
                            await fuzzy.click()
                            filled = True
                        else:
                            await page.keyboard.press("Enter")
                            await page.wait_for_timeout(200)
                            await page.keyboard.press("Enter")
                            await page.wait_for_timeout(200)
                            filled = bool((await row.evaluate("el => el.value || ''")).strip())

                    if filled:
                        logger.info(f"  属性「{attr_name}」按「{matched_label}」填写: {value}")
                        filled_count += 1
                        await page.wait_for_timeout(400)
                        break
                except Exception as e:
                    logger.warning(f"  属性「{attr_name}」候选「{value}」填写失败: {e}")
            if not filled:
                logger.warning(f"  属性「{attr_name}」未能按「{matched_label}」填入候选值: {_pdd_attr_value_candidates(str(attr_name), matched_label, str(attr_value))}")
        except Exception as e:
            logger.warning(f"  属性「{attr_name}」填写失败: {e}")
    return filled_count


def _pdd_pants_length_value(item: dict) -> str:
    """拼多多「下装长」使用的是短款/五分/七分/九分/长款，不接受短裤/长裤。"""
    attrs = item.get("attrs", {}) or {}
    parts = [
        attrs.get("下装长", ""),
        attrs.get("裤长", ""),
        attrs.get("下装长度", ""),
        item.get("title", ""),
        item.get("sale_title", ""),
        item.get("name", ""),
    ]
    text = " ".join(str(part or "") for part in parts)
    if "五分" in text:
        return "五分"
    if "七分" in text:
        return "七分"
    if "九分" in text:
        return "九分"
    if any(keyword in text for keyword in ["长款", "长裤", "阔腿裤", "拖地裤"]):
        return "长款"
    if any(keyword in text for keyword in ["短款", "短裤", "短裙", "花苞裤"]):
        return "短款"
    return "短款"


def _pdd_important_attr_value(attr_name: str, item: dict) -> str:
    """拼多多关键属性兜底值：有采集数据用采集数据，没有就用安全兜底值。"""
    attrs = item.get("attrs", {}) or {}

    if attr_name == "下装长":
        return _pdd_pants_length_value(item)

    direct = attrs.get(attr_name, "")
    if direct:
        return str(direct)

    if attr_name == "面料俗称":
        return str(item.get("fabric") or attrs.get("面料") or attrs.get("材质") or "棉")

    if attr_name in {"材质", "面料材质"}:
        return str(attrs.get("材质") or attrs.get("材质成分") or attrs.get("面料") or item.get("fabric") or "棉")

    if attr_name in {"成分含量", "材质成分含量", "面料成分含量"}:
        return str(attrs.get("成分含量") or attrs.get("材质成分含量") or attrs.get("面料成分含量") or "100%")

    if attr_name == "适用性别":
        text = str(attrs.get("适用性别", ""))
        if "女" in text:
            return "女"
        if "男" in text:
            return "男"

    if attr_name == "件数":
        return str(attrs.get("件数") or "两件套")

    if attr_name == "袖长":
        return str(attrs.get("袖长") or "短袖")

    if attr_name == "安全等级":
        return str(attrs.get("安全等级") or "B类")

    return "其他"


def _pdd_critical_attr_candidates(attr_name: str, item: dict) -> list[str]:
    """关键属性按字段给多个候选，适配拼多多下拉框和动态新增字段。"""
    primary = _pdd_important_attr_value(attr_name, item)
    candidates = [primary]
    if attr_name == "面料俗称":
        candidates.extend(["棉", "棉布", "其它", "其他"])
    elif attr_name in {"材质", "面料材质"}:
        candidates.extend(["棉", "棉纤维", "其他", "其它"])
    elif attr_name in {"成分含量", "材质成分含量", "面料成分含量"}:
        candidates.extend(["100%", "95%以上", "90%(含)-95%(不含)", "其他", "其它"])
    elif attr_name == "下装长":
        candidates.extend(["短款", "五分", "七分", "九分", "长款"])
    elif primary == "其他":
        candidates.append("其它")
    elif primary == "其它":
        candidates.append("其他")
    else:
        candidates.extend(["其他", "其它"])

    result: list[str] = []
    seen: set[str] = set()
    for value in candidates:
        value = str(value or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


async def _get_pdd_important_attr_states(page: Page) -> list[dict]:
    """读取拼多多属性区所有关键属性：重要、星号必填、或已有错误提示的空字段。"""
    try:
        return await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const textOf = (el) => String(el?.innerText || el?.textContent || '').replace(/\\s+/g, '').trim();
                const propertyRoot = document.querySelector('.goods-propertys')
                    || [...document.querySelectorAll('[class*="propertys-area"], [class*="property"]')]
                        .find((el) => visible(el) && textOf(el).includes('填写率'));
                if (!propertyRoot) return [];
                let rows = [...propertyRoot.querySelectorAll('[data-testid="beast-core-form-item"]')].filter(visible);
                if (!rows.length) {
                    rows = [...propertyRoot.querySelectorAll('[class*="Form_item"], [class*="form_item"]')]
                        .filter((el) => {
                            if (!visible(el)) return false;
                            const cls = String(el.className || '');
                            return /(Form_item|form_item)/.test(cls)
                                && !/(Form_itemLabel|Form_itemWrapper|Form_itemContent|Form_itemExtra|Form_itemError|form_item_label|form_item_wrapper|form_item_content)/.test(cls);
                        });
                }
                const seen = new Set();
                return rows.map((row) => {
                    const rowKey = row.id || row.getAttribute('data-volta') || textOf(row).slice(0, 120);
                    if (seen.has(rowKey)) return null;
                    seen.add(rowKey);

                    const rowText = textOf(row);
                    const label = row.querySelector('label[class*="Form_itemLabelContent"], [class*="Form_itemLabelContent"], label')
                        || row.querySelector('[class*="Form_itemLabel"]');
                    const labelText = textOf(label);
                    const hasImportant = labelText.includes('重要') || rowText.includes('重要');
                    const hasRequired = Boolean(row.querySelector('[class*="Form_itemRequired"]'))
                        || labelText.includes('*')
                        || /^\\*/.test(rowText);
                    const hasError = Boolean(row.querySelector('[class*="property-item-error"], [class*="Form_itemError"], [class*="form_item_error"]'))
                        || /不能为空|请选择|必填|请填写/.test(rowText);
                    if (!hasImportant && !hasRequired && !hasError) return null;

                    let attrName = labelText
                        .replace(/重要/g, '')
                        .replace(/\\*/g, '')
                        .trim();
                    if (!attrName) {
                        const parts = [...(label || row).querySelectorAll('span, div')]
                            .map(textOf)
                            .filter(Boolean)
                            .filter((text) => text !== '重要' && text !== '*');
                        attrName = parts.find((text) => text.length <= 20 && !/不能为空|请选择|必填|请填写/.test(text)) || '';
                    }
                    if (!attrName) {
                        attrName = rowText
                            .replace(/重要/g, '')
                            .replace(/\\*/g, '')
                            .replace(/不能为空|请选择|必填|请填写/g, '')
                            .slice(0, 20)
                            .trim();
                    }

                    const content = row.querySelector('[class*="Form_itemWrapper"], [class*="Form_itemContentBody"], [class*="Form_itemContent"], [class*="form_item_content"]') || row;
                    const contentText = textOf(content)
                        .replace(labelText, '')
                        .replace('重要', '')
                        .replace(/\\*/g, '')
                        .replace(/不能为空|请选择|必填|请填写/g, '')
                        .trim();
                    const inputs = [...row.querySelectorAll('input, textarea')];
                    const values = inputs
                        .map(input => (input.value || '').trim())
                        .filter((value) => value && value !== '请选择' && value !== '请输入');
                    const tags = [...row.querySelectorAll('[data-testid="beast-core-tagGroup-tag"], [class*="TagGroup_label"]')]
                        .map(textOf)
                        .filter(Boolean);
                    const hasVisibleValue = values.length > 0 || tags.length > 0;
                    const placeholderOnly = !contentText
                        || contentText === '请选择'
                        || contentText === '请输入'
                        || contentText === attrName
                        || /^请选择/.test(contentText);
                    const empty = !hasVisibleValue && (placeholderOnly || hasError || hasRequired || hasImportant);
                    return {
                        attrName,
                        rowId: row ? row.id : '',
                        text: rowText.slice(0, 500),
                        values,
                        tags,
                        empty,
                        hasImportant,
                        hasRequired,
                        hasError,
                    };
                }).filter(Boolean);
            }"""
        )
    except Exception as e:
        logger.warning(f"读取拼多多关键属性失败: {e}")
        return []


async def _fill_pdd_attribute_candidates(page: Page, attr_name: str, candidates: list[str]) -> bool:
    """按候选值填写拼多多属性；候选都失败时选择第一个可用选项。"""
    inp = await _find_pdd_property_control(page, [attr_name])
    if not inp:
        logger.warning(f"  关键属性「{attr_name}」输入框未找到")
        return False

    option_panel = page.locator('xpath=//div[@data-testid="beast-core-portal" or contains(@class,"ST_dropdown")]')

    for value in candidates:
        if not value:
            continue
        try:
            await inp.scroll_into_view_if_needed()
            await inp.click(force=True, timeout=3000)
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.keyboard.type(str(value), delay=40)
            await page.wait_for_timeout(600)

            exact = page.locator(
                f'xpath=//li[@role="option" and not(@data-disabled="true")][.//div[normalize-space()="{value}"]]'
            ).first
            if await exact.is_visible(timeout=1200):
                await exact.click()
                logger.info(f"  关键属性「{attr_name}」→ {value}")
                await page.wait_for_timeout(500)
                return True

            fuzzy = page.locator(
                f'xpath=//li[@role="option" and not(@data-disabled="true")][.//div[contains(normalize-space(),"{value}")]]'
            ).first
            if await fuzzy.is_visible(timeout=800):
                await fuzzy.click()
                logger.info(f"  关键属性「{attr_name}」模糊选择 → {value}")
                await page.wait_for_timeout(500)
                return True

            await page.keyboard.press("Enter")
            await page.wait_for_timeout(300)
            if (await inp.evaluate("el => el.value || ''")).strip():
                logger.info(f"  关键属性「{attr_name}」输入 → {value}")
                return True
        except Exception as e:
            logger.warning(f"  关键属性「{attr_name}」候选「{value}」失败: {e}")

    try:
        await inp.click(force=True, timeout=3000)
        await page.wait_for_timeout(500)
        first = option_panel.locator('xpath=.//li[@role="option" and not(@data-disabled="true")]').first
        if await first.is_visible(timeout=1500):
            text = (await first.inner_text()).strip()
            await first.click()
            logger.info(f"  关键属性「{attr_name}」兜底选择第一个选项: {text}")
            await page.wait_for_timeout(500)
            return True
    except Exception as e:
        logger.warning(f"  关键属性「{attr_name}」兜底选择失败: {e}")

    return False


async def fill_pdd_important_attributes_fallback(page: Page, item: dict):
    """循环补齐拼多多关键属性；填一个字段后可能动态新增新的必填字段。"""
    await wait_for_pdd_property_rows_ready(page, timeout=15000)
    saw_states = False
    for round_no in range(1, 6):
        states = await _get_pdd_important_attr_states(page)
        empty_states = [s for s in states if s.get("empty", True)]
        if states:
            saw_states = True
        if not empty_states:
            if not saw_states:
                logger.warning("未检测到拼多多关键属性标签，按当前类目无需关键属性处理并继续提交")
            return True

        logger.info(f"第 {round_no} 轮检测到拼多多待填关键属性: {[s.get('attrName') for s in empty_states]}")
        filled_any = False
        for state in empty_states:
            attr_name = state.get("attrName", "")
            if not attr_name:
                continue
            candidates = _pdd_critical_attr_candidates(attr_name, item)
            if await _fill_pdd_attribute_candidates(page, attr_name, candidates):
                filled_any = True
                await page.wait_for_timeout(900)

        if not filled_any:
            break
        await page.wait_for_timeout(1200)

    remaining = [s for s in await _get_pdd_important_attr_states(page) if s.get("empty", True)]
    if remaining:
        logger.warning(f"拼多多关键属性仍未填完整，停止提交: {[s.get('attrName') for s in remaining]}")
        return False
    return True


async def wait_for_sku_color_pdd(page: Page, color: str):
    """Wait until PDD accepts a color value and rebuilds the SKU area."""
    await page.wait_for_function(
        """(color) => {
            const root = document.querySelector('#goods-spec-sku');
            if (!root) return false;
            const inputs = [...root.querySelectorAll('input')];
            const hasInputValue = inputs.some((input) => String(input.value || '').trim() === color);
            const hasRenderedText = String(root.innerText || root.textContent || '').includes(color);
            return hasInputValue || hasRenderedText;
        }""",
        arg=color,
        timeout=10000,
    )
    await page.wait_for_timeout(1800)


async def _pdd_color_sku_file_index(page: Page, color: str) -> dict:
    return await page.evaluate(
        """(color) => {
            const root = document.querySelector('#goods-spec-sku');
            if (!root) return {status: 'no-root', index: -1};
            const textOf = (el) => String(el?.innerText || el?.textContent || '')
                .replace(/\\s+/g, ' ')
                .trim();
            const rows = [...root.querySelectorAll('.new-spec-single-color')];
            const row = rows.find((candidate) => {
                return [...candidate.querySelectorAll('input')]
                    .some((input) => String(input.value || '').trim() === color);
            });
            if (!row) return {status: 'row-not-found', index: -1};
            const file = row.querySelector('input[type="file"][accept*="image"]');
            if (!file) return {status: 'already-uploaded-or-no-input', index: -1, rowText: textOf(row)};
            const files = [...root.querySelectorAll('input[type="file"][accept*="image"]')];
            return {status: 'ok', index: files.indexOf(file), rowText: textOf(row)};
        }""",
        color,
    )


async def upload_color_sku_image_pdd(page: Page, color: str, img_file: str) -> bool:
    if not os.path.isfile(img_file):
        logger.warning(f"  SKU image not found for {color}: {img_file}")
        return False
    try:
        await page.locator("#goods-spec-sku").scroll_into_view_if_needed(timeout=5000)
    except Exception:
        pass

    info: dict = {}
    for _ in range(15):
        info = await _pdd_color_sku_file_index(page, color)
        if info.get("status") == "ok" and info.get("index", -1) >= 0:
            break
        if info.get("status") == "already-uploaded-or-no-input":
            logger.info(f"  SKU image already present for {color}: {info.get('rowText', '')}")
            return True
        await page.wait_for_timeout(500)

    if info.get("status") != "ok" or info.get("index", -1) < 0:
        logger.warning(f"  SKU upload input not found for {color}: {info}")
        return False

    file_input = page.locator('#goods-spec-sku input[type="file"][accept*="image"]').nth(info["index"])
    await file_input.set_input_files(img_file)
    await page.wait_for_timeout(3000)
    logger.info(f"  SKU {color} <- {os.path.basename(img_file)} (color row input {info['index']})")
    return True


async def fill_colors_pdd(page: Page, colors: list[str], sku_files: list[str] | None = None):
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
                    inp = page.locator(
                        'xpath=(//div[contains(@class,"new-color-standard")]//input[@placeholder="选择或输入主色"])[last()]'
                    ).first
                    await inp.wait_for(state="visible", timeout=5000)

            if not inp:
                logger.warning(f"  颜色 {i+1}「{color_name}」输入框未找到")
                continue

            await inp.click(force=True)
            await page.wait_for_timeout(200)
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.keyboard.type(color_name, delay=40)
            await page.keyboard.press("Enter")
            await wait_for_sku_color_pdd(page, color_name)
            if sku_files and i < len(sku_files):
                await upload_color_sku_image_pdd(page, color_name, sku_files[i])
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
        uploaded_by_color_row = await upload_color_sku_image_pdd(page, color_name, img_file)
        if uploaded_by_color_row:
            if not await wait_for_sku_image_count(page, i + 1):
                logger.warning(f"  SKU image preview not confirmed for {color_name}, continuing")
            continue
        if not os.path.isfile(img_file):
            logger.warning(f"  SKU 图片不存在: {img_file}")
            continue
        try:
            previews = page.locator(
                'xpath=//div[contains(@class,"new-color-standard")]//span[contains(@class,"sku-preview-img")]'
            )
            preview_count = await previews.count()
            if preview_count == 0:
                logger.warning(f"  SKU「{color_name}」图片格未找到")
                continue
            preview = previews.nth(i) if i < preview_count else previews.first
            await preview.wait_for(state="visible", timeout=5000)

            uploaded = await _choose_files_from_pdd_upload_button(
                page,
                preview,
                [img_file],
                f"SKU「{color_name}」",
            )
            if not uploaded:
                sku_inputs = page.locator(
                    'xpath=//div[contains(@class,"new-color-standard")]//input[@type="file" and contains(@accept,"image")]'
                )
                input_count = await sku_inputs.count()
                if input_count:
                    file_input = sku_inputs.nth(i) if i < input_count else sku_inputs.first
                else:
                    file_input = page.locator('input[type="file"][accept*="image"]').last
                await file_input.wait_for(state="attached", timeout=5000)
                await file_input.set_input_files(img_file)
                uploaded = True
                logger.info(f"  SKU「{color_name}」已通过 input 兜底上传 {os.path.basename(img_file)}")

            if uploaded:
                logger.info(f"  SKU「{color_name}」← {os.path.basename(img_file)}")
                if not await wait_for_sku_image_count(page, i + 1):
                    logger.warning(f"  SKU「{color_name}」图片预览未确认，继续后续流程")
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
    """步骤10：库存100、拼单价39、单买价40"""
    logger.info("填写价格库存...")
    try:
        stock_inp = page.locator('xpath=//input[@placeholder="库存"]').first
        if await stock_inp.is_visible(timeout=3000):
            await stock_inp.click()
            await stock_inp.fill("")
            await page.keyboard.type(PINDUODUO_DEFAULT_STOCK, delay=30)
            logger.info(f"  库存: {PINDUODUO_DEFAULT_STOCK}")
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
            await wait_for_pdd_idle(page, timeout=5000)
    except Exception as e:
        logger.warning(f"价格库存填写异常: {e}")


async def patch_table_prices(page: Page, colors_count: int, sizes_count: int):
    try:
        await page.wait_for_timeout(2500)
        result = await page.evaluate(
            """({firstPrice, colorsCount, sizesCount}) => {
                const root = document.querySelector('#goods-spec-sku') || document.body;
                const setValue = (input, value) => {
                    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
                    if (setter) setter.call(input, value);
                    else input.value = value;
                    input.dispatchEvent(new Event('input', {bubbles: true}));
                    input.dispatchEvent(new Event('change', {bubbles: true}));
                    input.dispatchEvent(new Event('blur', {bubbles: true}));
                };
                const textOf = (el) => String(el?.innerText || el?.textContent || '')
                    .replace(/\\s+/g, ' ')
                    .trim();
                const rowInputs = (row) => [...row.querySelectorAll('input')]
                    .filter((input) => input.type !== 'file' && input.type !== 'checkbox' && !input.disabled);
                const rows = [...root.querySelectorAll('tbody tr, tr')]
                    .map((row, index) => ({index, row, text: textOf(row), inputs: rowInputs(row)}))
                    .filter((item) => item.inputs.length >= 3)
                    .filter((item) => !/[0-9]+\\s*～/.test(item.text));
                const skuRows = rows.filter((item) => {
                    const values = item.inputs.slice(0, 3).map((input) => String(input.value || '').trim());
                    return values.length >= 3
                        && /^\\d+$/.test(values[0])
                        && /^\\d+(\\.\\d+)?$/.test(values[1])
                        && /^\\d+(\\.\\d+)?$/.test(values[2]);
                });
                const step = Math.max(Number(sizesCount) || 1, 1);
                const targets = [];
                for (let colorIndex = 0; colorIndex < Number(colorsCount || 0); colorIndex += 1) {
                    const row = skuRows[colorIndex * step];
                    if (row) targets.push(row);
                }
                const patched = targets.map((item) => {
                    setValue(item.inputs[1], String(firstPrice));
                    setValue(item.inputs[2], '30');
                    return {
                        index: item.index,
                        text: item.text,
                        values: item.inputs.slice(0, 4).map((input) => input.value),
                    };
                });
                const ok = patched.length === Number(colorsCount || 0)
                    && patched.every((item) => item.values[1] === String(firstPrice) && item.values[2] === '30');
                return {rowCount: skuRows.length, patched, ok};
            }""",
            {
                "firstPrice": DEFAULT_SKU_FIRST_PRICE,
                "colorsCount": colors_count,
                "sizesCount": sizes_count,
            },
        )
        logger.info(f"PDD first SKU row price patch result: {result}")
        return bool(result.get("ok"))
    except Exception as e:
        logger.warning(f"PDD first SKU row price patch failed: {e}")
        return False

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
    if "goods_add/index" not in (page.url or ""):
        if not await select_pdd_recent_category(page):
            return False
        if "goods_add/index" in (page.url or ""):
            next_page = page
        else:
            next_page = None
        if next_page is None:
            latest_page = next((p for p in reversed(page.context.pages) if not p.is_closed() and "goods_add/index" in (p.url or "")), None)
            if latest_page:
                page = latest_page
                next_page = latest_page
        if next_page is None:
            captcha_result = await pdd_human_pause(page, "点击下一步完善商品信息前", 4000, 8000)
            if captcha_result:
                return captcha_result
            next_page = await click_next_step(page)
            if not next_page:
                return False
        page = next_page

    if image_files:
        uploaded = await upload_main_images(page, image_files)
        if not uploaded:
            return False
        captcha_result = await pdd_human_pause(page, "主图上传后", 6000, 12000)
        if captcha_result:
            return captcha_result

    # 步骤3: 上传完图片后优先点击「立即使用」，没有 AI 结果再手动填写标题
    if image_files:
        captcha_result = await pdd_human_pause(page, "点击立即使用前", 2000, 5000)
        if captcha_result:
            return captcha_result
    used_ai_title = await click_ai_use_immediately(page) if image_files else False
    captcha_result = await pause_on_pdd_captcha(page, "点击立即使用后")
    if captcha_result:
        return captcha_result
    if not used_ai_title:
        await fill_product_title(page, str(title or ""))

    # 步骤3.5: 拼多多未自动识别分类时，选择最近使用的童装套装分类。
    # 有些账号上传图片后类目区暂不显示，先点一次「下一步」会触发 AI 类目渲染。
    next_page = page
    category_state = await get_pdd_category_state(page)
    if "category" in page.url and not category_state.get("ok") and not str(category_state.get("selectedText") or "").strip():
        captcha_result = await pdd_human_pause(page, "类目未显示点击下一步前", 4000, 8000)
        if captcha_result:
            return captcha_result
        maybe_edit_page = await click_next_to_reveal_pdd_category(page)
        if maybe_edit_page:
            next_page = maybe_edit_page
        else:
            await page.wait_for_timeout(1200)

    if next_page is None:
        if not await select_pdd_recent_category(page):
            return False

        # 步骤4: 点击「下一步, 完善商品信息」
        captcha_result = await pdd_human_pause(page, "点击下一步完善商品信息前", 4000, 8000)
        if captcha_result:
            return captcha_result
        next_page = await click_next_step(page)
        if not next_page:
            return False

    page = next_page

    # 步骤5: 「一键复用」— 成功则跳过属性填写
    reused = await try_one_key_reuse(page)

    # 步骤6: 填写商品属性（一键复用成功则跳过）
    if not reused:
        filled_attr_count = await fill_attributes_fuzzy(page, attrs)
        if not filled_attr_count:
            logger.warning("拼多多普通商品属性未能填写，继续尝试关键属性兜底")
    else:
        logger.info("一键复用已预填属性，跳过属性填写")

    # 一键复用/手动属性填写后，页面仍可能动态新增面料俗称、材质、成分含量等关键字段。
    important_ok = await fill_pdd_important_attributes_fallback(page, item)
    if important_ok is False:
        return False

    # 步骤6.1: 拼多多说明未编辑详情时会用轮播图自动填充商详。
    # 快捷编辑上传偶发红色“上传失败”，默认跳过，避免影响主上架链路。
    upload_detail_enabled = os.getenv("PDD_UPLOAD_DETAIL_IMAGES", "1").lower() not in {"0", "false", "no", "off"}
    if image_files and upload_detail_enabled:
        if not await upload_detail_images_pdd(page, image_files):
            logger.warning("拼多多详情图上传失败，停止提交")
            return False
    elif image_files:
        logger.info("跳过拼多多快捷编辑详情图上传，发布后由轮播图自动填充商详")

    # 步骤7: 填写颜色
    all_sku: list[str] = []
    if color:
        colors_list = [c.strip() for c in str(color).split() if c.strip()]
        all_sku = list(sku_image_paths) if sku_image_paths else []
        fallback_dir = color_image_paths.split()[0].strip() if color_image_paths else ""
        if fallback_dir and os.path.isdir(fallback_dir):
            existing = {os.path.basename(f) for f in all_sku}
            for f in sorted(get_images_from_folder(fallback_dir)):
                if os.path.basename(f) not in existing:
                    all_sku.append(f)
        await fill_colors_pdd(page, colors_list, all_sku)
    else:
        colors_list = []

    # 步骤8: 上传 SKU 图片 — 先文件后目录去重合并
    if colors_list and all_sku:
        logger.info("SKU images were uploaded immediately after each color was accepted")

    # 步骤9: 点选尺码。按拼多多上架流程固定点选 80-150，不跟随采集尺码。
    size_list = FIXED_PDD_SIZES
    n_colors = len(colors_list) if colors_list else 1
    n_sizes = len(size_list) if size_list else len(FIXED_PDD_SIZES)
    await select_sizes_checkbox(page, size_list)
    await wait_for_sku_table_rows(page, n_colors * n_sizes)
    size_chart_ok = await fill_size_chart_from_template(page)
    if not size_chart_ok:
        logger.warning("尺码表未填写完整，停止自动提交")
        return False

    # 步骤10: 填写库存和价格
    await fill_price_stock_pdd(page)

    # 步骤11: 表格内按颜色改价
    if not await patch_table_prices(page, n_colors, n_sizes):
        logger.warning("PDD first SKU row prices were not patched to 29/30, stop submit")
        return False

    if os.getenv("PDD_DRY_RUN", "").lower() in {"1", "true", "yes"}:
        logger.info("PDD_DRY_RUN=1，测试模式已停在提交前")
        return True
    if os.getenv("PDD_AUTO_SUBMIT", "1").lower() in {"0", "false", "no", "off"}:
        logger.info("PDD_AUTO_SUBMIT=0，已填写完成并停在提交前")
        return True

    logger.info("填写完成，自动点击「提交并上架」")
    submit_ok = await click_submit_and_wait_pdd(page)
    if not submit_ok:
        return False

    platform_product_id = extract_pdd_goods_id_from_url(page.url)
    if platform_product_id:
        logger.info(f"拼多多提交成功，使用当前编辑页 goods_id 作为商品ID: {platform_product_id}")
        return {"platform_product_id": platform_product_id}

    return True


async def run_uploader():
    """拼多多批量上架入口"""
    state_file = get_pdd_state_file()
    if not os.path.exists(state_file):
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
        context = await create_context(browser, state_file=state_file, no_viewport=True)
        page = await context.new_page()

        for i, item in enumerate(data, 1):
            try:
                await page.goto(PINDUODUO_DIRECT_GOODS_ADD_URL, wait_until="domcontentloaded")
                await page.wait_for_load_state("domcontentloaded", timeout=10000)

                login_ok = await check_and_relogin(page, context)
                if not login_ok:
                    logger.error("登录失败，终止上架")
                    break

                # 登录后可能跳到首页，重新导航到分类页
                if "category" not in page.url:
                    await page.goto(PINDUODUO_DIRECT_GOODS_ADD_URL, wait_until="domcontentloaded")
                    await page.wait_for_load_state("domcontentloaded", timeout=10000)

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
