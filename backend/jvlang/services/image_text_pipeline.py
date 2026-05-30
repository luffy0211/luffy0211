"""
AI 图文生成 + 跨平台分发流水线。

对一批商品，生成 AI 图文内容 → 按平台黄金时段排期 →
创建 ImageTextContent 记录 → 注册定时发布任务。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

logger = logging.getLogger("image_text_pipeline")

# 每件商品每个平台生成的图文数
CONTENT_PER_PRODUCT = 1

# 支持的图文发布平台
IMAGE_TEXT_PLATFORMS = ["doudian", "xhs", "qianniu", "pinduoduo", "shipinhao"]


async def build_product_dict(product) -> dict:
    """从 Product ORM 对象提取文案所需的商品信息。"""
    return {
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


async def generate_copy(product_dict: dict, images: list[str]) -> dict:
    """用 AI 生成图文标题 + 正文 + 标签。Agent 优先，云端降级。"""
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError

    try:
        conn = agent_registry.get_any_for_user(None)
        note = await agent_registry.call(
            conn.agent_id,
            "generate_note",
            {
                "product": product_dict,
                "images": images[:5],
                "deepseek_key": os.getenv("DEEPSEEK_API_KEY", ""),
                "vision_key": os.getenv("DASHSCOPE_API_KEY", ""),
                "vision_base_url": "https://api.siliconflow.cn/v1",
                "vision_model": "Qwen/Qwen3-VL-32B-Instruct",
            },
            timeout=180.0,
        )
        if note.get("success"):
            return {
                "title": note["title"],
                "body": note["content"],
                "tags": note.get("tags", []),
            }
    except (AgentNotConnected, AgentCallError, Exception) as e:
        logger.warning(f"Agent 文案生成不可用: {e}，降级云端")

    try:
        from jvlang.ai.note_copywriter import generate_note
        note = await generate_note(product_dict, [])
        return {
            "title": note["title"],
            "body": note["content"],
            "tags": note.get("tags", []),
        }
    except Exception as e:
        logger.error(f"云端文案也失败: {e}")
        return {
            "title": product_dict.get("name", "新品推荐"),
            "body": f"{product_dict.get('name', '')}，精选优质童装，限时优惠中。",
            "tags": ["童装", "新品"],
        }


async def run_image_text_pipeline(
    db: AsyncSession,
    product_id: int,
    user_id: int,
    platforms: Optional[list[str]] = None,
    shop_account_ids: Optional[dict[str, int]] = None,
    custom_title: str = "",
    custom_body: str = "",
    custom_tags: Optional[list[str]] = None,
) -> list[dict]:
    """对单个商品执行图文生成 + 排期。

    Args:
        db: 数据库会话
        product_id: 商品 ID
        user_id: 用户 ID
        platforms: 目标平台列表，默认全部 5 个
        shop_account_ids: {platform_code: shop_account_id} 指定店铺
        custom_title / custom_body / custom_tags: 人工提供的文案（跳过 AI 生成）

    Returns:
        [{"platform": "xhs", "scheduled_at": datetime, "content_id": 1}, ...]
    """
    from jvlang.models import Product, ImageTextContent

    if platforms is None:
        platforms = IMAGE_TEXT_PLATFORMS

    shop_account_ids = shop_account_ids or {}

    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()
    if not product:
        raise ValueError(f"商品 {product_id} 不存在")

    product_dict = await build_product_dict(product)
    main_images = [p.strip() for p in (product.main_images or "").split(";") if p.strip()]

    # AI 文案（人工提供则跳过）
    if custom_title and custom_body:
        copy = {
            "title": custom_title,
            "body": custom_body,
            "tags": custom_tags or [],
        }
        logger.info(f"使用人工文案: {copy['title']}")
    else:
        copy = await generate_copy(product_dict, main_images[:5])
        logger.info(f"AI 文案: {copy['title']}")

    # 排期
    from jvlang.services.content_scheduler import ContentScheduler

    scheduler = ContentScheduler()
    plans = await scheduler.schedule_batch([product_id], platforms, content_types=["image_text"])

    # 创建 ImageTextContent 记录 + 注册定时任务
    records = []
    for plan in plans:
        platform = plan["platform"]
        account_id = shop_account_ids.get(platform)

        content = ImageTextContent(
            product_id=product_id,
            shop_account_id=account_id,
            platform=platform,
            title=copy["title"],
            body=copy["body"],
            tags=json.dumps(copy["tags"], ensure_ascii=False),
            image_urls=json.dumps(main_images[:9], ensure_ascii=False),
            status="scheduled",
            scheduled_at=plan["scheduled_at"],
        )
        db.add(content)
        await db.flush()
        plan["content_id"] = content.id

        records.append({
            "content_id": content.id,
            "platform": platform,
            "scheduled_at": plan["scheduled_at"].isoformat(),
            "title": copy["title"],
        })

    # 先注册 APScheduler 定时发布（内存操作），再提交 DB
    # 如果注册失败，DB 回滚不留孤儿记录
    scheduler.register_jobs(plans)

    await db.commit()

    logger.info(f"图文 pipeline 完成: product={product_id}, {len(records)} 条内容已排期")
    return records


async def run_batch_pipeline(
    db: AsyncSession,
    product_ids: list[int],
    user_id: int,
    platforms: Optional[list[str]] = None,
    shop_account_ids: Optional[dict[str, int]] = None,
) -> dict:
    """批量执行图文 pipeline。

    Returns:
        {"total": N, "scheduled": N, "errors": [...]}
    """
    results = {"total": len(product_ids), "scheduled": 0, "errors": []}

    for pid in product_ids:
        try:
            records = await run_image_text_pipeline(
                db, pid, user_id, platforms, shop_account_ids,
            )
            results["scheduled"] += len(records)
        except Exception as e:
            logger.exception(f"商品 {pid} 图文 pipeline 失败")
            results["errors"].append({"product_id": pid, "error": str(e)[:500]})

    return results
