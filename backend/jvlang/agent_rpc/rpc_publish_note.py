"""Agent RPC: rpc_publish_note"""
import os
import sys
import time
import logging

logger = logging.getLogger("agent.rpc_publish_note")

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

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
            use_stealth=use_stealth,
            review_seconds=review_seconds,
        )
        return result
    except Exception as e:
        logger.exception("[publish_note] 发布异常")
        return {"success": False, "error": str(e)[:500]}
