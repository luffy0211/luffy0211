"""Agent RPC: rpc_get_login_status — 文件检测 + 可选浏览器验证"""
import asyncio
import logging
import os

logger = logging.getLogger("agent.rpc_get_login_status")


async def _browser_verify(platform_code: str, url: str, state_file: str) -> bool:
    """用 Playwright 打开平台页面，检测是否被重定向到登录页"""
    from playwright.async_api import async_playwright

    if not os.path.exists(state_file):
        return False

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(storage_state=state_file)
            page = await context.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=15000)
            await asyncio.sleep(2)

            current_url = page.url.lower()
            # 检测登录页关键词
            login_keywords = ["login", "passport", "signin", "auth", "qr", "scan"]
            is_login_page = any(kw in current_url for kw in login_keywords)
            await browser.close()
            return not is_login_page
    except Exception as e:
        logger.warning(f"浏览器验证 {platform_code} 失败: {e}")
        return False


# 平台首页 URL（用于检测是否跳转到登录页）
_VERIFY_URLS = {
    "doudian": "https://fxg.jinritemai.com/ffa/mshop/homepage/index",
    "xhs": "https://ark.xiaohongshu.com/app-item/list/shelf",
    "xhs_note": "https://creator.xiaohongshu.com/publish/publish",
    "qianniu": "https://myseller.taobao.com/home.htm/SellManage/on_sale",
    "pinduoduo": "https://mms.pinduoduo.com/goods/goods_list",
    "shipinhao": "https://store.weixin.qq.com/shop/goods/list",
    "taobao": "https://myseller.taobao.com/home.htm",
    "weixin": "https://store.weixin.qq.com/shop/goods/entry",
    "3e3e": "https://www.3e3e.cn/newstyle/page1.html",
}


async def rpc_get_login_status(params: dict) -> dict:
    """检查各平台登录状态。

    params:
      verify: bool = False  — 是否用浏览器验证（默认仅检查文件）
      platforms: list[str]  — 指定平台，默认全检查
      account_names: dict   — 多账号查询
    """
    from config import (
        TAOBAO_STATE_FILE, WEIXIN_STATE_FILE, SHIPINHAO_STATE_FILE,
        XHS_STATE_FILE, XHS_NOTE_STATE_FILE, DOUDIAN_STATE_FILE,
        QIANNIU_STATE_FILE, E3E3_STATE_FILE, PINDUODUO_STATE_FILE,
        STATE_DIR, get_state_file,
    )

    state_map = {
        "taobao": TAOBAO_STATE_FILE, "weixin": WEIXIN_STATE_FILE,
        "shipinhao": SHIPINHAO_STATE_FILE, "xhs": XHS_STATE_FILE,
        "xhs_note": XHS_NOTE_STATE_FILE, "doudian": DOUDIAN_STATE_FILE,
        "qianniu": QIANNIU_STATE_FILE, "3e3e": E3E3_STATE_FILE,
        "pinduoduo": PINDUODUO_STATE_FILE,
    }

    target_platforms = params.get("platforms", list(state_map.keys()))
    do_verify = params.get("verify", False)

    result = {}
    discovered: dict[str, list[str]] = {}
    import glob as _glob
    import re as _re

    for code in target_platforms:
        path = state_map.get(code, "")
        file_exists = os.path.exists(path) if path else False

        # 扫描账号级 state 文件: {platform}_{name}_state.json
        pattern = os.path.join(STATE_DIR, f"{code}_*_state.json")
        for f in _glob.glob(pattern):
            basename = os.path.basename(f)
            # 去掉平台前缀和后缀: 3e3e_czy_state.json → czy
            prefix = f"{code}_"
            suffix = "_state.json"
            if basename.startswith(prefix) and basename.endswith(suffix):
                name = basename[len(prefix):-len(suffix)]
                if name:
                    discovered.setdefault(code, []).append(name)
                    file_exists = True

        if do_verify and file_exists:
            url = _VERIFY_URLS.get(code)
            if url:
                verified = await _browser_verify(code, url, path)
                result[code] = verified
                logger.info(f"[verify] {code}: file={file_exists} browser={verified}")
            else:
                result[code] = file_exists
        else:
            result[code] = file_exists

    # 多账号状态
    account_names = params.get("account_names", {})
    if isinstance(account_names, dict):
        for platform_code, names in account_names.items():
            for name in names:
                path = get_state_file(platform_code, name)
                result[f"{platform_code}_{name}"] = os.path.exists(path)

    if discovered:
        result["_discovered"] = discovered

    return result
