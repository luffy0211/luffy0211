"""
3e3e 纯 HTTP 采集 — 列表页 + 详情页全部走 HTTP，无浏览器
- 列表页：FetcherSession（TLS 指纹伪装）
- 详情页：AsyncFetcher 并发 30（替代 Playwright）
- 输出格式与 txt33.py 完全一致，可直接被 txt33update.py 消费
"""
import os
import sys
import re
import json
import time
import random
import shutil
import asyncio
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bs4 import BeautifulSoup

from jvlang.config import E3E3_STATE_FILE, IMAGE_ROOT
from jvlang.utils.logger import setup_logger

logger = setup_logger("txt33_http")

START_URL = "https://www.3e3e.cn/newstyle/page1.html?sort=shelvesTime&cid=73"
OUTPUT_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "txt33_products.json")
IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.3e3e.cn/",
}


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
    logger.info(f"[cookies] 从 {state_file} 加载 {len(result)}/{len(cookie_list)} 个 3e3e cookie")
    return result


# ═══════════════════════════════════════════════════════════════
# 列表页（HTTP + BeautifulSoup，同 txt33.py）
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


# ═══════════════════════════════════════════════════════════════
# 详情页（纯 HTTP + BeautifulSoup，替代 Playwright）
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


def parse_detail_html(html: str, item: dict) -> dict | None:
    """纯 HTTP HTML 解析，提取所有字段（替代 Playwright 的 fetch_detail_playwright）"""
    soup = BeautifulSoup(html, "lxml")
    result = {"list_url": item.get("url", "")}

    # 标题
    title_el = soup.select_one(".product-details h5")
    if title_el:
        result["title"] = title_el.get_text(strip=True).replace("复制", "").strip()
    if not result.get("title"):
        result["title"] = item.get("title", "")

    # 价格
    price_el = soup.select_one(".product-price-info strong i")
    if price_el:
        result["price"] = price_el.get_text(strip=True)
    if not result.get("price"):
        result["price"] = item.get("price", "")

    # 商品 ID
    pid_el = soup.select_one(".product-collect-btn")
    if pid_el and pid_el.get("monitor-productid"):
        result["product_id"] = pid_el["monitor-productid"]

    # 主图
    main_images = []
    for img in soup.select(".small-img-list img"):
        src = img.get("data-url") or img.get("src") or ""
        if src and src not in main_images:
            main_images.append(src)
    result["main_images"] = main_images

    # SKU 图
    sku_images = []
    for img in soup.select("ul.sku-wrap img"):
        src = img.get("src") or img.get("data-url") or ""
        if src and src not in sku_images and src not in main_images:
            sku_images.append(src)
    result["sku_images"] = sku_images

    all_img_urls = list(main_images) + list(sku_images)

    # 视频
    video_el = soup.select_one("#video-flv")
    result["video_url"] = video_el.get("src", "") if video_el else ""

    # 颜色
    colors = []
    for el in soup.select(".sku-warp-li"):
        color = el.get("data-color", "").strip()
        if color and color not in colors:
            colors.append(color)
    result["colors"] = colors

    # 尺码
    sizes = []
    for el in soup.select(".sku-size"):
        text = el.get_text(strip=True)
        if text and text not in sizes:
            sizes.append(text)

    # 属性
    attrs = []
    for el in soup.select(".details-attribute-item"):
        text = el.get_text(strip=True)
        if text:
            attrs.append(text)
    result["attributes"] = attrs

    # 店铺
    shop_el = soup.select_one(".supplier-name a")
    if shop_el:
        result["shop_name"] = shop_el.get_text(strip=True)
        result["shop_url"] = shop_el.get("href", "")

    desc_el = soup.select_one(".desc")
    if desc_el:
        result["shop_address"] = desc_el.get_text(strip=True)

    # 从 productSpec JSON 补充尺码、颜色图片和价格
    specs = extract_product_spec(html)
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
            sku_size = str(sku.get("size", "")).strip()
            if sku_size and sku_size not in sizes:
                sizes.append(sku_size)
    result["sizes"] = sizes
    result["all_image_urls"] = all_img_urls

    return result


# ═══════════════════════════════════════════════════════════════
# 图片/视频下载（HTTP，同 txt33.py）
# ═══════════════════════════════════════════════════════════════

def download_images_http(img_urls: list[str], save_dir: str) -> list[str]:
    os.makedirs(save_dir, exist_ok=True)
    saved = []
    import requests as req
    session = req.Session()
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
    os.makedirs(save_dir, exist_ok=True)
    try:
        ext = os.path.splitext(video_url.split("?")[0])[1].lower()
        if ext not in (".mp4", ".avi", ".mov", ".webm", ".flv"):
            ext = ".mp4"
        fname = filename if filename else f"video{ext}"
        if not fname.endswith(ext):
            fname += ext
        fpath = os.path.join(save_dir, fname)
        import requests as req
        resp = req.get(video_url, timeout=120, headers=HEADERS)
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

async def main(limit: int = 0, parallel: int = 2, page_delay: float = 5):
    """纯 HTTP 采集主流程

    Args:
        limit:  限制商品数量，0=全量
        parallel: 详情页并发数（默认 2，极度保守）
        page_delay: 列表页翻页延迟（默认 5s）
    """
    if not os.path.exists(E3E3_STATE_FILE):
        logger.error(f"未找到 3e3e 登录状态: {E3E3_STATE_FILE}")
        return

    cookies = load_cookies(E3E3_STATE_FILE)
    logger.info(f"加载 {len(cookies)} 个 cookies")

    import requests as req

    session = req.Session()
    for name, value in cookies.items():
        session.cookies.set(name, value, domain=".3e3e.cn", path="/")
    session.headers.update(HEADERS)

    # ── 第一步：HTTP 遍历列表页 ──
    logger.info("=" * 50)
    logger.info("  第一步：HTTP 遍历列表页收集商品链接")
    logger.info("=" * 50)

    all_links = []
    prev_titles = set()
    page = 1

    while True:
        url = re.sub(r'page\d+', f'page{page}', START_URL)
        logger.info(f"[列表] 第 {page} 页: {url[:100]}...")
        resp = session.get(url, timeout=30)
        if resp.status_code != 200:
            logger.error(f"HTTP {resp.status_code}")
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
        if limit > 0 and len(all_links) >= limit:
            all_links = all_links[:limit]
            logger.info(f"已收集 {limit} 个链接，停止")
            break
        page += 1
        delay = page_delay + random.uniform(2, 8)  # 7-13s 随机
        time.sleep(delay)

    if not all_links:
        logger.error("列表为空")
        return
    logger.info(f"共 {len(all_links)} 个商品链接")

    # ── 第二步：Scrapling AsyncFetcher 并发抓详情 ──
    logger.info("=" * 50)
    logger.info("  第二步：Scrapling AsyncFetcher 并发抓取详情页")
    logger.info("=" * 50)

    from scrapling.fetchers import AsyncFetcher

    products = []
    base_dir = os.path.join(IMAGE_ROOT, f"3e3e_{datetime.now().strftime('%Y%m%d')}")
    os.makedirs(base_dir, exist_ok=True)

    sem = asyncio.Semaphore(parallel)
    success_count = 0
    fail_count = 0

    async def process_one(idx: int, item: dict) -> dict | None:
        nonlocal success_count, fail_count
        url = item.get("url", "")
        if not url:
            return None

        # 随机延迟 5-12s，模拟慢速人类浏览
        await asyncio.sleep(5 + random.random() * 7)

        async with sem:
            for attempt in range(3):
                try:
                    resp = await AsyncFetcher.get(
                        url, timeout=30, impersonate="chrome",
                        headers=HEADERS, cookies=cookies
                    )
                    if resp.status != 200:
                        if attempt < 2:
                            await asyncio.sleep(1)
                        continue
                    html = resp.body.decode("utf-8", errors="ignore")
                    detail = parse_detail_html(html, item)
                    if not detail:
                        if attempt < 2:
                            await asyncio.sleep(1)
                        continue

                    product_name = detail.get("title", f"product_{idx}")
                    safe_name = re.sub(r'[\\/*?:"<>|]', "_", product_name)[:50]
                    product_dir = os.path.join(base_dir, safe_name)

                    main_imgs = detail.get("main_images", [])
                    main_paths = download_images_http(main_imgs, product_dir) if main_imgs else []
                    sku_imgs = detail.get("sku_images", [])
                    sku_dir = os.path.join(product_dir, "sku")
                    sku_paths = download_images_http(sku_imgs, sku_dir) if sku_imgs else []
                    video_url = detail.get("video_url", "")
                    video_dir = os.path.join(product_dir, "video")
                    video_path = ""
                    if video_url:
                        video_path = download_video_http(video_url, video_dir, f"video.mp4")

                    success_count += 1
                    logger.info(f"[{idx}/{len(all_links)}] OK {product_name[:40]}...")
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
                except Exception as e:
                    if attempt < 2:
                        logger.warning(f"[{idx}] 第{attempt+1}次失败: {e}，重试...")
                        await asyncio.sleep(1)
                    else:
                        fail_count += 1
                        logger.error(f"[{idx}] 3次失败: {e}")
                        return {**item, "detail_error": True}

    tasks = [process_one(idx + 1, item) for idx, item in enumerate(all_links)]
    results = await asyncio.gather(*tasks)
    products = [r for r in results if r is not None]

    logger.info(f"[详情] {success_count}/{len(all_links)} 成功, {fail_count} 失败")

    # ── 第三步：筛选（女童 + 小童 90-140cm） ──
    def _attr_val(attrs_list, key):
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

        all_text = f"{gender} {' '.join(colors)}"
        if "男童" in all_text or "男" == str(gender).strip():
            skip = True

        size_nums = set()
        for src in [height, " ".join(p.get("sizes", []))]:
            size_nums.update(int(n) for n in re.findall(r'\d+', str(src)))

        if size_nums:
            too_big = [n for n in size_nums if n > 140]
            if too_big:
                logger.info(f"  跳过(尺码超过140): sizes={sorted(size_nums)}")
                skip = True

        if skip:
            all_local = p.get("main_image_paths", []) + p.get("sku_image_paths", [])
            if p.get("video_path"):
                all_local.append(p["video_path"])
            for fpath in all_local:
                parent = os.path.dirname(fpath)
                if os.path.basename(parent) == "sku":
                    parent = os.path.dirname(parent)
                if os.path.isdir(parent):
                    shutil.rmtree(parent, ignore_errors=True)
                    break
            removed += 1
            continue
        filtered.append(p)

    logger.info(f"[筛选] {len(products)} → {len(filtered)} 个（删除 {removed} 个）")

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

    logger.info(f"[完成] {OUTPUT_FILE}")
    logger.info(f"  图片目录: {base_dir}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="限制商品数，0=全量")
    ap.add_argument("--parallel", type=int, default=5, help="详情并发数 (默认5)")
    ap.add_argument("--page-delay", type=float, default=3.0, help="列表翻页延迟")
    args = ap.parse_args()
    asyncio.run(main(limit=args.limit, parallel=args.parallel, page_delay=args.page_delay))
