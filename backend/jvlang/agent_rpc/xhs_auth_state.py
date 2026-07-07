"""XHS merchant storage-state checks shared by Agent RPC handlers."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

XHS_STATE_UNUSABLE_ERROR = "小红书登录态不可用，请在账号管理重新登录并确认进入商品管理页面"

_XHS_AUTH_COOKIE_HINTS = (
    "access",
    "auth",
    "login",
    "merchant",
    "seller",
    "session",
    "sid",
    "shop",
    "token",
    "user",
)
_XHS_AUTH_STORAGE_HINTS = (
    "access",
    "auth",
    "login",
    "merchant",
    "seller",
    "session",
    "shop",
    "token",
    "user",
)
_XHS_NON_AUTH_COOKIE_NAMES = {
    "acw_tc",
}
_XHS_LOGIN_TEXTS = (
    "扫码登录",
    "手机验证码登录",
    "账号登录",
    "登录小红书",
    "请输入手机号",
    "请输入验证码",
)
_XHS_LOGIN_SELECTORS = (
    "input[placeholder*='手机号']",
    "input[placeholder*='验证码']",
    "input[type='password']",
)


def _safe_name(value: str | None) -> str:
    if not value:
        return "default"
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", value).strip("_") or "default"


def xhs_profile_dir(account_name: str | None) -> str:
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return str(Path(local) / "Jvlang" / "login-profiles" / f"xhs_{_safe_name(account_name)}")


def _cookie_is_current(cookie: dict, *, now: float) -> bool:
    value = str(cookie.get("value") or "")
    if not value:
        return False
    expires = cookie.get("expires", -1)
    try:
        expires_value = float(expires)
    except (TypeError, ValueError):
        expires_value = -1
    return expires_value == -1 or expires_value > now


def has_xhs_auth_state(state_file: str, *, now: float | None = None) -> bool:
    """Return True when a Playwright storage_state file can plausibly restore XHS login.

    A file with only anti-bot cookies such as ``acw_tc`` is not enough: opening a
    new browser context from that state still lands on the XHS login page.
    """
    if not state_file or not os.path.exists(state_file):
        return False
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return False

    now = time.time() if now is None else now
    durable_xhs_cookie_names: set[str] = set()
    for cookie in data.get("cookies", []) or []:
        domain = str(cookie.get("domain") or "").lower()
        if "xiaohongshu.com" not in domain:
            continue
        if not _cookie_is_current(cookie, now=now):
            continue
        name = str(cookie.get("name") or "").strip().lower()
        if not name:
            continue
        if name not in _XHS_NON_AUTH_COOKIE_NAMES:
            durable_xhs_cookie_names.add(name)
        if name in _XHS_NON_AUTH_COOKIE_NAMES:
            continue
        if any(hint in name for hint in _XHS_AUTH_COOKIE_HINTS):
            return True

    for origin in data.get("origins", []) or []:
        origin_url = str(origin.get("origin") or "").lower()
        if "xiaohongshu.com" not in origin_url:
            continue
        for item in origin.get("localStorage", []) or []:
            name = str(item.get("name") or "").strip().lower()
            value = str(item.get("value") or "").strip()
            if not name or not value:
                continue
            lower_value = value.lower()
            if any(hint in name for hint in _XHS_AUTH_STORAGE_HINTS):
                return True
            if len(value) >= 40 and any(hint in lower_value for hint in _XHS_AUTH_STORAGE_HINTS):
                return True
            if len(value) >= 120 and (value.startswith("{") or value.startswith("[")):
                return True

    return len(durable_xhs_cookie_names) >= 2


def is_xhs_login_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url or ""))
    except Exception:
        return False
    host = (parsed.netloc or "").lower()
    path = (parsed.path or "").lower()
    if "passport.xiaohongshu.com" in host:
        return True
    return "login" in path or "signin" in path or "passport" in path


async def is_xhs_login_page(page) -> bool:
    if is_xhs_login_url(getattr(page, "url", "")):
        return True
    for selector in _XHS_LOGIN_SELECTORS:
        try:
            if await page.locator(selector).first.is_visible(timeout=800):
                return True
        except Exception:
            continue
    for text in _XHS_LOGIN_TEXTS:
        try:
            if await page.locator(f"text={text}").first.is_visible(timeout=800):
                return True
        except Exception:
            continue
    return False


async def xhs_page_diagnostic(page, fallback: str) -> str:
    url = str(getattr(page, "url", "") or "")
    try:
        title = (await page.title() or "").strip()
    except Exception:
        title = ""
    if await is_xhs_login_page(page):
        suffix = f": {url[:180]}" if url else ""
        return f"{XHS_STATE_UNUSABLE_ERROR}，当前页面仍是登录页{suffix}"
    parts = [fallback]
    if title:
        parts.append(f"页面标题: {title[:80]}")
    if url:
        parts.append(f"页面地址: {url[:180]}")
    return "，".join(parts)
