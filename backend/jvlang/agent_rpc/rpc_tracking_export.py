"""Agent RPC: rpc_tracking_export"""
import os
import sys
import asyncio
import logging
import time

logger = logging.getLogger("agent.rpc_tracking_export")


async def _find_tracking_number(page) -> str | None:
    """标记元素 → 按文本匹配 → 提取物流单号（XPath 兜底）"""
    return await page.evaluate("""() => {
        const all = document.querySelectorAll('*');
        for (let i = 0; i < all.length; i++) {
            const el = all[i];
            el.setAttribute('data-skyvern-id', 't' + i);
            const txt = (el.textContent || '').trim();
            // 匹配 "物流单号" 或 "发货物流单号" 标签
            if ((txt === '物流单号' || txt === '发货物流单号') && txt.length <= 7) {
                // 向上找父容器，从中提取单号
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


if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

async def rpc_tracking_export(params: dict) -> dict:
    """导出抖店物流单号（基于 txt1.py 逻辑），结果写入桌面历史文件"""
    from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
    from agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    from config import get_state_file, BROWSER_CHANNEL
    from datetime import datetime as _dt

    account_name = params.get("account_name", "") or None
    state_file = get_state_file("doudian", account_name)
    foreground = params.get("browser_mode") != "hidden"

    HOMEPAGE_URL = "https://fxg.jinritemai.com/ffa/mshop/homepage/index"
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    HISTORY_FILE = os.path.join(desktop, "抖店物流单号历史.txt")
    SEEN_FILE = os.path.join(BASE_DIR, "txt1_seen_tracking_numbers.txt")

    # ---------- 已导出去重集 ----------
    def load_seen() -> set[str]:
        if not os.path.exists(SEEN_FILE):
            return set()
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return {line.strip() for line in f if line.strip()}

    def save_seen(num: str):
        with open(SEEN_FILE, "a", encoding="utf-8") as f:
            f.write(f"{num}\n")

    # ---------- 桌面历史文件追加 ----------
    def append_history(numbers: list[str]):
        with open(HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n{'='*50}\n")
            f.write(f"抓取时间: {_dt.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*50}\n")
            for num in numbers:
                f.write(f"{num}\n")

    # ---------- 点击查看物流 ----------
    async def click_view_logistics(status):
        candidates = [
            status.locator("xpath=ancestor::tr[1]//a[normalize-space()='查看物流']").first,
            status.locator("xpath=ancestor::tbody[1]//a[normalize-space()='查看物流']").first,
            status.locator(
                "xpath=ancestor::*[contains(@class,'auxo-table-row')][1]//a[normalize-space()='查看物流']"
            ).first,
            status.locator("xpath=ancestor::tr//a[contains(text(),'查看物流')]").first,
        ]
        last_error = None
        for link in candidates:
            try:
                if await link.count() == 0:
                    continue
                await link.wait_for(state="visible", timeout=3000)
                await link.scroll_into_view_if_needed()
                await link.click(timeout=10000)
                return
            except Exception as e:
                last_error = e
        raise PlaywrightTimeoutError(
            f"未找到'查看物流'按钮: {last_error}"
        )

    # ---------- 处理当前页 ----------
    async def process_page(page, seen, new_list):
        page_t0 = time.perf_counter()
        idx = 0
        count = 0
        while True:
            row_t0 = time.perf_counter()
            shipped = page.locator(
                "xpath=//td[contains(@class,'auxo-table-cell')]//div/span[normalize-space()='已发货']"
            )
            total = await shipped.count()
            if idx >= total:
                break
            status = shipped.nth(idx)
            await status.scroll_into_view_if_needed()
            await asyncio.sleep(0.5)
            try:
                await click_view_logistics(status)
                await asyncio.sleep(2)
            except Exception as e:
                logger.warning(f"[tracking][{idx+1}] 点击查看物流失败: {e}")
                logger.info(f"[tracking][perf] row {idx+1} elapsed={time.perf_counter() - row_t0:.2f}s")
                idx += 1
                continue
            try:
                # 找物流单号（新版div + 旧版td 兼容）
                span = None
                for sel in [
                    'xpath=//*[normalize-space()="发货物流单号"]/following-sibling::*//span[contains(@class,"value-text")]',
                    'xpath=//*[contains(.,"物流单号")]/following-sibling::*//span[contains(@class,"value-text")]',
                    'xpath=//td[normalize-space()="物流单号"]/following-sibling::td//span',
                    'xpath=//*[normalize-space()="物流单号"]/following-sibling::*//span',
                    'xpath=//*[normalize-space()="发货物流单号"]/following-sibling::*//span',
                ]:
                    el = page.locator(sel).first
                    if await el.count() > 0:
                        span = el
                        break
                # 5级选择器都失败，兜底标记匹配
                if not span:
                    num = await _find_tracking_number(page)
                    if num:
                        seen.add(num)
                        new_list.append(num)
                        save_seen(num)
                        count += 1
                        logger.info(f"[tracking][{idx+1}] 标记匹配导出单号: {num}")
                    else:
                        logger.info(f"[tracking][{idx+1}] 无物流信息（可能未发货），跳过")
                elif span:
                    await span.wait_for(state="visible", timeout=5000)
                    num = (await span.text_content() or "").strip()
                    # 去掉复制按钮等杂项，取字母数字混合单号
                    import re
                    m = re.search(r'[A-Za-z0-9]{10,40}', num)
                    if m:
                        num = m.group()
                        seen.add(num)
                        new_list.append(num)
                        save_seen(num)
                        count += 1
                        logger.info(f"[tracking][{idx+1}] 导出单号: {num}")
                    else:
                        logger.info(f"[tracking][{idx+1}] 无有效物流单号（可能未发货）")
                else:
                    logger.info(f"[tracking][{idx+1}] 无物流信息（可能未发货），跳过")
            except Exception as e:
                logger.warning(f"[tracking][{idx+1}] 获取单号失败: {e}")
            try:
                btn = page.locator(
                    'xpath=//button[contains(@class,"auxo-btn-primary") and .//span[normalize-space()="确定"]]'
                ).first
                await btn.wait_for(state="visible", timeout=5000)
                await btn.click()
                await btn.wait_for(state="hidden", timeout=5000)
                await asyncio.sleep(1)
            except Exception:
                pass
            logger.info(f"[tracking][perf] row {idx+1} elapsed={time.perf_counter() - row_t0:.2f}s")
            idx += 1
        logger.info(
            f"[tracking][perf] page processed_rows={idx} new_count={count} "
            f"elapsed={time.perf_counter() - page_t0:.2f}s"
        )
        return count

    # ---------- 主流程 ----------
    logger.info("[RPC] tracking_export: 开始导出物流单号")
    rpc_t0 = time.perf_counter()

    if not os.path.exists(state_file):
        return {"ok": False, "error": "未登录抖店，请先在售后页面创建店铺账号并扫码登录后再导出物流", "tracking_numbers": []}

    seen = load_seen()
    new_numbers: list[str] = []
    total_new = 0

    try:
        async with async_playwright() as p:
            browser = None
            context = None
            logger.info("[tracking] 正在启动浏览器... browser_mode=%s foreground=%s", params.get("browser_mode", "foreground"), foreground)
            step_t0 = time.perf_counter()
            browser, context = await open_isolated_task_context(
                p,
                channel=BROWSER_CHANNEL,
                state_file=state_file,
                foreground=foreground,
                no_viewport=True,
            )
            logger.info(f"[tracking][perf] browser_ready elapsed={time.perf_counter() - step_t0:.2f}s")
            try:
                logger.info("[tracking] 正在打开抖店首页...")
                page = await context.new_page()
                if foreground:
                    await force_page_foreground(page, "tracking initial")
                step_t0 = time.perf_counter()
                await page.goto(HOMEPAGE_URL, wait_until="domcontentloaded")
                await asyncio.sleep(3)
                if foreground:
                    await force_page_foreground(page, "tracking homepage")
                logger.info(f"[tracking][perf] homepage_loaded elapsed={time.perf_counter() - step_t0:.2f}s")

                step_t0 = time.perf_counter()
                order_link = page.locator('xpath=(//a[text()="订单管理"])[1]')
                await order_link.wait_for(state="visible", timeout=15000)
                await order_link.click()
                await asyncio.sleep(3)
                if foreground:
                    await force_page_foreground(page, "tracking order page")
                if page.is_closed():
                    raise RuntimeError("抖店订单页面在筛选前被关闭")
                logger.info(f"[tracking][perf] order_page_opened elapsed={time.perf_counter() - step_t0:.2f}s")

                step_t0 = time.perf_counter()
                filter_btn = page.locator('xpath=//span[text()="24h需发货及揽收"]')
                await filter_btn.wait_for(state="visible", timeout=15000)
                await filter_btn.click()
                await asyncio.sleep(3)
                logger.info(f"[tracking][perf] filter_applied elapsed={time.perf_counter() - step_t0:.2f}s")

                page_num = 1
                while True:
                    logger.info(f"[tracking] 第 {page_num} 页")
                    cnt = await process_page(page, seen, new_numbers)
                    total_new += cnt
                    logger.info(f"[tracking] 第 {page_num} 页新增 {cnt} 条")

                    next_btn = page.locator(
                        'xpath=//li[@title="下一页" and not(contains(@class,"disabled"))]/button'
                    )
                    if await next_btn.count() > 0 and await next_btn.first.is_visible(timeout=3000):
                        step_t0 = time.perf_counter()
                        await next_btn.first.click()
                        await asyncio.sleep(3)
                        logger.info(f"[tracking][perf] next_page elapsed={time.perf_counter() - step_t0:.2f}s")
                        page_num += 1
                    else:
                        break
            finally:
                if context is not None:
                    try:
                        await context.close()
                    except Exception as close_err:
                        logger.warning(f"[tracking] 关闭上下文失败（已忽略）: {close_err}")
                if browser is not None:
                    try:
                        await browser.close()
                    except Exception as close_err:
                        logger.debug(f"[tracking] 关闭浏览器失败（已忽略）: {close_err}")
    except Exception as e:
        logger.exception(f"[tracking] 执行失败: {e}")
        logger.info(f"[tracking][perf] total elapsed={time.perf_counter() - rpc_t0:.2f}s")
        return {"ok": False, "error": str(e)[:500], "tracking_numbers": new_numbers}

    if new_numbers:
        append_history(new_numbers)

    logger.info(f"[RPC] tracking_export 完成: 新增 {total_new} 条")
    logger.info(f"[tracking][perf] total elapsed={time.perf_counter() - rpc_t0:.2f}s")
    return {
        "ok": True,
        "total_new": total_new,
        "tracking_numbers": new_numbers,
        "history_file": HISTORY_FILE,
    }
