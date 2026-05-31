"""
小红书笔记文案生成 — DeepSeek-V4 + Qwen3-VL 视觉分析（服务端版本）。

prompts/few-shot 统一维护在 note_prompts.py，与 Agent 端共享。
"""
import base64
import logging
import mimetypes
import os

try:
    from jvlang.ai.llm_router import get_router, LLMCall
    from jvlang.ai.note_prompts import (
        SYSTEM_PROMPT, FORBIDDEN, VISION_PROMPT, build_user_prompt, scrub_content,
    )
    from jvlang.services.note_copy_quality import optimize_note_copy
except ImportError:
    from ai.llm_router import get_router, LLMCall
    from ai.note_prompts import (
        SYSTEM_PROMPT, FORBIDDEN, VISION_PROMPT, build_user_prompt, scrub_content,
    )
    from services.note_copy_quality import optimize_note_copy

logger = logging.getLogger("ai.note_copywriter")


async def _analyze_images(image_paths: list[str]) -> str:
    """Qwen3-VL 分析图片（白底图 + AI模特图）→ 写手 brief 文本。"""
    if not image_paths:
        return ""

    try:
        from jvlang.ai.api_client import chat_vision, VISION_MODEL
    except ImportError:
        from ai.api_client import chat_vision, VISION_MODEL

    valid = []
    for p in image_paths[:5]:
        if not os.path.exists(p):
            continue
        try:
            with open(p, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            mime = mimetypes.guess_type(p)[0] or "image/jpeg"
            valid.append({"base64": b64, "mimeType": mime})
        except Exception as e:
            logger.warning(f"读取图片失败 {p}: {e}")

    if not valid:
        return ""

    try:
        text = await chat_vision(VISION_PROMPT, valid, model=VISION_MODEL)
        return text.strip()
    except Exception as e:
        logger.warning(f"视觉分析失败: {e}")
        return ""


async def generate_note(
    product: dict,
    ai_image_paths: list[str] | None = None,
) -> dict:
    """生成小红书挂链接笔记文案。

    Args:
        product: { name, category, price, style, season, material, fabric, color, sizes, gender, safety_level }
        ai_image_paths: 图片路径列表（白底图 + AI 模特穿搭图，用于视觉分析）

    Returns:
        { title, content, tags, pinned_comment }
    """
    name = product.get("name") or product.get("title", "未知商品")

    # ── 1. 视觉分析 ──
    vision_brief = ""
    if ai_image_paths:
        vision_brief = await _analyze_images(ai_image_paths)
        logger.info(f"[Copywriter] 视觉分析完成: {len(vision_brief)} chars")

    # ── 2. 构建 prompt ──
    user_prompt = build_user_prompt(product, vision_brief)

    # ── 3. 调用 DeepSeek-V4 ──
    router = get_router()
    call = LLMCall(
        role="copywriter",
        system=SYSTEM_PROMPT,
        user=user_prompt,
        schema={"type": "json_object"},
    )

    result, usage = await router.call(call)
    logger.info(
        f"[Copywriter] DeepSeek-V4: {usage.input_tokens}+{usage.output_tokens} tokens, "
        f"¥{usage.cost_rmb:.4f}, {usage.latency_ms}ms"
    )

    if result.get("_error"):
        raise RuntimeError(f"DeepSeek-V4 文案生成失败: {result['_error']}")

    # ── 4. 解析验证 ──
    title = result.get("title", "")
    content = result.get("content", "")
    tags = result.get("tags", [])
    pinned = result.get("pinned_comment", "")

    if not title or not content:
        raise ValueError("AI 返回不完整: 缺少 title 或 content")

    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]

    # 检查禁用词
    combined = title + content
    for word in FORBIDDEN:
        if word in combined:
            logger.warning(f"[Copywriter] 检测到禁用词: {word}")

    # 后处理清除编造数据
    content = scrub_content(content)
    title = scrub_content(title)

    optimized = optimize_note_copy(
        product,
        {
            "title": title,
            "content": content,
            "tags": tags,
            "pinned_comment": pinned or "",
        },
        vision_brief,
    )
    logger.info(
        "[Copywriter] 文案质检: score=%s reasons=%s",
        optimized.get("quality_score"),
        optimized.get("quality_reasons", [])[:3],
    )
    return optimized
