"""Agent RPC: rpc_xhs_monitor — 抓取小红书货架商品列表（30天销量/库存）"""
import logging
import os

logger = logging.getLogger("agent.rpc_xhs_monitor")

XHS_SHELF_URL = "https://ark.xiaohongshu.com/app-item/list/shelf"
LOGIN_SELECTORS = [
    "text=登录",
    "text=扫码登录",
    "text=手机验证码登录",
    "text=请输入手机号",
]


async def _ensure_state_file(state_file: str, account_name: str | None, params: dict) -> tuple[bool, str | None]:
    if os.path.exists(state_file):
        return True, None

    if not params.get("auto_login") and params.get("browser_mode") == "hidden":
        return False, f"小红书未登录: {state_file}"

    logger.info("小红书商家后台登录态不存在，拉起可见浏览器登录: %s", state_file)
    try:
        try:
            from login.xiaohongshu_login import login_and_save_state
        except Exception:
            from jvlang.login.xiaohongshu_login import login_and_save_state
        await login_and_save_state(account_name)
    except Exception as e:
        logger.error("小红书商家后台登录失败: %s", e)
        return False, f"小红书商家后台登录失败: {e}"

    if not os.path.exists(state_file):
        return False, f"小红书登录态保存失败: {state_file}"
    return True, None


async def _looks_logged_out(page) -> bool:
    current_url = page.url.lower()
    if any(key in current_url for key in ("login", "passport", "signin")):
        return True
    for selector in LOGIN_SELECTORS:
        try:
            if await page.query_selector(selector):
                return True
        except Exception:
            pass
    return False


async def _login_and_refresh_state(account_name: str | None, state_file: str) -> tuple[bool, str | None]:
    logger.info("拉起小红书商家后台可见登录: %s", state_file)
    try:
        try:
            from login.xiaohongshu_login import login_and_save_state
        except Exception:
            from jvlang.login.xiaohongshu_login import login_and_save_state
        await login_and_save_state(account_name)
    except Exception as e:
        logger.error("小红书商家后台登录失败: %s", e)
        return False, f"小红书商家后台登录失败: {e}"

    if not os.path.exists(state_file):
        return False, f"小红书登录态保存失败: {state_file}"
    return True, None


async def rpc_xhs_monitor(params: dict) -> dict:
    """抓取小红书商品列表，供服务器端监控匹配"""
    from config import XHS_STATE_FILE, get_state_file

    account_name = params.get("account_name")
    state_file = get_state_file("xhs", account_name) if account_name else XHS_STATE_FILE

    auto_login = bool(params.get("auto_login") or params.get("browser_mode") != "hidden")
    ready, error = await _ensure_state_file(state_file, account_name, params)
    if not ready:
        return {"ok": False, "error": error}

    from playwright.async_api import async_playwright
    try:
        from agent_rpc.task_browser import force_page_foreground
    except Exception:
        from jvlang.agent_rpc.task_browser import force_page_foreground
    try:
        from utils.browser import BROWSER_ARGS_SAFE
    except Exception:
        BROWSER_ARGS_SAFE = [
            "--start-maximized",
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
        ]

    products = []
    async with async_playwright() as p:
        for attempt in range(2):
            background = params.get("browser_mode") == "hidden"
            browser_args = list(BROWSER_ARGS_SAFE)
            if background:
                browser_args.append("--window-position=-32000,-32000")
            browser = await p.chromium.launch(
                channel="msedge",
                headless=False,
                args=browser_args,
            )
            context = await browser.new_context(
                storage_state=state_file,
                no_viewport=True,
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
            )
            page = await context.new_page()
            if background:
                try:
                    await page.evaluate("() => window.moveTo(-32000, -32000)")
                except Exception:
                    pass
            else:
                await force_page_foreground(page, "xhs monitor initial")

            try:
                await page.goto(XHS_SHELF_URL, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)
                if not background:
                    await force_page_foreground(page, "xhs monitor shelf")
                if await _looks_logged_out(page):
                    try:
                        await context.close()
                    except Exception:
                        pass
                    await browser.close()
                    if not auto_login or attempt > 0:
                        return {"ok": False, "error": f"小红书登录态已失效: {state_file}"}
                    ok, login_error = await _login_and_refresh_state(account_name, state_file)
                    if not ok:
                        return {"ok": False, "error": login_error}
                    continue

                while True:
                    # 等待表格加载
                    await page.wait_for_selector("tr", timeout=15000)
                    await page.wait_for_timeout(1000)

                    # JS 提取当前页数据
                    page_data = await page.evaluate("""() => {
                        const rows = document.querySelectorAll('tr');
                        const items = [];
                        for (const row of rows) {
                            const titleEl = row.querySelector('.product-title');
                            if (!titleEl) continue;
                            const title = (titleEl.textContent || '').trim();
                            if (!title) continue;

                            const salesEl = row.querySelector('.item-sale-qty-cell span');
                            const sales = parseInt(salesEl?.textContent?.trim()) || 0;

                            const stockEl = row.querySelector('.stock-cell span');
                            const stock = parseInt(stockEl?.textContent?.trim()) || 0;

                            const idEl = row.querySelector('.ids-wrapper span');
                            let product_id = '';
                            if (idEl) {
                                const idText = (idEl.textContent || '').trim().replace('商品ID:', '').replace('商品ID：', '').trim();
                                product_id = idText;
                            }

                            items.push({title, sales_30d: sales, stock, product_id});
                        }
                        return items;
                    }""")
                    products.extend(page_data)
                    logger.info(f"小红书抓取 {len(page_data)} 件商品 (累计 {len(products)})")

                    # 下一页（JS 判断：最后一个带 SVG 图标的页码按钮）
                    has_next = await page.evaluate("""() => {
                        const pages = document.querySelectorAll('.d-pagination-page');
                        // 找所有带 SVG 的（箭头按钮），最后一个就是"下一页"
                        let nextBtn = null;
                        for (const p of pages) {
                            if (p.querySelector('svg')) nextBtn = p;
                        }
                        if (nextBtn && !nextBtn.classList.contains('--color-text-disabled')) {
                            nextBtn.click();
                            return true;
                        }
                        return false;
                    }""")
                    if has_next:
                        await page.wait_for_timeout(2000)
                    else:
                        break
                break

            except Exception as e:
                logger.error(f"小红书监控抓取异常: {e}")
                break
            finally:
                try:
                    await context.close()
                except Exception:
                    pass
                try:
                    await browser.close()
                except Exception:
                    pass

    logger.info(f"小红书监控完成: {len(products)} 件商品")
    return {"ok": True, "products": products, "account_name": account_name}
