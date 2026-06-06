"""Agent RPC: rpc_3e3e_selection"""
import os
import shutil
import asyncio
import json
import logging
import glob
import time
from urllib.parse import urlparse

logger = logging.getLogger("agent.rpc_3e3e_selection")

MAX_AGE_DAYS = 3          # 常规保留天数
LOW_DISK_DAYS = 1         # 磁盘紧张时只保留天数
DISK_THRESHOLD_GB = 20    # 低于此值触发激进清理
E3E3_LOGIN_URL = "https://www.3e3e.cn/user/login"
E3E3_LOGIN_ERROR = "3e3e 登录态已失效，请在账号管理重新登录采集账号"
E3E3_AUTH_COOKIE_NAMES = {
    "3e3ecn_v2",
    "user_hash",
    "user_is_user_login",
    "user_login_new",
    "user_sid",
    "user_user_id",
}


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


def _dedupe_urls(urls: list[str] | None) -> list[str]:
    """按原顺序去掉空 URL 和重复 URL。"""
    seen = set()
    result = []
    for url in urls or []:
        url = str(url or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        result.append(url)
    return result


def _existing_valid_images(image_dir: str) -> list[str]:
    """列出目录下真实存在且非空的图片文件。"""
    if not os.path.isdir(image_dir):
        return []
    valid = []
    for path in _list_existing_images(image_dir):
        try:
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                valid.append(path)
        except OSError:
            continue
    return valid


def _valid_saved_paths(paths: list[str] | None) -> list[str]:
    """过滤下载返回值，避免把空文件或不存在的路径写入 Product。"""
    result = []
    seen = set()
    for path in paths or []:
        path = str(path or "").strip()
        if not path or path in seen:
            continue
        try:
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                seen.add(path)
                result.append(path)
        except OSError:
            continue
    return result


def _is_3e3e_login_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url or ""))
    except Exception:
        return False
    host = (parsed.netloc or "").lower()
    path = (parsed.path or "").rstrip("/").lower()
    if host == "sso.3e3e.cn" or host.endswith(".sso.3e3e.cn"):
        return True
    return host.endswith("3e3e.cn") and path in {"/user/login", "/login"}


def _has_3e3e_auth_cookies(state_file: str, *, now: float | None = None) -> bool:
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return False
    now = time.time() if now is None else now
    found: set[str] = set()
    for cookie in data.get("cookies", []):
        name = str(cookie.get("name") or "")
        if name not in E3E3_AUTH_COOKIE_NAMES:
            continue
        domain = str(cookie.get("domain") or "").lower()
        if "3e3e.cn" not in domain:
            continue
        value = str(cookie.get("value") or "")
        if not value:
            continue
        expires = cookie.get("expires", -1)
        try:
            expires_value = float(expires)
        except (TypeError, ValueError):
            expires_value = -1
        if expires_value != -1 and expires_value <= now:
            continue
        found.add(name)
    return {"3e3ecn_v2", "user_sid", "user_is_user_login"}.issubset(found)


def _should_fail_detail_collection(total_links: int, result_count: int, failure_count: int) -> bool:
    """Detect massive detail-page failures so public list hits do not look successful."""
    if total_links <= 0 or failure_count <= 0:
        return False
    if result_count <= 0:
        return True
    high_failure = failure_count >= max(3, total_links // 2)
    sparse_results = result_count <= max(2, total_links // 5)
    return high_failure and sparse_results


async def _page_has_visible_3e3e_login_form(page) -> bool:
    selectors = [
        "input[type='password']",
        "input[placeholder*='密码']",
        "input[placeholder*='手机号']",
        "input[placeholder*='手机']",
        "input[placeholder*='验证码']",
    ]
    for selector in selectors:
        try:
            if await page.locator(selector).first.is_visible(timeout=800):
                return True
        except Exception:
            continue
    return False


async def _verify_3e3e_login_context(context, foreground: bool, force_page_foreground) -> tuple[bool, str]:
    page = await context.new_page()
    if foreground:
        await force_page_foreground(page, "3e3e login verify")
    try:
        await page.goto(E3E3_LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
        try:
            await page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        await page.wait_for_timeout(1200)
        current_url = page.url
        if _is_3e3e_login_url(current_url):
            return False, current_url
        if await _page_has_visible_3e3e_login_form(page):
            return False, current_url
        return True, current_url
    except Exception as e:
        logger.warning("[3e3e-selection] login verify failed: %s", e)
        return False, str(e)
    finally:
        try:
            await page.close()
        except Exception:
            pass


async def rpc_3e3e_selection(params: dict) -> dict:
    """3e3e 选品 — 调用 txt33.py 同事代码"""
    import re
    from datetime import datetime
    from agent_scripts.txt33 import (
        load_cookies, get_session, fetch_all_links, fetch_detail_playwright,
        download_images_http, download_video_http, START_URL,
    )
    from config import E3E3_STATE_FILE, IMAGE_ROOT, BROWSER_CHANNEL, STATE_DIR, get_state_file
    try:
        from agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    except Exception:
        from jvlang.agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    from playwright.async_api import async_playwright
    import aiohttp

    account_name = str(params.get("account_name") or "").strip() or None
    state_file = get_state_file("3e3e", account_name) if account_name else E3E3_STATE_FILE
    if not os.path.exists(state_file):
        if account_name:
            logger.warning(
                "[3e3e-selection] account state missing account=%s state=%s",
                account_name,
                state_file,
            )
        else:
            state_files = sorted(glob.glob(os.path.join(STATE_DIR, "3e3e_*_state.json")))
            if len(state_files) == 1:
                state_file = state_files[0]
                account_name = "auto"
                logger.info("[3e3e-selection] using only discovered account state: %s", state_file)
            elif len(state_files) > 1:
                logger.warning("[3e3e-selection] multiple account states found, account_name required: %s", state_files)
                return {"ok": False, "error": "检测到多个 3e3e 登录态，请选择采集账号"}
        if not os.path.exists(state_file):
            logger.warning("[3e3e-selection] state not found account=%s state=%s", account_name or "-", state_file)
            return {"ok": False, "error": "3e3e 未登录，请先在账号管理中登录"}

    # ── 启动时清理过期文件夹 ──
    _cleanup_old_3e3e_dirs(IMAGE_ROOT)

    max_items = params.get("max_items", 0)
    foreground = params.get("browser_mode") != "hidden"
    logger.info(
        "[3e3e-selection] state selected account=%s state=%s",
        account_name or "default",
        state_file,
    )
    logger.info(f"[3e3e-selection] 开始采集（上限 {max_items} 件）...")

    if not _has_3e3e_auth_cookies(state_file):
        logger.warning(
            "[3e3e-selection] login state missing auth cookies account=%s state=%s",
            account_name or "default",
            state_file,
        )
        return {"ok": False, "error": E3E3_LOGIN_ERROR}
    logger.info("[3e3e-selection] login auth cookies present account=%s", account_name or "default")

    # ── 第一步：HTTP 遍历列表（同事 fetch_all_links，放线程池避免阻塞事件循环）──
    cookies = load_cookies(state_file)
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
    detail_failure_count = 0
    detail_failures = []

    IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
    HEADERS_DL = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                  "Referer": "https://www.3e3e.cn/"}

    async def record_detail_failure(url: str, error: str):
        nonlocal detail_failure_count
        async with results_lock:
            detail_failure_count += 1
            if len(detail_failures) < 20:
                detail_failures.append({
                    "url": url,
                    "reason": str(error or "详情页为空")[:240],
                })

    async def download_images_async(img_urls: list[str], save_dir: str, label: str) -> tuple[list[str], dict]:
        """异步下载图片；失败或数量不完整时回退到 requests 下载并返回校验结果。"""
        img_urls = _dedupe_urls(img_urls)
        os.makedirs(save_dir, exist_ok=True)
        if not img_urls:
            return [], {
                "label": label,
                "url_count": 0,
                "saved_count": 0,
                "complete": True,
                "fallback_used": False,
                "failures": [],
            }

        failures = []

        async def dl_one(session, i, url):
            last_error = ""
            ext = os.path.splitext(url.split("?")[0])[1].lower()
            if ext not in IMG_EXTS:
                ext = ".jpg"
            fpath = os.path.join(save_dir, f"img_{i+1:02d}{ext}")
            for attempt in range(2):
                try:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                        if resp.status == 200:
                            content = await resp.read()
                            if not content:
                                last_error = "empty response"
                                continue
                            with open(fpath, "wb") as f:
                                f.write(content)
                            return {"path": fpath, "url": url, "error": ""}
                        last_error = f"HTTP {resp.status}"
                except Exception as e:
                    last_error = f"{type(e).__name__}: {e}"
                    if attempt < 1:
                        await asyncio.sleep(0.5)
            return {"path": "", "url": url, "error": last_error or "download failed"}

        connector = aiohttp.TCPConnector(limit=20, force_close=True)
        async with aiohttp.ClientSession(headers=HEADERS_DL, connector=connector) as session:
            tasks = [dl_one(session, i, url) for i, url in enumerate(img_urls)]
            results = await asyncio.gather(*tasks)

        saved = _valid_saved_paths([r.get("path", "") for r in results])
        failures = [
            {"url": r.get("url", ""), "error": r.get("error", "")}
            for r in results
            if not r.get("path")
        ]
        fallback_used = False

        if len(saved) < len(img_urls):
            logger.warning(
                "[3e3e-selection] 图片下载不完整，启用 requests 兜底: %s saved=%s/%s dir=%s failures=%s",
                label,
                len(saved),
                len(img_urls),
                save_dir,
                failures[:3],
            )
            fallback_used = True
            fallback_paths = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: download_images_http(img_urls, save_dir),
            )
            saved = _valid_saved_paths(saved + fallback_paths + _existing_valid_images(save_dir))

        stats = {
            "label": label,
            "url_count": len(img_urls),
            "saved_count": len(saved),
            "complete": len(saved) >= len(img_urls),
            "fallback_used": fallback_used,
            "failures": failures[:5],
        }
        if not stats["complete"]:
            logger.error(
                "[3e3e-selection] 图片下载仍不完整: %s saved=%s/%s dir=%s failures=%s",
                label,
                stats["saved_count"],
                stats["url_count"],
                save_dir,
                stats["failures"],
            )
        else:
            logger.info(
                "[3e3e-selection] 图片下载完成: %s saved=%s/%s fallback=%s",
                label,
                stats["saved_count"],
                stats["url_count"],
                fallback_used,
            )
        return saved, stats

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
                    await record_detail_failure(url, str(e))
                    queue.task_done()
                    continue
                if not detail:
                    await record_detail_failure(url, "详情页为空")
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

                main_imgs = _dedupe_urls(detail.get("all_image_urls", []))
                sku_imgs = _dedupe_urls(detail.get("sku_images", []))
                video_url = detail.get("video_url", "")

                # 检查是否已有图片（中断重跑时跳过下载）
                main_paths, sku_paths = [], []
                image_stats = {
                    "main": {
                        "label": "main",
                        "url_count": len(main_imgs),
                        "saved_count": 0,
                        "complete": False,
                        "fallback_used": False,
                        "failures": [],
                    },
                    "sku": {
                        "label": "sku",
                        "url_count": len(sku_imgs),
                        "saved_count": 0,
                        "complete": not sku_imgs,
                        "fallback_used": False,
                        "failures": [],
                    },
                }
                existing = _existing_valid_images(product_dir)
                existing_sku = _existing_valid_images(os.path.join(product_dir, "sku"))
                existing_main_complete = bool(main_imgs) and len(existing) >= len(main_imgs)
                existing_sku_complete = (not sku_imgs) or len(existing_sku) >= len(sku_imgs)
                if existing_main_complete and existing_sku_complete:
                    logger.info(f"[3e3e-selection] w{worker_id} 图片已存在，跳过下载: "
                                f"{product_name[:30]} ({len(existing)} 主图)")
                    main_paths = existing
                    sku_paths = existing_sku
                    image_stats["main"].update({"saved_count": len(main_paths), "complete": True})
                    image_stats["sku"].update({"saved_count": len(sku_paths), "complete": True})
                else:
                    # 异步并发下载：主图 + SKU 图 + 视频
                    dl_tasks = []
                    if main_imgs:
                        dl_tasks.append(download_images_async(main_imgs, product_dir, f"{product_name[:30]} main"))
                    if sku_imgs:
                        dl_tasks.append(download_images_async(sku_imgs, os.path.join(product_dir, "sku"), f"{product_name[:30]} sku"))
                    if video_url:
                        dl_tasks.append(asyncio.get_event_loop().run_in_executor(
                            None, lambda: download_video_http(video_url, os.path.join(product_dir, "video"), "video.mp4")))

                    main_paths, sku_paths = [], []
                    if dl_tasks:
                        gathered = await asyncio.gather(*dl_tasks)
                        i = 0
                        if main_imgs:
                            main_paths, image_stats["main"] = gathered[i]
                            i += 1
                        if sku_imgs:
                            sku_paths, image_stats["sku"] = gathered[i]
                            i += 1

                image_download_failed = (
                    not main_imgs
                    or len(main_paths) < len(main_imgs)
                    or (bool(sku_imgs) and len(sku_paths) < len(sku_imgs))
                )
                image_error = ""
                if not main_imgs:
                    image_error = "未采集到主图 URL"
                elif len(main_paths) < len(main_imgs):
                    image_error = f"主图下载不完整 {len(main_paths)}/{len(main_imgs)}"
                elif sku_imgs and len(sku_paths) < len(sku_imgs):
                    image_error = f"SKU 图下载不完整 {len(sku_paths)}/{len(sku_imgs)}"

                if image_download_failed:
                    logger.error(
                        "[3e3e-selection] w%s 图片不完整，商品不入库: %s reason=%s stats=%s",
                        worker_id,
                        product_name[:50],
                        image_error,
                        image_stats,
                    )

                async with results_lock:
                    done_count += 1
                    raw_results.append({
                        "detail": detail,
                        "main_image_urls": main_imgs,
                        "main_image_paths": main_paths,
                        "sku_image_paths": sku_paths,
                        "image_download": image_stats,
                        "image_download_failed": image_download_failed,
                        "image_error": image_error,
                        "list_url": url,
                    })
                queue.task_done()
                await asyncio.sleep(0.3)
        finally:
            try:
                await page.close()
            except Exception:
                pass

    async with async_playwright() as p:
        browser, context = await open_isolated_task_context(
            p, channel=BROWSER_CHANNEL, state_file=state_file, foreground=foreground, no_viewport=True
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
    if links and _should_fail_detail_collection(total, len(raw_results), detail_failure_count):
        has_closed_error = any(
            "target page, context or browser has been closed" in item.get("reason", "").lower()
            for item in detail_failures
        )
        error_prefix = (
            "Target page, context or browser has been closed: "
            if has_closed_error else ""
        )
        return {
            "ok": False,
            "error": (
                f"{error_prefix}3e3e 详情页大量失败，成功 {len(raw_results)}/{total}，"
                f"失败 {detail_failure_count}。请确认 3e3e 登录态有效后重试"
            ),
            "image_dir": base_dir,
            "total": 0,
            "failed_items": detail_failures[:20],
            "image_download_failed": 0,
        }

    if links and not raw_results:
        return {
            "ok": False,
            "error": "Target page, context or browser has been closed: 3e3e detail collection returned no results",
            "image_dir": base_dir,
            "total": 0,
            "failed_items": [],
            "image_download_failed": 0,
        }

    def _attr_val(attrs_list, key):
        for text in attrs_list:
            if key in text and "：" in text:
                return text.split("：", 1)[1].strip()
        return ""

    products = []
    download_failures = []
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
        if r.get("image_download_failed"):
            download_failures.append({
                "title": detail.get("title", ""),
                "url": r.get("list_url", ""),
                "reason": r.get("image_error", "图片下载不完整"),
                "image_download": r.get("image_download", {}),
            })
            continue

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
            "image_download": r.get("image_download", {}),
        })

    logger.info(
        f"[3e3e-selection] 完成: {len(products)}/{len(raw_results)} 件"
        f"（过滤 {len(raw_results)-len(products)} 件，图片失败 {len(download_failures)} 件）"
    )

    if not products and download_failures:
        return {
            "ok": False,
            "error": f"图片下载失败：{len(download_failures)} 个商品没有完整本地图片",
            "image_dir": base_dir,
            "total": 0,
            "failed_items": download_failures[:20],
            "image_download_failed": len(download_failures),
        }

    return {
        "ok": True,
        "products": products,
        "image_dir": base_dir,
        "total": len(products),
        "failed_items": download_failures[:20],
        "image_download_failed": len(download_failures),
    }
