"""
巨浪 Jvlang Agent — 本地代理主程序

运行后：
  1. 设备配对（显示 6 位码，等待用户在前端认领）
  2. WebSocket 长连接到云端服务器
  3. 接收 RPC 调用（采集 / 上架 / 登录 / 状态查询）
  4. 本地执行 Playwright，结果通过 WS 返回

打包:  pyinstaller --onefile --name jvlang-agent agent_main.py
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import random
import secrets
import string
import subprocess
import sys
import time
import traceback
from pathlib import Path

# ---------- Windows 事件循环策略 ----------
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

def _read_version_at_startup() -> str:
    """运行时从 VERSION 文件读取版本号。

    EXE（frozen）：只从 _MEIPASS 读（PyInstaller 打包时嵌入的根 VERSION）。
    dev 模式：从仓库根目录读（agent_main.py 向上 2 级 = 项目根）。
    """
    candidates = []
    if getattr(sys, "frozen", False):
        mei = getattr(sys, "_MEIPASS", None)
        if mei:
            candidates.append(os.path.join(mei, "VERSION"))
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        candidates.append(os.path.join(os.path.dirname(os.path.dirname(here)), "VERSION"))
    for p in candidates:
        try:
            if os.path.isfile(p):
                with open(p, "r", encoding="utf-8") as f:
                    v = f.read().strip()
                if v:
                    return v
        except Exception:
            continue
    return "0.0.0"


VERSION = _read_version_at_startup()
BUILD_TIME = "dev"

# ---------- 加载 .env 文件 ----------
def _load_dotenv():
    """简单 .env 加载器：从 EXE/脚本所在目录向上查找 .env，加载到 os.environ"""
    search_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    for _ in range(5):
        env_path = os.path.join(search_dir, ".env")
        if os.path.isfile(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    if k not in os.environ:
                        os.environ[k] = v.strip().strip('"').strip("'")
            break
        parent = os.path.dirname(search_dir)
        if parent == search_dir:
            break
        search_dir = parent

_load_dotenv()

# ---------- 路径修复（PyInstaller 解压目录） ----------
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
    # PyInstaller 临时解压目录 — 包含 --add-data 的所有文件
    sys.path.insert(0, sys._MEIPASS)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, BASE_DIR)
# 同时加入上级目录，使 login/uploader 模块的 `from jvlang.xxx` 导入也能在 agent 内正常工作
_parent = os.path.dirname(BASE_DIR)
if _parent not in sys.path:
    sys.path.insert(0, _parent)

# ---------- 日志 ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("jvlang-agent")

# ---------- 配置 ----------
SERVER_BASE_URL = os.getenv("JVLANG_SERVER_URL", "https://jvlangai.com")
API_PREFIX = "/api/jvlang"
WS_SCHEME = "wss" if SERVER_BASE_URL.startswith("https") else "ws"
WS_HOST = SERVER_BASE_URL.replace("https://", "").replace("http://", "")

TOKEN_FILE = os.path.join(BASE_DIR, ".jvlang_token.json")
HEARTBEAT_INTERVAL = 15  # 秒
MAX_RECONNECT_DELAY = 60  # 最大重连间隔

# ---------- 持久化 token ----------


def load_token() -> dict | None:
    """从本地文件读取 token 和 agent_id"""
    if os.path.exists(TOKEN_FILE):
        try:
            with open(TOKEN_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("agent_token") and data.get("agent_id"):
                return data
        except Exception:
            pass
    return None


def save_token(agent_id: str, agent_token: str, code: str = ""):
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"agent_id": agent_id, "agent_token": agent_token, "code": code},
            f,
            ensure_ascii=False,
        )


# ---------- HTTP 工具 ----------


async def http_request(method: str, path: str, body: dict | None = None) -> dict:
    """简易 HTTP 请求（用 asyncio 原生 socket 太重，改用 aiohttp）"""
    import aiohttp

    url = f"{SERVER_BASE_URL}{API_PREFIX}{path}"
    async with aiohttp.ClientSession() as session:
        if method.upper() == "GET":
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                return await resp.json()
        else:
            async with session.post(
                url, json=body, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                return await resp.json()


# ---------- 设备配对 ----------


def generate_code(length: int = 6) -> str:
    # 用 secrets 而非 random，防止可预测的配对码
    return "".join(secrets.choice(string.digits) for _ in range(length))


def generate_agent_id() -> str:
    hostname = platform.node() or "unknown"
    short = secrets.token_hex(4)
    return f"{hostname}-{short}"


async def device_pair() -> tuple[str, str]:
    """设备配对流程，返回 (agent_id, agent_token)"""

    # 先检查本地是否已有有效 token
    saved = load_token()
    if saved:
        logger.info(f"已有本地 token，agent_id={saved['agent_id']}")
        return saved["agent_id"], saved["agent_token"]

    agent_id = generate_agent_id()
    code = generate_code()
    machine_name = platform.node()

    logger.info("=" * 50)
    logger.info(f"  设备配对码: {code}")
    logger.info(f"  请在前端页面输入此配对码完成绑定")
    logger.info("=" * 50)

    # 注册配对码
    await http_request(
        "POST",
        "/devices/register",
        {"code": code, "agent_id": agent_id, "machine_name": machine_name},
    )
    logger.info("配对码已注册到服务器，等待用户认领...")

    # 轮询等待认领
    while True:
        await asyncio.sleep(3)
        try:
            resp = await http_request("GET", f"/devices/pair-status?code={code}")
            if resp.get("bound") and resp.get("agent_token"):
                agent_token = resp["agent_token"]
                save_token(agent_id, agent_token, code)
                logger.info("设备已认领！连接中...")
                return agent_id, agent_token
        except Exception as e:
            logger.warning(f"轮询配对状态失败: {e}")


# ---------- RPC 方法实现 ----------


async def rpc_crawl_url(params: dict) -> dict:
    """采集单个商品 URL"""
    url = params["url"]
    source = params.get("source", "")
    logger.info(f"[RPC] crawl_url: {url} (source={source})")

    from jvlang.services.crawler_service import crawl_single_url, detect_source

    if not source:
        source = detect_source(url)
    result = await crawl_single_url(url, source)
    logger.info(f"[RPC] crawl_url 完成: {result.get('title', '?')}")

    # 将第一张主图 base64 编码，传给服务端上传 OSS
    oss_b64 = ""
    main_images = result.get("main_images", "")
    if main_images:
        first_path = main_images.split(";")[0].strip()
        if first_path and os.path.isfile(first_path):
            try:
                import base64
                with open(first_path, "rb") as f:
                    oss_b64 = base64.b64encode(f.read()).decode()
                logger.info(f"[RPC] 首图已编码 base64: {len(oss_b64)} chars")
            except Exception:
                logger.exception("base64 编码失败")
    result["oss_image_b64"] = oss_b64

    return result


async def rpc_3e3e_selection(params: dict) -> dict:
    """3e3e 选品 — 调用 txt33.py 同事代码"""
    import re, time as _time
    from datetime import datetime
    from jvlang.agent_scripts.txt33 import (
        load_cookies, get_session, fetch_all_links, fetch_detail_playwright,
        download_images_http, download_video_http, START_URL,
    )
    from jvlang.config import E3E3_STATE_FILE, IMAGE_ROOT, BROWSER_CHANNEL
    from jvlang.utils.browser import launch_browser, create_context
    from playwright.async_api import async_playwright
    import aiohttp

    if not os.path.exists(E3E3_STATE_FILE):
        return {"ok": False, "error": "3e3e 未登录，请先在账号管理中登录"}

    max_items = params.get("max_items", 200)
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
                try:
                    detail = await fetch_detail_playwright(page, url, item)
                except Exception as e:
                    logger.warning(f"[3e3e-selection] w{worker_id} 详情失败: {e}")
                    queue.task_done()
                    continue
                if not detail:
                    queue.task_done()
                    continue

                product_name = detail.get("title", f"product_{idx+1}")
                safe_name = re.sub(r'[\\/*?:"<>|]', "_", product_name)[:50]
                product_dir = os.path.join(base_dir, safe_name)

                main_imgs = detail.get("all_image_urls", [])
                sku_imgs = detail.get("sku_images", [])
                video_url = detail.get("video_url", "")

                # 异步并发下载：主图 + SKU 图 + 视频 全部同时进行
                dl_tasks = []
                if main_imgs:
                    dl_tasks.append(download_images_async(main_imgs, product_dir))
                if sku_imgs:
                    dl_tasks.append(download_images_async(sku_imgs, os.path.join(product_dir, "sku")))
                if video_url:
                    dl_tasks.append(asyncio.get_event_loop().run_in_executor(
                        None, lambda: download_video_http(video_url, os.path.join(product_dir, "video"), "video.mp4")))

                main_paths, sku_paths, video_path = [], [], ""
                if dl_tasks:
                    gathered = await asyncio.gather(*dl_tasks)
                    i = 0
                    if main_imgs:
                        main_paths = gathered[i]; i += 1
                    if sku_imgs:
                        sku_paths = gathered[i]; i += 1
                    if video_url:
                        video_path = gathered[i] or ""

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
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, state_file=E3E3_STATE_FILE, no_viewport=True)
        await asyncio.gather(*[worker(i + 1, context) for i in range(WORKERS)])
        await browser.close()

    # ── 第三步：筛选（同事的过滤逻辑：女童 + 小童 90-140cm）──
    def _attr_val(attrs_list, key):
        for text in attrs_list:
            if key in text and "：" in text:
                return text.split("：", 1)[1].strip()
        return ""

    products = []
    for r in raw_results:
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

        products.append({
            "title": detail.get("title", ""),
            "price": detail.get("price", ""),
            "url": r.get("list_url", ""),
            "style": _attr_val(attrs_list, "款式") or _attr_val(attrs_list, "风格"),
            "color": _attr_val(attrs_list, "颜色"),
            "season": _attr_val(attrs_list, "季节"),
            "material": _attr_val(attrs_list, "材质"),
            "fabric": _attr_val(attrs_list, "面料"),
            "safety_level": _attr_val(attrs_list, "安全类别"),
            "height": height,
            "gender": gender,
            "main_images": ";".join(r.get("main_image_paths", [])),
            "sku_images": ";".join(r.get("sku_image_paths", [])),
            "image_urls": r.get("main_image_urls", []),
        })

    logger.info(f"[3e3e-selection] 完成: {len(products)}/{len(raw_results)} 件（过滤 {len(raw_results)-len(products)} 件）")

    # 写本地 DB
    user_id = params.get("user_id")
    if user_id and products:
        try:
            from jvlang.database import async_session
            from jvlang.models import Product as ProductModel
            async with async_session() as db:
                for p in products:
                    db.add(ProductModel(
                        user_id=user_id,
                        title=p.get("title", ""),
                        price=p.get("price", ""),
                        url=p.get("url", ""),
                        style=p.get("style", ""),
                        color=p.get("color", ""),
                        season=p.get("season", ""),
                        material=p.get("material", ""),
                        fabric=p.get("fabric", ""),
                        safety_level=p.get("safety_level", ""),
                        height=p.get("height", ""),
                        gender=p.get("gender", ""),
                        main_images=p.get("main_images", ""),
                        sku_images=p.get("sku_images", ""),
                        source="3e3e",
                        status="crawled",
                        crawled_at=datetime.now(),
                    ))
                await db.commit()
            logger.info(f"[3e3e-selection] 已写入本地 DB: {len(products)} 件")
        except Exception as e:
            logger.warning(f"[3e3e-selection] 写本地 DB 失败（不影响采集）: {e}")

    return {"ok": True, "products": products, "image_dir": base_dir, "total": len(products)}


async def rpc_upload_batch(params: dict) -> dict:
    """批量上架商品到指定平台"""
    import importlib
    from playwright.async_api import async_playwright
    from utils.browser import launch_browser, create_context, handle_popups
    from config import (
        BROWSER_CHANNEL,
        WEIXIN_STATE_FILE, SHIPINHAO_STATE_FILE, XHS_STATE_FILE, DOUDIAN_STATE_FILE,
        QIANNIU_STATE_FILE,
        WEIXIN_GOODS_URL, WEIXIN_MICRO_APP,
        SHIPINHAO_GOODS_URL, SHIPINHAO_MICRO_APP,
        XHS_GOODS_URL, DOUDIAN_GOODS_URL, QIANNIU_GOODS_URL,
    )

    PLATFORM_CONFIG = {
        "weixin": {
            "state_file": WEIXIN_STATE_FILE,
            "goods_url": WEIXIN_GOODS_URL,
            "micro_app": WEIXIN_MICRO_APP,
            "module": "uploader.weixin_uploader",
        },
        "shipinhao": {
            "state_file": SHIPINHAO_STATE_FILE,
            "goods_url": SHIPINHAO_GOODS_URL,
            "micro_app": SHIPINHAO_MICRO_APP,
            "module": "uploader.shipinhao_uploader",
        },
        "xhs": {
            "state_file": XHS_STATE_FILE,
            "goods_url": XHS_GOODS_URL,
            "micro_app": None,
            "module": "uploader.xiaohongshu_uploader",
        },
        "doudian": {
            "state_file": DOUDIAN_STATE_FILE,
            "goods_url": DOUDIAN_GOODS_URL,
            "micro_app": None,
            "module": "jvlang.agent_scripts.txt33update",
        },
        "qianniu": {
            "state_file": QIANNIU_STATE_FILE,
            "goods_url": QIANNIU_GOODS_URL,
            "micro_app": None,
            "module": "uploader.qianniu_uploader",
        },
    }

    platform_code = params["platform"]
    items = params["items"]
    logger.info(f"[RPC] upload_batch: platform={platform_code}, count={len(items)}")

    config = PLATFORM_CONFIG.get(platform_code)
    if not config:
        return {"results": [{"ok": False, "error": f"不支持的平台: {platform_code}"}] * len(items)}

    state_file = config["state_file"]
    if not os.path.exists(state_file):
        return {
            "results": [{"ok": False, "error": f"未登录 {platform_code}，请先登录"}] * len(items)
        }

    mod = importlib.import_module(config["module"])
    process_func = mod.process_single_item
    check_and_relogin = getattr(mod, "check_and_relogin", None)
    is_page_closed = getattr(mod, "is_page_closed", None)
    goods_url = config["goods_url"]
    micro_app = config.get("micro_app")

    results = []
    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, state_file=state_file, no_viewport=True)

        for idx, item_dict in enumerate(items, 1):
            max_retries = 2

            for retry in range(max_retries + 1):
                page = await context.new_page()
                try:
                    await page.goto(goods_url, wait_until="domcontentloaded")
                    await asyncio.sleep(3)

                    if check_and_relogin:
                        login_ok = await check_and_relogin(page, context)
                        if not login_ok:
                            logger.error(f"[RPC] upload [{idx}] 登录失败，终止上架")
                            results.append({"ok": False, "error": "登录已过期，重新登录失败"})
                            break

                    await handle_popups(page)

                    if micro_app:
                        try:
                            await page.wait_for_selector(micro_app, timeout=20000)
                        except Exception:
                            pass

                    ret = await process_func(page, item_dict, idx)
                    if ret is None:
                        if retry < max_retries:
                            logger.warning(f"[RPC] upload [{idx}] 返回 None，第 {retry+1} 次重试...")
                            await page.close()
                            await browser.close()
                            browser = await launch_browser(p, channel=BROWSER_CHANNEL)
                            context = await create_context(browser, state_file=state_file, no_viewport=True)
                            continue
                        results.append({"ok": False, "error": "process_single_item 返回 None"})
                    elif ret is False:
                        results.append({"ok": False, "error": "process_single_item 返回失败"})
                    else:
                        results.append({"ok": True})
                        logger.info(f"[RPC] upload [{idx}/{len(items)}] {item_dict.get('title', '?')} → 成功")
                    break
                except Exception as e:
                    logger.error(f"[RPC] upload [{idx}/{len(items)}] 失败: {e}")
                    if is_page_closed:
                        try:
                            if await is_page_closed(page):
                                logger.info(f"[RPC] upload [{idx}] 浏览器已被关闭，停止执行")
                                results.append({"ok": False, "error": "浏览器被关闭"})
                                break
                        except Exception:
                            pass
                    if retry < max_retries:
                        logger.warning(f"[RPC] upload [{idx}] 异常，第 {retry+1} 次重试...")
                        try:
                            await page.close()
                        except Exception:
                            pass
                        try:
                            await browser.close()
                        except Exception:
                            pass
                        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
                        context = await create_context(browser, state_file=state_file, no_viewport=True)
                        continue
                    results.append({"ok": False, "error": str(e)[:300]})
                    break
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass

            if idx < len(items):
                await asyncio.sleep(2)

        await browser.close()

    return {"results": results}


async def rpc_login(params: dict) -> dict:
    """启动平台登录（需要用户手动扫码）"""
    platform_code = params.get("platform", "")
    account_name = params.get("account_name", "") or None
    logger.info(f"[RPC] login: platform={platform_code} account={account_name}")

    login_map = {
        "taobao": "login.taobao_login",
        "weixin": "login.weixin_login",
        "shipinhao": "login.shipinhao_login",
        "doudian": "login.doudian_login",
        "qianniu": "login.qianniu_login",
        "3e3e": "login.e3e3_login",
        "xhs": "login.xiaohongshu_login",
        "xhs_note": "login.xhs_note_login",
        "pinduoduo": "login.pinduoduo_login",
    }

    module_path = login_map.get(platform_code)
    if not module_path:
        return {"ok": False, "error": f"不支持的平台: {platform_code}"}

    import importlib

    mod = importlib.import_module(module_path)
    await mod.login_and_save_state(account_name=account_name)
    logger.info(f"[RPC] login 完成: {platform_code} account={account_name}")

    if account_name:
        from config import get_state_file
        import shutil
        src = get_state_file(platform_code, account_name)
        dst = get_state_file(platform_code)
        if os.path.exists(src):
            shutil.copy2(src, dst)
            logger.info(f"[RPC] login 已同步平台级 state: {dst}")

    return {"ok": True}


async def rpc_get_login_status(params: dict) -> dict:
    """检查各平台登录状态（state/*.json 是否存在）。
    支持 params.account_names = {platform_code: [account_name, ...]} 查询多账号状态。
    """
    from config import (
        TAOBAO_STATE_FILE,
        WEIXIN_STATE_FILE,
        SHIPINHAO_STATE_FILE,
        XHS_STATE_FILE,
        XHS_NOTE_STATE_FILE,
        DOUDIAN_STATE_FILE,
        QIANNIU_STATE_FILE,
        E3E3_STATE_FILE,
        PINDUODUO_STATE_FILE,
        STATE_DIR,
        get_state_file,
    )

    state_map = {
        "taobao": TAOBAO_STATE_FILE,
        "weixin": WEIXIN_STATE_FILE,
        "shipinhao": SHIPINHAO_STATE_FILE,
        "xhs": XHS_STATE_FILE,
        "xhs_note": XHS_NOTE_STATE_FILE,
        "doudian": DOUDIAN_STATE_FILE,
        "qianniu": QIANNIU_STATE_FILE,
        "3e3e": E3E3_STATE_FILE,
        "pinduoduo": PINDUODUO_STATE_FILE,
    }
    result = {code: os.path.exists(path) for code, path in state_map.items()}

    # 聚合账号级 state 到平台级：只要存在 {platform}_*_state.json，平台即视为已登录
    import glob as _glob
    for code in state_map:
        if not result.get(code, False):
            pattern = os.path.join(STATE_DIR, f"{code}_*_state.json")
            if _glob.glob(pattern):
                result[code] = True

    # 多账号状态查询
    account_names = params.get("account_names", {})
    if isinstance(account_names, dict):
        for platform_code, names in account_names.items():
            for name in names:
                path = get_state_file(platform_code, name)
                result[f"{platform_code}_{name}"] = os.path.exists(path)

    return result


async def rpc_logout(params: dict) -> dict:
    """删除指定平台的状态文件，实现退出登录。支持 account_name 删除特定账号文件。"""
    platform_code = params.get("platform", "")
    account_name = params.get("account_name", "") or None
    from config import STATE_DIR, get_state_file

    path = get_state_file(platform_code, account_name)

    try:
        if os.path.exists(path):
            os.remove(path)
            logger.info(f"[RPC] logout 已删除 state 文件: {path}")

            if account_name:
                import glob as _glob
                remaining = _glob.glob(os.path.join(STATE_DIR, f"{platform_code}_*_state.json"))
                if not remaining:
                    plat_path = get_state_file(platform_code)
                    if os.path.exists(plat_path):
                        os.remove(plat_path)
                        logger.info(f"[RPC] logout 已清理平台级 state: {plat_path}")

            return {"ok": True}
        else:
            return {"ok": True, "message": "状态文件不存在，无需删除"}
    except Exception as e:
        logger.error(f"[RPC] logout 删除失败: {path} — {e}")
        return {"ok": False, "error": str(e)}


async def rpc_publish_note(params: dict) -> dict:
    """发布小红书笔记 — 完整在 agent 本地完成，包含图片裁切、EXIF 注入、Playwright 上传。

    params:
      title, content, tags(list), images(list of agent-local paths),
      product_id (str/int, optional), product_name (str, optional), dry_run (bool)
    """
    title = params.get("title", "") or ""
    content = params.get("content", "") or ""
    tags = params.get("tags", []) or []
    images = params.get("images", []) or []
    product_id = params.get("product_id", "")
    product_name = params.get("product_name", "")
    dry_run = bool(params.get("dry_run", False))

    if not images:
        return {"success": False, "error": "缺少图片"}

    # ── Agent 端路径白名单：images 必须落在 IMAGE_ROOT 或 BASE_DIR/data 子树内
    try:
        from config import IMAGE_ROOT
    except ImportError:
        try:
            from jvlang.config import IMAGE_ROOT
        except ImportError:
            IMAGE_ROOT = ""

    allowed_roots = []
    if IMAGE_ROOT:
        allowed_roots.append(os.path.realpath(IMAGE_ROOT) + os.sep)
    allowed_roots.append(os.path.realpath(os.path.join(BASE_DIR, "data")) + os.sep)
    allowed_roots.append(os.path.realpath(os.path.join(BASE_DIR, "..", "data")) + os.sep)

    safe_images = []
    for p in images:
        try:
            real = os.path.realpath(p)
        except Exception:
            continue
        if not any(real.startswith(root) for root in allowed_roots):
            logger.warning(f"[publish_note] 拒绝白名单外的图片路径: {real}")
            continue
        if not os.path.isfile(real):
            continue
        safe_images.append(real)

    if not safe_images:
        return {"success": False, "error": "所有图片路径都不在允许目录或不存在"}

    # ── 1) 图片裁切到 3:4
    task_dir = os.path.join(BASE_DIR, "data", "note_tasks", str(int(time.time())))
    os.makedirs(task_dir, exist_ok=True)

    try:
        from ai.image_utils import crop_to_3x4
    except ImportError:
        from jvlang.ai.image_utils import crop_to_3x4

    processed = []
    for img in safe_images[:10]:  # 单次最多 10 张
        try:
            dst = os.path.join(task_dir, os.path.basename(img))
            cropped = crop_to_3x4(img, dst)
            processed.append(cropped)
        except Exception as e:
            logger.warning(f"[publish_note] crop 失败 {img}: {e}，使用原图")
            processed.append(img)

    # ── 2) EXIF 注入已移除

    # ── 3) Playwright 发布
    try:
        from uploader.xhs_note_publisher import publish_note
    except ImportError:
        from jvlang.uploader.xhs_note_publisher import publish_note

    try:
        result = await publish_note(
            title=title,
            content=content,
            tags=tags,
            images=processed,
            product_id=str(product_id) if product_id else None,
            product_name=product_name or None,
            dry_run=dry_run,
        )
        return result
    except Exception as e:
        logger.exception("[publish_note] 发布异常")
        return {"success": False, "error": str(e)[:500]}


async def rpc_tracking_export(params: dict) -> dict:
    """导出抖店物流单号（基于 txt1.py 逻辑），结果写入桌面历史文件"""
    from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
    from utils.browser import launch_browser
    from config import get_state_file, BROWSER_CHANNEL
    from datetime import datetime as _dt

    account_name = params.get("account_name", "") or None
    state_file = get_state_file("doudian", account_name)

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
        idx = 0
        count = 0
        while True:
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
                idx += 1
                continue
            try:
                span = page.locator(
                    'xpath=//td[normalize-space()="物流单号"]/following-sibling::td//span'
                ).first
                await span.wait_for(state="visible", timeout=10000)
                num = (await span.text_content() or "").strip()
                if not num:
                    logger.info(f"[tracking][{idx+1}] 物流单号为空")
                elif num in seen:
                    logger.info(f"[tracking][{idx+1}] 已导出过: {num}")
                else:
                    seen.add(num)
                    new_list.append(num)
                    save_seen(num)
                    count += 1
                    logger.info(f"[tracking][{idx+1}] 新单号: {num}")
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
            idx += 1
        return count

    # ---------- 主流程 ----------
    logger.info("[RPC] tracking_export: 开始导出物流单号")

    if not os.path.exists(state_file):
        return {"ok": False, "error": "未登录抖店，请先在售后页面创建店铺账号并扫码登录后再导出物流", "tracking_numbers": []}

    seen = load_seen()
    new_numbers: list[str] = []
    total_new = 0

    try:
        async with async_playwright() as p:
            logger.info("[tracking] 正在启动浏览器...")
            browser = await launch_browser(p, channel=BROWSER_CHANNEL)
            logger.info("[tracking] 正在创建隔离上下文...")
            context = await browser.new_isolated_context(
                storage_state=state_file, no_viewport=True
            )
            try:
                logger.info("[tracking] 正在打开抖店首页...")
                page = await context.new_page()
                await page.goto(HOMEPAGE_URL, wait_until="domcontentloaded")
                await asyncio.sleep(3)

                order_link = page.locator('xpath=(//a[text()="订单管理"])[1]')
                await order_link.wait_for(state="visible", timeout=15000)
                await order_link.click()
                await asyncio.sleep(3)

                filter_btn = page.locator('xpath=//span[text()="24h需发货及揽收"]')
                await filter_btn.wait_for(state="visible", timeout=15000)
                await filter_btn.click()
                await asyncio.sleep(3)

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
                        await next_btn.first.click()
                        await asyncio.sleep(3)
                        page_num += 1
                    else:
                        break
            finally:
                await context.close()
    except Exception as e:
        logger.exception(f"[tracking] 执行失败: {e}")
        return {"ok": False, "error": str(e)[:500], "tracking_numbers": new_numbers}

    if new_numbers:
        append_history(new_numbers)

    logger.info(f"[RPC] tracking_export 完成: 新增 {total_new} 条")
    return {
        "ok": True,
        "total_new": total_new,
        "tracking_numbers": new_numbers,
        "history_file": HISTORY_FILE,
    }


async def rpc_after_sale_query(params: dict) -> dict:
    """抖店售后工作台 — 查询待商家收货的已发货订单，匹配关键字"""
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    from utils.browser import launch_browser
    from config import get_state_file, BROWSER_CHANNEL

    HOMEPAGE_URL = "https://fxg.jinritemai.com/ffa/mshop/homepage/index"
    KEYWORDS = params.get("keywords") or ["惠馨", "王圣召", "王亚威"]
    account_name = params.get("account_name", "") or None
    state_file = get_state_file("doudian", account_name)

    matched: list[dict] = []

    try:
        browser = await launch_browser(None, channel=BROWSER_CHANNEL)
        context = await browser.new_isolated_context(
            storage_state=state_file, no_viewport=True
        )
        try:
            page = await context.new_page()

            logger.info("[after-sale] 打开首页...")
            await page.goto(HOMEPAGE_URL, wait_until="domcontentloaded")
            await asyncio.sleep(3)

            logger.info("[after-sale] 点击售后工作台...")
            after_sale = page.locator(
                'xpath=(//div[contains(@class,"titleContainer")]/a[text()="售后工作台"])[1]'
            )
            await after_sale.wait_for(state="visible", timeout=15000)
            await after_sale.click()
            await asyncio.sleep(3)

            # 点击「退货待商家收货」筛选标签
            logger.info("[after-sale] 点击退货待商家收货...")
            target = page.locator(
                'xpath=//div[contains(@class,"item__")]//span[text()="退货待商家收货"]'
            ).first
            if await target.count() > 0 and await target.is_visible(timeout=3000):
                await target.click()
            else:
                target = page.locator(
                    'xpath=//span[contains(@class,"label-") and text()="退货待收货"]'
                ).first
                if await target.count() > 0 and await target.is_visible(timeout=3000):
                    await target.click()
                else:
                    logger.warning("[after-sale] 未找到退货待商家收货标签，跳过筛选")
            await asyncio.sleep(2)

            # 选择每页20条
            logger.info("[after-sale] 设置每页20条...")
            try:
                page_size_btn = page.locator(
                    "xpath=//span[@class='auxo-select-selection-item' and contains(@title,'条/页')]"
                ).first
                if await page_size_btn.is_visible(timeout=3000):
                    await page_size_btn.click()
                    await asyncio.sleep(0.5)
                    option_20 = page.locator(
                        'xpath=//div[contains(@class,"auxo-select-item-option") and @title="20 条/页"]'
                    ).first
                    if await option_20.is_visible(timeout=2000):
                        await option_20.click()
                        await asyncio.sleep(2)
                        logger.info("[after-sale] 已选择20条/页")
            except Exception as e:
                logger.warning(f"[after-sale] 设置每页20条失败: {e}")

            page_num = 1
            total_checked = 0
            stopped = False
            while page_num <= 50:
                logger.info(f"[after-sale] === 第 {page_num} 页 (已累计退款 {total_checked} 条) ===")
                rows = page.locator(
                    "xpath=//tr[contains(@class,'auxo-table-row')]//div[text()='待商家收货']"
                )
                page_matched = 0
                for i in range(100):
                    # 每9行预加载：把当前行滚入视图触发虚拟滚动加载下一批
                    if i > 0 and i % 9 == 0:
                        await rows.nth(i - 1).scroll_into_view_if_needed()
                        await asyncio.sleep(1)
                    if await rows.nth(i).count() == 0:
                        logger.info(f"[after-sale] 已处理全部 {i} 行")
                        break
                    row_div = rows.nth(i)
                    try:
                        shipped = row_div.locator(
                            "xpath=ancestor::tr//span[text()='已发货' or text()='已签收']"
                        )
                        if await shipped.count() == 0:
                            logger.info(f"[after-sale] 第{i+1}条 未检测到'已发货'或'已签收'，跳过")
                            continue

                        # 检查倒计时 < 3 天，第一个 ≥3天 → 停止全部匹配
                        deadline_el = row_div.locator(
                            "xpath=ancestor::tr//span[contains(@class,'normalDeadline')]"
                        ).first
                        deadline_ok = False
                        order_snippet = (await row_div.locator("xpath=ancestor::tr").first.text_content() or "")[:60].replace("\n", " ")
                        if await deadline_el.count() > 0:
                            deadline_text = (await deadline_el.text_content() or "").strip()
                            import re
                            days_match = re.search(r'(\d+)\s*天', deadline_text)
                            hours_match = re.search(r'(\d+)\s*小时', deadline_text)
                            days = int(days_match.group(1)) if days_match else 0
                            hours = int(hours_match.group(1)) if hours_match else 0
                            if days < 3 or (days == 0 and hours > 0):
                                deadline_ok = True
                            logger.info(f"[after-sale] 第{i+1}条「{order_snippet}」剩余: {deadline_text} → {'符合' if deadline_ok else '≥3天，停止'}")
                        else:
                            logger.info(f"[after-sale] 第{i+1}条「{order_snippet}」未找到倒计时，默认放行")
                            deadline_ok = True

                        if not deadline_ok:
                            stopped = True
                            break

                        await shipped.first.click()
                        await asyncio.sleep(2)

                        # 判断签收状态：必须是「已签收」才继续
                        sign_el = page.locator(
                            'xpath=//div[@class="auxo-timeline-item-content"]//h5[text()="已签收"]'
                        ).first
                        if await sign_el.count() == 0:
                            logger.info(f"[after-sale] 第{i+1}条 未找到'已签收'，跳过")
                            try:
                                close_btn = page.locator(
                                    "xpath=//button[@class='auxo-drawer-close']"
                                ).first
                                if await close_btn.count() > 0 and await close_btn.is_visible(timeout=2000):
                                    await close_btn.click()
                                    await asyncio.sleep(0.5)
                            except Exception:
                                pass
                            continue
                        logger.info(f"[after-sale] 第{i+1}条 已签收符合条件")

                        # 抓取详情面板文字
                        text = ""
                        selectors = [
                            "xpath=//*[@id=\"root\"]/div/div/div[1]/div[2]/div[2]/div/div/ul/li[1]/div[3]/div/div[2]/div",
                            "xpath=//div[contains(@class,'auxo-drawer-body')]",
                            "xpath=//div[contains(@class,'auxo-drawer')]",
                        ]
                        for sel in selectors:
                            try:
                                el = page.locator(sel).first
                                await el.wait_for(state="visible", timeout=3000)
                                t = (await el.text_content() or "").strip()
                                if t:
                                    text = t
                                    break
                            except Exception:
                                continue

                        hit_keywords = [kw for kw in KEYWORDS if kw in text]
                        if hit_keywords:
                            logger.info(f"[after-sale] 第{i+1}条 匹配: {' '.join(hit_keywords)}，勾选复选框...")
                            # 关闭详情弹窗
                            try:
                                close_btn = page.locator(
                                    "xpath=//button[@class='auxo-drawer-close']"
                                ).first
                                if await close_btn.count() > 0 and await close_btn.is_visible(timeout=2000):
                                    await close_btn.click()
                                    await asyncio.sleep(0.5)
                            except Exception:
                                pass
                            # 勾选复选框：div→ancestor::tr(level-1)→preceding-sibling::tr(level-0)
                            try:
                                checkbox = row_div.locator(
                                    "xpath=ancestor::tr[1]/preceding-sibling::tr[1]//label[contains(@class,'auxo-checkbox-wrapper')]"
                                ).first
                                if await checkbox.count() > 0 and await checkbox.is_visible(timeout=3000):
                                    await checkbox.click()
                                    await asyncio.sleep(0.3)
                                    page_matched += 1
                                    logger.info(f"[after-sale] 第{i+1}条 已勾选")
                                    matched.append({
                                        "index": len(matched) + 1,
                                        "keywords": hit_keywords,
                                        "text": text[:200],
                                        "checked": True,
                                    })
                            except Exception as e:
                                logger.warning(f"[after-sale] 第{i+1}条 勾选失败: {e}")
                        else:
                            logger.info(f"[after-sale] 第{i+1}条 未匹配 ({len(hit_keywords)}/{len(KEYWORDS)})，跳过")

                        # 关闭详情弹窗（兜底）
                        try:
                            close_btn = page.locator(
                                "xpath=//button[@class='auxo-drawer-close']"
                            ).first
                            if await close_btn.count() > 0 and await close_btn.is_visible(timeout=2000):
                                await close_btn.click()
                                await asyncio.sleep(0.5)
                        except Exception:
                            pass
                    except Exception as e:
                        logger.warning(f"[after-sale] 第{i+1}条处理失败: {e}")
                        continue

                if stopped:
                    if page_matched > 0:
                        logger.info(f"[after-sale] 遇 ≥3天，本页已勾选 {page_matched} 条，先批量退款再停止")
                    else:
                        logger.info("[after-sale] 遇 ≥3天 订单，停止所有处理")
                        break

                # 本页有勾选 → 批量同意退款 → 等页面刷新 → 重新扫描本页
                if page_matched > 0:
                    logger.info(f"[after-sale] 本页勾选 {page_matched} 条，批量退款...")
                    batch_btn = page.locator(
                        'xpath=//button[span[text()="批量同意退款"]]'
                    ).first
                    if await batch_btn.count() == 0:
                        logger.error("[after-sale] 未找到批量同意退款按钮，退出")
                        break
                    await batch_btn.click()
                    await asyncio.sleep(1)
                    # 可能有两种确认按钮，逐个尝试
                    confirm_xpaths = [
                        'xpath=//button[span[text()="确认退款"]]',
                        'xpath=//button[span[text()="确定"]]',
                    ]
                    clicked = False
                    for cx in confirm_xpaths:
                        confirm_btn = page.locator(cx).first
                        if await confirm_btn.count() > 0 and await confirm_btn.is_visible(timeout=3000):
                            await confirm_btn.click()
                            clicked = True
                            break
                    if not clicked:
                        logger.error("[after-sale] 未找到确认退款按钮，退出")
                        break
                    logger.info(f"[after-sale] 已确认退款，等待7秒...")
                    try:
                        await confirm_btn.wait_for(state="hidden", timeout=5000)
                    except Exception:
                        pass
                    await asyncio.sleep(7)
                    total_checked += page_matched
                    logger.info(f"[after-sale] 退款完成 (本页{page_matched}条 / 累计{total_checked}条)，重新扫描本页...")
                    if stopped:
                        logger.info("[after-sale] 已完成批量退款，停止处理")
                        break
                    continue

                # 本页没有勾选 → 检查是否还有下一页（兜底）
                next_btn = page.locator(
                    "xpath=//li[@title=\"下一页\"]/button[not(@disabled) and not(contains(@class,\"disabled\"))]"
                )
                if await next_btn.count() > 0:
                    page_num += 1
                    if page_num > 50:
                        logger.warning("[after-sale] 已翻 50 页，强制停止")
                        break
                    await next_btn.first.click()
                    await asyncio.sleep(3)
                else:
                    logger.info("[after-sale] 无下一页，处理完成")
                    break

        finally:
            await context.close()
    except Exception as e:
        logger.exception(f"[after-sale] 执行失败: {e}")
        return {"ok": False, "error": str(e)[:500], "matched": matched}

    checked_count = sum(1 for m in matched if m.get("checked"))
    logger.info(f"[after-sale] 完成: 匹配 {len(matched)} 条, 已勾选 {checked_count} 条（已批量退款）")
    return {"ok": True, "total_matched": len(matched), "checked": checked_count, "matched": matched, "keywords": KEYWORDS}


# RPC 方法路由表
RPC_METHODS: dict[str, callable] = {
    "crawl_url": rpc_crawl_url,
    "3e3e_selection": rpc_3e3e_selection,
    "upload_batch": rpc_upload_batch,
    "login": rpc_login,
    "get_login_status": rpc_get_login_status,
    "tracking_export": rpc_tracking_export,
    "after_sale_query": rpc_after_sale_query,
    "logout": rpc_logout,
    "publish_note": rpc_publish_note,
}


# ---------- WebSocket 主循环 ----------


class TokenInvalidError(Exception):
    """服务器拒绝 token，需要重新配对"""
    pass


async def ws_loop(agent_token: str):
    """WebSocket 长连接 + RPC 处理 + 心跳

    Raises:
        TokenInvalidError: 当服务器因 token 无效拒绝连接时抛出，
                           由 main() 捕获后清除本地 token 并重新配对。
    """
    import websockets

    try:
        from websockets.exceptions import InvalidStatus as _WSInvalidStatus
        _WS_NEW_API = True
    except ImportError:
        from websockets.exceptions import InvalidStatusCode as _WSInvalidStatus
        _WS_NEW_API = False

    ws_url = f"{WS_SCHEME}://{WS_HOST}{API_PREFIX}/agent/ws?token={agent_token}"
    reconnect_delay = 1
    token_reject_count = 0  # 连续 token 被拒次数

    while True:
        try:
            logger.info(f"正在连接 WebSocket: {WS_HOST}...")
            async with websockets.connect(
                ws_url,
                ping_interval=None,  # 我们自己管理心跳
                max_size=10 * 1024 * 1024,  # 10MB
                close_timeout=5,
            ) as ws:
                logger.info("WebSocket 已连接！等待任务指令...")
                reconnect_delay = 1  # 重置重连间隔
                token_reject_count = 0  # 连接成功，重置计数

                # 启动心跳
                heartbeat_task = asyncio.create_task(_heartbeat(ws))

                try:
                    async for raw_msg in ws:
                        payload = json.loads(raw_msg)

                        # pong 回复（由服务器发来的 pong）
                        if payload.get("kind") == "pong":
                            continue

                        req_id = payload.get("req_id")
                        method = payload.get("method")
                        params = payload.get("params", {})

                        if not req_id or not method:
                            logger.warning(f"收到无效消息: {payload}")
                            continue

                        logger.info(f"收到 RPC 请求: method={method}, req_id={req_id}")

                        # 异步执行 RPC，不阻塞接收循环
                        asyncio.create_task(
                            _handle_rpc(ws, req_id, method, params)
                        )
                finally:
                    heartbeat_task.cancel()

        except _WSInvalidStatus as e:
            sc = e.response.status_code if _WS_NEW_API else e.status_code
            if sc in (403, 401):
                token_reject_count += 1
                logger.error(
                    f"WebSocket 被服务器拒绝 (HTTP {sc})，"
                    f"token 可能已失效 (连续第 {token_reject_count} 次)"
                )
                if token_reject_count >= 1:
                    raise TokenInvalidError(
                        "Token 已被服务器拒绝（设备可能在前端被删除），需要重新配对"
                    )
            else:
                logger.warning(f"WebSocket 连接失败 (HTTP {sc}): {e}")

        except Exception as e:
            msg = str(e)
            if "403" in msg or "401" in msg:
                raise TokenInvalidError(
                    "Token 已被服务器拒绝（设备可能在前端被删除），需要重新配对"
                )
            logger.warning(f"WebSocket 断开: {e}")

        # 指数退避重连
        logger.info(f"{reconnect_delay} 秒后重连...")
        await asyncio.sleep(reconnect_delay)
        reconnect_delay = min(reconnect_delay * 2, MAX_RECONNECT_DELAY)


async def _heartbeat(ws):
    """定期发送心跳"""
    try:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            await ws.send(json.dumps({"kind": "ping"}))
    except asyncio.CancelledError:
        pass
    except Exception:
        pass


_BROWSER_DEAD_MARKERS = (
    "Target page, context or browser has been closed",
    "Browser closed",
    "Target closed",
    "Connection closed",
)


async def _handle_rpc(ws, req_id: int, method: str, params: dict):
    """执行单个 RPC 调用并回传结果"""
    handler = RPC_METHODS.get(method)
    if not handler:
        await ws.send(
            json.dumps({"req_id": req_id, "error": f"未知方法: {method}"})
        )
        return

    try:
        result = await handler(params)
        await ws.send(
            json.dumps({"req_id": req_id, "result": result}, ensure_ascii=False)
        )
        logger.info(f"RPC 完成: method={method}, req_id={req_id}")
    except Exception as e:
        msg = str(e)
        if any(m in msg for m in _BROWSER_DEAD_MARKERS):
            logger.error(f"[rpc] 检测到浏览器已死，触发 BrowserSession 重建: {msg}")
            try:
                from utils.browser import BrowserSession
                sess = await BrowserSession.get()
                await sess._hard_restart()
                logger.info("[rpc] 浏览器已重建，下一次 RPC 将使用新 context")
            except Exception:
                logger.exception("[rpc] 浏览器重建失败")
        logger.error(f"RPC 执行失败: method={method}, error={e}")
        logger.error(traceback.format_exc())
        await ws.send(
            json.dumps({"req_id": req_id, "error": str(e)[:500]})
        )


# ---------- 发送事件（供 RPC handler 内部调用） ----------


async def send_event(ws, event: str, data: dict):
    """向服务器推送事件（如进度更新）"""
    try:
        await ws.send(
            json.dumps(
                {"kind": "event", "event": event, "data": data},
                ensure_ascii=False,
            )
        )
    except Exception:
        pass


# ---------- 自动更新 ----------


def _parse_version(v: str) -> tuple[int, ...]:
    """将 semver 字符串解析为可比较的整数元组。"""
    try:
        return tuple(int(x) for x in str(v).strip().split("."))
    except Exception:
        return (0,)


def _version_newer(server: str, local: str) -> bool:
    """server > local 返回 True。"""
    return _parse_version(server) > _parse_version(local)


UPDATER_BATCH_TEMPLATE = """@echo off
rem updater: %1=old path (exe or dir)  %2=new path  %3=extra args
set "OLD=%~1"
set "NEW=%~2"
set "EXTRA=%~3"

timeout /t 2 /nobreak >nul

:retry
if not exist "%NEW%" exit /b 0

if exist "%OLD%\\*" (
    rd /s /q "%OLD%" 2>nul
) else (
    del /f /q "%OLD%" 2>nul
)
if exist "%OLD%" (
    timeout /t 1 /nobreak >nul
    goto retry
)

move /y "%NEW%" "%OLD%" 2>nul
if not exist "%OLD%" (
    timeout /t 1 /nobreak >nul
    goto retry
)

if exist "%OLD%\\jvlang-agent.exe" (
    start "" "%OLD%\\jvlang-agent.exe" --skip-update
) else (
    start "" "%OLD%" --skip-update
)
del "%~f0" & exit
"""


async def check_for_update(force: bool = False):
    """检查服务器是否有新版本，有则自动下载替换。"""
    if not getattr(sys, "frozen", False):
        logger.info("开发模式，跳过版本检查")
        return

    try:
        resp = await http_request("GET", "/agent/version")
        server_version = str(resp.get("version", "0.0.0"))
        download_url = resp.get("download_url", "")

        if not download_url:
            logger.warning("服务器未返回下载地址")
            return

        if force:
            logger.info(f"强制更新: v{VERSION} → v{server_version}")
        elif not _version_newer(server_version, str(VERSION)):
            logger.info(f"Agent 已是最新版本 (本地 v{VERSION}, 服务器 v{server_version})")
            return
        else:
            logger.info(f"发现新版本: v{VERSION} → v{server_version}")

        print()
        print("=" * 50)
        print(f"  新版本可用! v{VERSION} → v{server_version}")
        print("  正在下载更新...")
        print("=" * 50)
        await perform_self_update(download_url)

    except Exception as e:
        logger.warning(f"版本检查失败: {e}，继续使用当前版本")


async def perform_self_update(download_url: str):
    """下载新版本 exe，写 updater.bat，启动替换脚本后退出。"""
    import aiohttp

    exe_path = sys.executable
    new_path = exe_path + ".new"
    old_target = exe_path
    new_target = new_path

    # 下载（最多重试 3 次）
    last_error = None
    for attempt in range(3):
        try:
            timeout = aiohttp.ClientTimeout(total=300, connect=15, sock_connect=15)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(download_url) as resp:
                    if resp.status != 200:
                        raise RuntimeError(f"HTTP {resp.status}")
                    total = int(resp.headers.get("content-length", 0))
                    downloaded = 0
                    with open(new_path, "wb") as f:
                        async for chunk in resp.content.iter_chunked(1024 * 1024):
                            f.write(chunk)
                            downloaded += len(chunk)
                            if total:
                                pct = downloaded * 100 // total
                                print(f"\r  下载进度: {pct}%", end="", flush=True)
                    print()
            break
        except Exception as e:
            last_error = e
            if attempt < 2:
                logger.warning(f"下载失败(第{attempt+1}次): {e}，2秒后重试...")
                await asyncio.sleep(2)
            else:
                raise RuntimeError(f"下载失败(已重试3次): {last_error}")

    logger.info(f"[update] exe_path={exe_path}")
    logger.info(f"[update] old_target={old_target}  new_target={new_target}")
    updater_path = os.path.join(os.path.dirname(exe_path), "updater.bat")
    with open(updater_path, "w", encoding="utf-8") as f:
        f.write(UPDATER_BATCH_TEMPLATE)

    args_extra = [a for a in sys.argv[1:] if a != "--force-update"]

    subprocess.Popen(
        ["cmd", "/c", updater_path, old_target, new_target] + args_extra,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
    )
    os._exit(0)


# ---------- 入口 ----------


async def main():
    skip_update = "--skip-update" in sys.argv
    force_update = "--force-update" in sys.argv

    print()
    print("=" * 50)
    print(f"  巨浪 Jvlang Agent v{VERSION} (build {BUILD_TIME})")
    print(f"  服务器: {SERVER_BASE_URL}")
    print(f"  工作目录: {BASE_DIR}")
    print("=" * 50)
    print()

    if not skip_update:
        await check_for_update(force=force_update)

    # 浏览器预热：一次性付清 Playwright driver + Edge 冷启动成本
    # 消除"首次启动不可用、关掉重开才正常"问题
    try:
        from utils.browser import BrowserSession
        logger.info("[main] 正在预热浏览器（独立 Edge profile）...")
        await asyncio.wait_for(BrowserSession.get(), timeout=90)
        logger.info("[main] 浏览器预热完成")
    except asyncio.TimeoutError:
        logger.warning("[main] 浏览器预热 90 秒超时，RPC 时会自动重试")
    except Exception as e:
        logger.warning(f"[main] 浏览器预热失败（RPC 时会自动重试）: {e}")

    while True:
        # 第一步：设备配对（或使用已保存的 token）
        agent_id, agent_token = await device_pair()
        logger.info(f"Agent ID: {agent_id}")

        try:
            # 第二步：WebSocket 长连接
            await ws_loop(agent_token)
        except TokenInvalidError:
            # Token 失效，清除本地缓存并重新配对
            logger.error("Token 已失效，清除本地缓存，准备重新配对...")
            if os.path.exists(TOKEN_FILE):
                backup = TOKEN_FILE + ".bak"
                try:
                    os.replace(TOKEN_FILE, backup)
                    logger.info(f"旧 token 已备份到 {backup}")
                except Exception:
                    os.remove(TOKEN_FILE)
            logger.info("3 秒后开始重新配对...")
            await asyncio.sleep(3)
            # 循环回到 device_pair()


if __name__ == "__main__":
    if "--reset" in sys.argv:
        exe = sys.executable
        cleaned = []
        for f in [TOKEN_FILE, exe + ".new", os.path.join(os.path.dirname(exe), "updater.bat")]:
            if os.path.exists(f):
                os.remove(f)
                cleaned.append(f)
        if cleaned:
            for f in cleaned:
                print(f"已清除: {f}")
        else:
            print("本地无 token 或缓存文件，无需重置")
        sys.exit(0)

    if "--check" in sys.argv:
        print(f"jvlang-agent v{VERSION}")
        print("check: imports...", end=" ")
        try:
            from utils.browser import BrowserSession
            from config import BROWSER_CHANNEL
            print("OK")
        except Exception as e:
            print(f"FAIL: {e}")
            sys.exit(1)
        print("check: PASS")
        sys.exit(0)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Agent 已停止")
    except Exception as e:
        logger.error(f"Agent 异常退出: {e}")
        traceback.print_exc()
        input("按回车键退出...")
    finally:
        # 优雅关闭 BrowserSession，避免 Edge 进程残留导致下次启动 SingletonLock
        try:
            from utils.browser import BrowserSession
            asyncio.run(BrowserSession.close_if_started())
        except Exception:
            pass
