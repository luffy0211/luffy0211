"""
笔记发布 Pipeline — 5步编排。

[1/5] 准备数据 → [2/5] AI文案 → [3/5] AI图片 → [4/5] 后处理 → [5/5] 发布

移植自 xhs-automation/note/pipeline/note-pipeline.js。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import threading
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jvlang.models import Product

logger = logging.getLogger("note_pipeline")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEN_DIR = os.path.join(ROOT_DIR, "data", "generated")
RESULTS_DIR = os.path.join(ROOT_DIR, "data", "results")
MODELS_DIR = os.path.join(ROOT_DIR, "data", "models")
REFS_DIR = os.path.join(ROOT_DIR, "data", "references")

# ── 任务状态存储（内存）────────────────────────────────────────────────────

_task_status: dict[str, dict] = {}
# task_id → user_id 映射，用于 status/history 鉴权
_task_owner: dict[str, int] = {}


def get_task_status(task_id: str) -> dict | None:
    return _task_status.get(task_id)


def get_task_owner(task_id: str) -> int | None:
    return _task_owner.get(task_id)


def execute_note_task_background(
    task_id: str,
    user_id: int,
    product: Product | None = None,
    title: str = "",
    content: str = "",
    tags: list[str] | None = None,
    images: list[str] | None = None,
    product_name: str = "",
    dry_run: bool = False,
    review_seconds: int = 0,
    ref_image_base64: str = "",
    shop_account_id: int | None = None,
    shop_account_name: str = "",
    product_listing_id: int | None = None,
    platform_product_id: str = "",
    browser_mode: str = "foreground",
) -> None:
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
                review_seconds=review_seconds,
                ref_image_base64=ref_image_base64,
                shop_account_id=shop_account_id,
                shop_account_name=shop_account_name,
                product_listing_id=product_listing_id,
                platform_product_id=platform_product_id,
                browser_mode=browser_mode,
            ))
        finally:
            loop.close()

    t = threading.Thread(target=_target, daemon=True)
    t.start()


async def run_note_pipeline(
    task_id: str,
    user_id: int,
    product: Product | None = None,
    title: str = "",
    content: str = "",
    tags: list[str] | None = None,
    images: list[str] | None = None,
    product_name: str = "",
    dry_run: bool = False,
    review_seconds: int = 0,
    ref_image_base64: str = "",
    shop_account_id: int | None = None,
    shop_account_name: str = "",
    product_listing_id: int | None = None,
    platform_product_id: str = "",
    browser_mode: str = "foreground",
) -> None:
    """执行笔记发布 pipeline。

    步骤：
      [1/3] 准备数据 + 选图
      [2/3] AI 文案 (Agent 视觉分析 → 云端降级)
      [3/3] Agent RPC：图片处理 + CloakBrowser 发布
    """
    tags = tags or []
    images = images or []
    total_steps = 3

    _task_status[task_id] = {"status": "running", "step": 0, "total": total_steps, "message": "准备中"}
    _task_owner[task_id] = user_id

    os.makedirs(RESULTS_DIR, exist_ok=True)
    user_results_dir = os.path.join(RESULTS_DIR, f"user_{user_id}")
    os.makedirs(user_results_dir, exist_ok=True)
    result_file = os.path.join(user_results_dir, f"result_{task_id}.json")

    def _save_result(payload: dict):
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    async def _resolve_xhs_platform_product_id() -> str:
        if not product:
            return ""

        try:
            from jvlang.database import async_session
            from jvlang.models import ProductListing, ShopAccount
            from sqlalchemy import select

            async with async_session() as db:
                result = await db.execute(
                    select(ProductListing.platform_product_id, ShopAccount.platform_code)
                    .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
                    .where(
                        ProductListing.product_id == product.id,
                        ShopAccount.user_id == user_id,
                        ProductListing.platform_product_id != "",
                    )
                )
                rows = result.all()

            for platform_code in ("xhs", "xiaohongshu", "xhs_note"):
                for platform_product_id, row_platform_code in rows:
                    platform_product_id = str(platform_product_id or "").strip()
                    if platform_product_id and row_platform_code == platform_code:
                        return platform_product_id

            return ""
        except Exception:
            logger.exception("[Pipeline] resolve xhs platform_product_id failed")
            return ""

    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError

    # 提前获取 agent 连接（后续步骤复用）
    conn = None
    agent_available = False
    try:
        conn = agent_registry.get_any_for_user(user_id)
        agent_available = True
    except AgentNotConnected:
        logger.warning("[Pipeline] Agent 不在线，视觉分析不可用")

    try:
        # ══════════════════════════════════════════════════════════════════════
        # [1/3] 准备数据 + 选图
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 1, total_steps, "准备商品数据")

        if product:
            product_dict = {
                "name": product.title or "",
                "category": "童装",
                "price": product.price or "",
                "style": product.style or "",
                "season": product.season or "",
                "material": product.material or "",
                "fabric": product.fabric or "",
                "color": product.color or "",
                "sizes": product.height or "",
                "gender": product.gender or "",
                "safety_level": product.safety_level or "",
            }

            main_images = product.main_images or ""
            if main_images and not images:
                images = [p.strip() for p in main_images.split(";") if p.strip()]

            if not product_name:
                product_name = product.title or ""
        else:
            product_dict = {"name": title or "商品", "category": "童装", "price": ""}

        # ══════════════════════════════════════════════════════════════════════
        # [2/3] AI 文案 — Agent 视觉分析优先，云端降级
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 2, total_steps, "AI 生成种草文案...")

        pinned_comment = ""
        if not title or not content:
            copy_ok = False
            # 尝试 Agent 端（可视觉分析 AI 生图结果）
            if agent_available:
                try:
                    vision_images = images[:2] if images else []
                    note = await agent_registry.call(
                        conn.agent_id,
                        "generate_note",
                        {
                            "product": product_dict,
                            "images": vision_images,
                            "deepseek_key": os.getenv("DEEPSEEK_API_KEY", ""),
                            "vision_key": os.getenv("DASHSCOPE_API_KEY", ""),
                            "vision_base_url": "https://api.siliconflow.cn/v1",
                            "vision_model": "Qwen/Qwen3-VL-32B-Instruct",
                        },
                        timeout=180.0,
                    )
                    if note.get("success"):
                        title = note["title"]
                        content = note["content"]
                        tags = note["tags"]
                        pinned_comment = note.get("pinned_comment", "")
                        copy_ok = True
                        logger.info(f"[Pipeline] Agent 文案+视觉分析: {title}")
                except Exception as e:
                    logger.warning(f"[Pipeline] Agent 文案失败: {e}，降级云端")

            # 云端降级（纯文本，无视觉）
            if not copy_ok:
                try:
                    from jvlang.ai.note_copywriter import generate_note
                    note = await generate_note(product_dict, [])
                    title = note["title"]
                    content = note["content"]
                    tags = note["tags"]
                    pinned_comment = note.get("pinned_comment", "")
                    logger.info(f"[Pipeline] 云端文案: {title}")
                except Exception as e:
                    logger.error(f"[Pipeline] 云端文案也失败: {e}，使用手动输入")

        # ══════════════════════════════════════════════════════════════════════
        # [3/3] Agent RPC：发布
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 3, total_steps, "委派 Agent 发布...")

        if not images:
            await _save_content_record(
                user_id=user_id,
                product=product,
                title=title,
                body=content,
                tags=tags,
                images=images,
                shop_account_id=shop_account_id,
                product_listing_id=product_listing_id,
                status="failed",
                error_msg="no images",
            )
            _update_status(task_id, 3, total_steps, "失败: 没有图片", "failed")
            _save_result({
                "task_id": task_id, "user_id": user_id, "success": False,
                "error": "没有图片可发布", "title": title, "content": content,
                "tags": tags, "pinned_comment": pinned_comment,
                "published_at": datetime.now().isoformat(),
            })
            return

        if not agent_available:
            await _save_content_record(
                user_id=user_id,
                product=product,
                title=title,
                body=content,
                tags=tags,
                images=images,
                shop_account_id=shop_account_id,
                product_listing_id=product_listing_id,
                status="failed",
                error_msg="agent not connected",
            )
            msg = "本地代理未连接，请先下载并运行 jvlang-agent.exe"
            _update_status(task_id, 3, total_steps, f"失败: {msg}", "failed")
            _save_result({
                "task_id": task_id, "user_id": user_id, "success": False,
                "error": msg, "title": title, "content": content,
                "tags": tags, "pinned_comment": pinned_comment,
                "published_at": datetime.now().isoformat(),
            })
            return

        if product and not platform_product_id:
            error_msg = "商品没有绑定小红书上架记录，不能发布笔记"
            await _save_content_record(
                user_id=user_id,
                product=product,
                title=title,
                body=content,
                tags=tags,
                images=images,
                shop_account_id=shop_account_id,
                product_listing_id=product_listing_id,
                status="failed",
                error_msg=error_msg,
            )
            _update_status(task_id, 3, total_steps, f"失败: {error_msg}", "failed")
            _save_result({
                "task_id": task_id, "user_id": user_id, "success": False,
                "error": error_msg, "title": title, "content": content,
                "tags": tags, "pinned_comment": pinned_comment,
                "published_at": datetime.now().isoformat(),
            })
            return

        if shop_account_id:
            try:
                from jvlang.database import async_session
                from jvlang.services.login_state_service import require_current_agent_login_state

                async with async_session() as db:
                    await require_current_agent_login_state(
                        db,
                        user_id=user_id,
                        shop_account_id=shop_account_id,
                        platform_code="xhs",
                        capability="content",
                        agent_id=conn.agent_id,
                    )
            except Exception as e:
                error_msg = str(e)[:1000]
                await _save_content_record(
                    user_id=user_id,
                    product=product,
                    title=title,
                    body=content,
                    tags=tags,
                    images=images,
                    shop_account_id=shop_account_id,
                    product_listing_id=product_listing_id,
                    status="failed",
                    error_msg=error_msg,
                )
                _update_status(task_id, 3, total_steps, f"失败: {error_msg}", "failed")
                _save_result({
                    "task_id": task_id,
                    "user_id": user_id,
                    "success": False,
                    "error": error_msg,
                    "title": title,
                    "content": content,
                    "tags": tags,
                    "pinned_comment": pinned_comment,
                    "published_at": datetime.now().isoformat(),
                })
                return

        published_title = title
        title_match_key = ""
        if shop_account_id:
            try:
                from jvlang.database import async_session
                from jvlang.services.xhs_note_contract import ensure_unique_xhs_title

                async with async_session() as db:
                    published_title, title_match_key = await ensure_unique_xhs_title(
                        db,
                        user_id=user_id,
                        shop_account_id=shop_account_id,
                        title=title,
                    )
            except Exception as e:
                error_msg = str(e)[:1000]
                await _save_content_record(
                    user_id=user_id,
                    product=product,
                    title=title,
                    body=content,
                    tags=tags,
                    images=images,
                    shop_account_id=shop_account_id,
                    product_listing_id=product_listing_id,
                    status="failed",
                    error_msg=error_msg,
                )
                _update_status(task_id, 3, total_steps, f"失败: {error_msg}", "failed")
                _save_result({
                    "task_id": task_id,
                    "user_id": user_id,
                    "success": False,
                    "error": error_msg,
                    "title": title,
                    "content": content,
                    "tags": tags,
                    "pinned_comment": pinned_comment,
                    "published_at": datetime.now().isoformat(),
                })
                return

        try:
            result = await agent_registry.call(
                conn.agent_id,
                "publish_note",
                {
                    "title": published_title,
                    "content": content,
                    "tags": tags,
                    "images": images,
                    "product_id": platform_product_id,
                    "product_name": product_name,
                    "account_name": shop_account_name,
                    "shop_account_id": shop_account_id,
                    "capability": "content",
                    "dry_run": dry_run,
                    "pinned_comment": pinned_comment,
                    "review_seconds": review_seconds,
                    "browser_mode": "hidden" if browser_mode == "hidden" else "foreground",
                },
                timeout=600.0,
            )
        except AgentCallError as e:
            result = {"success": False, "error": str(e)}
        except Exception as e:
            logger.exception("[Pipeline] agent.publish_note 调用失败")
            result = {"success": False, "error": str(e)[:500]}

        _save_result({
            "task_id": task_id,
            "user_id": user_id,
            "success": bool(result.get("success", False)),
            "title": published_title,
            "content": content,
            "tags": tags,
            "pinned_comment": pinned_comment,
            "images": images,
            "url": result.get("url", ""),
            "error": result.get("error", ""),
            "published_at": datetime.now().isoformat(),
        })

        if result.get("success"):
            content_status = _status_for_publish_result(dry_run, review_seconds)
            _update_status(task_id, 3, total_steps, "发布成功", "done")
            logger.info(f"[Pipeline] 笔记发布成功: {result.get('url', '')}")
            await _save_content_record(
                user_id=user_id,
                product=product,
                title=title,
                published_title=published_title,
                title_match_key=title_match_key,
                body=content,
                tags=tags,
                images=images,
                url=result.get("url", ""),
                published_at=datetime.now() if content_status == "published" else None,
                shop_account_id=shop_account_id,
                product_listing_id=product_listing_id,
                status=content_status,
            )
        else:
            error_msg = str(result.get("error", "unknown"))[:1000]
            await _save_content_record(
                user_id=user_id,
                product=product,
                title=title,
                published_title=published_title,
                title_match_key=title_match_key,
                body=content,
                tags=tags,
                images=images,
                shop_account_id=shop_account_id,
                product_listing_id=product_listing_id,
                status="failed",
                error_msg=error_msg,
            )
            _update_status(task_id, 3, total_steps, f"发布失败: {result.get('error', '未知')}", "failed")
            logger.error(f"[Pipeline] 笔记发布失败: {result.get('error', '')}")

    except Exception as e:
        logger.exception(f"[Pipeline] 任务 {task_id} 异常")
        _update_status(task_id, 0, total_steps, str(e)[:200], "failed")
        _save_result(
            {"task_id": task_id, "user_id": user_id, "success": False, "error": str(e)[:500]}
        )


def _status_for_publish_result(dry_run: bool, review_seconds: int) -> str:
    if dry_run:
        return "dry_run"
    if review_seconds > 0:
        return "review"
    return "published"


async def _save_content_record(
    user_id: int,
    product,
    title: str,
    body: str,
    tags: list[str],
    images: list[str],
    url: str = "",
    published_at=None,
    shop_account_id: int | None = None,
    product_listing_id: int | None = None,
    published_title: str = "",
    title_match_key: str = "",
    status: str = "published",
    error_msg: str = "",
):
    """发布成功后写入 ImageTextContent 表，供内容监控使用。"""
    import re
    from jvlang.database import async_session
    from jvlang.models import ImageTextContent

    # 从 URL 提取内容 ID
    platform_content_id = ""
    if status == "published" and url:
        m = re.search(r"/explore/([a-f0-9]{16,})", url)
        if m:
            platform_content_id = m.group(1)
        elif url:
            platform_content_id = url.rsplit("/", 1)[-1][:200]
    if status != "published":
        published_at = None
    if not published_title:
        try:
            from jvlang.services.xhs_note_contract import actual_xhs_title, xhs_title_match_key

            published_title = actual_xhs_title(title)
            title_match_key = title_match_key or xhs_title_match_key(published_title, already_actual=True)
        except Exception:
            published_title = title

    if not product:
        logger.warning("[Pipeline] product=None，跳过 ImageTextContent 写入")
        return

    try:
        async with async_session() as db:
            content = ImageTextContent(
                product_id=product.id,
                shop_account_id=shop_account_id,
                product_listing_id=product_listing_id,
                platform="xhs",
                title=published_title or title,
                published_title=published_title or title,
                title_match_key=title_match_key,
                body=body,
                tags=json.dumps(tags, ensure_ascii=False),
                image_urls=json.dumps(images[:9], ensure_ascii=False),
                platform_content_id=platform_content_id,
                status=status,
                published_at=published_at,
                error_msg=error_msg,
            )
            db.add(content)
            await db.commit()
            logger.info(f"[Pipeline] ImageTextContent 已写入: id={content.id}")
    except Exception:
        logger.exception("[Pipeline] 写入 ImageTextContent 失败（不影响发布）")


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
