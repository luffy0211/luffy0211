"""Agent RPC: rpc_generate_note — 视觉分析+DeepSeek-V4文案生成，全在本地跑"""
import os
import sys
import base64
import json
import logging
import mimetypes

logger = logging.getLogger("agent.rpc_generate_note")

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


async def _vision_analyze(image_paths: list[str], api_key: str, base_url: str, model: str) -> str:
    """Qwen3-VL 分析图片 → 写手 brief"""
    VISION_PROMPT = """分析这张童装模特穿搭图，你是为写卖货笔记提供素材的人。按以下要点输出一段话（不要分段、不要编号）：
1. 衣服在真人身上的版型效果（宽松/合身，衣长到哪里，袖长如何）
2. 面料视觉表现（垂感、是否易皱、光泽度、厚度体感）
3. 颜色还原度（和实物可能的差异）
4. 整体穿搭氛围和适合场景
5. 搭配效果（鞋子、配饰、协调度）
用口语化但精准的中文，直接当文案素材用。"""
    import urllib.request

    valid = []
    for p in image_paths[:3]:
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
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.warning(f"[generate_note] 视觉分析失败: {e}")
        return ""


async def rpc_generate_note(params: dict) -> dict:
    """本地跑完整链路：视觉分析 + DeepSeek-V4 文案生成。

    params:
      product: dict {name, category, price, style, season, material, color, sizes}
      images: list[str] 图片路径（agent 本地路径）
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

    # ── 1. 选图：优先 AI 生成图 ──
    analyze_images = []
    for img in images[:10]:
        if not os.path.exists(img):
            continue
        # Check for AI images
        img_dir = os.path.dirname(img)
        ai_dir = os.path.join(img_dir, "gpt_processed")
        if os.path.isdir(ai_dir):
            ai_files = sorted([
                os.path.join(ai_dir, f) for f in os.listdir(ai_dir)
                if os.path.splitext(f)[1].lower() in (".jpg", ".jpeg", ".png")
            ])
            analyze_images.extend(ai_files[:3])
        if not analyze_images:
            analyze_images.append(img)

    if not analyze_images:
        analyze_images = images[:3]

    logger.info(f"[generate_note] 视觉分析用图: {len(analyze_images)} 张")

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
        import urllib.request

        # Build few-shot (same as note_copywriter)
        fewshot = _build_fewshot()
        product_text = _build_product_text(product)

        system_prompt = _SYSTEM_PROMPT
        user_prompt = f"""以下是5个童装店铺挂链接笔记的示例：

{fewshot}

现在请为以下商品写一篇小红书挂链接笔记：

{product_text}
视觉分析（AI生图穿搭效果）: {vision_brief if vision_brief else "无"}

请严格遵循系统提示里的人设和规则，以 JSON 格式输出：
{{"title": "标题", "content": "正文", "tags": ["标签1", "标签2", "标签3", "标签4", "标签5"], "pinned_comment": "置顶评论"}}"""

        body = json.dumps({
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
            "max_tokens": 2048,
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
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        result = json.loads(data["choices"][0]["message"]["content"])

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

    return {
        "success": True,
        "title": title,
        "content": content,
        "tags": tags[:5],
        "pinned_comment": pinned_comment,
    }


def _build_product_text(product: dict) -> str:
    lines = [
        f"品名: {product.get('name', '')}",
    ]
    if product.get("category"):
        cat = product["category"]
        if product.get("style"):
            cat += f" / {product['style']}"
        lines.append(f"品类: {cat}")
    if product.get("price"):
        lines.append(f"价格: {product['price']}元")
    if product.get("material"):
        lines.append(f"材质: {product['material']}")
    if product.get("color"):
        lines.append(f"颜色: {product['color']}")
    if product.get("sizes"):
        lines.append(f"尺码: {product['sizes']}")
    if product.get("season"):
        lines.append(f"季节: {product['season']}")
    return "\n".join(lines)


def _build_fewshot() -> str:
    examples = [
        {
            "product": "品名: 儿童棉麻套装\n品类: 童装/套装\n价格: 59元\n材质: 55%亚麻45%棉\n颜色: 卡其、灰绿、白色\n尺码: 90-140码\n季节: 夏季",
            "vision": "模特穿着卡其色棉麻套装在户外公园场景。上衣版型略宽松，衣长盖过裤腰。裤子松紧腰七分裤到膝盖下方。面料有亚麻纹理自然微皱，垂感中等。整体氛围休闲自然。",
            "output": {"title": "这套棉麻套装打版改了两次 主要是裤腰", "content": "第一版裤腰松紧太紧…", "tags": ["#儿童棉麻套装", "#夏季童装", "#幼儿园穿搭", "#透气童装", "#宝宝夏装"], "pinned_comment": "尺码正码。105cm/17kg穿110码刚好。"}
        },
        {
            "product": "品名: 女童碎花连衣裙\n品类: 童装/连衣裙\n价格: 79元\n材质: 纯棉府绸\n颜色: 浅粉碎花、蓝白碎花\n尺码: 90-140码\n风格: 田园\n季节: 春夏",
            "vision": "模特穿着浅粉色碎花连衣裙在户外花丛背景。A字版型自然散开，领口细木耳边。裙长到膝盖下方。纯棉府绸有微光泽和自然垂感。整体氛围甜美日常。",
            "output": {"title": "这条碎花裙上架一周返单了3次", "content": "本来只备了200条试水…", "tags": ["#女童碎花裙", "#纯棉连衣裙", "#田园风童装", "#春夏女童装", "#女宝穿搭"], "pinned_comment": "正码不偏。105cm穿110码裙长到膝盖下。"}
        },
    ]
    text = ""
    for i, ex in enumerate(examples):
        text += f"--- 示例 {i+1} ---\n输入:\n{ex['product']}\n视觉分析: {ex['vision']}\n输出:\n{json.dumps(ex['output'], ensure_ascii=False)}\n\n"
    return text


_SYSTEM_PROMPT = """你是童装店的老板，同时也是妈妈。店里的每一件衣服都是你亲手选的。

=== 你的人设 ===
- 懂面料、懂版型、懂做工。用具体数据说话（克重、支数、缩率、前裆加深几厘米）。
- 口语化但不水。会说专业术语，但马上用"说人话就是..."让顾客听懂。
- 你挂左下角链接卖这件衣服，所以更有义务把好坏都讲清楚。
- 不假装买家或素人。你就是卖家——说"我们家""这个款""店里上了"。

=== 正文结构（250-500字） ===
[P1 钩子] 从"为什么选这个款"切入。不说"今天给大家分享..."。
[P2 产品拆解] 面料/版型/尺码/做工至少覆盖3项，全部用具体数字或事实。
[P3 穿搭场景] 基于视觉分析里的穿搭效果来写，看到什么写什么。
[P4 信任收尾] 一个真实的注意事项（洗护/搭配限制/面料特性/颜色选择建议）+ 自然提及左下角链接。

=== 标题 8-20字，标签 4-5个，置顶评论 25-50字含尺码参考 ===

=== 绝对禁止 ===
闭眼入/无脑入/手慢无/YYDS/绝绝子/天花板/封神/神仙/宝藏/超级软糯/宝妈必备/精工细作/匠心之作/完美无缺/强烈推荐"""
