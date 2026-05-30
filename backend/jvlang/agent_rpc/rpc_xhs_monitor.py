"""Agent RPC: rpc_xhs_monitor — 抓取小红书货架商品列表（30天销量/库存）"""
import logging
import os

logger = logging.getLogger("agent.rpc_xhs_monitor")

XHS_SHELF_URL = "https://ark.xiaohongshu.com/app-item/list/shelf"


async def rpc_xhs_monitor(params: dict) -> dict:
    """抓取小红书商品列表，供服务器端监控匹配"""
    from config import XHS_STATE_FILE, get_state_file

    account_name = params.get("account_name")
    state_file = get_state_file("xhs", account_name) if account_name else XHS_STATE_FILE

    if not os.path.exists(state_file):
        return {"ok": False, "error": f"小红书未登录: {state_file}"}

    from playwright.async_api import async_playwright
    from utils.browser import launch_browser

    products = []
    async with async_playwright() as p:
        browser = await launch_browser(
            p,
            channel="msedge",
            foreground=params.get("browser_mode") == "foreground",
        )
        context = await browser.new_context(storage_state=state_file, no_viewport=True)
        page = await context.new_page()

        try:
            await page.goto(XHS_SHELF_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(3000)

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

        except Exception as e:
            logger.error(f"小红书监控抓取异常: {e}")
        finally:
            await browser.close()

    logger.info(f"小红书监控完成: {len(products)} 件商品")
    return {"ok": True, "products": products, "account_name": account_name}
