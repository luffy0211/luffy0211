"""Agent RPC: export DouDian tracking numbers for unmarked order rows."""
import asyncio
import logging
import os
import re
import sys
import time

logger = logging.getLogger("agent.rpc_tracking_export_unmarked")

HOMEPAGE_URL = "https://fxg.jinritemai.com/ffa/mshop/homepage/index"
AFTER_SALE_WORKBENCH_SELECTOR = 'xpath=(//div[contains(@class,"titleContainer")]/a[text()="售后工作台"])[1]'
SHIPPED_REFUND_SELECTORS = [
    'xpath=//span[normalize-space()="已发货退款"]',
    'xpath=//*[contains(@class,"label") and normalize-space()="已发货退款"]',
]

ORDER_SHIPMENT_ROW_SELECTOR = (
    "xpath=//*[self::tr or contains(@class,'auxo-table-row')]"
    "[.//*[contains(@class,'LogisticsTagtext') and normalize-space()='订单发货']]"
)

ORDER_SHIPMENT_CLICK_SELECTORS = [
    (
        'xpath=.//*[contains(@class,"LogisticsTagtext") and normalize-space()="订单发货"]'
        '/ancestor::*[contains(@class,"logisticsWrapper")][1]'
        '//*[contains(@class,"logisticsText")][1]'
    ),
    (
        'xpath=.//*[contains(@class,"LogisticsTagtext") and normalize-space()="订单发货"]'
        '/ancestor::*[contains(@class,"logisticsWrapper")][1]'
        '//*[@data-btm-id="c34000.d179928" or @data-btm="c34000.d179928"][1]'
    ),
    (
        'xpath=.//*[contains(@class,"LogisticsTagtext") and normalize-space()="订单发货"]'
        '/ancestor::*[contains(@class,"clickable")][1]'
    ),
]

TRACKING_NUMBER_SELECTORS = [
    'xpath=//*[normalize-space()="发货物流单号"]/following-sibling::*//span[contains(@class,"value-text")]',
    'xpath=//*[contains(.,"物流单号")]/following-sibling::*//span[contains(@class,"value-text")]',
    'xpath=//td[normalize-space()="物流单号"]/following-sibling::td//span',
    'xpath=//*[normalize-space()="物流单号"]/following-sibling::*//span',
    'xpath=//*[normalize-space()="发货物流单号"]/following-sibling::*//span',
]

ROW_FLAG_SELECTORS = [
    'xpath=.//i[contains(@class,"flagIcon") and @data-btm="d088818"]',
    'xpath=.//*[contains(@class,"flagIcon")]',
    (
        'xpath=ancestor::tr[1]/preceding-sibling::tr'
        '[.//*[contains(@class,"flagIcon") and @data-btm="d088818"]][1]'
        '//*[contains(@class,"flagIcon") and @data-btm="d088818"]'
    ),
    (
        'xpath=ancestor::tr[1]/preceding-sibling::tr'
        '[.//*[contains(@class,"flagIcon")]][1]//*[contains(@class,"flagIcon")]'
    ),
]

RED_FLAG_RADIO_SELECTOR = (
    'xpath=//div[contains(@class,"aurora-modal-container")]'
    '//input[contains(@class,"aurora-radio-input") and @value="5"]/ancestor::label[1]'
)

FLAG_CONFIRM_SELECTOR = (
    'xpath=//div[contains(@class,"aurora-modal-container")]'
    '//button[contains(@class,"aurora-btn-primary") and .//span[normalize-space()="确定"]]'
)

LOGISTICS_CLOSE_SELECTORS = [
    'xpath=//div[contains(@class,"auxo-drawer")]//*[contains(@class,"auxo-drawer-close")]',
    'xpath=//*[contains(@class,"auxo-drawer")]//button[@aria-label="Close"]',
    'xpath=//*[contains(@class,"auxo-drawer")]//*[contains(@class,"sp-icon") and .//use[@href="#icon-guanbi"]]',
    'xpath=//button[contains(@class,"auxo-btn-primary") and .//span[normalize-space()="确定"]]',
]

FLAG_MODAL_SELECTOR = 'xpath=//div[contains(@class,"aurora-modal-container")]'

FLAG_CONFIRM_SELECTORS = [
    FLAG_CONFIRM_SELECTOR,
    'xpath=//div[contains(@class,"aurora-modal-container")]//button[contains(@class,"aurora-btn-primary")]',
    'xpath=(//button[contains(@class,"aurora-btn-primary")])[last()]',
]

MANUAL_RED_TAG_JS = """(row) => {
    const logisticsRoots = Array.from(row.querySelectorAll(
        '[class*="logisticsWrapper"], [class*="LogisticsTagtext"], [class*="logisticsText"]'
    )).map((el) => el.closest('[class*="logisticsWrapper"]') || el);

    const insideLogistics = (el) => logisticsRoots.some((root) => root && root.contains(el));
    const textOf = (el) => (el.textContent || '').replace(/\\s+/g, '').trim();
    const isRed = (value) => {
        if (!value || value === 'transparent') return false;
        const m = String(value).match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/i);
        if (!m) return false;
        const r = Number(m[1]);
        const g = Number(m[2]);
        const b = Number(m[3]);
        return r >= 170 && r > g * 1.35 && r > b * 1.35;
    };
    const tagSelector = [
        '[class*="tag"]', '[class*="Tag"]',
        '[class*="label"]', '[class*="Label"]',
        '[class*="flag"]', '[class*="Flag"]',
        '[class*="mark"]', '[class*="Mark"]',
        '[class*="badge"]', '[class*="Badge"]',
    ].join(',');

    for (const flag of row.querySelectorAll('[class*="flagIcon"]')) {
        if (String(flag.className || '').includes('flag_5')) return true;
        const style = window.getComputedStyle(flag);
        if (isRed(style.color) || isRed(style.backgroundColor) || isRed(style.borderColor)) {
            return true;
        }
    }

    for (const el of row.querySelectorAll('*')) {
        const text = textOf(el);
        if (!text || text === '订单发货') continue;
        if (insideLogistics(el)) continue;

        const tag = el.closest(tagSelector);
        if (!tag || insideLogistics(tag)) continue;

        for (const candidate of [el, tag]) {
            const style = window.getComputedStyle(candidate);
            if (isRed(style.color) || isRed(style.backgroundColor) || isRed(style.borderColor)) {
                return true;
            }
        }
    }
    return false;
}"""


RED_TAG_DETAIL_JS = """(row) => {
    const candidates = [];
    const candidateOwners = [];
    const push = (el, owner = 'current') => {
        if (el && !candidates.includes(el)) {
            candidates.push(el);
            candidateOwners.push(owner);
        }
    };
    const findRowByKey = (key) => {
        if (!key) return null;
        return document.querySelector(`tr[data-row-key="${key}"]`);
    };
    const short = (value) => String(value || '').slice(0, 180);
    const isRed = (value) => {
        if (!value || value === 'transparent') return false;
        const m = String(value).match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
        if (!m) return false;
        const r = Number(m[1]);
        const g = Number(m[2]);
        const b = Number(m[3]);
        return r >= 170 && r > g * 1.35 && r > b * 1.35;
    };
    const flagInfo = (flag, owner) => {
        const style = window.getComputedStyle(flag);
        const className = String(flag.className || '');
        const byClass = className.includes('flag_5');
        const byStyle = (
            isRed(style.color) ||
            isRed(style.backgroundColor) ||
            isRed(style.borderColor) ||
            isRed(style.fill) ||
            isRed(style.stroke)
        );
        return {
            owner,
            className: short(className),
            color: style.color,
            fill: style.fill,
            stroke: style.stroke,
            isRed: byClass || byStyle,
            reason: byClass ? 'flag_5' : (byStyle ? 'red_style' : 'not_red'),
        };
    };

    const baseTr = row.closest('tr') || row;
    const rowKey = baseTr && baseTr.getAttribute('data-row-key') || '';
    let parentKey = '';
    let parentRow = null;
    push(row, 'current');
    push(baseTr, 'current');
    if (rowKey) {
        push(findRowByKey(rowKey), 'current');
        if (rowKey.startsWith('child_')) {
            const parts = rowKey.split('_');
            if (parts.length >= 2 && parts[1]) {
                push(findRowByKey(parts[1]), 'parent');
                push(findRowByKey(`parent_${parts[1]}`), 'parent');
            }
        }
    }
    if (rowKey.startsWith('child_')) {
        const parts = rowKey.split('_');
        if (parts.length >= 2 && parts[1]) {
            parentKey = `parent_${parts[1]}`;
            parentRow = findRowByKey(parentKey) || findRowByKey(parts[1]);
        }
    }
    const prev = baseTr && baseTr.previousElementSibling;
    if (!parentRow && prev && parentKey && prev.getAttribute('data-row-key') === parentKey) {
        parentRow = prev;
    }
    push(parentRow, 'parent');

    const tableRow = row.closest('[class*="auxo-table-row"]');
    push(tableRow, 'current');

    const logisticsRoots = Array.from(row.querySelectorAll(
        '[class*="logisticsWrapper"], [class*="LogisticsTagtext"], [class*="logisticsText"]'
    )).map((el) => el.closest('[class*="logisticsWrapper"]') || el);
    const insideLogistics = (el) => logisticsRoots.some((root) => root && root.contains(el));
    const tagSelector = [
        '[class*="tag"]', '[class*="Tag"]',
        '[class*="label"]', '[class*="Label"]',
        '[class*="flag"]', '[class*="Flag"]',
        '[class*="mark"]', '[class*="Mark"]',
        '[class*="badge"]', '[class*="Badge"]',
    ].join(',');

    const flags = [];
    for (const [idx, candidate] of candidates.entries()) {
        const owner = candidateOwners[idx] || 'current';
        for (const flag of candidate.querySelectorAll('[class*="flagIcon"], [class*="FlagIcon"]')) {
            flags.push(flagInfo(flag, owner));
        }
        for (const el of candidate.querySelectorAll(tagSelector)) {
            if (insideLogistics(el)) continue;
            const style = window.getComputedStyle(el);
            const byStyle = (
                isRed(style.color) ||
                isRed(style.backgroundColor) ||
                isRed(style.borderColor) ||
                isRed(style.fill) ||
                isRed(style.stroke)
            );
            if (byStyle) {
                flags.push({
                    owner,
                    className: short(String(el.className || '')),
                    color: style.color,
                    fill: style.fill,
                    stroke: style.stroke,
                    isRed: true,
                    reason: 'red_style',
                });
            }
        }
    }
    const redFlags = flags.filter((flag) => flag.isRed);

    return {
        hasRed: redFlags.length > 0,
        rowKey,
        parentKey,
        flags,
        redFlags,
    };
}"""


if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _parse_tracking_number(text: str) -> str | None:
    match = re.search(r"[A-Za-z0-9]{10,40}", text or "")
    return match.group() if match else None


def _xpath_literal(value: str) -> str:
    if '"' not in value:
        return f'"{value}"'
    if "'" not in value:
        return f"'{value}'"
    return "concat(" + ', "\'", '.join(f'"{part}"' for part in value.split("'")) + ")"


def _row_key_candidates(row_key: str | None) -> list[str]:
    if not row_key:
        return []
    keys = [row_key]
    if row_key.startswith("child_"):
        parts = row_key.split("_")
        if len(parts) >= 2 and parts[1]:
            keys.extend([parts[1], f"parent_{parts[1]}"])
    return list(dict.fromkeys(keys))


async def _get_row_key(row) -> str:
    try:
        row_key = await row.evaluate("""(row) => {
            const tr = row.closest('tr') || row;
            return tr && tr.getAttribute('data-row-key') || '';
        }""")
        return row_key if isinstance(row_key, str) else ""
    except Exception as e:
        logger.debug(f"[tracking-unmarked] 读取售后行 row-key 失败，将使用当前 locator 兜底：{e}")
        return ""


def _row_relocate_selectors(row_key: str | None) -> list[str]:
    selectors = []
    for key in _row_key_candidates(row_key):
        literal = _xpath_literal(key)
        selectors.extend([
            f"xpath=//tr[@data-row-key={literal}]",
            f"xpath=//*[@data-row-key={literal} and contains(@class,'auxo-table-row')]",
        ])
    if row_key and row_key.startswith("child_"):
        literal = _xpath_literal(row_key)
        selectors.extend([
            (
                f"xpath=//tr[@data-row-key={literal}]/preceding-sibling::tr"
                "[.//*[contains(@class,'flagIcon')]][1]"
            ),
            (
                f"xpath=//*[@data-row-key={literal} and contains(@class,'auxo-table-row')]"
                "/preceding-sibling::*[.//*[contains(@class,'flagIcon')]][1]"
            ),
        ])
    return list(dict.fromkeys(selectors))


async def _scroll_row_to_center(row, sleep=asyncio.sleep):
    try:
        await row.evaluate("""(row) => {
            const target = row.closest('tr') || row;
            target.scrollIntoView({block: 'center', inline: 'nearest'});
        }""")
    except Exception:
        await row.scroll_into_view_if_needed()
    await sleep(0.5)


async def _restore_row_for_red_mark(row, page, row_key: str | None, sleep=asyncio.sleep):
    try:
        await page.keyboard.press("Escape")
        await sleep(0.2)
    except Exception:
        pass

    for selector in _row_relocate_selectors(row_key):
        candidate = page.locator(selector).first
        try:
            if await candidate.count() == 0:
                continue
            await candidate.wait_for(state="attached", timeout=3000)
            await _scroll_row_to_center(candidate, sleep=sleep)
            logger.info(f"[tracking-unmarked] 补红旗前已按 row-key 回定位售后行：{row_key or '-'}")
            return candidate
        except Exception as e:
            logger.debug(f"[tracking-unmarked] 按 row-key 回定位售后行失败，selector={selector}，原因：{e}")

    try:
        await _scroll_row_to_center(row, sleep=sleep)
        logger.info("[tracking-unmarked] 补红旗前已使用原始行 locator 回滚动")
    except Exception as e:
        logger.warning(f"[tracking-unmarked] 补红旗前回滚动失败，将直接尝试点击红旗：{e}")
    return row


async def _find_tracking_number(page) -> str | None:
    return await page.evaluate("""() => {
        const all = document.querySelectorAll('*');
        for (let i = 0; i < all.length; i++) {
            const el = all[i];
            el.setAttribute('data-skyvern-id', 'unmarked-tracking-' + i);
            const txt = (el.textContent || '').trim();
            if ((txt === '物流单号' || txt === '发货物流单号') && txt.length <= 7) {
                const parent = el.closest('div, tr, section, [class*="base-info"]');
                if (parent) {
                    const text = parent.textContent || '';
                    const m = text.match(/[A-Za-z0-9]{10,40}/);
                    if (m) return m[0];
                }
            }
        }
        return null;
    }""")


async def _row_has_manual_red_tag(row) -> bool:
    try:
        return bool((await _row_red_tag_detail(row)).get("hasRed"))
    except Exception as e:
        logger.warning(f"[tracking-unmarked] 红旗检查失败，按“无红旗”继续处理：{e}")
        return False


async def _row_red_tag_detail(row) -> dict:
    try:
        detail = await row.evaluate(RED_TAG_DETAIL_JS)
        if isinstance(detail, dict):
            return detail
        return {"hasRed": bool(detail), "rowKey": "", "parentKey": "", "flags": [], "redFlags": []}
    except Exception as e:
        logger.warning(f"[tracking-unmarked] 读取红旗详情失败，按“无红旗”继续处理：{e}")
        return {"hasRed": False, "rowKey": "", "parentKey": "", "flags": [], "redFlags": [], "error": str(e)}


def _format_red_tag_detail(detail: dict) -> str:
    flags = detail.get("flags") or []
    flag_parts = []
    for flag in flags[:4]:
        owner = "父行" if flag.get("owner") == "parent" else "当前行"
        reason = {
            "flag_5": "红旗",
            "red_style": "红色旗帜样式",
            "not_red": "非红旗",
        }.get(flag.get("reason") or "", flag.get("reason") or "未知")
        class_name = (flag.get("className") or "").replace("\n", " ")[:80]
        flag_parts.append(f"{owner}={reason}({class_name or '无class'})")
    flags_text = "；".join(flag_parts) if flag_parts else "未找到旗帜图标"
    state = "有红旗" if detail.get("hasRed") else "无红旗"
    return (
        f"结果={state}；"
        f"当前行={detail.get('rowKey') or '-'}；"
        f"父行={detail.get('parentKey') or '-'}；"
        f"旗帜={flags_text}"
    )


async def _row_has_export_red_flag(row) -> bool:
    for selector in ROW_FLAG_SELECTORS:
        flag = row.locator(selector).first
        try:
            if await flag.count() == 0:
                continue
            class_name = await flag.get_attribute("class") or ""
            if "flag_5" in class_name:
                return True
            if await flag.evaluate("""(el) => {
                const isRed = (value) => {
                    if (!value || value === 'transparent') return false;
                    const m = String(value).match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/i);
                    if (!m) return false;
                    const r = Number(m[1]);
                    const g = Number(m[2]);
                    const b = Number(m[3]);
                    return r >= 170 && r > g * 1.35 && r > b * 1.35;
                };
                const style = window.getComputedStyle(el);
                return (
                    isRed(style.color) ||
                    isRed(style.backgroundColor) ||
                    isRed(style.borderColor) ||
                    isRed(style.fill) ||
                    isRed(style.stroke)
                );
            }"""):
                return True
        except Exception:
            continue
    return False


async def _click_order_shipment_logistics(row):
    last_error = None
    for selector in ORDER_SHIPMENT_CLICK_SELECTORS:
        target = row.locator(selector).first
        try:
            if await target.count() == 0:
                continue
            await target.wait_for(state="visible", timeout=3000)
            await target.scroll_into_view_if_needed()
            await target.click(timeout=10000)
            return
        except Exception as e:
            last_error = e
    raise RuntimeError(f"未找到'订单发货'物流状态入口: {last_error}")


async def _extract_tracking_number_from_modal(page) -> str | None:
    for selector in TRACKING_NUMBER_SELECTORS:
        target = page.locator(selector).first
        if await target.count() == 0:
            continue
        try:
            await target.wait_for(state="visible", timeout=5000)
            number = _parse_tracking_number(await target.text_content() or "")
            if number:
                return number
        except Exception:
            continue
    return await _find_tracking_number(page)


def _record_tracking_number(
    number: str,
    seen: set[str],
    new_list: list[str],
    save_seen,
    row_num: int,
) -> bool:
    # The red flag on the after-sale row is the only skip marker. Keep writing
    # the local history file for traceability, but never use it to suppress export.
    seen.add(number)
    new_list.append(number)
    save_seen(number)
    logger.info(f"[tracking-unmarked][第{row_num}条] 已导出物流单号：{number}")
    return True


async def _close_tracking_dialog(page, sleep=asyncio.sleep):
    for selector in LOGISTICS_CLOSE_SELECTORS:
        button = page.locator(selector).first
        try:
            if await button.count() == 0:
                continue
            await button.wait_for(state="visible", timeout=3000)
            await button.click(timeout=5000, force=True)
            await button.wait_for(state="hidden", timeout=5000)
            await sleep(1)
            return
        except Exception as e:
            logger.debug(f"[tracking-unmarked] close logistics detail skipped: {e}")
    try:
        await page.keyboard.press("Escape")
        await sleep(1)
    except Exception:
        pass


async def _select_red_flag_and_confirm(page, sleep=asyncio.sleep):
    red_radio = page.locator(RED_FLAG_RADIO_SELECTOR).first
    try:
        await red_radio.wait_for(state="attached", timeout=5000)
        red_class = await red_radio.get_attribute("class") or ""
    except Exception:
        red_class = ""
    if "checked" not in red_class:
        await red_radio.wait_for(state="visible", timeout=5000)
        await red_radio.click(timeout=5000, force=True)

    last_error = None
    for selector in FLAG_CONFIRM_SELECTORS:
        confirm = page.locator(selector).first
        try:
            if await confirm.count() == 0:
                continue
            await confirm.wait_for(state="visible", timeout=3000)
            await confirm.click(timeout=5000, force=True)
            await page.locator(FLAG_MODAL_SELECTOR).first.wait_for(state="hidden", timeout=5000)
            await sleep(1)
            return
        except Exception as e:
            last_error = e
        logger.debug(f"[tracking-unmarked] 确认红旗弹窗时跳过选择器：{selector}；原因：{e}")

    try:
        clicked = await page.evaluate("""() => {
            const modal = document.querySelector('.aurora-modal-container') || document;
            const buttons = Array.from(modal.querySelectorAll('button'));
            const primary = buttons.find((button) => String(button.className || '').includes('aurora-btn-primary'));
            const confirm = primary || buttons[buttons.length - 1];
            if (!confirm) return false;
            confirm.click();
            return true;
        }""")
        if clicked:
            await page.locator(FLAG_MODAL_SELECTOR).first.wait_for(state="hidden", timeout=5000)
            await sleep(1)
            return
    except Exception as e:
        last_error = e
        logger.debug(f"[tracking-unmarked] 确认红旗弹窗 JS 兜底失败：{e}")

    raise RuntimeError(f"绾㈣壊璁㈠崟鏍囪纭澶辫触: {last_error}")


async def _mark_row_red(row, page, sleep=asyncio.sleep, row_key: str | None = None):
    global_selectors = []
    try:
        if not row_key:
            row_key = await _get_row_key(row)
        row = await _restore_row_for_red_mark(row, page, row_key, sleep=sleep)
        if isinstance(row_key, str) and row_key:
            for key in _row_key_candidates(row_key):
                literal = _xpath_literal(key)
                global_selectors.extend([
                    f'xpath=//tr[@data-row-key={literal}]//i[contains(@class,"flagIcon") and @data-btm="d088818"]',
                    f'xpath=//tr[@data-row-key={literal}]//*[contains(@class,"flagIcon")]',
                    (
                        f'xpath=//*[@data-row-key={literal} and contains(@class,"auxo-table-row")]'
                        '//*[contains(@class,"flagIcon")]'
                    ),
                    (
                        f'xpath=//tr[@data-row-key={literal}]/preceding-sibling::tr'
                        '[.//*[contains(@class,"flagIcon") and @data-btm="d088818"]][1]'
                        '//*[contains(@class,"flagIcon") and @data-btm="d088818"]'
                    ),
                    (
                        f'xpath=//tr[@data-row-key={literal}]/preceding-sibling::tr'
                        '[.//*[contains(@class,"flagIcon")]][1]//*[contains(@class,"flagIcon")]'
                    ),
                ])
    except Exception as e:
        logger.debug(f"[tracking-unmarked] 查找行旗帜入口失败，准备使用兜底选择器：{e}")

    last_error = None
    tried = []
    for selector in global_selectors:
        tried.append(selector)
        flag = page.locator(selector).first
        try:
            if await flag.count() == 0:
                continue
            await flag.wait_for(state="visible", timeout=3000)
            await flag.scroll_into_view_if_needed()
            try:
                await page.keyboard.press("Escape")
                await sleep(0.2)
            except Exception:
                pass
            await flag.click(timeout=10000, force=True)
            await sleep(0.5)
            try:
                modal = page.locator(FLAG_MODAL_SELECTOR).first
                if await modal.count() > 0:
                    await modal.wait_for(state="visible", timeout=3000)
            except Exception as e:
                logger.debug(f"[tracking-unmarked] 等待红旗弹窗时继续兜底选择红旗：{e}")

            await _select_red_flag_and_confirm(page, sleep=sleep)
            return True
        except Exception as e:
            last_error = e
    for selector in ROW_FLAG_SELECTORS:
        tried.append(selector)
        flag = row.locator(selector).first
        try:
            if await flag.count() == 0:
                continue
            await flag.wait_for(state="visible", timeout=3000)
            await flag.scroll_into_view_if_needed()
            try:
                await page.keyboard.press("Escape")
                await sleep(0.2)
            except Exception:
                pass
            await flag.click(timeout=10000, force=True)
            await sleep(0.5)
            try:
                modal = page.locator(FLAG_MODAL_SELECTOR).first
                if await modal.count() > 0:
                    await modal.wait_for(state="visible", timeout=3000)
            except Exception as e:
                logger.debug(f"[tracking-unmarked] 等待红旗弹窗时继续兜底选择红旗：{e}")

            await _select_red_flag_and_confirm(page, sleep=sleep)
            return True
        except Exception as e:
            last_error = e
    raise RuntimeError(f"设置红色订单标记失败: {last_error}; tried={len(tried)}")


async def _process_tracking_page(
    page,
    seen: set[str],
    new_list: list[str],
    save_seen,
    sleep=asyncio.sleep,
) -> int:
    page_t0 = time.perf_counter()
    count = 0
    rows = page.locator(ORDER_SHIPMENT_ROW_SELECTOR)
    total = await rows.count()

    for idx in range(total):
        row_num = idx + 1
        row_t0 = time.perf_counter()
        row = rows.nth(idx)
        await row.scroll_into_view_if_needed()
        await sleep(0.5)

        red_detail = await _row_red_tag_detail(row)
        row_key = red_detail.get("rowKey") or await _get_row_key(row)
        logger.info(f"[tracking-unmarked][第{row_num}条] 红旗检查：{_format_red_tag_detail(red_detail)}")
        if red_detail.get("hasRed"):
            logger.info(f"[tracking-unmarked][第{row_num}条] 已有红旗，跳过，不导出物流单号")
            logger.info(f"[tracking-unmarked][耗时] 第{row_num}条处理完成，用时={time.perf_counter() - row_t0:.2f}秒")
            continue
        logger.info(f"[tracking-unmarked][第{row_num}条] 没有红旗，开始点击“订单发货”导出物流单号")

        try:
            await _click_order_shipment_logistics(row)
            await sleep(2)
        except Exception as e:
            logger.warning(f"[tracking-unmarked][第{row_num}条] 点击“订单发货/查看物流”失败：{e}")
            logger.info(f"[tracking-unmarked][耗时] 第{row_num}条处理完成，用时={time.perf_counter() - row_t0:.2f}秒")
            continue

        number = None
        try:
            number = await _extract_tracking_number_from_modal(page)
            if not number:
                logger.info(f"[tracking-unmarked][第{row_num}条] 未读取到有效物流单号")
        except Exception as e:
            logger.warning(f"[tracking-unmarked][第{row_num}条] 读取物流单号失败：{e}")

        await _close_tracking_dialog(page, sleep=sleep)

        if number:
            recorded = _record_tracking_number(number, seen, new_list, save_seen, row_num)
            if recorded:
                count += 1
                try:
                    await _mark_row_red(row, page, sleep=sleep, row_key=row_key)
                    logger.info(f"[tracking-unmarked][第{row_num}条] 导出后已补红旗")
                except Exception as e:
                    logger.warning(f"[tracking-unmarked][第{row_num}条] 导出后补红旗失败：{e}")
            else:
                logger.info(f"[tracking-unmarked][第{row_num}条] 单号未记录为新导出，跳过补红旗")
        logger.info(f"[tracking-unmarked][耗时] 第{row_num}条处理完成，用时={time.perf_counter() - row_t0:.2f}秒")

    logger.info(
        f"[tracking-unmarked][汇总] 本页共识别到 {total} 条可处理售后，"
        f"本页新导出 {count} 个物流单号，用时={time.perf_counter() - page_t0:.2f}秒"
    )
    return count


async def _open_after_sale_workbench(page, foreground: bool, force_page_foreground):
    step_t0 = time.perf_counter()
    after_sale = page.locator(AFTER_SALE_WORKBENCH_SELECTOR)
    await after_sale.wait_for(state="visible", timeout=15000)
    await after_sale.click()
    await asyncio.sleep(3)
    if foreground:
        await force_page_foreground(page, "tracking-unmarked after-sale workspace")
    if page.is_closed():
        raise RuntimeError("抖店售后页面在筛选前被关闭")
    logger.info(f"[tracking-unmarked][步骤] 已打开抖店售后工作台，用时={time.perf_counter() - step_t0:.2f}秒")


async def _select_shipped_refund_tab(page):
    step_t0 = time.perf_counter()
    clicked = False
    for retry in range(10):
        for selector in SHIPPED_REFUND_SELECTORS:
            target = page.locator(selector).first
            if await target.count() > 0 and await target.is_visible(timeout=3000):
                await target.click()
                clicked = True
                break
        if clicked:
            break
        logger.info(f"[tracking-unmarked][步骤] “已发货退款”标签还没加载好，重试 {retry + 1}/10")
        await asyncio.sleep(2)
    if not clicked:
        logger.warning("[tracking-unmarked][步骤] 没找到“已发货退款”标签，将继续使用当前售后列表")
    await asyncio.sleep(2)
    logger.info(f"[tracking-unmarked][步骤] 已进入“已发货退款”列表，用时={time.perf_counter() - step_t0:.2f}秒")


async def _set_after_sale_page_size_20(page):
    step_t0 = time.perf_counter()
    try:
        page_size_button = page.locator(
            "xpath=//span[@class='auxo-select-selection-item' and contains(@title,'条/页')]"
        ).first
        if await page_size_button.is_visible(timeout=3000):
            await page_size_button.click(timeout=3000, force=True)
            await asyncio.sleep(0.5)
            option_20 = page.locator(
                'xpath=//div[contains(@class,"auxo-select-item-option") and @title="20 条/页"]'
            ).first
            if await option_20.is_visible(timeout=2000):
                await option_20.click(timeout=3000, force=True)
                await asyncio.sleep(2)
                logger.info("[tracking-unmarked][步骤] 已设置每页显示 20 条")
    except Exception as e:
        logger.warning(f"[tracking-unmarked][步骤] 设置每页 20 条失败，将继续按当前页处理：{e}")
    logger.info(f"[tracking-unmarked][步骤] 分页设置完成，用时={time.perf_counter() - step_t0:.2f}秒")


async def rpc_tracking_export_unmarked(params: dict) -> dict:
    """Export tracking numbers from shipped-refund DouDian after-sale rows."""
    from datetime import datetime as _dt

    from playwright.async_api import async_playwright

    from agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    from config import BROWSER_CHANNEL, get_state_file

    account_name = params.get("account_name", "") or None
    state_file = get_state_file("doudian", account_name)
    foreground = params.get("browser_mode") != "hidden"

    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    history_file = os.path.join(desktop, "抖店已发货退款物流单号历史.txt")
    seen_file = os.path.join(BASE_DIR, "txt1_refunded_seen_tracking_numbers.txt")

    def load_seen() -> set[str]:
        if not os.path.exists(seen_file):
            return set()
        with open(seen_file, "r", encoding="utf-8") as f:
            return {line.strip() for line in f if line.strip()}

    def save_seen(number: str):
        with open(seen_file, "a", encoding="utf-8") as f:
            f.write(f"{number}\n")

    def append_history(numbers: list[str]):
        with open(history_file, "a", encoding="utf-8") as f:
            f.write(f"\n{'=' * 50}\n")
            f.write(f"抓取时间: {_dt.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'=' * 50}\n")
            for number in numbers:
                f.write(f"{number}\n")

    logger.info("[tracking-unmarked][开始] 已发货退款单号导出任务开始")
    rpc_t0 = time.perf_counter()

    if not os.path.exists(state_file):
        return {
            "ok": False,
            "error": "未登录抖店，请先在售后页面创建店铺账号并扫码登录后再导出物流",
            "tracking_numbers": [],
        }

    seen = load_seen()
    new_numbers: list[str] = []
    total_new = 0
    try:
        async with async_playwright() as playwright:
            browser = None
            context = None
            mode_label = "后台" if params.get("browser_mode") == "hidden" else "前台"
            logger.info(f"[tracking-unmarked][步骤] 正在启动浏览器，模式={mode_label}")
            step_t0 = time.perf_counter()
            browser, context = await open_isolated_task_context(
                playwright,
                channel=BROWSER_CHANNEL,
                state_file=state_file,
                foreground=foreground,
                no_viewport=True,
            )
            logger.info(f"[tracking-unmarked][步骤] 浏览器已启动，用时={time.perf_counter() - step_t0:.2f}秒")
            try:
                page = await context.new_page()
                if foreground:
                    await force_page_foreground(page, "tracking-unmarked initial")

                step_t0 = time.perf_counter()
                await page.goto(HOMEPAGE_URL, wait_until="domcontentloaded")
                await asyncio.sleep(3)
                if foreground:
                    await force_page_foreground(page, "tracking-unmarked homepage")
                logger.info(f"[tracking-unmarked][步骤] 抖店首页已打开，用时={time.perf_counter() - step_t0:.2f}秒")

                await _open_after_sale_workbench(page, foreground, force_page_foreground)
                await _select_shipped_refund_tab(page)
                await _set_after_sale_page_size_20(page)

                page_num = 1
                while True:
                    logger.info(f"[tracking-unmarked][分页] 开始处理第 {page_num} 页")
                    count = await _process_tracking_page(
                        page,
                        seen,
                        new_numbers,
                        save_seen,
                    )
                    total_new += count
                    logger.info(f"[tracking-unmarked][分页] 第 {page_num} 页处理完成，新导出 {count} 个物流单号")
                    next_button = page.locator(
                        'xpath=//li[@title="下一页" and not(contains(@class,"disabled"))]/button'
                    )
                    if await next_button.count() > 0 and await next_button.first.is_visible(timeout=3000):
                        step_t0 = time.perf_counter()
                        await next_button.first.click()
                        await asyncio.sleep(3)
                        logger.info(f"[tracking-unmarked][分页] 已进入下一页，用时={time.perf_counter() - step_t0:.2f}秒")
                        page_num += 1
                    else:
                        break
            finally:
                if context is not None:
                    try:
                        await context.close()
                    except Exception as close_err:
                        logger.warning(f"[tracking-unmarked] 关闭任务浏览器上下文失败：{close_err}")
                if browser is not None:
                    try:
                        await browser.close()
                    except Exception as close_err:
                        logger.debug(f"[tracking-unmarked] 关闭浏览器失败：{close_err}")
    except Exception as e:
        logger.exception(f"[tracking-unmarked][失败] 已发货退款单号导出任务失败：{e}")
        logger.info(f"[tracking-unmarked][耗时] 任务结束，用时={time.perf_counter() - rpc_t0:.2f}秒")
        return {"ok": False, "error": str(e)[:500], "tracking_numbers": new_numbers}

    if new_numbers:
        append_history(new_numbers)

    logger.info(f"[tracking-unmarked][完成] 已发货退款单号导出任务完成，本次新导出 {total_new} 个物流单号")
    logger.info(f"[tracking-unmarked][耗时] 任务结束，用时={time.perf_counter() - rpc_t0:.2f}秒")
    return {
        "ok": True,
        "total_new": total_new,
        "tracking_numbers": new_numbers,
        "history_file": history_file,
    }
