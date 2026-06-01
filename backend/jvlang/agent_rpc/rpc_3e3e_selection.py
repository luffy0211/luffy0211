"""Agent RPC: rpc_3e3e_selection"""
import os
import shutil
import asyncio
import logging

logger = logging.getLogger("agent.rpc_3e3e_selection")

MAX_AGE_DAYS = 3          # 常规保留天数
LOW_DISK_DAYS = 1         # 磁盘紧张时只保留天数
DISK_THRESHOLD_GB = 20    # 低于此值触发激进清理


def _cleanup_old_3e3e_dirs(image_root: str, dry_run: bool = False):
    """清理过期 3e3e 文件夹，返回清理计数。"""
    if not os.path.isdir(image_root):
        return 0

    import re
    from datetime import datetime, timedelta

    today = datetime.now().date()
    keep_days = MAX_AGE_DAYS

    # 检测磁盘空间
    try:
        usage = shutil.disk_usage(image_root)
        free_gb = usage.free / (1024 ** 3)
        if free_gb < DISK_THRESHOLD_GB:
            keep_days = LOW_DISK_DAYS
            logger.warning(f"[cleanup] 磁盘余量 {free_gb:.1f}GB < {DISK_THRESHOLD_GB}GB，"
                           f"只保留最近 {keep_days} 天")
    except Exception:
        pass

    cutoff = today - timedelta(days=keep_days)
    cleaned = 0
    for entry in os.listdir(image_root):
        full = os.path.join(image_root, entry)
        if not os.path.isdir(full):
            continue
        m = re.match(r"3e3e_(\d{8})", entry)
        if not m:
            continue
        try:
            folder_date = datetime.strptime(m.group(1), "%Y%m%d").date()
        except ValueError:
            continue
        if folder_date < cutoff:
            logger.info(f"[cleanup] 删除过期文件夹: {entry}")
            try:
                shutil.rmtree(full, ignore_errors=True)
                cleaned += 1
            except Exception as e:
                logger.warning(f"[cleanup] 删除失败 {entry}: {e}")

    if cleaned:
        logger.info(f"[cleanup] 已清理 {cleaned} 个过期文件夹 (保留最近 {keep_days} 天)")
    return cleaned


def _list_existing_images(product_dir: str) -> list[str]:
    """列出 product_dir 下已有的图片文件（主图），用于跳过重下载。"""
    IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
    if not os.path.isdir(product_dir):
        return []
    files = []
    for f in sorted(os.listdir(product_dir)):
        if os.path.splitext(f)[1].lower() in IMG_EXTS:
            files.append(os.path.join(product_dir, f))
    return files


def _existing_sku_images(sku_dir: str) -> list[str]:
    """列出 sku 子目录下已有的图片。"""
    IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
    if not os.path.isdir(sku_dir):
        return []
    files = []
    for f in sorted(os.listdir(sku_dir)):
        if os.path.splitext(f)[1].lower() in IMG_EXTS:
            files.append(os.path.join(sku_dir, f))
    return files


async def rpc_3e3e_selection(params: dict) -> dict:
    """3e3e 选品 — 调用 txt33.py 同事代码"""
    import re
    from datetime import datetime
    from agent_scripts.txt33 import (
        load_cookies, get_session, fetch_all_links, fetch_detail_playwright,
        download_video_http, START_URL,
    )
    from config import E3E3_STATE_FILE, IMAGE_ROOT, BROWSER_CHANNEL
    try:
        from agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    except Exception:
        from jvlang.agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    from playwright.async_api import async_playwright
    import aiohttp

    if not os.path.exists(E3E3_STATE_FILE):
        return {"ok": False, "error": "3e3e 未登录，请先在账号管理中登录"}

    # ── 启动时清理过期文件夹 ──
    _cleanup_old_3e3e_dirs(IMAGE_ROOT)

    max_items = params.get("max_items", 0)
    foreground = params.get("browser_mode") != "hidden"
    logger.info(f"[3e3e-selection] 开始采集（上限 {max_items} 件）...")

    # ── 第一步：HTTP 遍历列表（同事 fetch_all_links，放线程池避免阻塞事件循环）──
    cookies = load_cookies(E3E3_STATE_FILE)
    session = get_session(cookies)
    loop = asyncio.get_event_loop()
    links = await loop.run_in_executor(
        None, lambda: fetch_all_links(session, START_URL, max_links=max_items)
    )
    if not links:
        return {"ok": False, "error": "列表为空"}

    logger.info(f"[3e3e-selection] 列表 {len(links)} 条，抓详情（5 并发）...")

    # ── 第二步：Playwright 抓详情（5 worker 并发）──
    base_dir = os.path.join(IMAGE_ROOT, f"3e3e_{datetime.now().strftime('%Y%m%d')}")
    os.makedirs(base_dir, exist_ok=True)

    WORKERS = 4
    queue = asyncio.Queue()
    for idx, item in enumerate(links):
        await queue.put((idx, item))

    raw_results = []
    results_lock = asyncio.Lock()
    total = len(links)
    done_count = 0

    IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
    HEADERS_DL = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                  "Referer": "https://www.3e3e.cn/"}

    async def download_images_async(img_urls: list[str], save_dir: str) -> list[str]:
        """异步并发下载图片，比同步 requests 快 5-10 倍"""
        os.makedirs(save_dir, exist_ok=True)
        saved = []

        async def dl_one(session, i, url):
            for attempt in range(2):
                try:
                    ext = os.path.splitext(url.split("?")[0])[1].lower()
                    if ext not in IMG_EXTS:
                        ext = ".jpg"
                    fpath = os.path.join(save_dir, f"img_{i+1:02d}{ext}")
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                        if resp.status == 200:
                            with open(fpath, "wb") as f:
                                f.write(await resp.read())
                            return fpath
                except Exception:
                    if attempt < 1:
                        await asyncio.sleep(0.5)
            return None

        connector = aiohttp.TCPConnector(limit=20, force_close=True)
        async with aiohttp.ClientSession(headers=HEADERS_DL, connector=connector) as session:
            tasks = [dl_one(session, i, url) for i, url in enumerate(img_urls)]
            results = await asyncio.gather(*tasks)
            saved = [r for r in results if r is not None]
        return saved

    async def worker(worker_id: int, context):
        nonlocal done_count
        page = await context.new_page()
        if foreground:
            await force_page_foreground(page, f"3e3e-selection worker {worker_id}")
        try:
            while True:
                try:
                    idx, item = queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
                url = item.get("url", "")
                if not url:
                    queue.task_done()
                    continue
                logger.info(f"[3e3e-selection] w{worker_id} [{idx+1}/{total}] {item.get('title', url)[:40]}")
                if foreground:
                    await force_page_foreground(page, f"3e3e-selection worker {worker_id} item {idx+1}")
                try:
                    detail = await fetch_detail_playwright(page, url, item)
                except Exception as e:
                    logger.warning(f"[3e3e-selection] w{worker_id} 详情失败: {e}")
                    queue.task_done()
                    continue
                if not detail:
                    queue.task_done()
                    continue

                # ── 预筛选（不下载图片，仅凭属性判断）──
                attrs_list = detail.get("attributes", [])
                def _get_attr(key):
                    for text in attrs_list:
                        if key in text and "：" in text:
                            return text.split("：", 1)[1].strip()
                    return ""

                gender = _get_attr("性别")
                height = _get_attr("身高")
                sizes_raw = detail.get("sizes", [])
                size_nums = set()
                for src in [height, " ".join(sizes_raw)]:
                    size_nums.update(int(n) for n in re.findall(r'\d+', str(src)))

                skip_reason = ""
                if "男" in gender:
                    skip_reason = "男童"
                elif size_nums:
                    if max(size_nums) > 140:
                        skip_reason = f"尺码超140 ({sorted(size_nums)})"
                    elif not any(n <= 90 for n in size_nums):
                        skip_reason = f"无90以下 ({sorted(size_nums)})"

                if skip_reason:
                    logger.info(f"[3e3e-selection] w{worker_id} 跳过({skip_reason}): "
                                f"{detail.get('title', '')[:30]}")
                    async with results_lock:
                        done_count += 1
                        raw_results.append({
                            "detail": detail,
                            "skipped": True,
                            "reason": skip_reason,
                            "list_url": url,
                        })
                    queue.task_done()
                    await asyncio.sleep(0.1)
                    continue

                # ── 通过筛选 → 下载图片 ──
                product_name = detail.get("title", f"product_{idx+1}")
                safe_name = re.sub(r'[\\/*?:"<>|]', "_", product_name)[:50]
                product_dir = os.path.join(base_dir, safe_name)

                main_imgs = detail.get("all_image_urls", [])
                sku_imgs = detail.get("sku_images", [])
                video_url = detail.get("video_url", "")

                # 检查是否已有图片（中断重跑时跳过下载）
                main_paths, sku_paths = [], []
                existing = _list_existing_images(product_dir)
                existing_sku = _existing_sku_images(os.path.join(product_dir, "sku"))
                if existing and (not sku_imgs or existing_sku):
                    logger.info(f"[3e3e-selection] w{worker_id} 图片已存在，跳过下载: "
                                f"{product_name[:30]} ({len(existing)} 主图)")
                    main_paths = existing
                    sku_paths = existing_sku
                else:
                    # 异步并发下载：主图 + SKU 图 + 视频
                    dl_tasks = []
                    if main_imgs:
                        dl_tasks.append(download_images_async(main_imgs, product_dir))
                    if sku_imgs:
                        dl_tasks.append(download_images_async(sku_imgs, os.path.join(product_dir, "sku")))
                    if video_url:
                        dl_tasks.append(asyncio.get_event_loop().run_in_executor(
                            None, lambda: download_video_http(video_url, os.path.join(product_dir, "video"), "video.mp4")))

                    main_paths, sku_paths = [], []
                    if dl_tasks:
                        gathered = await asyncio.gather(*dl_tasks)
                        i = 0
                        if main_imgs:
                            main_paths = gathered[i]
                            i += 1
                        if sku_imgs:
                            sku_paths = gathered[i]
                            i += 1

                async with results_lock:
                    done_count += 1
                    raw_results.append({
                        "detail": detail,
                        "main_image_urls": main_imgs,
                        "main_image_paths": main_paths,
                        "sku_image_paths": sku_paths,
                        "list_url": url,
                    })
                queue.task_done()
                await asyncio.sleep(0.3)
        finally:
            await page.close()

    async with async_playwright() as p:
        browser, context = await open_isolated_task_context(
            p, channel=BROWSER_CHANNEL, state_file=E3E3_STATE_FILE, foreground=foreground, no_viewport=True
        )
        try:
            await asyncio.gather(*[worker(i + 1, context) for i in range(WORKERS)])
        finally:
            try:
                await context.close()
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass

    # ── 第三步：汇总结果（已在 worker 中预筛选，只处理通过项）──
    def _attr_val(attrs_list, key):
        for text in attrs_list:
            if key in text and "：" in text:
                return text.split("：", 1)[1].strip()
        return ""

    products = []
    for r in raw_results:
        if r.get("skipped"):
            continue  # 已在 worker 中预筛跳过的，不处理

        detail = r["detail"]
        attrs_list = detail.get("attributes", [])

        gender = _attr_val(attrs_list, "性别")
        if "男" in gender:
            logger.info(f"[3e3e-selection] 跳过男童: {detail.get('title', '')[:30]}")
            continue

        height = _attr_val(attrs_list, "身高")
        sizes_raw = detail.get("sizes", [])
        size_nums = set()
        for src in [height, " ".join(sizes_raw)]:
            size_nums.update(int(n) for n in re.findall(r'\d+', str(src)))

        if size_nums:
            too_big = [n for n in size_nums if n > 140]
            if too_big:
                logger.info(f"[3e3e-selection] 跳过(尺码超过140): sizes={sorted(size_nums)} {detail.get('title', '')[:30]}")
                continue
            if not any(n <= 90 for n in size_nums):
                logger.info(f"[3e3e-selection] 跳过(无90及以下尺码): sizes={sorted(size_nums)} {detail.get('title', '')[:30]}")
                continue

        main_paths = r.get("main_image_paths", [])
        main_urls = r.get("main_image_urls", [])

        products.append({
            "title": detail.get("title", ""),
            "price": detail.get("price", ""),
            "url": r.get("list_url", ""),
            "style": _attr_val(attrs_list, "款式") or _attr_val(attrs_list, "风格"),
            "color": _attr_val(attrs_list, "颜色"),
            "season": _attr_val(attrs_list, "季节"),
            "material": _attr_val(attrs_list, "材质"),
            "fabric": _attr_val(attrs_list, "面料"),
            "safety_level": _attr_val(attrs_list, "安全等级"),
            "height": height,
            "gender": gender,
            "main_images": ";".join(main_paths),
            "sku_images": ";".join(r.get("sku_image_paths", [])),
            "image_urls": main_urls,
        })

    logger.info(f"[3e3e-selection] 完成: {len(products)}/{len(raw_results)} 件（过滤 {len(raw_results)-len(products)} 件）")

    return {"ok": True, "products": products, "image_dir": base_dir, "total": len(products)}
