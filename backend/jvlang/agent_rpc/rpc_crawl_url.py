"""Agent RPC: rpc_crawl_url"""
import os
import logging

logger = logging.getLogger("agent.rpc_crawl_url")

async def rpc_crawl_url(params: dict) -> dict:
    """采集单个商品 URL"""
    url = params["url"]
    source = params.get("source", "")
    account_name = str(params.get("account_name") or "").strip()
    browser_mode = "hidden" if params.get("browser_mode") == "hidden" else "foreground"
    logger.info("[RPC] crawl_url: %s (source=%s account=%s)", url, source, account_name or "-")
    from jvlang.services.crawler_service import crawl_single_url, detect_source

    if not source:
        source = detect_source(url)
    result = await crawl_single_url(url, source, browser_mode=browser_mode, account_name=account_name)
    logger.info(f"[RPC] crawl_url 完成: {result.get('title', '?')}")

    # 将第一张主图 base64 编码，传给服务端上传 OSS
    oss_b64 = ""
    oss_bg_b64 = ""
    main_images = result.get("main_images", "")
    if main_images:
        paths = [p.strip() for p in main_images.split(";") if p.strip()]
        import base64
        # 主图：第一张
        if paths and os.path.isfile(paths[0]):
            try:
                with open(paths[0], "rb") as f:
                    oss_b64 = base64.b64encode(f.read()).decode()
                logger.info(f"[RPC] 主图已编码 base64: {len(oss_b64)} chars")
            except Exception:
                logger.exception("主图 base64 编码失败")
        # 白底图：第6张（3e3e thumblist li[6]）
        if len(paths) > 5 and os.path.isfile(paths[5]):
            try:
                with open(paths[5], "rb") as f:
                    oss_bg_b64 = base64.b64encode(f.read()).decode()
                logger.info(f"[RPC] 白底图已编码 base64: {len(oss_bg_b64)} chars")
            except Exception:
                logger.exception("白底图 base64 编码失败")
    result["oss_image_b64"] = oss_b64
    result["oss_bg_image_b64"] = oss_bg_b64

    return result
