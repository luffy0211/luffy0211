"""Agent RPC: rpc_upload_batch"""
import os
import asyncio
import logging

logger = logging.getLogger("agent.rpc_upload_batch")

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
        "pinduoduo": {
            "state_file": PINDUODUO_STATE_FILE,
            "goods_url": PINDUODUO_GOODS_URL,
            "micro_app": None,
            "module": "uploader.pinduoduo_uploader",
        },
    }

    platform_code = params["platform"]
    items = params["items"]
    account_name = params.get("account_name", "") or None
    logger.info(f"[RPC] upload_batch: platform={platform_code} account={account_name} count={len(items)}")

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
