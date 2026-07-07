"""Agent RPC: publish scheduled image-text content."""
from __future__ import annotations

import hashlib
import logging
import os
import sys
import time
from urllib.parse import urlparse

logger = logging.getLogger("agent.rpc_publish_content")

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MAX_REMOTE_IMAGE_BYTES = 15 * 1024 * 1024
REMOTE_IMAGE_TIMEOUT = 30
SUPPORTED_PLATFORMS = {"xhs", "xhs_note", "xiaohongshu", "doudian", "qianniu"}


def _browser_mode(params: dict) -> str:
    return "hidden" if params.get("browser_mode") == "hidden" else "foreground"


def _is_remote_image(value: str) -> bool:
    try:
        parsed = urlparse(value)
    except Exception:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _extension_from_content_type(content_type: str) -> str:
    content_type = (content_type or "").split(";", 1)[0].strip().lower()
    return {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }.get(content_type, ".jpg")


def _download_remote_image(url: str, target_dir: str) -> str | None:
    import requests

    os.makedirs(target_dir, exist_ok=True)
    try:
        resp = requests.get(url, timeout=REMOTE_IMAGE_TIMEOUT, stream=True)
        if resp.status_code != 200:
            logger.warning("[publish_content] image download failed %s: HTTP %s", url[:120], resp.status_code)
            return None
        content_type = resp.headers.get("Content-Type", "")
        if content_type and not content_type.lower().startswith("image/"):
            logger.warning("[publish_content] remote resource is not image %s: %s", url[:120], content_type)
            return None

        ext = _extension_from_content_type(content_type)
        dst = os.path.join(target_dir, hashlib.sha256(url.encode("utf-8")).hexdigest()[:20] + ext)
        total = 0
        with open(dst, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_REMOTE_IMAGE_BYTES:
                    logger.warning("[publish_content] remote image too large: %s", url[:120])
                    try:
                        os.remove(dst)
                    except OSError:
                        pass
                    return None
                f.write(chunk)
        return dst if os.path.isfile(dst) else None
    except Exception as e:
        logger.warning("[publish_content] remote image download error %s: %s", url[:120], e)
        return None


def _allowed_roots() -> list[str]:
    try:
        from config import IMAGE_ROOT
    except ImportError:
        try:
            from jvlang.config import IMAGE_ROOT
        except ImportError:
            IMAGE_ROOT = ""

    roots = []
    if IMAGE_ROOT:
        roots.append(os.path.realpath(IMAGE_ROOT) + os.sep)
    roots.append(os.path.realpath(os.path.join(BASE_DIR, "data")) + os.sep)
    roots.append(os.path.realpath(os.path.join(BASE_DIR, "..", "data")) + os.sep)
    return roots


def _prepare_images(images: list[str]) -> list[str]:
    remote_dir = os.path.join(BASE_DIR, "data", "content_inputs", str(int(time.time())))
    allowed_roots = _allowed_roots()
    prepared: list[str] = []

    for raw in images[:10]:
        if not isinstance(raw, str):
            continue
        value = raw.strip()
        if not value:
            continue
        if _is_remote_image(value):
            downloaded = _download_remote_image(value, remote_dir)
            if downloaded:
                prepared.append(downloaded)
            continue

        try:
            real = os.path.realpath(value)
        except Exception:
            continue
        if not any(real.startswith(root) for root in allowed_roots):
            logger.warning("[publish_content] reject image outside allowed roots: %s", real)
            continue
        if os.path.isfile(real):
            prepared.append(real)

    return prepared


def _state_platform(platform: str, capability: str) -> str:
    if platform in {"xhs", "xhs_note", "xiaohongshu"} and capability == "content":
        return "xhs_note"
    if platform == "xiaohongshu":
        return "xhs"
    return platform


def _state_file(platform: str, account_name: str | None, capability: str) -> str | None:
    try:
        from config import get_state_file
    except ImportError:
        try:
            from jvlang.config import get_state_file
        except ImportError:
            return None
    return get_state_file(_state_platform(platform, capability), account_name)


def _normalize_result(platform: str, result: dict) -> dict:
    ok = bool(result.get("success") or result.get("ok"))
    return {
        "success": ok,
        "platform": platform,
        "url": result.get("url", ""),
        "platform_content_id": result.get("platform_content_id") or result.get("content_id") or "",
        "screenshot": result.get("screenshot", ""),
        "error": "" if ok else str(result.get("error") or "publish failed"),
        "raw": result,
    }


async def rpc_publish_content(params: dict) -> dict:
    platform = (params.get("platform") or "").strip().lower()
    content_type = (params.get("content_type") or "image_text").strip().lower()
    title = params.get("title", "") or ""
    body = params.get("content") or params.get("body") or ""
    tags = params.get("tags", []) or []
    images = params.get("images", []) or []
    account_name = params.get("account_name", "") or None
    capability = params.get("capability", "") or ("content" if platform in {"xhs", "xhs_note", "xiaohongshu"} else "listing")
    dry_run = bool(params.get("dry_run", False))
    review_seconds = int(params.get("review_seconds") or 0)
    browser_mode = _browser_mode(params)
    product_keyword = (
        params.get("product_keyword")
        or params.get("platform_product_id")
        or params.get("product_name")
        or ""
    )

    if platform not in SUPPORTED_PLATFORMS:
        return {"success": False, "unsupported": True, "error": f"{platform} 内容发布暂未接入 Agent RPC"}
    if content_type != "image_text":
        return {"success": False, "unsupported": True, "error": f"{platform} 暂不支持 {content_type} 内容发布"}
    if platform != "doudian" and (not title or not body):
        return {"success": False, "error": "缺少标题或正文"}
    if not images:
        return {"success": False, "error": "缺少图片"}

    if platform in {"xhs", "xhs_note", "xiaohongshu"}:
        try:
            from agent_rpc.rpc_publish_note import rpc_publish_note
        except ImportError:
            from jvlang.agent_rpc.rpc_publish_note import rpc_publish_note

        return await rpc_publish_note({
            "title": title,
            "content": body,
            "tags": tags,
            "images": images,
            "product_id": params.get("platform_product_id") or "",
            "product_name": params.get("product_name") or "",
            "account_name": account_name or "",
            "shop_account_id": params.get("shop_account_id"),
            "capability": "content",
            "dry_run": dry_run,
            "review_seconds": review_seconds,
            "browser_mode": browser_mode,
        })

    prepared_images = _prepare_images(images)
    if not prepared_images:
        return {"success": False, "error": "所有图片路径都不可用或不在允许目录"}

    state_file = _state_file(platform, account_name, capability)
    if account_name and (not state_file or not os.path.exists(state_file)):
        return {"success": False, "error": f"{platform} 店铺 {account_name} 登录态不存在，请先登录"}

    if platform == "doudian":
        try:
            from uploader.doudian_image_text_publisher_v2 import publish
        except ImportError:
            from jvlang.uploader.doudian_image_text_publisher_v2 import publish
        result = await publish(
            title=title,
            content=body,
            images=prepared_images,
            state_file=state_file,
            product_keyword=product_keyword,
            dry_run=dry_run,
            review_seconds=review_seconds,
            browser_mode=browser_mode,
        )
        return _normalize_result(platform, result)

    if platform == "qianniu":
        try:
            from uploader.qianniu_image_text_publisher import publish_image_text
        except ImportError:
            from jvlang.uploader.qianniu_image_text_publisher import publish_image_text
        result = await publish_image_text(
            title=title,
            content=body,
            images=prepared_images,
            state_file=state_file,
            product_keyword=product_keyword,
            dry_run=dry_run,
            review_seconds=review_seconds,
            browser_mode=browser_mode,
        )
        return _normalize_result(platform, result)

    return {"success": False, "unsupported": True, "error": f"{platform} 内容发布暂未接入 Agent RPC"}
