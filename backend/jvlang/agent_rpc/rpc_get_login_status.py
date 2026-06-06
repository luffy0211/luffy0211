"""Agent RPC: get login status by state file and optional browser verification."""
import asyncio
import glob
import json
import logging
import os
import time
from urllib.parse import urlparse

logger = logging.getLogger("agent.rpc_get_login_status")

try:
    from .xhs_auth_state import has_xhs_auth_state, is_xhs_login_page, xhs_profile_dir
except ImportError:
    from agent_rpc.xhs_auth_state import has_xhs_auth_state, is_xhs_login_page, xhs_profile_dir

E3E3_AUTH_COOKIE_NAMES = {
    "3e3ecn_v2",
    "user_hash",
    "user_is_user_login",
    "user_login_new",
    "user_sid",
    "user_user_id",
}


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


def _xhs_account_name_from_state_file(state_file: str) -> str | None:
    basename = os.path.basename(str(state_file or ""))
    prefix = "xhs_"
    suffix = "_state.json"
    if basename.startswith(prefix) and basename.endswith(suffix):
        return basename[len(prefix):-len(suffix)] or None
    return None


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


async def _browser_verify(platform_code: str, url: str, state_file: str) -> bool:
    """Open the platform page with saved storage and detect login redirects."""
    import config
    from playwright.async_api import async_playwright

    if not os.path.exists(state_file):
        return False
    if platform_code == "3e3e":
        return _has_3e3e_auth_cookies(state_file)
    if platform_code == "xhs" and not has_xhs_auth_state(state_file):
        return os.path.isdir(xhs_profile_dir(_xhs_account_name_from_state_file(state_file)))

    browser = None
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                channel=config.BROWSER_CHANNEL,
            )
            context = await browser.new_context(storage_state=state_file)
            page = await context.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=15000)
            await asyncio.sleep(2)

            current_url = page.url.lower()
            if platform_code == "3e3e":
                is_login_page = (
                    _is_3e3e_login_url(current_url)
                    or await _page_has_visible_3e3e_login_form(page)
                )
                await browser.close()
                return not is_login_page
            if platform_code == "xhs":
                is_login_page = await is_xhs_login_page(page)
                await browser.close()
                return not is_login_page

            login_keywords = ["login", "passport", "signin", "auth", "qr", "scan"]
            is_login_page = any(kw in current_url for kw in login_keywords)
            login_selectors = [
                "text=登录",
                "text=扫码登录",
                "text=请输入手机号",
                "text=手机验证码登录",
            ]
            if not is_login_page:
                for selector in login_selectors:
                    try:
                        if await page.query_selector(selector):
                            is_login_page = True
                            break
                    except Exception:
                        pass
            await browser.close()
            return not is_login_page
    except Exception as e:
        logger.warning(f"browser verify failed: platform={platform_code}, error={e}")
        if browser is not None:
            try:
                await browser.close()
            except Exception:
                pass
        return False


_VERIFY_URLS = {
    "doudian": "https://fxg.jinritemai.com/ffa/mshop/homepage/index",
    "xhs": "https://ark.xiaohongshu.com/app-item/list/shelf",
    "xhs_note": "https://creator.xiaohongshu.com/publish/publish",
    "qianniu": "https://myseller.taobao.com/home.htm/SellManage/on_sale",
    "pinduoduo": "https://mms.pinduoduo.com/goods/goods_list",
    "shipinhao": "https://store.weixin.qq.com/shop/goods/list",
    "taobao": "https://myseller.taobao.com/home.htm",
    "weixin": "https://store.weixin.qq.com/shop/goods/entry",
    "3e3e": "https://www.3e3e.cn/user/login",
}


def _account_state_files(state_dir: str, code: str) -> list[str]:
    """Return account state files for exactly one platform code."""
    files = glob.glob(os.path.join(state_dir, f"{code}_*_state.json"))
    if code == "xhs":
        files = [
            path for path in files
            if not os.path.basename(path).startswith("xhs_note")
        ]
    return files


async def rpc_get_login_status(params: dict) -> dict:
    """Check platform login status.

    params:
      verify: bool = False
      platforms: list[str]
      account_names: dict[str, list[str]]
    """
    from config import (
        DOUDIAN_STATE_FILE,
        E3E3_STATE_FILE,
        PINDUODUO_STATE_FILE,
        QIANNIU_STATE_FILE,
        SHIPINHAO_STATE_FILE,
        STATE_DIR,
        TAOBAO_STATE_FILE,
        WEIXIN_STATE_FILE,
        XHS_NOTE_STATE_FILE,
        XHS_STATE_FILE,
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

    target_platforms = params.get("platforms", list(state_map.keys()))
    do_verify = params.get("verify", False)
    verify_platforms = params.get("verify_platforms", True)
    verify_accounts = params.get("verify_accounts", True)
    verify_account_platforms = params.get("verify_account_platforms")
    if isinstance(verify_account_platforms, (list, tuple, set)):
        verify_account_platforms = {str(code) for code in verify_account_platforms}
    else:
        verify_account_platforms = None

    result = {}
    discovered: dict[str, list[str]] = {}

    for code in target_platforms:
        path = state_map.get(code, "")
        file_exists = os.path.exists(path) if path else False
        if code == "xhs" and file_exists:
            file_exists = has_xhs_auth_state(path) or os.path.isdir(xhs_profile_dir(_xhs_account_name_from_state_file(path)))

        prefix = f"{code}_"
        suffix = "_state.json"
        for f in _account_state_files(STATE_DIR, code):
            if code == "xhs" and not (
                has_xhs_auth_state(f) or os.path.isdir(xhs_profile_dir(_xhs_account_name_from_state_file(f)))
            ):
                continue
            basename = os.path.basename(f)
            if basename.startswith(prefix) and basename.endswith(suffix):
                name = basename[len(prefix):-len(suffix)]
                if name:
                    discovered.setdefault(code, []).append(name)
                    file_exists = True

        if do_verify and verify_platforms and file_exists:
            url = _VERIFY_URLS.get(code)
            if url:
                verified = await _browser_verify(code, url, path)
                result[code] = verified
                logger.info(f"[verify] {code}: file={file_exists} browser={verified}")
            else:
                result[code] = file_exists
        else:
            result[code] = file_exists

    account_names = params.get("account_names", {})
    if isinstance(account_names, dict):
        for platform_code, names in account_names.items():
            seen_names: set[str] = set()
            for name in names:
                if name in seen_names:
                    continue
                seen_names.add(name)
                path = get_state_file(platform_code, name)
                file_exists = os.path.exists(path)
                if platform_code == "xhs" and file_exists:
                    file_exists = has_xhs_auth_state(path) or os.path.isdir(xhs_profile_dir(name))
                should_verify_account = bool(do_verify and verify_accounts)
                if verify_account_platforms is not None:
                    should_verify_account = should_verify_account and platform_code in verify_account_platforms
                if should_verify_account and file_exists and _VERIFY_URLS.get(platform_code):
                    result[f"{platform_code}_{name}"] = await _browser_verify(
                        platform_code,
                        _VERIFY_URLS[platform_code],
                        path,
                    )
                else:
                    result[f"{platform_code}_{name}"] = file_exists

    if discovered:
        result["_discovered"] = discovered

    return result
