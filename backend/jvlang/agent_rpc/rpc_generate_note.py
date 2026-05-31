"""Agent RPC: rpc_generate_note — 视觉分析（白底图+AI图）+ DeepSeek-V4 文案生成。

prompts/few-shot 统一维护在 note_prompts.py，与云端共享。
"""
import os
import sys
import asyncio
import base64
import json
import logging
import mimetypes

logger = logging.getLogger("agent.rpc_generate_note")

# note_prompts 通过 hot-reload 模块加载
from jvlang.ai.note_prompts import (
    SYSTEM_PROMPT, VISION_PROMPT, build_user_prompt, scrub_content,
)
from jvlang.services.note_copy_quality import optimize_note_copy

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


async def _vision_analyze(image_paths: list[str], api_key: str, base_url: str, model: str) -> str:
    """Qwen3-VL 分析白底图+AI模特图 → 写手 brief"""
    import urllib.request

    valid = []
    for p in image_paths[:5]:
        if not os.path.exists(p):
            continue
        try:
            with open(p, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            mime = mimetypes.guess_type(p)[0] or "image/jpeg"
            valid.append({"b64": b64, "mime": mime})
        except Exception as e:
            logger.warning(f"[generate_note] 读图失败 {p}: {e}")

    if not valid:
        logger.warning("[generate_note] 没有有效图片，视觉分析跳过")
        return ""

    content = [{"type": "text", "text": VISION_PROMPT}]
    for img in valid:
        content.append({"type": "image_url", "image_url": {"url": f"data:{img['mime']};base64,{img['b64']}"}})

    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.3,
        "max_tokens": 1024,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    def _post() -> str:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()

    try:
        return await asyncio.to_thread(_post)
    except Exception as e:
        logger.warning(f"[generate_note] 视觉分析失败: {e}")
        return ""


async def _deepseek_generate(
    product: dict,
    vision_brief: str,
    deepseek_key: str,
) -> dict:
    import urllib.request

    user_prompt = build_user_prompt(product, vision_brief if vision_brief else "无")

    body = json.dumps({
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 4096,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.deepseek.com/v1/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {deepseek_key}",
        },
    )

    def _post() -> dict:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return json.loads(data["choices"][0]["message"]["content"])

    return await asyncio.to_thread(_post)


async def rpc_generate_note(params: dict) -> dict:
    """本地跑完整链路：视觉分析（白底图实物 + AI模特图）→ DeepSeek-V4 文案生成。

    params:
      product: dict {name, category, price, style, season, material, fabric, color, sizes, gender, safety_level}
      images: list[str] — [0] 白底实物图, [1+] AI 模特穿搭图
      deepseek_key: DeepSeek API key
      vision_key: 硅基流动 API key
      vision_base_url: 硅基流动 base URL
      vision_model: 视觉模型名
    """
    product = params.get("product", {})
    images = params.get("images", [])
    deepseek_key = params.get("deepseek_key", "")
    vision_key = params.get("vision_key", "")
    vision_base_url = params.get("vision_base_url", "https://api.siliconflow.cn/v1")
    vision_model = params.get("vision_model", "Qwen/Qwen3-VL-32B-Instruct")

    if not deepseek_key:
        return {"success": False, "error": "缺少 deepseek_key"}
    if not product.get("name"):
        return {"success": False, "error": "缺少商品名称"}

    # ── 1. 选图：白底图（实物标准）+ AI 生成图（穿搭参考） ──
    white_bg_images = []   # 白底实物图
    ai_model_images = []    # AI 生成的模特穿搭图

    for img in images[:10]:
        if not os.path.exists(img):
            continue
        # 白底图：原始商品图
        white_bg_images.append(img)
        # AI 生成图：同目录下的 gpt_processed/
        ai_dir = os.path.join(os.path.dirname(img), "gpt_processed")
        if os.path.isdir(ai_dir):
            ai_files = sorted([
                os.path.join(ai_dir, f) for f in os.listdir(ai_dir)
                if os.path.splitext(f)[1].lower() in (".jpg", ".jpeg", ".png")
            ])[:3]
            ai_model_images.extend(ai_files)

    # 合并：白底图在前（让视觉模型先看到实物），AI图在后
    analyze_images = white_bg_images[:2] + ai_model_images[:3]

    if not analyze_images:
        analyze_images = [p for p in images[:5] if os.path.exists(p)]

    logger.info(f"[generate_note] 视觉分析用图: 白底{len(white_bg_images[:2])}张 + AI模特{len(ai_model_images[:3])}张")

    # ── 2. 视觉分析 ──
    vision_brief = ""
    if vision_key:
        try:
            vision_brief = await _vision_analyze(analyze_images, vision_key, vision_base_url, vision_model)
            logger.info(f"[generate_note] 视觉分析: {len(vision_brief)} chars")
        except Exception as e:
            logger.warning(f"[generate_note] 视觉分析失败: {e}")
    else:
        logger.warning("[generate_note] 无 vision_key，跳过视觉分析")

    # ── 3. DeepSeek-V4 文案生成 ──
    title, content, tags, pinned_comment = "", "", [], ""
    try:
        result = await _deepseek_generate(product, vision_brief, deepseek_key)

        title = result.get("title", "")
        content = result.get("content", "")
        tags = result.get("tags", [])
        pinned_comment = result.get("pinned_comment", "")
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]

        logger.info(f"[generate_note] 标题: {title[:40]}")
    except Exception as e:
        logger.exception("[generate_note] DeepSeek-V4 失败")
        return {"success": False, "error": f"文案生成失败: {e}"}

    # 后处理清除编造数据
    content = scrub_content(content)
    title = scrub_content(title)

    optimized = optimize_note_copy(
        product,
        {
            "title": title,
            "content": content,
            "tags": tags,
            "pinned_comment": pinned_comment,
        },
        vision_brief,
    )
    logger.info(
        "[generate_note] 文案质检: score=%s reasons=%s",
        optimized.get("quality_score"),
        optimized.get("quality_reasons", [])[:3],
    )

    return {
        "success": True,
        **optimized,
    }
