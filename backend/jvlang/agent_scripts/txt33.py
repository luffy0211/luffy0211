"""
3e3e 列表页+详情页完整采集
- 列表页：纯 HTTP 请求（快速遍历分页）
- 详情页：Playwright 自动化（抓取动态渲染的属性/SKU图/颜色/尺码/视频）
"""
import os
import sys
import re
import json
import time
import shutil
import asyncio
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from jvlang.config import E3E3_STATE_FILE, IMAGE_ROOT, BROWSER_CHANNEL
from jvlang.utils.browser import launch_browser, create_context
from jvlang.utils.logger import setup_logger

logger = setup_logger("txt33")

START_URL = "https://www.3e3e.cn/newstyle/page1.html?sort=shelvesTime&cid=73"
OUTPUT_FILE = os.path.join(os.path.dirname(__file__), "txt33_products.json")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.3e3e.cn/",
}
IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")


def load_cookies(state_file: str) -> dict:
    if not os.path.exists(state_file):
        raise FileNotFoundError(f"登录状态文件不存在: {state_file}")
    with open(state_file, "r", encoding="utf-8") as f:
        state = json.load(f)
    cookie_list = state.get("cookies", [])
    result = {}
    for c in cookie_list:
        name = c.get("name", "")
        if not name:
            continue
        domain = c.get("domain") or ""
        if domain and "3e3e" not in str(domain):
            continue
        result[name] = c.get("value", "")
    logger.info(f"[cookies] 从 {state_file} 加载 {len(result)}/{len(cookie_list)} 个 3e3e cookie: {list(result.keys())}")
    return result


def get_session(cookies: dict) -> requests.Session:
    s = requests.Session()
    for name, value in cookies.items():
        s.cookies.set(name, value, domain=".3e3e.cn", path="/")
    s.headers.update(HEADERS)
    logger.info(f"[session] Cookie header 长度: {len(s.cookies)} 个, headers: {dict(s.headers)}")
    return s


# ═══════════════════════════════════════════════════════════════
# 列表页（纯 HTTP）
# ═══════════════════════════════════════════════════════════════

def parse_list(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    container = soup.select_one("#pjax-container > div:nth-of-type(1) > ul")
    if not container:
        return []

    items = []
    for li in container.find_all("li"):
        try:
            img = li.find("img")
            img_src = img.get("src") or img.get("data-src") or ""

            title_el = li.find("h5") or li.find(class_=re.compile("title|name"))
            title = title_el.get_text(strip=True) if title_el else ""

            price_el = li.find("i") or li.find("strong") or li.find(class_=re.compile("price"))
            price = price_el.get_text(strip=True) if price_el else ""

            link_el = li.find("a")
            href = link_el.get("href", "") if link_el else ""
            if href and not href.startswith("http"):
                href = "https://www.3e3e.cn" + href

            items.append({"title": title, "price": price, "image": img_src, "url": href})
        except Exception:
            pass
    return items


def parse_pagination(html: str, current_url: str) -> tuple:
    soup = BeautifulSoup(html, "lxml")
    pager = soup.select_one("#pjax-container > div:nth-of-type(2) > div")
    if not pager:
        return None, 1, 1

    total_pages = 1
    current_page = 1
    for a in pager.find_all("a"):
        text = a.get_text(strip=True)
        classes = a.get("class", [])
        if "active" in classes and text.isdigit():
            current_page = int(text)
        if text.isdigit():
            total_pages = max(total_pages, int(text))

    if current_page < total_pages:
        next_page = current_page + 1
        next_url = re.sub(r'page\d+', f'page{next_page}', current_url)
        return next_url, current_page, total_pages
    return None, current_page, total_pages


def fetch_all_links(session: requests.Session, start_url: str, max_links: int = 0) -> list[dict]:
    """遍历列表页提取商品链接。max_links>0 时提前停止。"""
    all_links = []
    prev_titles = set()
    page = 1

    while True:
        url = re.sub(r'page\d+', f'page{page}', start_url)
        logger.info(f"[列表] 第 {page} 页: {url[:100]}...")
        logger.info(f"[请求] URL={url}")
        logger.info(f"[请求] Cookies({len(session.cookies)}个)={[(c.name, c.value[:20]) for c in session.cookies]}")
        logger.info(f"[请求] Headers={dict(session.headers)}")
        resp = session.get(url, timeout=30)
        resp.encoding = "utf-8"
        if resp.status_code != 200:
            logger.error(f"HTTP {resp.status_code}")
            logger.error(f"[响应] Headers={dict(resp.headers)}")
            logger.error(f"[响应] Body(前500字)={resp.text[:500]}")
            break

        items = parse_list(resp.text)
        if not items:
            logger.info("无商品，停止")
            break

        cur_titles = frozenset(i["title"] for i in items)
        if cur_titles == prev_titles:
            logger.info("与上一页重复，已到末尾")
            break
        prev_titles = cur_titles

        for item in items:
            item["index"] = len(all_links) + 1
        all_links.extend(items)

        _, _, total = parse_pagination(resp.text, url)
        logger.info(f"  本页 {len(items)} 个，累计 {len(all_links)} 个，共约 {total} 页")

        if page >= total:
            logger.info("已到最后一页")
            break

        if max_links > 0 and len(all_links) >= max_links:
            all_links = all_links[:max_links]
            logger.info(f"已收集 {max_links} 个链接，停止列表爬取")
            break

        page += 1
        time.sleep(1)

    return all_links


# ═══════════════════════════════════════════════════════════════
# 详情页（Playwright 自动化）
# ═══════════════════════════════════════════════════════════════

def extract_product_spec(html: str) -> list[dict]:
    """从 HTML 中提取 productSpec JSON（SKU 结构化数据）"""
    m = re.search(r"var productSpec\s*=\s*JSON\.parse\('(.*?)'\)", html)
    if not m:
        return []
    raw = m.group(1)
    raw = raw.replace(r"\/", "/")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return []


async def fetch_detail_playwright(page, url: str, item: dict) -> dict | None:
    """用 Playwright 打开详情页，提取完整数据"""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        try:
            await page.wait_for_selector(".product-details h5", timeout=15000)
        except Exception:
            await page.wait_for_timeout(3000)
    except Exception as e:
        logger.error(f"  页面加载失败: {e}")
        return None

    result = {"list_url": url}

    # —— 标题 ——
    try:
        title_el = page.locator(".product-details h5").first
        if await title_el.count() > 0:
            result["title"] = (await title_el.inner_text()).strip().replace("复制", "").strip()
    except Exception:
        pass
    if not result.get("title"):
        result["title"] = item.get("title", "")

    # —— 价格 ——
    try:
        price_el = page.locator(".product-price-info").first
        if await price_el.count() > 0:
            result["price"] = (await price_el.inner_text()).strip()
    except Exception:
        pass
    if not result.get("price"):
        result["price"] = item.get("price", "")

    # —— 商品 ID ——
    try:
        pid_el = page.locator(".product-collect-btn").first
        if await pid_el.count() > 0:
            result["product_id"] = (await pid_el.get_attribute("monitor-productid")) or ""
    except Exception:
        pass

    # —— 主图（small-img-list 里的 img，反爬时重试） ——
    main_images = []
    for attempt in range(3):
        try:
            main_img_els = page.locator("#thumblist img")
            count = await main_img_els.count()
            for i in range(count):
                src = (await main_img_els.nth(i).get_attribute("data-url")) or \
                      (await main_img_els.nth(i).get_attribute("src")) or ""
                if src and src not in main_images:
                    main_images.append(src)
        except Exception:
            pass
        if main_images:
            break
        if attempt < 2:
            logger.warning(f"  主图为空，3秒后重试({attempt+2}/3)...")
            await page.wait_for_timeout(3000)
            try:
                await page.reload(wait_until="domcontentloaded")
                await page.wait_for_timeout(2000)
            except Exception:
                pass
    result["main_images"] = main_images

    # —— SKU 图（.properties-box-sku img） ——
    sku_images = []
    try:
        sku_img_els = page.locator(".properties-box-sku img")
        count = await sku_img_els.count()
        for i in range(count):
            src = (await sku_img_els.nth(i).get_attribute("src")) or \
                  (await sku_img_els.nth(i).get_attribute("data-url")) or ""
            if src and src not in sku_images and src not in main_images:
                sku_images.append(src)
    except Exception:
        pass
    result["sku_images"] = sku_images

    # —— 收集所有图片 URL（主图 + SKU） ——
    all_img_urls = list(main_images) + list(sku_images)

    # —— 视频（#video-flv） ——
    try:
        video_el = page.locator("#video-flv").first
        if await video_el.count() > 0:
            result["video_url"] = (await video_el.get_attribute("src")) or ""
    except Exception:
        result["video_url"] = ""

    # —— 颜色（.sku-warp-li） ——
    colors = []
    try:
        color_els = page.locator(".sku-warp-li")
        count = await color_els.count()
        for i in range(count):
            color = (await color_els.nth(i).get_attribute("data-color")) or ""
            if color and color not in colors:
                colors.append(color)
    except Exception:
        pass
    result["colors"] = colors

    # —— 尺码（.sku-size） ——
    sizes = []
    try:
        size_els = page.locator(".sku-size")
        count = await size_els.count()
        for i in range(count):
            size_text = (await size_els.nth(i).inner_text()).strip()
            if size_text and size_text not in sizes:
                sizes.append(size_text)
    except Exception:
        pass
    result["sizes"] = sizes

    # —— 属性（逐条 .details-attribute-item） ——
    attrs = []
    try:
        attr_els = page.locator(".details-attribute-item")
        count = await attr_els.count()
        for i in range(count):
            text = (await attr_els.nth(i).inner_text()).strip()
            if text:
                attrs.append(text)
    except Exception:
        pass
    result["attributes"] = attrs

    # —— 店铺 ——
    try:
        shop_el = page.locator(".supplier-name a").first
        if await shop_el.count() > 0:
            result["shop_name"] = (await shop_el.inner_text()).strip()
            result["shop_url"] = (await shop_el.get_attribute("href")) or ""
    except Exception:
        pass

    try:
        desc_el = page.locator(".desc").first
        if await desc_el.count() > 0:
            result["shop_address"] = (await desc_el.inner_text()).strip()
    except Exception:
        pass

    # —— 从 HTML 提取 productSpec JSON ——
    html_content = await page.content()
    specs = extract_product_spec(html_content)

    # 从 productSpec 补充尺码、颜色图片和价格，但不保留 product_specs 到最终输出
    for spec in specs:
        if spec.get("image") and spec["image"] not in all_img_urls:
            all_img_urls.append(spec["image"])
        for sku in spec.get("skus", []):
            price_val = sku.get("price")
            if price_val:
                if "min_price" not in result or price_val < result["min_price"]:
                    result["min_price"] = price_val
                if "max_price" not in result or price_val > result["max_price"]:
                    result["max_price"] = price_val
            # 从 SKU 提取尺码补充到 sizes 列表
            sku_size = str(sku.get("size", "")).strip()
            if sku_size and sku_size not in sizes:
                sizes.append(sku_size)
    result["sizes"] = sizes
    result["all_image_urls"] = all_img_urls

    return result


# ═══════════════════════════════════════════════════════════════
# 图片下载（HTTP）
# ═══════════════════════════════════════════════════════════════

def download_images_http(img_urls: list[str], save_dir: str) -> list[str]:
    os.makedirs(save_dir, exist_ok=True)
    saved = []
    session = requests.Session()
    session.headers.update(HEADERS)
    for i, url in enumerate(img_urls):
        try:
            ext = os.path.splitext(url.split("?")[0])[1].lower()
            if ext not in IMG_EXTS:
                ext = ".jpg"
            fname = f"img_{i+1:02d}{ext}"
            fpath = os.path.join(save_dir, fname)
            for attempt in range(3):
                try:
                    resp = session.get(url, timeout=30)
                    if resp.status_code == 200:
                        with open(fpath, "wb") as f:
                            f.write(resp.content)
                        saved.append(fpath)
                        break
                except Exception:
                    if attempt < 2:
                        time.sleep(1)
        except Exception:
            pass
    return saved


def download_video_http(video_url: str, save_dir: str, filename: str = "") -> str:
    """下载视频到本地，返回保存路径"""
    os.makedirs(save_dir, exist_ok=True)
    try:
        ext = os.path.splitext(video_url.split("?")[0])[1].lower()
        if ext not in (".mp4", ".avi", ".mov", ".webm", ".flv"):
            ext = ".mp4"
        fname = filename if filename else f"video{ext}"
        if not fname.endswith(ext):
            fname += ext
        fpath = os.path.join(save_dir, fname)
        resp = requests.get(video_url, timeout=120, headers=HEADERS)
        if resp.status_code == 200:
            with open(fpath, "wb") as f:
                f.write(resp.content)
            return fpath
    except Exception as e:
        logger.warning(f"  视频下载失败: {e}")
    return ""


# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

async def main(headless: bool = False, limit: int = 0, parallel: int = 4):
    if not os.path.exists(E3E3_STATE_FILE):
        logger.error(f"未找到 3e3e 登录状态: {E3E3_STATE_FILE}")
        return

    cookies = load_cookies(E3E3_STATE_FILE)
    session = get_session(cookies)
    logger.info(f"加载 {len(cookies)} 个 cookies")

    if headless:
        logger.info("模式: 无头浏览器")

    # ── 第一步：HTTP 遍历列表页 ──
    logger.info("=" * 50)
    logger.info("  第一步：HTTP 遍历列表页收集商品链接")
    logger.info("=" * 50)
    links = fetch_all_links(session, START_URL, max_links=limit)

    if not links:
        logger.error("列表为空")
        return
    logger.info(f"共 {len(links)} 个商品链接")

    # ── 第二步：Playwright 抓详情 ──
    logger.info("=" * 50)
    logger.info("  第二步：Playwright 自动化抓取详情页")
    logger.info("=" * 50)

    products = []
    base_dir = os.path.join(IMAGE_ROOT, f"3e3e_{datetime.now().strftime('%Y%m%d')}")
    os.makedirs(base_dir, exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL, headless=headless)
        context = await create_context(browser, state_file=E3E3_STATE_FILE, no_viewport=True)

        # 并行 tab 数
        n_tabs = max(1, min(6, parallel))
        pages = [await context.new_page() for _ in range(n_tabs)]
        logger.info(f"使用 {n_tabs} 个 tab 并行抓取详情")

        async def process_one(page, idx: int, item: dict):
            """单页处理一个商品，返回结果 dict"""
            url = item.get("url", "")
            if not url:
                return None
            logger.info(f"[{idx}/{len(links)}] {item.get('title', '?')[:40]}...")

            detail = await fetch_detail_playwright(page, url, item)
            if not detail:
                return {**item, "detail_error": True}

            product_name = detail.get("title", f"product_{idx}")
            safe_name = re.sub(r'[\\/*?:"<>|]', "_", product_name)[:50]
            product_dir = os.path.join(base_dir, safe_name)

            main_imgs = detail.get("main_images", [])
            main_paths = download_images_http(main_imgs, product_dir) if main_imgs else []
            sku_imgs = detail.get("sku_images", [])
            sku_dir = os.path.join(product_dir, "sku")
            sku_paths = download_images_http(sku_imgs, sku_dir) if sku_imgs else []
            # 视频下载到 product_dir/video/
            video_url = detail.get("video_url", "")
            video_dir = os.path.join(product_dir, "video")
            video_path = ""
            if video_url:
                video_path = download_video_http(video_url, video_dir, f"video.mp4")

            return {
                "index": idx,
                "title": detail.get("title", ""),
                "price": detail.get("price", ""),
                "min_price": detail.get("min_price"),
                "max_price": detail.get("max_price"),
                "product_id": detail.get("product_id", ""),
                "shop_name": detail.get("shop_name", ""),
                "shop_url": detail.get("shop_url", ""),
                "shop_address": detail.get("shop_address", ""),
                "raw_attributes": detail.get("attributes", []),
                "colors": detail.get("colors", []),
                "sizes": detail.get("sizes", []),
                "video_url": video_url,
                "video_path": video_path,
                "list_url": url,
                "main_images": main_imgs,
                "sku_images": sku_imgs,
                "main_image_paths": main_paths,
                "sku_image_paths": sku_paths,
            }

        # 分批并行处理
        batch_size = n_tabs
        for batch_start in range(0, len(links), batch_size):
            batch = links[batch_start:batch_start + batch_size]
            tasks = []
            for j, item in enumerate(batch):
                idx = batch_start + j + 1
                page = pages[j % n_tabs]
                tasks.append(process_one(page, idx, item))
            results = await asyncio.gather(*tasks)
            products.extend(r for r in results if r is not None)
            await asyncio.sleep(0.5)

        await browser.close()

    # ── 第三步：筛选（女童 + 小童 90-140cm） ──
    def _attr_val(attrs_list, key):
        """从 raw_attributes 列表中提取指定属性值"""
        for text in attrs_list:
            if key in text and "：" in text:
                return text.split("：", 1)[1].strip()
        return ""

    filtered = []
    removed = 0
    for p in products:
        raw = p.get("raw_attributes", [])
        gender = _attr_val(raw, "适用性别")
        height = _attr_val(raw, "身高")
        colors = p.get("colors", [])
        skip = False

        # 过滤男童
        all_text = f"{gender} {' '.join(colors)}"
        if "男童" in all_text or "男" == str(gender).strip():
            skip = True

        # 收集所有尺码数字（从属性 + SKU 尺码列表）
        size_nums = set()
        for src in [height, " ".join(p.get("sizes", []))]:
            size_nums.update(int(n) for n in re.findall(r'\d+', str(src)))

        # 小童 90-140：所有尺码必须 ≤ 140，且至少有一个 ≥ 90
        if size_nums:
            too_big = [n for n in size_nums if n > 140]
            if too_big:
                logger.info(f"  跳过(尺码超过140): sizes={sorted(size_nums)}")
                skip = True

        if skip:
            # 删除整个商品图片目录
            all_local = p.get("main_image_paths", []) + p.get("sku_image_paths", [])
            if p.get("video_path"):
                all_local.append(p["video_path"])
            for fpath in all_local:
                # 往上找到 product_dir（如 product_dir/sku/img_01.jpg → product_dir）
                parent = os.path.dirname(fpath)
                # 如果 parent 是 sku 子目录，再往上一层
                if os.path.basename(parent) == "sku":
                    parent = os.path.dirname(parent)
                if os.path.isdir(parent):
                    shutil.rmtree(parent, ignore_errors=True)
                    break
            removed += 1
            continue
        filtered.append(p)

    logger.info(f"[筛选] {len(products)} → {len(filtered)} 个（删除 {removed} 个 + 图片）")

    # 清理不需要的字段
    for p in filtered:
        p.pop("colors", None)
        p.pop("sizes", None)
        p.pop("main_images", None)
        p.pop("sku_images", None)

    # ── 第四步：保存 ──
    result = {
        "start_url": START_URL,
        "total": len(filtered),
        "total_before_filter": len(products),
        "crawled_at": datetime.now().isoformat(),
        "image_dir": base_dir,
        "items": filtered,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    success = sum(1 for p in products if not p.get("detail_error"))
    logger.info(f"[完成] {success}/{len(products)} 详情成功 → {OUTPUT_FILE}")
    logger.info(f"  图片目录: {base_dir}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--parallel", type=int, default=4, help="并行 tab 数 (1-6)")
    args = ap.parse_args()
    asyncio.run(main(headless=args.headless, limit=args.limit, parallel=args.parallel))
