"""Agent RPC: rpc_upload_batch"""
import os
import asyncio
import logging
import re
from datetime import datetime

logger = logging.getLogger("agent.rpc_upload_batch")
try:
    from .xhs_auth_state import XHS_STATE_UNUSABLE_ERROR, has_xhs_auth_state, is_xhs_login_page, xhs_page_diagnostic, xhs_profile_dir
except ImportError:
    from agent_rpc.xhs_auth_state import XHS_STATE_UNUSABLE_ERROR, has_xhs_auth_state, is_xhs_login_page, xhs_page_diagnostic, xhs_profile_dir

SHIPINHAO_LIST_SYNC_WAIT_MS = 20000
DOUDIAN_ID_ATTEMPTS = 12
DOUDIAN_ID_RETRY_WAIT_MS = 5000
DOUDIAN_STOCK_OVERRIDES = {
    "DEFAULT_STOCK": "0",
    "DEFAULT_SPOT_STOCK": "0",
    "SPOT_STOCK": "0",
    "DEFAULT_PRESALE_STOCK": "100",
    "PRESALE_STOCK": "100",
}
DOUDIAN_LIST_TABS = ("全部", "在售中", "出售中", "发布中", "审核中", "待审核")


class DoudianSubmitBlockedError(RuntimeError):
    """Raised when the doudian submit action leaves validation errors on the form."""


def _apply_doudian_stock_overrides(module) -> None:
    for name, value in DOUDIAN_STOCK_OVERRIDES.items():
        setattr(module, name, value)


def _doudian_post_submit_debug_dir() -> str:
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return os.path.join(local, "Jvlang", "debug", "doudian-post-submit")


def _cache_doudian_post_submit_url(url: str, source: str) -> None:
    if not url:
        return
    try:
        debug_dir = _doudian_post_submit_debug_dir()
        os.makedirs(debug_dir, exist_ok=True)
        with open(os.path.join(debug_dir, "latest-url.txt"), "w", encoding="utf-8") as f:
            f.write(url.strip() + "\n")
        with open(os.path.join(debug_dir, "latest-url-source.txt"), "w", encoding="utf-8") as f:
            f.write(source + "\n")
        logger.info(f"[RPC] cached doudian post-submit url ({source}): {url}")
    except Exception as e:
        logger.info(f"[RPC] doudian post-submit url cache skipped: {e}")


async def _detect_doudian_submit_errors(page) -> str:
    """Return visible doudian form validation messages after submit, if any."""
    try:
        return await page.evaluate(
            """() => {
                const patterns = /(必填|请填写|请选择|不能为空|未填写|缺少|required)/i;
                const selectors = [
                    '[role="alert"]',
                    '[class*="error"]',
                    '[class*="Error"]',
                    '[class*="danger"]',
                    '[class*="warning"]',
                    '[class*="validate"]',
                    '[class*="feedback"]',
                    '.ecom-g-form-item-explain',
                    '.auxo-form-item-explain',
                    '.semi-form-field-error-message'
                ];
                const values = [];
                const seen = new Set();
                const visible = (el) => {
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style
                        && style.visibility !== 'hidden'
                        && style.display !== 'none'
                        && rect.width > 0
                        && rect.height > 0;
                };
                for (const selector of selectors) {
                    for (const el of document.querySelectorAll(selector)) {
                        const text = (el.innerText || el.textContent || '').trim().replace(/\\s+/g, ' ');
                        if (!text || text.length > 160 || !patterns.test(text) || !visible(el)) continue;
                        if (!seen.has(text)) {
                            seen.add(text);
                            values.push(text);
                        }
                    }
                }
                return values.slice(0, 8).join(' | ');
            }"""
        ) or ""
    except Exception as e:
        logger.info(f"[RPC] doudian submit error detection skipped: {e}")
        return ""


def _doudian_item_titles(item_dict: dict) -> list[str]:
    titles: list[str] = []
    for key in ("_published_title", "published_title", "sale_title", "title", "name"):
        value = (item_dict.get(key) or "").strip()
        if value and value not in titles:
            titles.append(value)
    return titles


def _extract_doudian_product_id_from_url(url: str) -> str:
    if not url:
        return ""
    patterns = (
        r"[?&](?:product_id|productId|goods_id|goodsId|spu_id|spuId)=([0-9]{5,})",
        r"/(?:product|goods|spu)/(?:detail/)?([0-9]{5,})(?:[/?#]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, url, flags=re.I)
        if match:
            return match.group(1)
    return ""


def _extract_pinduoduo_goods_id_from_url(url: str) -> str:
    """Extract the real Pinduoduo goods id from an edit/detail URL.

    Pinduoduo edit URLs can contain both a generic ``id`` and ``goods_id``.
    The generic ``id`` is not the platform goods id, so do not accept it here.
    """
    if not url:
        return ""
    id_pattern = r"([A-Za-z0-9_-]*\d[A-Za-z0-9_-]{4,})"
    patterns = (
        r"[?&](?:goods_id|goodsId)=([A-Za-z0-9_-]{5,})",
        r"[?&](?:product_id|productId|spu_id|spuId)=([A-Za-z0-9_-]{5,})",
        rf"/(?:goods|product|spu)/(?:detail/)?{id_pattern}(?:[/?#]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, url, flags=re.I)
        if match:
            return match.group(1)
    return ""


XHS_REVIEW_LIST_URL = "https://ark.xiaohongshu.com/app-item/list/auditing"
XHS_REVIEW_TAB_XPATH = '//*[@id="ark-app-itemark-mount-container"]/div[2]/div/div/div[3]/div[1]/div[1]/div/div[6]/div/div[1]'
XHS_REVIEW_FIRST_ID_XPATH = '//*[@id="ark-app-itemark-mount-container"]/div[2]/div/div/div[5]/div/table/tbody/tr/td[1]/div/div/div[2]/div/div/span'
DOUDIAN_HOME_URL = "https://fxg.jinritemai.com/ffa/mshop/homepage/index"
DOUDIAN_LIST_URL = "https://fxg.jinritemai.com/ffa/g/list?btm_ppre=a2427.b90384.c49158.d0&btm_pre=a2427.b76571.c902327.d871297&btm_show_id=0b5576e3-18ec-44a9-8340-5ab8da0c8637"


def _is_3e3e_hot_item(item: dict) -> bool:
    """Infer hot workflow for old backend processes that do not pass workflow_source."""
    haystack = " ".join(
        str(item.get(key, "") or "")
        for key in (
            "source_url",
            "image_path",
            "color_image_paths",
            "main_image_urls",
            "sku_image_urls",
        )
    ).lower()
    return "3e3e.cn" in haystack or "3e3e_" in haystack


def _clean_xhs_platform_id(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    text = re.sub(r"^(商品ID[:：]?|ID[:：]?|产品ID[:：]?)\s*", "", text, flags=re.I).strip()
    tokens = re.findall(r"[A-Za-z0-9_-]{5,}", text)
    if tokens:
        return max(tokens, key=len)
    return text


def _clean_shipinhao_product_id(raw: str) -> str:
    text = str(raw or "").strip()
    match = re.search(r"\b\d{8,}\b", text)
    return match.group(0) if match else ""


def _item_title_candidates(item_dict: dict) -> list[str]:
    titles: list[str] = []
    for key in ("_published_title", "published_title", "sale_title", "title", "name"):
        value = (item_dict.get(key) or "").strip()
        if value and value not in titles:
            titles.append(value)
    return titles


async def _extract_current_page_product_id(page, item_dict: dict, platform: str, foreground: bool = False) -> str:
    """Read a visible product id from the post-submit/current page before navigating away."""
    title_candidates = _item_title_candidates(item_dict)
    try:
        await page.wait_for_timeout(3000)
        if foreground:
            await _force_foreground_page(page, f"{platform} post-submit page")

        matched = await page.evaluate(
            """([titleCandidates, platform]) => {
                const normalize = (value) => String(value || '').replace(/\\s+/g, '').trim();
                const targets = (titleCandidates || []).map(normalize).filter(Boolean);
                const platformName = String(platform || '').toLowerCase();

                const validId = (value) => {
                    const id = String(value || '').trim();
                    if (!id) return '';
                    if (platformName === 'qianniu' && /^\\d{6,}$/.test(id)) return id;
                    if (platformName === 'pinduoduo' && /^[A-Za-z0-9_-]{5,}$/.test(id)) return id;
                    if (/^[A-Za-z0-9_-]{5,}$/.test(id)) return id;
                    return '';
                };
                const explicitId = (value) => {
                    const text = String(value || '');
                    const patterns = [
                        /[?&](?:goods_id|goodsId|product_id|productId|spu_id|spuId|item_id|itemId|auction_id|auctionId|id)=([A-Za-z0-9_-]{5,})/i,
                        /\\/(?:goods|product|spu|item|auction)\\/(?:detail\\/)?([A-Za-z0-9_-]{5,})(?:[/?#]|$)/i,
                        /\\b(?:goods_id|goodsId|product_id|productId|item_id|itemId|auction_id|auctionId)[:=]([A-Za-z0-9_-]{5,})\\b/i
                    ];
                    for (const pattern of patterns) {
                        const match = text.match(pattern);
                        const id = match && match[1] ? validId(match[1]) : '';
                        if (id) return id;
                    }
                    return '';
                };
                const idFromElement = (el) => {
                    if (!el) return '';
                    const attrs = [
                        'data-goods-id', 'data-product-id', 'data-spu-id',
                        'data-id', 'data-item-id', 'data-itemid',
                        'data-auction-id', 'data-auctionid',
                        'goods-id', 'product-id', 'spu-id',
                        'item-id', 'itemid', 'auction-id', 'auctionid',
                    ];
                    for (const attr of attrs) {
                        const raw = el.getAttribute?.(attr) || '';
                        const direct = validId(raw);
                        if (direct) return direct;
                        const parsed = explicitId('?' + attr + '=' + raw);
                        if (parsed) return parsed;
                    }
                    return explicitId(el.getAttribute?.('href') || '');
                };
                const labeledId = (text) => {
                    const match = String(text || '').match(
                        /(?:商品ID|商品编号|商品编码|产品ID|货品ID|宝贝ID|ID|goods\\s*id|product\\s*id|item\\s*id|auction\\s*id)[:：\\s#-]*([A-Za-z0-9_-]{5,})/i
                    );
                    return match && match[1] ? validId(match[1]) : '';
                };
                const titleMatches = (text) => {
                    if (!targets.length) return false;
                    const normalized = normalize(text);
                    return targets.some((target) => normalized.includes(target) || (normalized.length >= 8 && target.includes(normalized)));
                };

                const urlId = explicitId(window.location.href || '');
                if (urlId) return {productId: urlId, source: 'url'};

                const rows = Array.from(document.querySelectorAll(
                    'tr, [role="row"], [class*=table-row], [class*=TableRow], [class*=goods], [class*=Goods], [class*=product], [class*=Product], [class*=item], [class*=Item]'
                ));
                const titleElements = Array.from(document.querySelectorAll(
                    '[class*=goods-name], [class*=goodsName], [class*=GoodsName], [class*=productName], [class*=ProductName], [class*=title], [class*=Title], a[href]'
                ));
                const seen = new Set(rows);
                for (const el of titleElements) {
                    if (!titleMatches(el.innerText || el.textContent || '')) continue;
                    const row = el.closest('tr') || el.closest('[role="row"]')
                        || el.closest('[class*=table-row]') || el.closest('[class*=TableRow]')
                        || el.closest('[class*=goods]') || el.closest('[class*=Goods]')
                        || el.closest('[class*=product]') || el.closest('[class*=Product]')
                        || el.closest('[class*=item]') || el.closest('[class*=Item]')
                        || el.parentElement;
                    if (row && !seen.has(row)) {
                        rows.unshift(row);
                        seen.add(row);
                    }
                }

                for (const row of rows) {
                    const rowText = row.innerText || row.textContent || '';
                    if (!titleMatches(rowText)) continue;
                    for (const el of [row, ...Array.from(row.querySelectorAll('a[href], [data-id], [data-product-id], [data-goods-id], [data-spu-id], [data-item-id], [data-auction-id]'))]) {
                        const id = idFromElement(el);
                        if (id) return {productId: id, source: 'matched-row-attr'};
                    }
                    const labelId = labeledId(rowText);
                    if (labelId) return {productId: labelId, source: 'matched-row-label'};
                }

                const bodyText = document.body ? (document.body.innerText || document.body.textContent || '') : '';
                const globalLabelId = labeledId(bodyText);
                if (globalLabelId) return {productId: globalLabelId, source: 'global-label'};
                return {productId: '', source: 'not-found'};
            }""",
            [title_candidates, platform],
        )
        product_id = str((matched or {}).get("productId") or "").strip()
        if product_id:
            source = str((matched or {}).get("source") or "").strip()
            logger.info(f"[RPC] matched {platform} current-page product_id={product_id} source={source}")
            return product_id
        reason = str((matched or {}).get("source") or "").strip()
        logger.info(f"[RPC] {platform} current-page product_id not found reason={reason}")
    except Exception as e:
        logger.info(f"[RPC] {platform} current-page id extraction skipped: {e}")
    return ""


async def _force_foreground_page(page, reason: str = ""):
    """Best-effort foreground fallback for hot-reloaded RPC modules."""
    client = None
    try:
        client = await page.context.new_cdp_session(page)
        info = await client.send("Browser.getWindowForTarget")
        window_id = info.get("windowId")
        if window_id is not None:
            await client.send(
                "Browser.setWindowBounds",
                {
                    "windowId": window_id,
                    "bounds": {
                        "windowState": "normal",
                        "left": 0,
                        "top": 0,
                        "width": 1920,
                        "height": 1040,
                    },
                },
            )
    except Exception as e:
        logger.debug("[RPC] foreground CDP window move skipped (%s): %s", reason, e)
    finally:
        if client is not None:
            try:
                await client.detach()
            except Exception:
                pass
    try:
        await page.evaluate(
            """() => {
                window.moveTo(0, 0);
                window.resizeTo(window.screen?.availWidth || 1920, window.screen?.availHeight || 1040);
                window.focus();
            }"""
        )
    except Exception as e:
        logger.debug("[RPC] foreground evaluate skipped (%s): %s", reason, e)
    try:
        await page.bring_to_front()
    except Exception as e:
        logger.debug("[RPC] foreground bring_to_front skipped (%s): %s", reason, e)
    try:
        await page.wait_for_timeout(200)
    except Exception:
        pass
    logger.info("[RPC] foreground page requested: %s", reason or "page")


class _PersistentBrowserHandle:
    def __init__(self, context):
        self._context = context
        self._browser = getattr(context, "browser", None)
        self._closed = False

    @property
    def contexts(self):
        return [self._context]

    def is_connected(self):
        if self._closed:
            return False
        if self._browser is not None:
            try:
                return self._browser.is_connected()
            except Exception:
                pass
        return True

    async def close(self):
        self._closed = True
        return await self._context.close()


async def _open_upload_browser(
    playwright,
    channel: str,
    state_file: str,
    foreground: bool,
    launch_browser_func=None,
    create_context_func=None,
    persistent_profile_dir: str | None = None,
):
    """Open the browser used by upload_batch."""
    if persistent_profile_dir:
        args = [
            "--window-position=0,0",
            "--window-size=1920,1040",
            "--start-maximized",
            "--disable-features=CalculateNativeWinOcclusion",
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--no-first-run",
            "--no-default-browser-check",
        ]
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=persistent_profile_dir,
            channel=channel,
            headless=not foreground,
            no_viewport=True,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            args=args,
        )
        browser = _PersistentBrowserHandle(context)
        logger.info("[RPC] persistent profile browser launched (channel=%s profile=%s)", channel, persistent_profile_dir)
        return browser, context

    if foreground:
        args = [
            "--window-position=0,0",
            "--window-size=1920,1040",
            "--start-maximized",
            "--disable-features=CalculateNativeWinOcclusion",
        ]
        browser = await playwright.chromium.launch(
            channel=channel,
            headless=False,
            args=args,
        )
        context = await browser.new_context(
            storage_state=state_file,
            no_viewport=True,
        )
        logger.info("[RPC] foreground isolated browser launched (channel=%s)", channel)
        return browser, context

    if not launch_browser_func or not create_context_func:
        raise RuntimeError("background upload requires shared browser helpers")
    browser = await launch_browser_func(playwright, channel=channel, foreground=False)
    context = await create_context_func(browser, state_file=state_file, no_viewport=True)
    return browser, context


async def _wait_for_manual_browser_close(browser) -> None:
    logger.info("[RPC] waiting for user to close foreground browser")
    try:
        while browser.is_connected():
            has_open_page = False
            for context in browser.contexts:
                for page in context.pages:
                    if not page.is_closed():
                        has_open_page = True
                        break
                if has_open_page:
                    break
            if not has_open_page:
                break
            await asyncio.sleep(5)
    except Exception as e:
        logger.info(f"[RPC] manual browser close wait ended: {e}")


async def rpc_upload_batch(params: dict) -> dict:
    """批量上架商品到指定平台"""
    import importlib
    from playwright.async_api import async_playwright
    from utils.browser import launch_browser, create_context, handle_popups
    from config import (
        BROWSER_CHANNEL, get_state_file,
        WEIXIN_STATE_FILE, SHIPINHAO_STATE_FILE, XHS_STATE_FILE, DOUDIAN_STATE_FILE,
        QIANNIU_STATE_FILE, PINDUODUO_STATE_FILE,
        WEIXIN_GOODS_URL, WEIXIN_MICRO_APP,
        SHIPINHAO_GOODS_URL, SHIPINHAO_MICRO_APP,
        XHS_GOODS_URL, DOUDIAN_GOODS_URL, QIANNIU_GOODS_URL,
        PINDUODUO_GOODS_URL,
    )

    PLATFORM_CONFIG = {
        "weixin": {
            "state_file": WEIXIN_STATE_FILE,
            "goods_url": WEIXIN_GOODS_URL,
            "list_url": "https://store.weixin.qq.com/shop/goods/list",
            "micro_app": WEIXIN_MICRO_APP,
            "module": "uploader.weixin_uploader",
        },
        "shipinhao": {
            "state_file": SHIPINHAO_STATE_FILE,
            "goods_url": SHIPINHAO_GOODS_URL,
            "list_url": "https://store.weixin.qq.com/shop/goods/list",
            "micro_app": SHIPINHAO_MICRO_APP,
            "module": "uploader.shipinhao_uploader",
        },
        "xhs": {
            "state_file": XHS_STATE_FILE,
            "goods_url": XHS_GOODS_URL,
            "list_url": "https://ark.xiaohongshu.com/app-item/list/shelf",
            "micro_app": None,
            "module": "uploader.xiaohongshu_uploader",
        },
        "doudian": {
            "state_file": DOUDIAN_STATE_FILE,
            "goods_url": DOUDIAN_GOODS_URL,
            "list_url": "https://fxg.jinritemai.com/ffa/g/list",
            "micro_app": None,
            "module": "agent_scripts.txt33update",
        },
        "qianniu": {
            "state_file": QIANNIU_STATE_FILE,
            "goods_url": QIANNIU_GOODS_URL,
            "list_url": "https://myseller.taobao.com/home.htm/SellManage/on_sale",
            "micro_app": None,
            "module": "uploader.qianniu_uploader",
        },
        "pinduoduo": {
            "state_file": PINDUODUO_STATE_FILE,
            "goods_url": PINDUODUO_GOODS_URL,
            "list_url": "https://mms.pinduoduo.com/goods/goods_list",
            "micro_app": None,
            "module": "uploader.pinduoduo_uploader",
        },
    }

    platform_code = params["platform"]
    items = params["items"]
    account_name = params.get("account_name", "") or None
    foreground = params.get("browser_mode") != "hidden"
    workflow_source = str(params.get("workflow_source") or "").strip()
    inferred_hot_workflow = (
        platform_code == "xhs"
        and not workflow_source
        and any(_is_3e3e_hot_item(item) for item in items)
    )
    hot_workflow = platform_code == "xhs" and (
        workflow_source == "hot" or inferred_hot_workflow
    )
    logger.info(
        f"[RPC] upload_batch: platform={platform_code} account={account_name} "
        f"count={len(items)} workflow_source={workflow_source or '-'} "
        f"hot_workflow={hot_workflow} inferred_hot={inferred_hot_workflow}"
    )

    config = PLATFORM_CONFIG.get(platform_code)
    if not config:
        return {"results": [{"ok": False, "error": f"不支持的平台: {platform_code}"}] * len(items)}

    if account_name:
        state_file = get_state_file(platform_code, account_name)
    else:
        state_file = config["state_file"]
    if not os.path.exists(state_file):
        return {
            "results": [{"ok": False, "error": f"未登录 {platform_code}，请先登录"}] * len(items)
        }
    persistent_profile_dir = xhs_profile_dir(account_name) if platform_code == "xhs" else None
    if platform_code == "xhs" and not has_xhs_auth_state(state_file) and not os.path.isdir(persistent_profile_dir or ""):
        logger.warning(
            "[RPC] upload_batch xhs unusable state: account=%s state=%s",
            account_name or "-",
            state_file,
        )
        return {
            "results": [{"ok": False, "error": XHS_STATE_UNUSABLE_ERROR}] * len(items)
        }

    if platform_code == "doudian":
        # Prefer the top-level hot-reload package. Some existing exes already
        # have a bundled jvlang package loaded, so jvlang.agent_scripts can
        # resolve to stale bundled code before the hot-reload copy.
        candidate_modules = [
            config["module"],
            "jvlang.agent_scripts.txt33update",
        ]
        mod = None
        loaded_modules = []
        for module_name in candidate_modules:
            try:
                candidate = importlib.import_module(module_name)
            except Exception as e:
                logger.warning("[RPC] doudian module import skipped: %s error=%s", module_name, e)
                continue
            _apply_doudian_stock_overrides(candidate)
            loaded_modules.append(f"{module_name}<{getattr(candidate, '__file__', '')}>")
            if mod is None:
                mod = candidate
        if mod is None:
            raise RuntimeError("doudian upload module unavailable")
        logger.info("[RPC] doudian spot stock forced to 0: modules=%s", loaded_modules)
    else:
        mod = importlib.import_module(config["module"])
    process_func = mod.process_single_item
    check_and_relogin = getattr(mod, "check_and_relogin", None)
    is_page_closed = getattr(mod, "is_page_closed", None)
    goods_url = config["goods_url"]
    list_url = config.get("list_url", "")
    micro_app = config.get("micro_app")

    results = []
    async with async_playwright() as p:
        browser, context = await _open_upload_browser(
            p, BROWSER_CHANNEL, state_file, foreground, launch_browser, create_context, persistent_profile_dir
        )
        keep_browser_open = False

        for idx, item_dict in enumerate(items, 1):
            if hot_workflow:
                item_dict["_hot_workflow"] = True
            max_retries = 2

            for retry in range(max_retries + 1):
                page = await context.new_page()
                leave_page_open = False
                try:
                    if foreground:
                        await _force_foreground_page(page, f"{platform_code} upload[{idx}]")
                    await page.goto(goods_url, wait_until="domcontentloaded")
                    await asyncio.sleep(3)
                    if foreground:
                        await _force_foreground_page(page, f"{platform_code} upload[{idx}] after goto")
                    if platform_code == "xhs" and await is_xhs_login_page(page):
                        error_msg = await xhs_page_diagnostic(page, XHS_STATE_UNUSABLE_ERROR)
                        logger.error("[RPC] upload [%s] xhs login page detected: %s", idx, error_msg)
                        results.append({"ok": False, "error": error_msg})
                        break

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
                            browser, context = await _open_upload_browser(
                                p, BROWSER_CHANNEL, state_file, foreground, launch_browser, create_context, persistent_profile_dir
                            )
                            continue
                        results.append({"ok": False, "error": "process_single_item 返回 None"})
                    elif ret is False:
                        error_msg = "process_single_item 返回失败"
                        if platform_code == "xhs":
                            error_msg = await xhs_page_diagnostic(page, error_msg)
                        results.append({"ok": False, "error": error_msg})
                    else:
                        publish_result = ret if isinstance(ret, dict) else {}
                        published_title = str(publish_result.get("published_title") or "").strip()
                        if published_title:
                            item_dict["_published_title"] = published_title
                            logger.info(f"[RPC] upload [{idx}] published_title={published_title}")
                        platform_product_id = ""
                        submit_blocked_error = ""
                        if publish_result.get("ok") is False:
                            submit_blocked_error = str(
                                publish_result.get("error") or "process_single_item 返回失败"
                            )
                            if foreground and (
                                publish_result.get("keep_browser_open")
                                or publish_result.get("leave_page_open")
                            ):
                                keep_browser_open = True
                                leave_page_open = True
                        platform_product_id = str(
                            publish_result.get("platform_product_id")
                            or publish_result.get("product_id")
                            or ""
                        ).strip()
                        if platform_product_id:
                            logger.info(
                                f"[RPC] upload [{idx}] using returned platform_product_id={platform_product_id}"
                            )
                        try:
                            if not submit_blocked_error and not platform_product_id:
                                if platform_code == "pinduoduo":
                                    platform_product_id = _extract_pinduoduo_goods_id_from_url(page.url or "")
                                    if platform_product_id:
                                        logger.info(
                                            f"[RPC] upload [{idx}] using pinduoduo current url goods_id={platform_product_id}"
                                        )
                                if not platform_product_id:
                                    platform_product_id = await _extract_platform_product_id(
                                        page, context, state_file, platform_code, item_dict, list_url, micro_app, foreground
                                    )
                        except DoudianSubmitBlockedError as e:
                            submit_blocked_error = str(e)
                            logger.warning(f"[RPC] upload [{idx}] doudian submit blocked: {e}")
                        except Exception as e:
                            logger.warning(f"[RPC] upload [{idx}] 提取 platform_product_id 失败: {e}")
                        if submit_blocked_error:
                            if foreground and (
                                platform_code == "doudian"
                                or publish_result.get("keep_browser_open")
                                or publish_result.get("leave_page_open")
                            ):
                                keep_browser_open = True
                                leave_page_open = True
                            results.append({"ok": False, "error": submit_blocked_error})
                            logger.info(f"[RPC] upload [{idx}/{len(items)}] {item_dict.get('title', '?')} → 失败 ({submit_blocked_error})")
                        elif platform_code in {"doudian", "qianniu", "pinduoduo", "shipinhao"} and not platform_product_id:
                            if foreground and platform_code != "doudian":
                                keep_browser_open = True
                                leave_page_open = True
                            platform_label = {
                                "doudian": "抖店",
                                "qianniu": "千牛",
                                "pinduoduo": "拼多多",
                                "shipinhao": "视频号",
                            }.get(platform_code, platform_code)
                            error_msg = f"{platform_label}上架后未能确认本次商品ID"
                            if foreground:
                                error_msg += "，已保留浏览器待人工检查"
                            results.append({"ok": False, "error": error_msg})
                            logger.info(f"[RPC] upload [{idx}/{len(items)}] {item_dict.get('title', '?')} → 失败 ({error_msg})")
                        else:
                            ok_result = {"ok": True, "platform_product_id": platform_product_id}
                            if item_dict.get("_published_title"):
                                ok_result["published_title"] = item_dict["_published_title"]
                            results.append(ok_result)
                            logger.info(f"[RPC] upload [{idx}/{len(items)}] {item_dict.get('title', '?')} → 成功 (product_id={platform_product_id})")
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
                        browser, context = await _open_upload_browser(
                            p, BROWSER_CHANNEL, state_file, foreground, launch_browser, create_context, persistent_profile_dir
                        )
                        continue
                    results.append({"ok": False, "error": str(e)[:300]})
                    break
                finally:
                    if not leave_page_open:
                        try:
                            await page.close()
                        except Exception:
                            pass

            if idx < len(items):
                await asyncio.sleep(2)

        if keep_browser_open:
            logger.info("[RPC] foreground browser left open after empty product_id")
            await _wait_for_manual_browser_close(browser)
        else:
            await browser.close()

    return {"results": results}


async def _extract_doudian_current_page_product_id(page, item_dict: dict, foreground: bool = False) -> str:
    """Read doudian product id from post-submit/list pages."""
    async def click_list_tab(tab_text: str) -> bool:
        try:
            return bool(await page.evaluate(
                """(tabText) => {
                    const target = String(tabText || '').trim();
                    if (!target) return false;
                    const visible = (el) => {
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style
                            && style.visibility !== 'hidden'
                            && style.display !== 'none'
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const directSelector = target.includes('\\u5ba1\\u6838\\u4e2d')
                        ? '#rc-tabs-0-tab-releaseRecord_in_progress, [aria-controls="rc-tabs-0-panel-releaseRecord_in_progress"]'
                        : (target.includes('\\u5168\\u90e8')
                            ? '#rc-tabs-0-tab-all, [aria-controls="rc-tabs-0-panel-all"]'
                            : '');
                    if (directSelector) {
                        const direct = document.querySelector(directSelector);
                        if (direct && visible(direct)) {
                            direct.scrollIntoView({block: 'center', inline: 'center'});
                            direct.click();
                            return true;
                        }
                    }
                    const nodes = Array.from(document.querySelectorAll(
                        'button, [role=tab], [class*=tab], [class*=Tab], a, span, div'
                    ));
                    for (const el of nodes) {
                        const text = (el.innerText || el.textContent || '').replace(/\\s+/g, '');
                        if (!text || !text.includes(target) || !visible(el)) continue;
                        const clickable = el.closest('button,[role=tab],a,[class*=tab],[class*=Tab]') || el;
                        clickable.scrollIntoView({block: 'center', inline: 'center'});
                        clickable.click();
                        return true;
                    }
                    return false;
                }""",
                tab_text,
            ))
        except Exception as e:
            logger.info(f"[RPC] doudian list tab click skipped tab={tab_text}: {e}")
            return False

    async def open_list_from_homepage() -> bool:
        try:
            logger.info(f"[RPC] doudian list fallback via homepage: {DOUDIAN_HOME_URL}")
            await page.goto(DOUDIAN_HOME_URL, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(3000)
            if foreground:
                await _force_foreground_page(page, "doudian homepage before list click")

            selectors = [
                'a[href="/ffa/g/list"]',
                'a[data-url="/ffa/g/list"]',
                'a[data-id="45"]',
                'a:has-text("商品管理")',
            ]
            for selector in selectors:
                try:
                    link = page.locator(selector).first
                    if await link.count() == 0:
                        continue
                    await link.scroll_into_view_if_needed(timeout=3000)
                    await link.click(timeout=10000)
                    logger.info(f"[RPC] doudian 商品管理 clicked selector={selector}")
                    try:
                        await page.wait_for_url("**/ffa/g/list**", timeout=30000)
                    except Exception:
                        try:
                            await page.wait_for_load_state("domcontentloaded", timeout=15000)
                        except Exception:
                            pass
                    await page.wait_for_timeout(5000)
                    if "/ffa/g/list" in (page.url or ""):
                        logger.info("[RPC] doudian 商品管理 page loaded via homepage")
                        return True
                except Exception as e:
                    logger.info(f"[RPC] doudian 商品管理 click failed selector={selector}: {e}")

            logger.info("[RPC] doudian homepage fallback did not reach list page")
            return False
        except Exception as e:
            logger.info(f"[RPC] doudian homepage fallback failed: {e}")
            return False

    async def goto_doudian_list(source: str) -> bool:
        list_loaded = False
        try:
            await page.goto(DOUDIAN_LIST_URL, wait_until="domcontentloaded", timeout=30000)
            logger.info(f"[RPC] doudian configured list url loaded for product_id extraction source={source}")
            list_loaded = "/ffa/g/list" in (page.url or "")
        except Exception as e:
            logger.info(f"[RPC] doudian configured list url goto failed source={source}: {e}")
        if not list_loaded:
            list_loaded = await open_list_from_homepage()
        if not list_loaded:
            return False
        _cache_doudian_post_submit_url(page.url, f"rpc_after_list_goto_{source}")
        await page.wait_for_timeout(5000)
        if foreground:
            await _force_foreground_page(page, f"doudian list page {source}")
        return True

    async def read_first_list_product_id(tab_text: str, source: str) -> str:
        if "/ffa/g/list" not in (page.url or ""):
            return ""
        if tab_text:
            if await click_list_tab(tab_text):
                logger.info(f"[RPC] doudian first-row id tab selected: {tab_text} source={source}")
                await page.wait_for_timeout(2500)
        matched = await page.evaluate(
            """() => {
                const href = String(window.location.href || '');
                const explicitId = (value) => {
                    const text = String(value || '');
                    const patterns = [
                        /[?&](?:product_id|productId|goods_id|goodsId|spu_id|spuId)=([0-9]{5,})/i,
                        /\\/(?:product|goods|spu)\\/(?:detail\\/)?([0-9]{5,})(?:[/?#]|$)/i
                    ];
                    for (const pattern of patterns) {
                        const match = text.match(pattern);
                        if (match && match[1]) return match[1];
                    }
                    return '';
                };
                const idFromElement = (el) => {
                    if (!el || !el.getAttribute) return '';
                    const attrs = [
                        'data-product-id', 'data-goods-id', 'data-spu-id',
                        'data-id', 'data-item-id', 'data-itemid'
                    ];
                    for (const attr of attrs) {
                        const raw = String(el.getAttribute(attr) || '').trim();
                        const direct = raw.match(/^[0-9]{5,}$/);
                        if (direct) return direct[0];
                        const id = explicitId('?' + attr + '=' + raw);
                        if (id) return id;
                    }
                    const hrefId = explicitId(el.getAttribute('href') || '');
                    if (hrefId) return hrefId;
                    return '';
                };
                const labeledId = (text) => {
                    const match = String(text || '').match(
                        /(?:\\u5546\\u54c1ID|\\u5546\\u54c1\\u7f16\\u53f7|\\u4ea7\\u54c1ID|\\u8d27\\u54c1ID|goods\\s*id|product\\s*id|spu\\s*id|\\bID)[:\\uff1a\\s#-]*([0-9]{5,})/i
                    );
                    return match && match[1] ? match[1] : '';
                };
                const pureId = (text) => {
                    const normalized = String(text || '').trim();
                    const match = normalized.match(/^[0-9]{8,}$/);
                    return match ? match[0] : '';
                };
                const isVisible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style
                        && style.visibility !== 'hidden'
                        && style.display !== 'none'
                        && rect.width > 0
                        && rect.height > 0;
                };
                const rowSelectors = [
                    'table tbody tr',
                    'tr',
                    '[role="row"]',
                    '[class*=table-row]',
                    '[class*=TableRow]',
                    '[class*=goods]',
                    '[class*=Goods]',
                    '[class*=product]',
                    '[class*=Product]'
                ];
                const rows = [];
                const seen = new Set();
                for (const selector of rowSelectors) {
                    for (const row of document.querySelectorAll(selector)) {
                        if (seen.has(row) || !isVisible(row)) continue;
                        seen.add(row);
                        rows.push(row);
                    }
                }
                for (const row of rows) {
                    for (const el of [row, ...Array.from(row.querySelectorAll('a[href], [data-id], [data-product-id], [data-goods-id], [data-spu-id], [data-item-id]'))]) {
                        const id = idFromElement(el);
                        if (id) return {productId: id, source: 'first-row-attr'};
                    }
                    const text = row.innerText || row.textContent || '';
                    const labelId = labeledId(text);
                    if (labelId) return {productId: labelId, source: 'first-row-label'};
                    for (const el of row.querySelectorAll('[class*=id], [class*=Id], [class*=ID], [class*=product], [class*=Product], [class*=goods], [class*=Goods], td, span, div')) {
                        if (!isVisible(el)) continue;
                        const id = pureId(el.innerText || el.textContent || '');
                        if (id) return {productId: id, source: 'first-row-text'};
                    }
                }
                const urlId = explicitId(href);
                if (urlId) return {productId: urlId, source: 'url'};
                return {productId: '', source: 'first-row-not-found'};
            }"""
        )
        product_id = str((matched or {}).get("productId") or "").strip()
        if product_id:
            matched_source = str((matched or {}).get("source") or "").strip()
            logger.info(
                f"[RPC] matched doudian first-row product_id={product_id} "
                f"source={source}/{matched_source}"
            )
            return product_id
        reason = str((matched or {}).get("source") or "").strip()
        logger.info(f"[RPC] doudian first-row product_id not found source={source} reason={reason}")
        return ""

    try:
        title_candidates = _doudian_item_titles(item_dict)
        _cache_doudian_post_submit_url(page.url, "rpc_before_wait")
        current_url = page.url or ""
        if "/ffa/g/create" in current_url:
            submit_errors = await _detect_doudian_submit_errors(page)
            if submit_errors:
                raise DoudianSubmitBlockedError(f"抖店提交未成功，存在必填/校验错误: {submit_errors}")
            logger.info(f"[RPC] doudian still on create page after submit; will refresh before list fallback: {current_url}")
        logger.info("[RPC] doudian waiting 20s on post-submit page before refresh")
        await page.wait_for_timeout(20000)
        try:
            await page.reload(wait_until="domcontentloaded", timeout=30000)
            logger.info("[RPC] doudian post-submit page refreshed")
        except Exception as e:
            logger.info(f"[RPC] doudian post-submit page refresh skipped: {e}")
        _cache_doudian_post_submit_url(page.url, "rpc_after_refresh")
        await page.wait_for_timeout(2000)
        if foreground:
            await _force_foreground_page(page, "doudian post-submit page")

        refreshed_url = page.url or ""
        if "/ffa/g/create" in refreshed_url:
            submit_errors = await _detect_doudian_submit_errors(page)
            if submit_errors:
                raise DoudianSubmitBlockedError(f"抖店提交未成功，存在必填/校验错误: {submit_errors}")
            if not title_candidates:
                logger.info("[RPC] doudian remains on create page after refresh; no title, using first-row list id fallback")
            logger.info(f"[RPC] doudian remains on create page after refresh; goto configured list url for verified id: {DOUDIAN_LIST_URL}")
            if not await goto_doudian_list("create-refresh"):
                return ""

        current_url = page.url or ""
        if "/ffa/g/create" not in current_url and "/ffa/g/list" not in current_url:
            product_id = _extract_doudian_product_id_from_url(current_url)
            if product_id:
                logger.info(f"[RPC] matched doudian url product_id={product_id}")
                return product_id
            if not await goto_doudian_list("post-submit"):
                return ""

        if "/ffa/g/list" in (page.url or ""):
            review_tab = DOUDIAN_LIST_TABS[4] if len(DOUDIAN_LIST_TABS) > 4 else ""
            all_tab = DOUDIAN_LIST_TABS[0] if DOUDIAN_LIST_TABS else ""
            product_id = await read_first_list_product_id(review_tab, "review-first")
            if product_id:
                return product_id
            product_id = await read_first_list_product_id(all_tab, "all-first")
            if product_id:
                return product_id

        for attempt in range(DOUDIAN_ID_ATTEMPTS):
            current_url = page.url or ""
            if "/ffa/g/create" not in current_url and "/ffa/g/list" not in current_url:
                product_id = _extract_doudian_product_id_from_url(current_url)
                if product_id:
                    logger.info(f"[RPC] matched doudian url product_id={product_id}")
                    return product_id

            if "/ffa/g/list" in current_url:
                if attempt > 0 and attempt % 4 == 0:
                    try:
                        await page.reload(wait_until="domcontentloaded", timeout=30000)
                        logger.info("[RPC] doudian list page refreshed during product_id extraction")
                    except Exception as e:
                        logger.info(f"[RPC] doudian list refresh skipped: {e}")
                tab_text = DOUDIAN_LIST_TABS[attempt % len(DOUDIAN_LIST_TABS)]
                if await click_list_tab(tab_text):
                    logger.info(f"[RPC] doudian list tab selected: {tab_text}")
                    await page.wait_for_timeout(2500)

            matched = await page.evaluate(
                """(titleCandidates) => {
                    const normalize = (value) => String(value || '').replace(/\\s+/g, '').trim();
                    const targets = (titleCandidates || []).map(normalize).filter(Boolean);
                    const href = String(window.location.href || '');
                    const isCreate = href.includes('/ffa/g/create');
                    const isList = href.includes('/ffa/g/list');
                    const explicitId = (value) => {
                        const text = String(value || '');
                        const patterns = [
                            /[?&](?:product_id|productId|goods_id|goodsId|spu_id|spuId)=([0-9]{5,})/i,
                            /\\/(?:product|goods|spu)\\/(?:detail\\/)?([0-9]{5,})(?:[/?#]|$)/i
                        ];
                        for (const pattern of patterns) {
                            const match = text.match(pattern);
                            if (match && match[1]) return match[1];
                        }
                        return '';
                    };
                    if (!isCreate && !isList) {
                        const fromUrl = explicitId(href);
                        if (fromUrl) return {productId: fromUrl, source: 'url'};
                    }
                    const idFromElement = (el) => {
                        if (!el) return '';
                        const attrs = [
                            'data-product-id', 'data-goods-id', 'data-spu-id',
                            'data-id', 'data-item-id', 'data-itemid'
                        ];
                        for (const attr of attrs) {
                            const raw = String(el.getAttribute(attr) || '').trim();
                            const direct = raw.match(/^[0-9]{5,}$/);
                            if (direct) return direct[0];
                            const id = explicitId('?' + attr + '=' + raw);
                            if (id) return id;
                        }
                        if (el.getAttribute) {
                            const hrefId = explicitId(el.getAttribute('href') || '');
                            if (hrefId) return hrefId;
                        }
                        return '';
                    };
                    const labeledId = (text) => {
                        const match = String(text || '').match(
                            /(?:商品ID|商品编号|产品ID|货品ID|goods\\s*id|product\\s*id|spu\\s*id|\\bID)[:：\\s#-]*([0-9]{5,})/i
                        );
                        return match && match[1] ? match[1] : '';
                    };
                    const pureId = (text) => {
                        const normalized = String(text || '').trim();
                        const match = normalized.match(/^[0-9]{8,}$/);
                        return match ? match[0] : '';
                    };
                    const titleMatches = (text) => {
                        const normalized = normalize(text);
                        if (!normalized) return false;
                        return targets.some((target) => normalized.includes(target));
                    };
                    const rows = Array.from(document.querySelectorAll(
                        'tr, [role="row"], [class*=table-row], [class*=TableRow], [class*=goods], [class*=Goods], [class*=product], [class*=Product]'
                    ));
                    const isVisible = (el) => {
                        if (!el) return false;
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style
                            && style.visibility !== 'hidden'
                            && style.display !== 'none'
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const titleElements = Array.from(document.querySelectorAll(
                        '[class*=productName], [class*=ProductName], [class*=goodsName], [class*=GoodsName], [class*=title], [class*=Title], a[href]'
                    ));
                    const seen = new Set(rows);
                    for (const el of titleElements) {
                        if (!titleMatches(el.innerText || el.textContent || '')) continue;
                        const row = el.closest('tr') || el.closest('[role="row"]')
                            || el.closest('[class*=table-row]') || el.closest('[class*=TableRow]')
                            || el.closest('[class*=goods]') || el.closest('[class*=Goods]')
                            || el.closest('[class*=product]') || el.closest('[class*=Product]')
                            || el.parentElement;
                        if (row && !seen.has(row)) {
                            rows.unshift(row);
                            seen.add(row);
                        }
                    }
                    for (const row of rows) {
                        const rowText = row.innerText || row.textContent || '';
                        if (!titleMatches(rowText)) continue;
                        for (const el of [row, ...Array.from(row.querySelectorAll('a[href], [data-id], [data-product-id], [data-goods-id], [data-spu-id]'))]) {
                            const id = idFromElement(el);
                            if (id) return {productId: id, source: 'matched-row-attr'};
                        }
                        const labelId = labeledId(rowText);
                        if (labelId) return {productId: labelId, source: 'matched-row-label'};
                        for (const el of row.querySelectorAll('td, span, div')) {
                            const id = pureId(el.innerText || el.textContent || '');
                            if (id) return {productId: id, source: 'matched-row-text'};
                        }
                    }
                    if (isList) {
                        for (const row of rows.filter((row) => isVisible(row))) {
                            const rowText = row.innerText || row.textContent || '';
                            const labelId = labeledId(rowText);
                            if (!labelId) continue;
                            for (const el of [row, ...Array.from(row.querySelectorAll('a[href], [data-id], [data-product-id], [data-goods-id], [data-spu-id]'))]) {
                                const id = idFromElement(el);
                                if (id) return {productId: id, source: 'first-row-attr'};
                            }
                            return {productId: labelId, source: 'first-row-label'};
                        }
                    }
                    return {productId: '', source: 'not-found'};
                }""",
                title_candidates,
            )
            product_id = str((matched or {}).get("productId") or "").strip()
            if product_id:
                source = str((matched or {}).get("source") or "").strip()
                logger.info(f"[RPC] matched doudian post-submit product_id={product_id} source={source}")
                return product_id
            reason = str((matched or {}).get("source") or "").strip()
            logger.info(f"[RPC] doudian verified product_id not found attempt={attempt + 1} reason={reason}")
            await page.wait_for_timeout(DOUDIAN_ID_RETRY_WAIT_MS)
    except DoudianSubmitBlockedError:
        raise
    except Exception as e:
        logger.warning(f"[RPC] doudian post-submit id extraction failed: {e}")
    return ""


async def _extract_platform_product_id(page, context, state_file, platform: str, item_dict: dict, list_url: str, micro_app: str | None, foreground: bool = False) -> str:
    """上传成功后到商品管理页，按标题找到刚上架的商品，提取平台商品ID。"""
    if platform == "doudian":
        return await _extract_doudian_current_page_product_id(page, item_dict, foreground)

    if platform == "qianniu":
        current_page_id = await _extract_current_page_product_id(page, item_dict, platform, foreground)
        if current_page_id:
            return current_page_id

    if platform == "pinduoduo":
        current_page_id = _extract_pinduoduo_goods_id_from_url(page.url or "")
        if current_page_id:
            logger.info(f"[RPC] pinduoduo current url goods_id={current_page_id}")
            return current_page_id

    title_candidates = _item_title_candidates(item_dict)
    today_text = datetime.now().strftime("%Y-%m-%d")
    if not title_candidates or not list_url:
        return ""

    if platform in {"shipinhao", "weixin"}:
        try:
            sync_wait_ms = int(os.getenv("SHIPINHAO_LIST_SYNC_WAIT_MS", str(SHIPINHAO_LIST_SYNC_WAIT_MS)))
        except ValueError:
            sync_wait_ms = SHIPINHAO_LIST_SYNC_WAIT_MS
        sync_wait_ms = max(0, sync_wait_ms)
        if sync_wait_ms:
            logger.info(f"[RPC] wait before opening Shipinhao list for backend sync: {sync_wait_ms}ms")
            await page.wait_for_timeout(sync_wait_ms)

    list_page = await context.new_page()

    async def dismiss_shipinhao_list_popups() -> bool:
        if platform not in {"shipinhao", "weixin"}:
            return False
        clicked_any = False
        for _ in range(3):
            try:
                result = await list_page.evaluate(
                    """() => {
                        const roots = [document];
                        for (const app of document.querySelectorAll('micro-app')) {
                            if (app.shadowRoot) roots.push(app.shadowRoot);
                        }
                        const visible = (el) => {
                            const style = window.getComputedStyle(el);
                            const rect = el.getBoundingClientRect();
                            return style.display !== 'none'
                                && style.visibility !== 'hidden'
                                && Number(style.opacity) !== 0
                                && rect.width > 0
                                && rect.height > 0;
                        };
                        const words = [
                            '\\u6211\\u77e5\\u9053\\u4e86',
                            '\\u77e5\\u9053\\u4e86',
                            '\\u786e\\u5b9a',
                            '\\u5173\\u95ed'
                        ];
                        for (const root of roots) {
                            const dialogs = Array.from(root.querySelectorAll([
                                '.weui-desktop-dialog',
                                '[role="dialog"]',
                                '[class*="dialog"]',
                                '[class*="modal"]'
                            ].join(','))).filter(visible);
                            for (const dialog of dialogs) {
                                const nodes = Array.from(dialog.querySelectorAll('button, a, [role="button"], .weui-desktop-dialog__close-btn'));
                                for (const node of nodes) {
                                    const text = (node.innerText || node.textContent || '').trim();
                                    if (!visible(node)) continue;
                                    if (words.some((word) => text.includes(word)) || node.className.includes('close')) {
                                        node.scrollIntoView({block: 'center', inline: 'center'});
                                        node.click();
                                        return {clicked: true, text: text || 'close'};
                                    }
                                }
                            }
                        }
                        return {clicked: false};
                    }"""
                )
                if not result.get("clicked"):
                    break
                clicked_any = True
                logger.info(f"[RPC] dismissed Shipinhao list popup: {result.get('text')}")
                await list_page.wait_for_timeout(800)
            except Exception as e:
                logger.info(f"[RPC] Shipinhao popup dismiss skipped: {e}")
                break
        return clicked_any

    try:
        if foreground:
            await _force_foreground_page(list_page, f"{platform} list page")
        await list_page.goto(list_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)
        await dismiss_shipinhao_list_popups()
        if foreground:
            await _force_foreground_page(list_page, f"{platform} list page after goto")

        selectors = _LIST_ID_SELECTORS.get(platform, {})
        title_sel = selectors.get("title", "")
        id_sel = selectors.get("id", "")
        id_attr = selectors.get("attr", "")
        if not title_sel:
            return ""

        async def find_current_page_product_id() -> dict:
            return await list_page.evaluate(
                """([titleSel, idSel, targetTitles, microApp, attrName]) => {
                    let root = document;
                    if (microApp) {
                        const ma = document.querySelector(microApp);
                        if (ma && ma.shadowRoot) root = ma.shadowRoot;
                    }
                    const normalize = (value) => String(value || '').replace(/\\s+/g, '').trim();
                    const targets = (targetTitles || []).map(normalize).filter(Boolean);
                    const titleMatches = (value) => {
                        const text = normalize(value);
                        return targets.some((target) => text === target || text.includes(target) || (text.length >= 8 && target.includes(text)));
                    };
                    const rows = Array.from(root.querySelectorAll(titleSel));
                    for (const row of rows) {
                        const text = (row.textContent || '').trim();
                        if (!text) continue;
                        if (titleMatches(text)) {
                            const tr = row.closest('tr') || row.closest('[class*=table]') || row.closest('[class*=item]') || row.parentElement;
                            let productId = '';
                            if (idSel) {
                                let idEl = tr ? tr.querySelector(idSel) : null;
                                if (!idEl) idEl = root.querySelector(idSel);
                                if (idEl) {
                                    productId = (idEl.textContent || '').replace(/^(商品ID[:：]|ID[:：]|产品ID[:：])\\s*/i, '').trim();
                                }
                            }
                            if (!productId && idSel) {
                                const idEl = (tr ? tr.querySelector(idSel) : null) || root.querySelector(idSel);
                                const raw = idEl ? (
                                    idEl.getAttribute('href')
                                    || idEl.getAttribute('data-id')
                                    || idEl.getAttribute('data-product-id')
                                    || idEl.getAttribute('data-goods-id')
                                    || ''
                                ) : '';
                                const queryMatch = raw.match(/[?&](?:product_id|productId|goods_id|goodsId|spu_id|spuId|id)=([A-Za-z0-9_-]{5,})/i);
                                const pathMatch = raw.match(/(?:product|goods|spu|id)[^A-Za-z0-9_-]+([A-Za-z0-9_-]{5,})/i);
                                const anyToken = raw.match(/[A-Za-z0-9_-]{8,}/);
                                productId = (queryMatch && queryMatch[1]) || (pathMatch && pathMatch[1]) || (anyToken && anyToken[0]) || '';
                            }
                            if (!productId && attrName && tr) {
                                productId = tr.getAttribute(attrName) || row.getAttribute(attrName) || '';
                            }
                            if (!productId && tr) {
                                const m = (tr.textContent || '').match(/(?:商品ID|ID|产品ID)[:：\\s]*([A-Za-z0-9_-]{5,})/i);
                                if (m) productId = m[1];
                            }
                            return {found: true, productId};
                        }
                    }
                    const nextBtn = root.querySelector('.d-pagination-page:last-child, .weui-desktop-pagination__btn__next, li.next, [class*="next"]');
                    const hasNext = nextBtn && !nextBtn.classList.contains('disabled') && !nextBtn.classList.contains('--color-text-disabled');
                    return {found: false, hasNext: !!hasNext};
                }""",
                [title_sel, id_sel, title_candidates, micro_app, id_attr],
            )

        async def click_tab(tab_text: str) -> bool:
            if platform == "xhs" and tab_text == "审核中":
                try:
                    review_tab = list_page.locator(f"xpath={XHS_REVIEW_TAB_XPATH}").first
                    await review_tab.wait_for(state="visible", timeout=5000)
                    await review_tab.scroll_into_view_if_needed(timeout=5000)
                    await review_tab.click(timeout=8000)
                    try:
                        await list_page.wait_for_url("**/app-item/list/auditing", timeout=5000)
                    except Exception:
                        pass
                    return True
                except Exception as e:
                    logger.info(f"[RPC] XHS review xpath click skipped: {e}")
                    try:
                        await list_page.goto(XHS_REVIEW_LIST_URL, wait_until="domcontentloaded", timeout=30000)
                        return True
                    except Exception as goto_error:
                        logger.info(f"[RPC] XHS review url fallback skipped: {goto_error}")

            return await list_page.evaluate(
                """(text) => {
                    const normalize = (value) => String(value || '').replace(/\\s+/g, '').trim();
                    const cleanTab = (value) => normalize(value).replace(/[（(]\\d+[）)]\\s*$/, '');
                    const target = cleanTab(text);
                    const visible = (el) => {
                        const style = window.getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && rect.width > 0
                            && rect.height > 0;
                    };
                    const nodes = Array.from(document.querySelectorAll('button, a, div, span, [role=tab]'));
                    const candidates = nodes
                        .filter((el) => visible(el))
                        .map((el) => ({el, text: cleanTab(el.textContent || '')}))
                        .filter((item) => item.text === target || item.text.startsWith(target));
                    const exact = candidates.find((item) => item.text === target);
                    const node = (exact || candidates[0] || {}).el;
                    if (node) {
                        node.scrollIntoView({block: 'center', inline: 'center'});
                        node.click();
                        return true;
                    }
                    return false;
                }""",
                tab_text,
            )

        async def read_xhs_first_row_id() -> str:
            try:
                id_span = list_page.locator(f"xpath={XHS_REVIEW_FIRST_ID_XPATH}").first
                await id_span.wait_for(state="visible", timeout=3000)
                text = (await id_span.text_content(timeout=3000) or "").strip()
                product_id = _clean_xhs_platform_id(text)
                if product_id:
                    logger.info(f"[RPC] matched xhs xpath first-row product_id={product_id}")
                    return product_id
            except Exception as e:
                logger.info(f"[RPC] XHS xpath first-row id skipped: {e}")

            try:
                text = await list_page.evaluate(
                    """() => {
                        const row = document.querySelector('#ark-app-itemark-mount-container table tbody tr')
                            || document.querySelector('table tbody tr')
                            || document.querySelector('tbody tr');
                        if (!row) return '';
                        const idEl = row.querySelector('.ids-wrapper span') || row.querySelector('[class*=ids] span');
                        if (idEl) return (idEl.textContent || '').trim();
                        const m = (row.innerText || row.textContent || '').match(/(?:商品ID|ID|产品ID)[:：\\s]*([A-Za-z0-9_-]{5,})/i);
                        return m ? m[1] : '';
                    }"""
                )
                product_id = _clean_xhs_platform_id(text or "")
                if product_id:
                    logger.info(f"[RPC] matched xhs first-row product_id={product_id}")
                    return product_id
            except Exception as e:
                logger.info(f"[RPC] XHS first-row id fallback skipped: {e}")
            return ""

        async def read_qianniu_current_page_id(tab_text: str) -> str:
            try:
                product_id = await list_page.evaluate(
                    """(targetTitles) => {
                        const normalize = (s) => String(s || '').replace(/\\s+/g, '').trim();
                        const targets = (targetTitles || []).map(normalize).filter(Boolean);
                        const titleMatches = (value) => {
                            const text = normalize(value);
                            return targets.some((target) => text.includes(target) || (text.length >= 8 && target.includes(text)));
                        };
                        const idFrom = (el) => {
                            if (!el) return '';
                            const attrs = [
                                'data-id', 'data-item-id', 'data-itemid',
                                'data-auction-id', 'data-auctionid',
                                'item-id', 'itemid', 'auction-id', 'auctionid',
                            ];
                            for (const attr of attrs) {
                                const val = el.getAttribute?.(attr) || '';
                                if (/^\\d{6,}$/.test(val.trim())) return val.trim();
                            }
                            const href = el.getAttribute?.('href') || '';
                            const hrefMatch = href.match(/[?&](?:id|item_id|itemId|auction_id|auctionId)=(\\d{6,})/i)
                                || href.match(/(?:item|auction)[/=](\\d{6,})/i)
                                || href.match(/\\b(\\d{10,})\\b/);
                            if (hrefMatch) return hrefMatch[1];
                            return '';
                        };

                        const rows = Array.from(document.querySelectorAll(
                            'tr, [class*=table-row], [class*=item], [class*=Item], [class*=goods], [class*=Goods]'
                        ));
                        const titleCandidates = Array.from(document.querySelectorAll(
                            'a.title-link, a[href*="id="], a[href*="item"], [class*=title], [class*=Title]'
                        ));
                        const seenRows = new Set(rows);
                        for (const el of titleCandidates) {
                            const row = el.closest('tr') || el.closest('[class*=table-row]')
                                || el.closest('[class*=item]') || el.closest('[class*=Item]')
                                || el.closest('[class*=goods]') || el.closest('[class*=Goods]')
                                || el.parentElement;
                            if (row && !seenRows.has(row)) {
                                rows.push(row);
                                seenRows.add(row);
                            }
                        }

                        for (const row of rows) {
                            const rowText = normalize(row.innerText || row.textContent || '');
                            if (!rowText || !titleMatches(rowText)) continue;

                            const links = Array.from(row.querySelectorAll('a[href], a.title-link'));
                            for (const link of links) {
                                const id = idFrom(link);
                                if (id) return id;
                            }
                            const id = idFrom(row);
                            if (id) return id;

                            const labelled = (row.innerText || row.textContent || '').match(/(?:商品ID|宝贝ID|ID)[:：\\s]*(\\d{6,})/i);
                            if (labelled) return labelled[1];
                        }
                        return '';
                    }""",
                    title_candidates,
                )
                product_id = (product_id or "").strip()
                if product_id:
                    logger.info(f"[RPC] matched qianniu product_id={product_id} tab={tab_text}")
                return product_id
            except Exception as e:
                logger.info(f"[RPC] Qianniu id scan skipped tab={tab_text}: {e}")
                return ""

        async def read_pinduoduo_current_page_id(tab_text: str) -> str:
            try:
                product_id = await list_page.evaluate(
                    """(targetTitles) => {
                        const normalize = (s) => String(s || '').replace(/\\s+/g, '').trim();
                        const targets = (targetTitles || []).map(normalize).filter(Boolean);
                        const titleMatches = (value) => {
                            const text = normalize(value);
                            return targets.some((target) => text.includes(target) || (text.length >= 8 && target.includes(text)));
                        };
                        const idFrom = (el) => {
                            if (!el) return '';
                            const attrs = [
                                'data-goods-id', 'data-product-id', 'data-spu-id',
                                'data-id', 'goods-id', 'product-id', 'spu-id',
                            ];
                            for (const attr of attrs) {
                                const val = String(el.getAttribute?.(attr) || '').trim();
                                if (/^[A-Za-z0-9_-]{5,}$/.test(val)) return val;
                            }
                            const href = String(el.getAttribute?.('href') || '');
                            const match = href.match(/[?&](?:goods_id|goodsId|product_id|productId|spu_id|spuId|id)=([A-Za-z0-9_-]{5,})/i)
                                || href.match(/(?:goods|product|spu)[/=]([A-Za-z0-9_-]{5,})/i)
                                || href.match(/\\b([A-Za-z0-9_-]{8,})\\b/);
                            return match && match[1] ? match[1] : '';
                        };

                        const rows = Array.from(document.querySelectorAll(
                            'tr, [role="row"], [class*=table-row], [class*=TableRow], [class*=goods], [class*=Goods], [class*=product], [class*=Product], [data-goods-id], [data-product-id]'
                        ));
                        const titleCandidates = Array.from(document.querySelectorAll(
                            '.goods-name, [class*=goodsName], [class*=GoodsName], [class*=goods-name], [class*=title], [class*=Title], a[href]'
                        ));
                        const seenRows = new Set(rows);
                        for (const el of titleCandidates) {
                            if (!titleMatches(el.innerText || el.textContent || '')) continue;
                            const row = el.closest('tr') || el.closest('[role="row"]')
                                || el.closest('[class*=table-row]') || el.closest('[class*=TableRow]')
                                || el.closest('[class*=goods]') || el.closest('[class*=Goods]')
                                || el.closest('[class*=product]') || el.closest('[class*=Product]')
                                || el.closest('[data-goods-id]') || el.closest('[data-product-id]')
                                || el.parentElement;
                            if (row && !seenRows.has(row)) {
                                rows.unshift(row);
                                seenRows.add(row);
                            }
                        }

                        for (const row of rows) {
                            const rowText = normalize(row.innerText || row.textContent || '');
                            if (!rowText || !titleMatches(rowText)) continue;

                            for (const el of [row, ...Array.from(row.querySelectorAll('a[href], [data-id], [data-product-id], [data-goods-id], [data-spu-id]'))]) {
                                const id = idFrom(el);
                                if (id) return id;
                            }
                            const labelled = (row.innerText || row.textContent || '').match(/(?:商品ID|商品编号|产品ID|goods\\s*id|product\\s*id|spu\\s*id|ID)[:：\\s#-]*([A-Za-z0-9_-]{5,})/i);
                            if (labelled) return labelled[1];
                        }
                        return '';
                    }""",
                    title_candidates,
                )
                product_id = (product_id or "").strip()
                if product_id:
                    logger.info(f"[RPC] matched pinduoduo product_id={product_id} tab={tab_text}")
                return product_id
            except Exception as e:
                logger.info(f"[RPC] Pinduoduo id scan skipped tab={tab_text}: {e}")
                return ""

        async def click_shipinhao_review_tab(tab_text: str) -> bool:
            try:
                return await list_page.evaluate(
                    """(text) => {
                        const roots = [document];
                        for (const app of document.querySelectorAll('micro-app')) {
                            if (app.shadowRoot) roots.push(app.shadowRoot);
                        }
                        const normalize = (value) => String(value || '').replace(/\\s+/g, '').trim();
                        const target = normalize(text);
                        const visible = (el) => {
                            const style = window.getComputedStyle(el);
                            const rect = el.getBoundingClientRect();
                            return style.display !== 'none'
                                && style.visibility !== 'hidden'
                                && rect.width > 0
                                && rect.height > 0;
                        };
                        for (const root of roots) {
                            const nodes = Array.from(root.querySelectorAll('button, a, div, span, [role=tab], li'));
                            const candidates = nodes
                                .filter((el) => visible(el))
                                .map((el) => ({el, text: normalize(el.innerText || el.textContent || '')}))
                                .filter((item) => item.text === target || item.text.startsWith(target));
                            const exact = candidates.find((item) => item.text === target);
                            const node = (exact || candidates[0] || {}).el;
                            if (node) {
                                node.scrollIntoView({block: 'center', inline: 'center'});
                                node.click();
                                return true;
                            }
                        }
                        return false;
                    }""",
                    tab_text,
                )
            except Exception as e:
                logger.info(f"[RPC] Shipinhao tab click skipped tab={tab_text}: {e}")
                return False

        async def read_shipinhao_auditing_page_id(tab_text: str) -> str:
            try:
                product_id = await list_page.evaluate(
                    """(targetTitles) => {
                        const roots = [document];
                        for (const app of document.querySelectorAll('micro-app')) {
                            if (app.shadowRoot) roots.push(app.shadowRoot);
                        }
                        const normalize = (s) => String(s || '').replace(/\\s+/g, '').trim();
                        const targets = (targetTitles || []).map(normalize).filter(Boolean);
                        const titleMatches = (value) => {
                            const text = normalize(value);
                            return targets.some((target) => text.includes(target)
                                || target.includes(text)
                                || (text.length >= 8 && target.includes(text)));
                        };
                        const idFrom = (el) => {
                            if (!el) return '';
                            const attrs = [
                                'data-spu-id', 'data-product-id', 'data-goods-id',
                                'data-id', 'spu-id', 'product-id', 'goods-id',
                                'data-sku-id', 'data-item-id'
                            ];
                            for (const attr of attrs) {
                                const val = String(el.getAttribute?.(attr) || '').trim();
                                if (/^[A-Za-z0-9_-]{5,}$/.test(val) && val.toLowerCase() !== 'javascript') return val;
                            }
                            const href = String(el.getAttribute?.('href') || '');
                            const match = href.match(/[?&](?:spu_id|spuId|product_id|productId|goods_id|goodsId|id)=([A-Za-z0-9_-]{5,})/i)
                                || href.match(/(?:spu|product|goods)[/=]([A-Za-z0-9_-]{5,})/i)
                                || (href.toLowerCase().startsWith('javascript') ? null : href.match(/\\b([A-Za-z0-9_-]{8,})\\b/));
                            return match && match[1] ? match[1] : '';
                        };
                        for (const root of roots) {
                            const rows = Array.from(root.querySelectorAll([
                                'tr',
                                '[role="row"]',
                                '[class*=table-row]',
                                '[class*=goods]',
                                '[class*=Goods]',
                                '[class*=product]',
                                '[class*=Product]',
                                '[data-spu-id]',
                                '[data-product-id]',
                                '[data-goods-id]'
                            ].join(',')));
                            const titleEls = Array.from(root.querySelectorAll([
                                '.goods_title_1',
                                '[class*=goods_title]',
                                '[class*=goods-title]',
                                '[class*=title]',
                                '[class*=Title]',
                                'a[href]'
                            ].join(',')));
                            const seenRows = new Set(rows);
                            for (const el of titleEls) {
                                if (!titleMatches(el.innerText || el.textContent || '')) continue;
                                const row = el.closest('tr') || el.closest('[role="row"]')
                                    || el.closest('[class*=table-row]')
                                    || el.closest('[class*=goods]') || el.closest('[class*=Goods]')
                                    || el.closest('[class*=product]') || el.closest('[class*=Product]')
                                    || el.closest('[data-spu-id]') || el.closest('[data-product-id]') || el.closest('[data-goods-id]')
                                    || el.parentElement;
                                if (row && !seenRows.has(row)) {
                                    rows.unshift(row);
                                    seenRows.add(row);
                                }
                            }

                            for (const row of rows) {
                                const rowText = normalize(row.innerText || row.textContent || '');
                                if (!rowText || !titleMatches(rowText)) continue;
                                for (const el of [row, ...Array.from(row.querySelectorAll('a[href], [data-id], [data-spu-id], [data-product-id], [data-goods-id]'))]) {
                                    const id = idFrom(el);
                                    if (id) return id;
                                }
                                const labelled = (row.innerText || row.textContent || '').match(/(?:商品ID|商品编号|产品ID|spu\\s*id|goods\\s*id|product\\s*id|ID)[:：\\s#-]*([A-Za-z0-9_-]{5,})/i);
                                if (labelled) return labelled[1];
                            }
                        }
                        return '';
                    }""",
                    title_candidates,
                )
                product_id = (product_id or "").strip()
                if product_id:
                    logger.info(f"[RPC] matched shipinhao auditing product_id={product_id} tab={tab_text}")
                return product_id
            except Exception as e:
                logger.info(f"[RPC] Shipinhao auditing id scan skipped tab={tab_text}: {e}")
                return ""

        async def read_shipinhao_latest_today_id(tab_text: str) -> str:
            if tab_text not in {"审核中", "审核待处理", "销售中", "售卖中", "全部", "审核"}:
                return ""
            try:
                matched = await list_page.evaluate(
                    """([todayText]) => {
                        const roots = [document];
                        for (const app of document.querySelectorAll('micro-app')) {
                            if (app.shadowRoot) roots.push(app.shadowRoot);
                        }
                        const normalize = (s) => String(s || '').replace(/\\s+/g, ' ').trim();
                        const visible = (el) => {
                            const style = window.getComputedStyle(el);
                            const rect = el.getBoundingClientRect();
                            return style.display !== 'none'
                                && style.visibility !== 'hidden'
                                && rect.width > 0
                                && rect.height > 0;
                        };
                        const labelledId = (text) => {
                            const m = String(text || '').match(/(?:商品ID|商品编号|产品ID|ID)[:：\\s]*([A-Za-z0-9_-]{5,})/i);
                            return m && m[1] && m[1].toLowerCase() !== 'javascript' ? m[1] : '';
                        };
                        for (const root of roots) {
                            const rows = Array.from(root.querySelectorAll([
                                'tr',
                                '[role="row"]',
                                '[class*=table-row]',
                                '[class*=goods]',
                                '[class*=Goods]',
                                '[class*=product]',
                                '[class*=Product]',
                                '[data-spu-id]',
                                '[data-product-id]',
                                '[data-goods-id]'
                            ].join(',')));
                            for (const row of rows) {
                                if (!visible(row)) continue;
                                const text = normalize(row.innerText || row.textContent || '');
                                if (!text || !text.includes(todayText)) continue;
                                const id = labelledId(text);
                                if (!id) continue;
                                const beforeId = text.split(/ID[:：]/)[0] || '';
                                if (beforeId.length < 6) continue;
                                return {id, text: text.slice(0, 240)};
                            }
                        }
                        return {id: '', text: ''};
                    }""",
                    [today_text],
                )
                product_id = str((matched or {}).get("id") or "").strip()
                if product_id:
                    logger.info(
                        f"[RPC] fallback matched latest Shipinhao today product_id={product_id} "
                        f"tab={tab_text} row={str((matched or {}).get('text') or '')[:120]}"
                    )
                return product_id
            except Exception as e:
                logger.info(f"[RPC] Shipinhao latest-today id scan skipped tab={tab_text}: {e}")
                return ""

        if platform in {"shipinhao", "weixin"}:
            for tab_text in ["审核中", "审核待处理", "销售中", "售卖中", "审核", "全部"]:
                clicked = await click_shipinhao_review_tab(tab_text)
                if clicked:
                    logger.info(f"[RPC] Shipinhao list tab clicked: {tab_text}")
                    await asyncio.sleep(2)
                    await dismiss_shipinhao_list_popups()

                for _ in range(8):
                    await list_page.wait_for_timeout(1500)
                    product_id = await read_shipinhao_auditing_page_id(tab_text)
                    product_id = _clean_shipinhao_product_id(product_id)
                    if product_id:
                        return product_id

                    result = await find_current_page_product_id()
                    if isinstance(result, dict) and result.get("found"):
                        product_id = _clean_shipinhao_product_id(result.get("productId") or "")
                        if product_id:
                            logger.info(f"[RPC] matched shipinhao product_id={product_id} tab={tab_text}")
                            return product_id
                    product_id = await read_shipinhao_latest_today_id(tab_text)
                    product_id = _clean_shipinhao_product_id(product_id)
                    if product_id:
                        return product_id
                logger.info(f"[RPC] Shipinhao product not matched on tab: {tab_text}")
            return ""

        if platform == "xhs":
            for tab_text in ["审核中", "审核", "全部", "售卖中"]:
                clicked = await click_tab(tab_text)
                if clicked:
                    logger.info(f"[RPC] XHS list tab clicked: {tab_text}")
                    await asyncio.sleep(2)

                for _ in range(8):
                    await list_page.wait_for_timeout(1500)
                    product_id = await read_xhs_first_row_id()
                    if product_id:
                        return product_id
                    result = await find_current_page_product_id()
                    if isinstance(result, dict) and result.get("found"):
                        product_id = _clean_xhs_platform_id(result.get("productId") or "")
                        logger.info(f"[RPC] matched xhs product_id={product_id} tab={tab_text}")
                        if product_id:
                            return product_id
                logger.info(f"[RPC] XHS product not matched on tab: {tab_text}")
            return ""

        if platform == "qianniu":
            for tab_text in ["审核中", "审核", "出售中", "售卖中", "全部", "仓库中"]:
                clicked = await click_tab(tab_text)
                if clicked:
                    logger.info(f"[RPC] Qianniu list tab clicked: {tab_text}")
                    await asyncio.sleep(2)

                for _ in range(8):
                    await list_page.wait_for_timeout(1500)
                    product_id = await read_qianniu_current_page_id(tab_text)
                    if product_id:
                        return product_id

                    result = await find_current_page_product_id()
                    if isinstance(result, dict) and result.get("found"):
                        product_id = (result.get("productId") or "").strip()
                        if product_id and re.fullmatch(r"\\d{6,}", product_id):
                            logger.info(f"[RPC] matched qianniu product_id={product_id} tab={tab_text}")
                            return product_id
                logger.info(f"[RPC] Qianniu product not matched on tab: {tab_text}")
            return ""

        if platform == "pinduoduo":
            for tab_text in ["", "审核中", "待审核", "发布中", "全部", "在售中", "已售中", "已售罄", "已驳回", "已下架"]:
                if tab_text:
                    clicked = await click_tab(tab_text)
                    if clicked:
                        logger.info(f"[RPC] Pinduoduo list tab clicked: {tab_text}")
                        await asyncio.sleep(2)

                for _ in range(10):
                    await list_page.wait_for_timeout(1500)
                    product_id = await read_pinduoduo_current_page_id(tab_text or "default")
                    if product_id:
                        return product_id

                    result = await find_current_page_product_id()
                    if isinstance(result, dict) and result.get("found"):
                        product_id = (result.get("productId") or "").strip()
                        if product_id:
                            logger.info(f"[RPC] matched pinduoduo product_id={product_id} tab={tab_text or 'default'}")
                            return product_id
                    if not isinstance(result, dict) or not result.get("hasNext"):
                        break
                    await list_page.evaluate(
                        """() => {
                            const btns = [
                                document.querySelector('.d-pagination-page:last-child:not(.--color-text-disabled)'),
                                document.querySelector('li.next:not(.disabled)'),
                                document.querySelector('[class*="next"]:not([disabled])'),
                                ...Array.from(document.querySelectorAll('button, a, div, span'))
                                    .filter((el) => /下一页|next/i.test(el.textContent || el.getAttribute('aria-label') || '')),
                            ];
                            for (const b of btns) {
                                if (!b) continue;
                                const style = window.getComputedStyle(b);
                                const rect = b.getBoundingClientRect();
                                const disabled = b.disabled
                                    || b.getAttribute('aria-disabled') === 'true'
                                    || /disabled|--color-text-disabled/.test(String(b.className || ''));
                                if (!disabled && style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0) {
                                    b.scrollIntoView({block: 'center', inline: 'center'});
                                    b.click();
                                    return true;
                                }
                            }
                            return false;
                        }"""
                    )
                    await asyncio.sleep(2)
                logger.info(f"[RPC] Pinduoduo product not matched on tab: {tab_text or 'default'}")
            return ""

        for _ in range(10):
            await list_page.wait_for_timeout(2000)
            result = await find_current_page_product_id()
            if isinstance(result, dict) and result.get("found"):
                return (result.get("productId") or "").strip()
            if not isinstance(result, dict) or not result.get("hasNext"):
                break
            await list_page.evaluate(
                """(microApp) => {
                    let root = document;
                    if (microApp) {
                        const ma = document.querySelector(microApp);
                        if (ma && ma.shadowRoot) root = ma.shadowRoot;
                    }
                    const btns = [
                        root.querySelector('.weui-desktop-pagination__btn__next:not(.weui-desktop-pagination__btn__disabled)'),
                        root.querySelector('.d-pagination-page:last-child:not(.--color-text-disabled)'),
                        root.querySelector('li.next:not(.disabled)'),
                    ];
                    for (const b of btns) { if (b) { b.click(); return true; } }
                    return false;
                }""",
                micro_app,
            )
            await asyncio.sleep(2)

        return ""
    except Exception as e:
        logger.warning(f"[RPC] _extract_platform_product_id 异常: {e}")
        return ""
    finally:
        await list_page.close()


# 各平台商品列表页的元素选择器 {title, id}
_LIST_ID_SELECTORS = {
    "xhs": {
        "title": ".product-title",
        "id": ".ids-wrapper span",
        "attr": "",
    },
    "doudian": {
        "title": "[class*='productName']",
        "id": "a[href*='product']",
        "attr": "data-id",
    },
    "qianniu": {
        "title": "a.title-link",
        "id": "a.title-link",
        "attr": "data-id",
    },
    "pinduoduo": {
        "title": ".goods-name",
        "id": "",
        "attr": "data-goods-id",
    },
    "shipinhao": {
        "title": ".goods_title_1",
        "id": "",
        "attr": "data-spu-id",
    },
    "weixin": {
        "title": ".goods_title_1",
        "id": "",
        "attr": "data-spu-id",
    },
}
