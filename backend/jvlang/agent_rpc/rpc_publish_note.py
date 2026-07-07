"""Agent RPC: rpc_publish_note"""
import os
import sys
import time
import logging
import hashlib
import importlib.util
import inspect
from urllib.parse import urlparse

logger = logging.getLogger("agent.rpc_publish_note")

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MAX_REMOTE_IMAGE_BYTES = 15 * 1024 * 1024
REMOTE_IMAGE_TIMEOUT = 30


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
            logger.warning("[publish_note] 图片下载失败 %s: HTTP %s", url[:120], resp.status_code)
            return None

        content_type = resp.headers.get("Content-Type", "")
        if content_type and not content_type.lower().startswith("image/"):
            logger.warning("[publish_note] 远程资源不是图片 %s: %s", url[:120], content_type)
            return None

        ext = _extension_from_content_type(content_type)
        name = hashlib.sha256(url.encode("utf-8")).hexdigest()[:20] + ext
        dst = os.path.join(target_dir, name)

        total = 0
        with open(dst, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_REMOTE_IMAGE_BYTES:
                    logger.warning("[publish_note] 远程图片超过大小限制: %s", url[:120])
                    try:
                        os.remove(dst)
                    except OSError:
                        pass
                    return None
                f.write(chunk)
        return dst if os.path.isfile(dst) else None
    except Exception as e:
        logger.warning("[publish_note] 下载远程图片异常 %s: %s", url[:120], e)
        return None


def _load_publish_note():
    module_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    module_root_real = os.path.realpath(module_root)
    hot_path = os.path.join(module_root, "uploader", "xhs_note_publisher.py")
    if os.path.exists(hot_path):
        try:
            if module_root not in sys.path:
                sys.path.insert(0, module_root)
            for mod_name in ("jvlang.utils.browser", "utils.browser"):
                mod = sys.modules.get(mod_name)
                mod_file = os.path.realpath(getattr(mod, "__file__", "") or "") if mod else ""
                if mod and module_root_real not in mod_file and not hasattr(mod, "force_page_foreground"):
                    sys.modules.pop(mod_name, None)
            spec = importlib.util.spec_from_file_location("_hot_xhs_note_publisher", hot_path)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                publish_note = getattr(module, "publish_note", None)
                if publish_note:
                    return publish_note
        except Exception:
            logger.exception("[publish_note] failed to load hot uploader: %s", hot_path)

    try:
        from uploader.xhs_note_publisher import publish_note
    except ImportError:
        from jvlang.uploader.xhs_note_publisher import publish_note
    return publish_note


def _filter_kwargs(func, kwargs: dict) -> dict:
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return kwargs
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        return kwargs
    return {k: v for k, v in kwargs.items() if k in sig.parameters}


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
    account_name = params.get("account_name", "") or None
    dry_run = bool(params.get("dry_run", False))
    use_stealth = bool(params.get("use_stealth", True))
    review_seconds = int(params.get("review_seconds", 0))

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

    remote_dir = os.path.join(BASE_DIR, "data", "note_inputs", str(int(time.time())))
    normalized_images = []
    for p in images[:10]:
        if not isinstance(p, str):
            continue
        p = p.strip()
        if not p:
            continue
        if _is_remote_image(p):
            downloaded = _download_remote_image(p, remote_dir)
            if downloaded:
                normalized_images.append(downloaded)
            continue
        normalized_images.append(p)

    safe_images = []
    for p in normalized_images:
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

    # ── 1) 选图：优先用 AI 生成的模特穿搭图（gpt_processed/）
    publish_images = []
    for img in safe_images[:10]:
        img_dir = os.path.dirname(img)
        ai_dir = os.path.join(img_dir, "gpt_processed")
        if os.path.isdir(ai_dir):
            ai_files = sorted([
                f for f in os.listdir(ai_dir)
                if os.path.splitext(f)[1].lower() in (".jpg", ".jpeg", ".png", ".webp")
            ])
            for af in ai_files:
                publish_images.append(os.path.join(ai_dir, af))
        if not os.path.isdir(ai_dir) or not publish_images:
            publish_images.append(img)

    if not publish_images:
        publish_images = safe_images[:10]

    logger.info(f"[publish_note] 图片选择: {len(publish_images)} 张 (优先AI生图)")

    # ── 2) 图片裁切到 3:4
    task_dir = os.path.join(BASE_DIR, "data", "note_tasks", str(int(time.time())))
    os.makedirs(task_dir, exist_ok=True)

    try:
        from ai.image_utils import crop_to_3x4
    except ImportError:
        from jvlang.ai.image_utils import crop_to_3x4

    processed = []
    for img in publish_images[:10]:
        try:
            dst = os.path.join(task_dir, os.path.basename(img))
            cropped = crop_to_3x4(img, dst)
            processed.append(cropped)
        except Exception as e:
            logger.warning(f"[publish_note] crop 失败 {img}: {e}，使用原图")
            processed.append(img)

    # ── 2) EXIF 注入已移除

    # ── 3) Playwright 发布
    publish_note = _load_publish_note()

    state_file = None
    try:
        from config import get_state_file
        state_file = get_state_file("xhs_note", account_name) if account_name else None
    except Exception:
        state_file = None
    if account_name and (not state_file or not os.path.exists(state_file)):
        return {
            "success": False,
            "error": f"未找到店铺 {account_name} 的小红书笔记登录态，请先在账号管理里登录该店铺的笔记能力",
        }

    try:
        publish_kwargs = {
            "title": title,
            "content": content,
            "tags": tags,
            "images": processed,
            "state_file": state_file,
            "product_id": str(product_id) if product_id else None,
            "product_name": product_name or None,
            "dry_run": dry_run,
            "use_stealth": use_stealth,
            "review_seconds": review_seconds,
            "browser_mode": "hidden" if params.get("browser_mode") == "hidden" else "foreground",
        }
        result = await publish_note(**_filter_kwargs(publish_note, publish_kwargs))
        return result
    except Exception as e:
        logger.exception("[publish_note] 发布异常")
        return {"success": False, "error": str(e)[:500]}
