"""
抖店商品列表抓取器 — 从 fxg.jinritemai.com/ffa/g/list 抓取全部商品。
支持分页翻页 + 虚拟滚动中间位置采集 + 标题去重。
"""
import re
from typing import Optional

from playwright.async_api import async_playwright, Page

try:
    from jvlang.utils.logger import setup_logger
    import jvlang.config as config
    from jvlang.agent_rpc.task_browser import force_page_foreground
except ImportError:
    from utils.logger import setup_logger
    import config
    from agent_rpc.task_browser import force_page_foreground

logger = setup_logger("doudian_crawler")

PRODUCT_LIST_URL = "https://fxg.jinritemai.com/ffa/g/list"

_DOUDIAN_PRODUCT_ID_RE = re.compile(
    r"(?:商品\s*ID|商品编号|商品编码|goods\s*id|product\s*id|ID|编号)[:：\s]*(\d{12,24})",
    re.IGNORECASE,
)
_DOUDIAN_LONG_ID_RE = re.compile(r"(?<!\d)(\d{12,24})(?!\d)")


class DoudianProductCrawler:
    def __init__(
        self,
        state_file: Optional[str] = None,
        dedup: bool = True,
        foreground: bool = True,
    ):
        self.state_file = state_file
        self.dedup = dedup
        self.foreground = foreground
        self._page: Optional[Page] = None

    async def run(self) -> list[dict]:
        """抓取单个店铺的全部商品，返回商品列表。"""
        if not self.state_file or not __import__("os").path.exists(self.state_file):
            logger.warning(f"state_file 不存在: {self.state_file}")

        playwright = await async_playwright().start()
        browser_args = ["--start-maximized"]
        if not self.foreground:
            browser_args.append("--window-position=-32000,-32000")
        else:
            browser_args.append("--window-position=0,0")
        browser = await playwright.chromium.launch(
            headless=False,
            channel=config.BROWSER_CHANNEL,
            args=browser_args,
        )

        context_kwargs = {
            "no_viewport": True,
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        }
        if self.state_file and __import__("os").path.exists(self.state_file):
            context_kwargs["storage_state"] = self.state_file

        context = await browser.new_context(**context_kwargs)
        self._page = await context.new_page()
        if not self.foreground:
            try:
                await self._page.evaluate("() => window.moveTo(-32000, -32000)")
            except Exception:
                pass
        else:
            await force_page_foreground(self._page, "doudian product monitor initial")
        products = []

        try:
            logger.info("正在打开抖店商品列表...")
            await self._page.goto(PRODUCT_LIST_URL, wait_until="domcontentloaded", timeout=30000)
            await self._page.wait_for_timeout(3000)
            if self.foreground:
                await force_page_foreground(self._page, "doudian product monitor list")

            await self._dismiss_popups()
            await self._switch_page_size(target="10")
            products = await self._paginate_and_collect()

        finally:
            if self._page and not self._page.is_closed():
                await self._page.close()
            await browser.close()
            await playwright.stop()

        logger.info(f"共抓取 {len(products)} 件商品")
        return products

    async def _switch_page_size(self, target: str = "10"):
        """切到 10条/页（参考 agent_main.py 退款功能）。"""
        try:
            btn = self._page.locator(
                'xpath=//span[contains(@class,"select-selection-item") and contains(@title,"条/页")]'
            )
            if not await btn.is_visible(timeout=2000):
                btn = self._page.locator('xpath=//*[contains(@class,"select-selector")]').first
            if await btn.is_visible(timeout=1000):
                await btn.click()
                await self._page.wait_for_timeout(800)

                option = self._page.locator(
                    f'xpath=//div[contains(@class,"select-item-option") and @title="{target} 条/页"]'
                )
                if not await option.is_visible(timeout=800):
                    option = self._page.locator(f'xpath=//*[@title="{target} 条/页"]').first
                if await option.is_visible(timeout=1000):
                    await option.click()
                    await self._page.wait_for_timeout(2000)
                    logger.info(f"已切换到 {target}条/页")
        except Exception as e:
            logger.debug(f"切换分页大小失败: {e}")

    async def _paginate_and_collect(self) -> list[dict]:
        """翻页 + 每页中间滚动采集。"""
        seen_titles: set = set()
        products: list[dict] = []

        for page_num in range(50):
            products_before = len(products)

            # 在当前页滚到中间触发虚拟表格渲染全部行
            if self.dedup:
                # 去重模式：多个位置互补
                offsets = [0.22, 0.30, 0.26]
            else:
                # 不去重模式：单位置，避免同页重复计数
                offsets = [0.25]
            for offset_pct in offsets:
                await self._page.evaluate(
                    f"window.scrollTo(0, document.body.scrollHeight * {offset_pct})"
                )
                await self._page.wait_for_timeout(500)
                await self._parse_visible_rows(seen_titles, products)

            page_new = len(products) - products_before
            logger.info(f"第 {page_num + 1} 页: +{page_new}, 累计 {len(products)}")

            # 翻页
            if not await self._click_next_page():
                break

        return products

    async def _parse_visible_rows(self, seen_titles: set, products: list):
        """解析当前可见行，标题去重。"""
        rows = self._page.locator(
            'xpath=//tr[contains(@class,"ecom-g-table-row")]'
            '//div[contains(@class,"style_productNameNew__")]'
            '/ancestor::tr[contains(@class,"ecom-g-table-row")]'
        )
        row_count = await rows.count()
        for i in range(row_count):
            try:
                row = rows.nth(i)
                title_el = row.locator('xpath=.//div[contains(@class,"style_productNameNew__")]')
                if not await title_el.is_visible(timeout=500):
                    continue
                title = (await title_el.text_content() or "").strip()
                if not title:
                    continue
                if self.dedup and title in seen_titles:
                    continue
                seen_titles.add(title)
                product = await self._parse_row(row, title)
                products.append(product)
            except Exception:
                continue

    async def _click_next_page(self) -> bool:
        """点击下一页，返回 False 表示已到最后一页。"""
        selectors = [
            'xpath=//li[contains(@class,"ecom-g-pagination-next") and not(contains(@class,"disabled"))]',
            'xpath=//li[contains(@class,"next") and not(contains(@class,"disabled"))]',
            'xpath=//button[contains(text(),"下一页") and not(@disabled)]',
            'xpath=//li[contains(text(),"下一页")]',
            'xpath=//*[contains(@class,"pagination-next") and not(contains(@class,"disabled"))]',
            'xpath=//*[@title="下一页"]',
            'xpath=//*[text()="下一页"]',
        ]
        for sel in selectors:
            btn = self._page.locator(sel).first
            try:
                if await btn.is_visible(timeout=300):
                    cls = await btn.get_attribute("class") or ""
                    disabled = await btn.get_attribute("disabled") or ""
                    if "disabled" in cls or disabled in ("true", "disabled"):
                        continue
                    await btn.click()
                    await self._page.wait_for_timeout(2000)
                    return True
            except Exception:
                continue

        # JS 兜底
        clicked = await self._page.evaluate("""() => {
            const all = document.querySelectorAll('li');
            for (const li of all) {
                const text = (li.innerText || li.textContent || '').trim();
                if (text === '下一页') {
                    if (!li.classList.contains('disabled') && !li.classList.contains('ecom-g-pagination-disabled')) {
                        li.click();
                        return true;
                    }
                }
            }
            return false;
        }""")
        if clicked:
            await self._page.wait_for_timeout(2000)
        return clicked

    @staticmethod
    async def _parse_row(row, title: str) -> dict:
        """从商品行提取价格、销量、库存、主图、商品ID。"""
        product = {"title": title, "sales_30d": 0, "sales_7d": 0, "price": "", "stock": 0, "image_url": "", "product_id": ""}

        # 商品ID优先从行属性读取，抖店虚拟表格常把商品ID放在 data-row-key。
        for attr in ("data-row-key", "data-id", "data-product-id", "data-goods-id", "id"):
            if product["product_id"]:
                break
            try:
                value = (await row.get_attribute(attr) or "").strip()
                product["product_id"] = DoudianProductCrawler._extract_product_id_from_text(value)
            except Exception:
                pass

        # 链接中的 product_id/goods_id/id 参数。
        try:
            link_el = row.locator('xpath=.//a[contains(@href, "product") or contains(@href, "detail") or contains(@href, "goods")]').first
            if await link_el.is_visible(timeout=300):
                href = (await link_el.get_attribute("href") or "").strip()
                if not product["product_id"]:
                    product["product_id"] = DoudianProductCrawler._extract_product_id_from_text(href)
        except Exception:
            pass

        # 兜底从整行文本提取。抖店当前列表的 ID 在标题下方普通文本节点里。
        if not product["product_id"]:
            try:
                row_text = await row.inner_text(timeout=500)
                product["product_id"] = DoudianProductCrawler._extract_product_id_from_text(row_text)
            except Exception:
                pass

        # 销量
        try:
            sales_el = row.locator(
                'xpath=.//td[contains(@class,"style_newSellTitle__")]'
                '//div[@style="margin-right: 4px;"]/div'
            )
            if await sales_el.is_visible(timeout=500):
                sales_text = (await sales_el.text_content() or "").strip()
                product["sales_30d"] = DoudianProductCrawler._parse_number(sales_text)
        except Exception:
            pass

        # 价格
        try:
            price_el = row.locator(
                'xpath=.//td[contains(@class,"price") or contains(@class,"Price")]'
            ).first
            if not await price_el.is_visible(timeout=300):
                price_el = row.locator('xpath=.//*[contains(text(),"¥") or contains(text(),"￥")]').first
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
                product["stock"] = DoudianProductCrawler._parse_number(stock_text)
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

    async def _dismiss_popups(self):
        try:
            await self._page.evaluate("""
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
            await self._page.wait_for_timeout(500)
        except Exception:
            pass

    @staticmethod
    def _parse_number(text: str) -> int:
        """从文本中提取数字，支持 '1.2万' 格式。"""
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

    @staticmethod
    def _extract_product_id_from_text(text: str) -> str:
        """Extract a Doudian product ID from attributes, links, or visible row text."""
        text = (text or "").strip()
        if not text:
            return ""
        labeled = _DOUDIAN_PRODUCT_ID_RE.search(text)
        if labeled:
            return labeled.group(1)
        generic = _DOUDIAN_LONG_ID_RE.search(text)
        return generic.group(1) if generic else ""
