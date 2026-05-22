"""
测试脚本：用已有登录态抓取抖店商品列表，验证能不能抓到标题+销量。
用法：在 backend/ 目录下运行
  uv run python -m jvlang.crawler.test_doudian_crawler
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
import config

# 复用的解析逻辑（从 doudian_product_crawler.py 搬过来，避免依赖 BrowserSession）
import re

PRODUCT_LIST_URL = "https://fxg.jinritemai.com/ffa/g/list"


def parse_number(text: str) -> int:
    text = text.strip().replace(",", "").replace("+", "")
    if "万" in text:
        num = float(text.replace("万", "").strip())
        return int(num * 10000)
    try:
        return int(float(text))
    except ValueError:
        nums = "".join(ch for ch in text if ch.isdigit() or ch == ".")
        try:
            return int(float(nums)) if nums else 0
        except ValueError:
            return 0


async def test_crawl(state_file: str, store_label: str):
    """用指定的 state 文件登录抖店并抓取商品列表。"""
    print(f"\n{'='*60}")
    print(f"Shop: {store_label}")
    print(f"State: {state_file}")
    print(f"{'='*60}")

    if not os.path.exists(state_file):
        print(f"[ERROR] State file not found: {state_file}")
        return []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=config.BROWSER_CHANNEL,
            args=["--start-maximized"],
        )
        context = await browser.new_context(
            storage_state=state_file,
            no_viewport=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
        page = await context.new_page()

        products = []
        try:
            print("Opening product list...")
            await page.goto(PRODUCT_LIST_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(3000)

            # 切换每页显示条数：找到 "20条/页" 改为 "10条/页"
            await switch_page_size(page, target="10")

            # 关弹窗
            try:
                await page.evaluate("""
                    () => {
                        const btns = document.querySelectorAll('button');
                        for (const btn of btns) {
                            const text = btn.innerText || '';
                            if (text.includes('我知道了') || text.includes('确定')) {
                                btn.click();
                            }
                        }
                    }
                """)
                await page.wait_for_timeout(500)
            except Exception:
                pass

            # 抓取 + 翻页
            products = await scroll_and_collect(page)

        finally:
            await browser.close()

        print(f"\nTotal: {len(products)} products")
        if products:
            print(f"\nFirst 5 products:")
            for i, prod in enumerate(products[:5], 1):
                print(f"  {i}. [sales_30d={prod.get('sales_30d', 0)}] {prod.get('title', 'N/A')[:80]}")
                print(f"     price={prod.get('price', 'N/A')} | stock={prod.get('stock', 0)}")

        return products


async def switch_page_size(page, target: str = "10"):
    """将分页选择器切换为目标值（如 10条/页），借鉴 agent_main.py 退款功能的做法。"""
    print(f"  [PAGE_SIZE] Switching to {target}条/页...")
    try:
        # 点开下拉选择器（参考 agent_main.py:1002-1006）
        page_size_btn = page.locator(
            'xpath=//span[contains(@class,"select-selection-item") and contains(@title,"条/页")]'
        )
        if not await page_size_btn.is_visible(timeout=2000):
            # fallback: ecom 前缀
            page_size_btn = page.locator(
                'xpath=//*[contains(@class,"select-selector")]'
            ).first

        if await page_size_btn.is_visible(timeout=1000):
            await page_size_btn.click()
            await page.wait_for_timeout(800)
            print(f"  [PAGE_SIZE] Opened dropdown")
        else:
            print(f"  [PAGE_SIZE] Could not open dropdown")
            return

        # 选目标选项（参考 agent_main.py:1009: @title="20 条/页"）
        option = page.locator(
            f'xpath=//div[contains(@class,"select-item-option") and @title="{target} 条/页"]'
        )
        if not await option.is_visible(timeout=800):
            option = page.locator(
                f'xpath=//*[@title="{target} 条/页"]'
            ).first
        if not await option.is_visible(timeout=800):
            option = page.locator(
                f'xpath=//*[contains(text(),"{target} 条/页") or contains(text(),"{target}条/页")]'
            ).first

        if await option.is_visible(timeout=1000):
            await option.click()
            await page.wait_for_timeout(2000)
            print(f"  [PAGE_SIZE] Switched to {target}条/页")
        else:
            print(f"  [PAGE_SIZE] Option '{target}条/页' not found")
    except Exception as e:
        print(f"  [PAGE_SIZE] Error: {e}")


async def find_pagination(page):
    """检测分页控件：是否有下一页按钮、总页数。"""
    result = await page.evaluate("""() => {
        const info = {nextButtons: [], pageNumbers: [], totalText: ''};
        // 找包含 "下一页" 的按钮/li
        const all = document.querySelectorAll('*');
        for (const el of all) {
            const text = (el.innerText || el.textContent || '').trim();
            if (text === '下一页' || text === '下一頁') {
                info.nextButtons.push({
                    tag: el.tagName,
                    class: (el.className || '').substring(0, 80),
                    disabled: el.disabled || el.classList.contains('disabled') || false,
                });
            }
            if (text.match(/^\\d+$/) && el.tagName === 'LI') {
                info.pageNumbers.push(text);
            }
            if (text.match(/共\\s*\\d+\\s*条/) || text.match(/\\d+\\s*条/)) {
                info.totalText = text;
            }
        }
        // 查找 ecom-g-pagination 相关
        const paginations = document.querySelectorAll('[class*="pagination"]');
        for (const p of paginations) {
            info.nextButtons.push({
                tag: p.tagName,
                class: (p.className || '').substring(0, 80),
                innerText: (p.innerText || '').substring(0, 100),
            });
        }
        return info;
    }""")
    return result


async def _parse_current_rows(page, seen_titles: set, products: list) -> int:
    """解析当前可见的商品行，返回新增数量。"""
    rows = page.locator(
        'xpath=//tr[contains(@class,"ecom-g-table-row")]'
        '//div[contains(@class,"style_productNameNew__")]'
        '/ancestor::tr[contains(@class,"ecom-g-table-row")]'
    )
    row_count = await rows.count()
    new_count = 0
    skipped_invisible = 0
    skipped_empty = 0
    skipped_duplicate = 0
    dup_titles = []
    for i in range(row_count):
        try:
            row = rows.nth(i)
            title_el = row.locator(
                'xpath=.//div[contains(@class,"style_productNameNew__")]'
            )
            if not await title_el.is_visible(timeout=500):
                skipped_invisible += 1
                continue
            title = (await title_el.text_content() or "").strip()
            if not title:
                skipped_empty += 1
                continue
            if title in seen_titles:
                skipped_duplicate += 1
                dup_titles.append(title[:40])
                continue
            seen_titles.add(title)
            product = await parse_row(row, title)
            products.append(product)
            new_count += 1
        except Exception:
            continue
    if skipped_duplicate:
        print(f"    [DUP] {skipped_duplicate}x: {dup_titles}")
    return new_count


async def scroll_and_collect(page) -> list[dict]:
    """虚拟滚动 + 分页翻页。"""
    seen_titles: set = set()
    products: list[dict] = []

    has_pagination = True  # 抖店商品列表始终有分页
    max_pages = 50

    for page_num in range(max_pages):
        # === 当前页：在页面中间上下滚动，触发虚拟表格渲染全部行 ===
        products_before = len(products)

        # 先滚到顶部再慢慢往下
        await page.evaluate("window.scrollTo(0, 0)")
        await page.wait_for_timeout(400)

        # 在中间位置上下微调
        for offset_pct in [0.22, 0.30, 0.26]:
            await page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {offset_pct})")
            await page.wait_for_timeout(500)
            await _parse_current_rows(page, seen_titles, products)

        page_new_total = len(products) - products_before
        print(
            f"  Page {page_num + 1}: page_total={page_new_total}, grand_total={len(products)}"
        )

        # === 翻页 ===
        if has_pagination:
            # 多种策略找"下一页"按钮
            clicked = False
            next_selectors = [
                # 策略1: ecom-g-pagination-next (抖店专用)
                'xpath=//li[contains(@class,"ecom-g-pagination-next") and not(contains(@class,"disabled"))]',
                # 策略2: li 带 next class 且不带 disabled class
                'xpath=//li[contains(@class,"next") and not(contains(@class,"disabled"))]',
                # 策略2: button 文本 "下一页" 且未 disabled
                'xpath=//button[contains(text(),"下一页") and not(@disabled)]',
                # 策略3: li 文本 "下一页"
                'xpath=//li[contains(text(),"下一页")]',
                # 策略4: 任意元素 pagination-next 且不带 disabled
                'xpath=//*[contains(@class,"pagination-next") and not(contains(@class,"disabled"))]',
                # 策略5: title="下一页"
                'xpath=//*[@title="下一页"]',
                # 策略6: 找包含下一页文本的任意元素
                'xpath=//*[text()="下一页"]',
            ]
            for sel in next_selectors:
                btn = page.locator(sel).first
                try:
                    if await btn.is_visible(timeout=300):
                        # 检查是否被 disabled
                        cls = await btn.get_attribute("class") or ""
                        disabled = await btn.get_attribute("disabled") or ""
                        if "disabled" in cls or disabled == "true" or disabled == "disabled":
                            print(f"  -> Next button found but disabled: {sel[:60]}")
                            continue
                        print(f"  -> Clicking next page [{sel[:60]}]...")
                        await btn.click()
                        await page.wait_for_timeout(2000)
                        clicked = True
                        break
                except Exception:
                    continue

            if not clicked:
                # 最后尝试：直接用 JS 点击下一页
                js_clicked = await page.evaluate("""() => {
                    const all = document.querySelectorAll('li');
                    for (const li of all) {
                        if ((li.innerText || li.textContent || '').trim() === '下一页') {
                            if (!li.classList.contains('disabled') && !li.classList.contains('ecom-g-pagination-disabled')) {
                                li.click();
                                return true;
                            }
                        }
                    }
                    return false;
                }""")
                if js_clicked:
                    print(f"  -> Clicked next page via JS")
                    await page.wait_for_timeout(2000)
                else:
                    print(f"  -> No more pages (all strategies exhausted)")
                    break
        else:
            # 无分页，只滚一轮
            break

    return products


async def parse_row(row, title: str) -> dict:
    """从商品行提取价格、销量、库存、主图。"""
    product = {"title": title, "sales_30d": 0, "sales_7d": 0, "price": "", "stock": 0, "image_url": ""}

    # 销量
    try:
        sales_el = row.locator(
            'xpath=.//td[contains(@class,"style_newSellTitle__")]'
            '//div[@style="margin-right: 4px;"]/div'
        )
        if await sales_el.is_visible(timeout=500):
            sales_text = (await sales_el.text_content() or "").strip()
            product["sales_30d"] = parse_number(sales_text)
    except Exception:
        pass

    # 价格
    try:
        price_el = row.locator(
            'xpath=.//td[contains(@class,"price") or contains(@class,"Price")]'
        ).first
        if not await price_el.is_visible(timeout=300):
            price_el = row.locator(
                'xpath=.//*[contains(text(),"¥") or contains(text(),"￥")]'
            ).first
        if await price_el.is_visible(timeout=500):
            price_text = (await price_el.text_content() or "").strip()
            product["price"] = price_text.replace("¥", "").replace("￥", "").strip()
    except Exception:
        pass

    # 库存
    try:
        stock_el = row.locator(
            'xpath=.//td[contains(@class,"stock") or contains(@class,"Stock") '
            'or contains(@class,"inventory")]'
        ).first
        if await stock_el.is_visible(timeout=300):
            stock_text = (await stock_el.text_content() or "").strip()
            product["stock"] = parse_number(stock_text)
    except Exception:
        pass

    # 主图
    try:
        img_el = row.locator('xpath=.//img').first
        if await img_el.is_visible(timeout=500):
            product["image_url"] = (await img_el.get_attribute("src") or "").strip()
    except Exception:
        pass

    return product


async def main():
    # 找到所有抖店 state 文件
    state_dir = config.STATE_DIR
    doudian_states = []
    for f in os.listdir(state_dir):
        if f.startswith("doudian") and f.endswith("_state.json"):
            label = f.replace("doudian_", "").replace("_state.json", "") or "默认"
            doudian_states.append((label, os.path.join(state_dir, f)))

    if not doudian_states:
        print("[ERROR] No doudian state files found. Run doudian_login.py first.")
        return

    print(f"Found {len(doudian_states)} doudian state(s): {[s[0] for s in doudian_states]}")

    # 测试第一个店铺
    label, state_file = doudian_states[0]
    products = await test_crawl(state_file, label)

    if products:
        total_sales = sum(p.get("sales_30d", 0) or 0 for p in products)
        print(f"\n[OK] Test passed! Total 30d sales: {total_sales}")
    else:
        print("\n[WARN] No products found, check XPath or page structure")


if __name__ == "__main__":
    asyncio.run(main())
