"""
笔记发布 Pipeline — 5步编排。

[1/5] 准备数据 → [2/5] AI文案 → [3/5] AI图片 → [4/5] 后处理 → [5/5] 发布

移植自 xhs-automation/note/pipeline/note-pipeline.js。
"""

import asyncio
import json
import logging
import os
import sys
import threading
from datetime import datetime

logger = logging.getLogger("note_pipeline")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEN_DIR = os.path.join(ROOT_DIR, "data", "generated")
RESULTS_DIR = os.path.join(ROOT_DIR, "data", "results")
MODELS_DIR = os.path.join(ROOT_DIR, "data", "models")
REFS_DIR = os.path.join(ROOT_DIR, "data", "references")

# ── 任务状态存储（内存）────────────────────────────────────────────────────

_task_status: dict[str, dict] = {}


def get_task_status(task_id: str) -> dict | None:
    return _task_status.get(task_id)


def execute_note_task_background(
    task_id: str,
    user_id: int,
    product=None,
    title: str = "",
    content: str = "",
    tags: list[str] = None,
    images: list[str] = None,
    product_name: str = "",
    dry_run: bool = False,
):
    """在后台线程中执行笔记发布 pipeline。"""

    def _target():
        if sys.platform.startswith("win"):
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_note_pipeline(
                task_id=task_id,
                user_id=user_id,
                product=product,
                title=title,
                content=content,
                tags=tags or [],
                images=images or [],
                product_name=product_name,
                dry_run=dry_run,
            ))
        finally:
            loop.close()

    t = threading.Thread(target=_target, daemon=True)
    t.start()


async def run_note_pipeline(
    task_id: str,
    user_id: int,
    product=None,
    title: str = "",
    content: str = "",
    tags: list[str] = None,
    images: list[str] = None,
    product_name: str = "",
    dry_run: bool = False,
):
    """执行完整笔记发布 5 步 pipeline。"""
    tags = tags or []
    images = images or []

    _task_status[task_id] = {"status": "running", "step": 0, "total": 5, "message": "准备中"}

    task_dir = os.path.join(GEN_DIR, task_id)
    os.makedirs(task_dir, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)

    try:
        # ══════════════════════════════════════════════════════════════════════
        # [1/5] 准备数据
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 1, 5, "准备商品数据")

        if product:
            # 从 Product ORM 对象提取数据
            product_dict = {
                "name": product.title or "",
                "category": "童装",
                "price": product.price or "",
                "style": product.style or "",
                "season": product.season or "",
                "material": product.material or "",
                "color": product.color or "",
                "sizes": product.height or "",
            }

            # 解析主图
            main_images = product.main_images or ""
            if main_images and not images:
                images = [p.strip() for p in main_images.split(";") if p.strip() and os.path.exists(p.strip())]

            # 商品名用于挂链接
            if not product_name:
                product_name = product.title or ""

        else:
            product_dict = {"name": title or "商品", "category": "童装", "price": ""}

        # ══════════════════════════════════════════════════════════════════════
        # [2/5] AI 文案生成
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 2, 5, "AI 生成种草文案...")

        if not title or not content:
            try:
                from luffy.ai.note_copywriter import generate_note
                from luffy.ai.image_utils import list_images as ai_list_images

                supplier_images = []
                if product and product.main_images:
                    # 从主图路径提取目录
                    first_path = (product.main_images or "").split(";")[0].strip()
                    if first_path and os.path.exists(first_path):
                        img_dir = os.path.dirname(first_path)
                        supplier_images = ai_list_images(img_dir)[:3]

                note = await generate_note(product_dict, supplier_images)
                title = note["title"]
                content = note["content"]
                tags = note["tags"]

                logger.info(f"[Pipeline] 标题: {title}")
                logger.info(f"[Pipeline] 标签: {' '.join(tags)}")
            except Exception as e:
                logger.error(f"[Pipeline] AI 文案生成失败: {e}，使用手动输入")

        # ══════════════════════════════════════════════════════════════════════
        # [3/5] AI 图片生成（虚拟试穿 + 场景合成）
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 3, 5, "AI 图片生成...")

        generated_images = []
        if images:
            # 如果已有商品图片，直接使用（不需要 AI 生成）
            generated_images = images
            logger.info(f"[Pipeline] 使用现有图片 {len(images)} 张")
        # Note: AI 图片生成（虚拟试穿+场景合成）需要额外的配置
        # （模特底图、参考场景图等），暂时跳过，使用现有商品图片

        # ══════════════════════════════════════════════════════════════════════
        # [4/5] 图片后处理（裁切 + EXIF 注入）
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 4, 5, "图片后处理...")

        processed_images = []
        for img_path in generated_images[:10]:  # 最多10张
            try:
                from luffy.ai.image_utils import crop_to_3x4
                cropped = crop_to_3x4(img_path, os.path.join(task_dir, os.path.basename(img_path)))
                processed_images.append(cropped)
            except Exception as e:
                logger.warning(f"[Pipeline] 裁切失败 {img_path}: {e}")
                if os.path.exists(img_path):
                    processed_images.append(img_path)

        # EXIF 注入
        if processed_images:
            try:
                from luffy.anti_detect.exif import inject_exif_batch
                inject_exif_batch(processed_images)
            except Exception as e:
                logger.warning(f"[Pipeline] EXIF 注入失败: {e}")

        # ══════════════════════════════════════════════════════════════════════
        # [5/5] Playwright 反检测发布
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 5, 5, "发布中...")

        if not processed_images:
            _update_status(task_id, 5, 5, "失败: 没有可用图片", "failed")
            return

        from luffy.uploader.xhs_note_publisher import publish_note

        result = await publish_note(
            title=title,
            content=content,
            tags=tags,
            images=processed_images,
            product_name=product_name,
            dry_run=dry_run,
        )

        # 保存结果
        result_file = os.path.join(RESULTS_DIR, f"result_{task_id}.json")
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump({
                "task_id": task_id,
                "success": result.get("success", False),
                "title": title,
                "content": content,
                "tags": tags,
                "images": processed_images,
                "url": result.get("url", ""),
                "error": result.get("error", ""),
                "published_at": datetime.now().isoformat(),
            }, f, ensure_ascii=False, indent=2)

        if result.get("success"):
            _update_status(task_id, 5, 5, "发布成功", "done")
            logger.info(f"[Pipeline] 笔记发布成功: {result.get('url', '')}")
        else:
            _update_status(task_id, 5, 5, f"发布失败: {result.get('error', '未知')}", "failed")
            logger.error(f"[Pipeline] 笔记发布失败: {result.get('error', '')}")

    except Exception as e:
        logger.exception(f"[Pipeline] 任务 {task_id} 异常")
        _update_status(task_id, 0, 5, str(e)[:200], "failed")

        result_file = os.path.join(RESULTS_DIR, f"result_{task_id}.json")
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump({"task_id": task_id, "success": False, "error": str(e)}, f, ensure_ascii=False)


def _update_status(task_id: str, step: int, total: int, message: str, status: str = "running"):
    _task_status[task_id] = {
        "task_id": task_id,
        "status": status,
        "step": step,
        "total": total,
        "message": message,
        "updated_at": datetime.now().isoformat(),
    }
    logger.info(f"[Pipeline] [{step}/{total}] {message}")
