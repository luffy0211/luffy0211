"""
3e3e 列表页+详情页完整采集 — 纯 HTTP 请求
复用本地 Playwright 登录态 cookies
"""
import os
import sys
import json
import re
import time
import shutil
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests
from bs4 import BeautifulSoup

from config import E3E3_STATE_FILE, IMAGE_ROOT

START_URL = "https://www.3e3e.cn/newstyle/page1.html?sort=defaultSort&fromTime=20260509&cid=73"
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
    return {c["name"]: c["value"] for c in state.get("cookies", [])}


def get_session(cookies: dict) -> requests.Session:
    s = requests.Session()
    s.cookies.update(cookies)
    s.headers.update(HEADERS)
    return s


# ─── 列表页 ─────────────────────────────────────────────────────────────

def parse_list(html: str) -> list[dict]:
    """从列表页提取所有商品链接和基本信息"""
    soup = BeautifulSoup(html, "lxml")
    container = soup.select_one("#pjax-container > div:nth-of-type(1) > ul")
    if not container:
        print("[警告] 未找到列表容器")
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
        except Exception as e:
            print(f"  列表解析失败: {e}")
    return items


def parse_pagination(html: str, current_url: str) -> tuple[str | None, int, int]:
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

    # 不光依赖 href（可能是 javascript:;），直接用页码构造
    if current_page < total_pages:
        next_page = current_page + 1
        next_url = re.sub(r'page\d+', f'page{next_page}', current_url)
        return next_url, current_page, total_pages

    return None, current_page, total_pages


def fetch_all_links(session: requests.Session, start_url: str) -> list[dict]:
    """遍历所有列表页，提取全部商品链接"""
    all_links = []
    prev_titles = set()
    page = 1

    while True:
        url = re.sub(r'page\d+', f'page{page}', start_url)
        print(f"\n[列表] 第 {page} 页: {url[:80]}...")
        resp = session.get(url, timeout=30)
        resp.encoding = "utf-8"
        if resp.status_code != 200:
            print(f"[错误] HTTP {resp.status_code}")
            break

        items = parse_list(resp.text)
        if not items:
            print("  无商品，停止")
            break

        # 用标题集合判断是否跟上一页完全相同
        cur_titles = frozenset(i["title"] for i in items)
        if cur_titles == prev_titles:
            print("  与上一页重复，已到末尾")
            break
        prev_titles = cur_titles

        for item in items:
            item["index"] = len(all_links) + 1
        all_links.extend(items)

        # 从分页区获取总页数
        _, _, total = parse_pagination(resp.text, url)
        print(f"  本页 {len(items)} 个，累计 {len(all_links)} 个，共约 {total} 页")

        if page >= total:
            print("  已到最后一页")
            break

        page += 1
        time.sleep(1)

    return all_links


# ─── 详情页 ─────────────────────────────────────────────────────────────

def http_get_retry(session: requests.Session, url: str, max_retries: int = 2, timeout: int = 20, **kwargs):
    """带重试的 GET 请求"""
    for attempt in range(max_retries + 1):
        try:
            resp = session.get(url, timeout=timeout, **kwargs)
            if "stream" not in kwargs:
                resp.encoding = "utf-8"
            return resp
        except Exception as e:
            if attempt < max_retries:
                print(f"  请求失败({attempt+1}/{max_retries+1}): {e}，1秒后重试...")
                time.sleep(1)
            else:
                raise e


def fetch_detail(session: requests.Session, url: str) -> dict | None:
    """进入商品详情页，提取全部数据和图片"""
    try:
        resp = http_get_retry(session, url)
        if resp.status_code != 200:
            print(f"  HTTP {resp.status_code}，跳过")
            return None
    except Exception as e:
        print(f"  请求失败: {e}，跳过")
        return None

    soup = BeautifulSoup(resp.text, "lxml")

    # 标题
    title_el = soup.select_one(".product-details h5, .detail-title, h1")
    title = title_el.get_text(strip=True).replace("复制", "").strip() if title_el else ""

    # 价格
    price_el = soup.select_one(".product-price-info strong i, .price i, .sale-price")
    price = price_el.get_text(strip=True) if price_el else ""

    # 属性（品牌/风格/面料/季节/材质/安全等级/身高/性别/颜色）
    attrs = {}
    attr_els = soup.select(".details-attribute-item, .attr-item, .param-item")
    for el in attr_els:
        text = el.get_text(strip=True)
        if "：" not in text:
            continue
        k, v = text.split("：", 1)
        k, v = k.strip(), v.strip()
        attr_map = {
            "风格": "style", "面料": "fabric", "材质成分": "material",
            "适用季节": "season", "安全类别": "safety_level", "安全等级": "safety_level",
            "身高": "height", "适用性别": "gender", "颜色分类": "color",
            "品牌": "brand", "货号": "item_no",
        }
        key = attr_map.get(k, k)
        # 颜色用空格/换行分隔多个值，归一化为空格分隔
        if key == "color":
            v = " ".join(v.replace(",", " ").replace("，", " ").replace("\n", " ").split())
        attrs[key] = v

    # 供应商信息
    shop_el = soup.select_one(".shop-name, .store-name, .supplier-name")
    shop_name = shop_el.get_text(strip=True) if shop_el else ""

    # 所有图片 URL
    img_urls = []
    for img in soup.select(".small-img-list img, .sku-wrap img, .product-images img, .detail-img img"):
        src = img.get("data-url") or img.get("data-src") or img.get("src") or ""
        if src and src not in img_urls:
            img_urls.append(src)

    # 详情描述图片
    for img in soup.select(".detail-content img, .product-description img, .desc-img"):
        src = img.get("data-url") or img.get("src") or ""
        if src and src not in img_urls:
            img_urls.append(src)

    return {
        "title": title,
        "price": price,
        "attrs": attrs,
        "shop_name": shop_name,
        "image_urls": img_urls,
    }


def download_images(session: requests.Session, img_urls: list[str], save_dir: str) -> list[str]:
    """下载图片到本地目录，返回成功路径列表"""
    os.makedirs(save_dir, exist_ok=True)
    saved = []
    for i, url in enumerate(img_urls):
        try:
            ext = os.path.splitext(url.split("?")[0])[1].lower()
            if ext not in IMG_EXTS:
                ext = ".jpg"
            fname = f"img_{i+1:02d}{ext}"
            fpath = os.path.join(save_dir, fname)
            resp = http_get_retry(session, url, max_retries=2, timeout=30)
            if resp.status_code == 200:
                with open(fpath, "wb") as f:
                    for chunk in resp.iter_content(8192):
                        f.write(chunk)
                saved.append(fpath)
            else:
                print(f"    下载失败 [{i+1}]: HTTP {resp.status_code}")
        except Exception as e:
            print(f"    下载异常 [{i+1}]: {e}，跳过")
    return saved


# ─── 主流程 ─────────────────────────────────────────────────────────────

def main():
    if not os.path.exists(E3E3_STATE_FILE):
        print(f"[错误] 未找到 3e3e 登录状态: {E3E3_STATE_FILE}")
        return

    cookies = load_cookies(E3E3_STATE_FILE)
    session = get_session(cookies)
    print(f"[0] 加载 {len(cookies)} 个 cookies")

    # 1. 收集所有列表链接
    print("\n" + "=" * 50)
    print("  第一步：遍历列表页收集商品链接")
    print("=" * 50)
    links = fetch_all_links(session, START_URL)

    if not links:
        print("[错误] 列表为空")
        return

    print(f"\n[汇总] 共 {len(links)} 个商品链接")

    # 2. 逐个抓详情 + 下载图片
    print("\n" + "=" * 50)
    print("  第二步：进入详情页采集数据 + 下载图片")
    print("=" * 50)

    products = []
    base_dir = os.path.join(IMAGE_ROOT, f"3e3e_{datetime.now().strftime('%Y%m%d')}")
    os.makedirs(base_dir, exist_ok=True)

    for idx, item in enumerate(links, 1):
        url = item.get("url", "")
        if not url:
            continue
        print(f"\n[{idx}/{len(links)}] {item.get('title', '?')[:40]}...")

        detail = fetch_detail(session, url)
        if not detail:
            products.append({**item, "detail_error": True})
            continue

        # 下载图片
        product_dir = os.path.join(base_dir, re.sub(r'[\\/*?:"<>|]', "_", detail["title"])[:40])
        img_paths = download_images(session, detail["image_urls"], product_dir)

        products.append({
            "index": idx,
            "title": detail["title"],
            "price": detail["price"],
            "shop_name": detail["shop_name"],
            "attrs": detail["attrs"],
            "list_url": url,
            "image_urls": detail["image_urls"],
            "image_paths": img_paths,
        })
        time.sleep(0.5)  # 礼貌等待

    # 3. 后处理过滤
    filtered = []
    removed = 0
    for p in products:
        attrs = p.get("attrs", {})
        gender = attrs.get("gender", "")
        height = attrs.get("height", "")
        skip = False
        if "男童" in str(gender) or "男" == str(gender).strip():
            skip = True
        nums = re.findall(r'\d+', str(height))
        if nums and any(int(n) > 90 for n in nums):
            skip = True
        if skip:
            # 删除该商品图片目录
            for img_path in p.get("image_paths", []):
                img_dir = os.path.dirname(img_path)
                if os.path.isdir(img_dir):
                    shutil.rmtree(img_dir, ignore_errors=True)
                    break
            removed += 1
            continue
        filtered.append(p)

    print(f"\n[筛选] {len(products)} → {len(filtered)} 个（删除 {removed} 个 + 图片）")

    # 4. 保存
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
    print(f"\n[完成] {success}/{len(products)} 成功 → {OUTPUT_FILE}")
    print(f"  图片目录: {base_dir}")


if __name__ == "__main__":
    main()
