"""
浏览器版本 + User-Agent 管理。

支持 Chrome 和 Edge，实时获取最新版本号，构建匹配的 UA 和 userAgentData。
便携自 xhs-automation/note/publish/fingerprint-config.js，增加 Edge 支持。
"""

import json
import logging
import os
import time
from urllib.request import Request, urlopen

logger = logging.getLogger("anti_detect.fingerprint")

_CACHE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".chrome_version_cache.json")
FALLBACK_VERSION = "136.0.7103.93"
CACHE_TTL = 24 * 60 * 60


def get_latest_chrome_version() -> str:
    """获取最新 Chrome 稳定版版本号，缓存 24 小时。Edge 与 Chrome 共用版本号。"""
    try:
        if os.path.exists(_CACHE_FILE):
            with open(_CACHE_FILE) as f:
                cache = json.load(f)
            if cache.get("version") and cache.get("fetchedAt"):
                if time.time() - cache["fetchedAt"] < CACHE_TTL:
                    return cache["version"]
    except Exception:
        pass

    try:
        version = _fetch_chrome_version()
        os.makedirs(os.path.dirname(_CACHE_FILE), exist_ok=True)
        with open(_CACHE_FILE, "w") as f:
            json.dump({"version": version, "fetchedAt": time.time()}, f)
        return version
    except Exception as e:
        logger.warning(f"Chrome 版本获取失败: {e}，使用 fallback {FALLBACK_VERSION}")
        return FALLBACK_VERSION


def _fetch_chrome_version() -> str:
    url = "https://versionhistory.googleapis.com/v1/chrome/platforms/win64/channels/stable/versions?pageSize=1"
    req = Request(url)
    try:
        with urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
        version = data["versions"][0]["version"]
        import re
        if re.match(r"^\d+\.\d+\.\d+\.\d+$", version):
            return version
        raise ValueError(f"Invalid version format: {version}")
    except Exception:
        raise


def build_user_agent(version: str = None, browser: str = "chrome") -> str:
    """构建 Windows 浏览器 User-Agent。

    Args:
        version: Chrome/Edge 版本号，不传使用 fallback
        browser: "chrome" 或 "edge"
    """
    v = version or FALLBACK_VERSION
    ua = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v} Safari/537.36"
    if browser == "edge":
        ua += f" Edg/{v}"
    return ua


def _compute_not_a_brand(major_version: int) -> dict:
    """计算 'Not A Brand' hint。"""
    brand_strings = [
        "Not=A?Brand", "Not A(Brand", "Not;A=Brand", "Not_A Brand",
        "Not)A;Brand", "Not A;Brand", "Not.A/Brand", "Not/A)Brand",
    ]
    return {"brand": brand_strings[major_version % 8], "version": "8"}


def build_user_agent_data(full_version: str, browser: str = "chrome") -> dict:
    """构建 navigator.userAgentData 对象。

    Args:
        full_version: 完整版本号
        browser: "chrome" 或 "edge"
    """
    major_version = int(full_version.split(".")[0])
    not_a_brand = _compute_not_a_brand(major_version)

    browser_brand = "Google Chrome" if browser == "chrome" else "Microsoft Edge"

    brands = [
        {"brand": "Chromium", "version": str(major_version)},
        {"brand": browser_brand, "version": str(major_version)},
        not_a_brand,
    ]

    full_version_list = [
        {"brand": "Chromium", "version": full_version},
        {"brand": browser_brand, "version": full_version},
        {"brand": not_a_brand["brand"], "version": f"{not_a_brand['version']}.0.0.0"},
    ]

    return {
        "brands": brands,
        "mobile": False,
        "platform": "Windows",
        "fullVersionList": full_version_list,
        "fullVersion": full_version,
        "majorVersion": major_version,
        "highEntropy": {
            "brands": brands,
            "fullVersionList": full_version_list,
            "mobile": False,
            "model": "",
            "platform": "Windows",
            "platformVersion": "15.0.0",
            "architecture": "x86",
            "bitness": "64",
            "uaFullVersion": full_version,
            "wow64": False,
        },
    }
