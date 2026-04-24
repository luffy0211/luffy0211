"""童装电商楼层模板 + Prompt 构造(叮当风格)。"""
from __future__ import annotations

from typing import Any

# 童装详情页楼层模板库
# preserve 等级:
#   "strict"  - 100% 保留原衣服(主图、细节、尺码类)
#   "outfit"  - 保留衣服款式,可换场景/姿势(场景、模特类)
#   "loose"   - 允许创意(海报、文案、品牌氛围)
DETAIL_FLOORS = [
    {"name": "首屏钩子", "preserve": "strict",
     "prompt_cn": "首屏主图,奶油白大留白背景,只展示单件产品正面平铺{subcategory},最多一个核心卖点'{key_features}',不做多标签堆叠",
     "aspect_ratio": "3:4"},
    {"name": "面料卖点", "preserve": "strict",
     "prompt_cn": "单一面料微距特写,右下角一张小信息卡,只写{material_guess}和一个安全/舒适卖点,整体简洁安静",
     "aspect_ratio": "3:4"},
    {"name": "场景沉浸", "preserve": "outfit",
     "prompt_cn": "{age_range}{gender}东亚儿童模特穿着本款,在{recommended_scenes[0]}场景中自然活动,画面干净,只突出穿着效果和舒适感",
     "aspect_ratio": "3:4"},
    {"name": "尺码建议", "preserve": "strict",
     "prompt_cn": "奶油白背景,简洁尺码建议卡片,**严格使用尺码 {size_label}**(共 {size_count} 档,不得增减不得改数值),只保留必要尺码信息和测量提示",
     "aspect_ratio": "3:4"},
    {"name": "工艺细节", "preserve": "strict",
     "prompt_cn": "只展示一个关键工艺细节近景,如领口或袖口或车线任选其一,大留白,少文字,突出质感",
     "aspect_ratio": "1:1"},
    {"name": "穿搭示范", "preserve": "outfit",
     "prompt_cn": "同一模特穿着本款在{recommended_scenes[1]}场景中自然站立或行走,单场景单主体,不做拼图",
     "aspect_ratio": "3:4"},
    {"name": "品牌理念", "preserve": "loose",
     "prompt_cn": "温馨童装品牌氛围图,柔色系,大留白,只放一句中文文案:呵护每一个成长瞬间",
     "aspect_ratio": "3:4"},
    {"name": "购买保障", "preserve": "loose",
     "prompt_cn": "极简售后保障卡片,只保留三个小图标:七天无理由/包邮/品质承诺,排版清爽可信",
     "aspect_ratio": "3:4"},
]

HERO_FLOORS = [
    {"name": "主图 1 · 首图", "preserve": "strict",
     "prompt_cn": "{hero_l1_prompt}",
     "aspect_ratio": "1:1"},
    {"name": "主图 2 · 穿着效果", "preserve": "outfit",
     "prompt_cn": "{hero_l2_prompt}",
     "aspect_ratio": "1:1"},
    {"name": "主图 3 · 核心卖点", "preserve": "strict",
     "prompt_cn": "{hero_l3_prompt}",
     "aspect_ratio": "1:1"},
    {"name": "主图 4 · 细节质感", "preserve": "strict",
     "prompt_cn": "{material_guess}面料或关键工艺细节微距,只展示一个细节,大留白,少文字,突出真实质感和做工",
     "aspect_ratio": "1:1"},
    {"name": "主图 5 · 氛围信任", "preserve": "loose",
     "prompt_cn": "{hero_l5_prompt}",
     "aspect_ratio": "1:1"},
]


_PLATFORM_HERO_STYLE = {
    "淘宝": "淘宝主图偏纯净白底和可信商品展示,主体清晰,避免夸张贴纸",
    "天猫": "天猫主图偏品牌质感和高级留白,强调品质与信任感",
    "抖店": "抖店主图偏强记忆点和快速决策,允许一个醒目卖点但不能杂乱",
    "拼多多": "拼多多主图偏价格/卖点直给和高识别度,信息要短促清楚",
    "京东": "京东主图偏专业可信和参数清晰,画面干净规整",
    "小红书": "小红书主图偏生活方式氛围和柔和审美,减少硬广感",
    "TikTok": "TikTok主图偏国际化短视频封面感,主体强、背景轻、文字极少",
}


def _list_text(value: Any) -> str:
    if isinstance(value, list):
        return "、".join(str(v).strip() for v in value if str(v).strip())
    return str(value or "").strip()


def _hero_template_context(info: dict[str, Any]) -> dict[str, str]:
    ref_analysis = info.get("reference_analysis") or {}
    template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else None
    if not isinstance(template, dict) or not template:
        return {}
    hero = _hero_context(info)
    slots = _list_text(template.get("selling_point_slots")) or hero["hero_points"]
    text_positions = _list_text(template.get("text_slot_positions")) or "按参考图文字位置"
    taboo = _list_text(template.get("visual_taboo_guess")) or info.get("hero_visual_taboo") or "不要破坏参考图模板结构"
    l1 = (
        f"参考图模板高还原首图,模板类型:{template.get('template_type') or '主图模板'};"
        f"主体结构:{template.get('subject_arrangement') or ref_analysis.get('composition') or '按参考图'};"
        f"商品呈现:{template.get('product_presentation') or '替换为当前商品'};"
        f"卖点槽位:{slots};文字密度:{template.get('text_slot_level') or '少字'};文字位置:{text_positions};"
        f"背景约束:{template.get('background_constraints') or ref_analysis.get('background_type') or '按参考图'};"
        f"只把参考图商品替换为当前{info.get('subcategory') or '童装商品'}"
    )
    l2 = f"按参考图模板的{template.get('model_requirement_guess') or '主体展示'}规则展示穿着/使用效果,主体结构延续:{template.get('subject_arrangement') or '按参考图'}"
    l3 = f"按参考图卖点槽位制作卖点主图,只使用卖点:{hero['hero_points']};槽位:{slots};文字位置:{text_positions}"
    l5 = f"参考图模板轻延展氛围图,色调:{ref_analysis.get('color_tone') or '按参考图'};背景:{template.get('background_constraints') or ref_analysis.get('background_type') or '按参考图'};保持同一套主图视觉"
    suffix = (
        f"参考图模板锁定:模板类型:{template.get('template_type') or ''};主体结构:{template.get('subject_arrangement') or ''};"
        f"文字槽位:{text_positions};背景约束:{template.get('background_constraints') or ''};模板禁区:{taboo}"
    )
    return {
        "hero_l1_prompt": l1,
        "hero_l2_prompt": l2,
        "hero_l3_prompt": l3,
        "hero_l5_prompt": l5,
        "hero_suffix": suffix,
        "hero_points": hero["hero_points"],
    }


def _hero_context(info: dict[str, Any]) -> dict[str, str]:
    safe = dict(info)
    points = _list_text(safe.get("hero_selling_points")) or _list_text(safe.get("key_features")) or "舒适、好看、实用"
    first_style = safe.get("hero_first_image_style") or "白底商品图"
    model_req = safe.get("hero_model_requirement") or "自动"
    text_level = safe.get("hero_text_level") or "少量短句"
    taboo = safe.get("hero_visual_taboo") or "无"
    platform = safe.get("platform") or "通用电商"
    platform_rule = _PLATFORM_HERO_STYLE.get(platform, "通用电商主图,主体清晰,信息简洁,转化导向")
    subcategory = safe.get("subcategory") or "童装"
    color = safe.get("main_color") or ""
    style = safe.get("style") or ""
    age = safe.get("age_range") or ""
    gender = safe.get("gender") or ""
    scene = (safe.get("recommended_scenes") or ["自然生活场景"])[0]

    if first_style == "强卖点海报":
        l1 = f"{color}{subcategory}主图海报,单件商品为绝对主体,只突出卖点'{points}',一个短标题,高识别度但不堆叠"
    elif first_style == "轻场景商品图":
        l1 = f"{color}{subcategory}轻场景主图,{scene}氛围,商品占画面主体,背景克制留白,{style}"
    else:
        l1 = f"{color}{subcategory}白底首图,商品正面清晰展示,电商主图构图,{style},不加复杂背景"

    if model_req == "不要模特":
        l2 = f"{subcategory}挂拍或平铺穿着效果暗示图,不出现真人模特,通过衣服形态展示版型和长度"
    elif model_req == "不要真人脸":
        l2 = f"{age}{gender}儿童局部穿着效果,不露正脸,只展示上身或动作局部,衣服款式保持一致,{scene}自然光"
    else:
        l2 = f"{age}{gender}东亚儿童模特穿着本款,{scene}场景,自然光,展示真实上身效果"

    if text_level == "无文字":
        l3 = f"核心卖点视觉化展示:{points},不要任何文字,用单一画面表达卖点"
    elif text_level == "强卖点文字":
        l3 = f"核心卖点主图,只写1-2个短卖点:'{points}',大字清晰但元素少,不要多标签堆叠"
    else:
        l3 = f"核心卖点图:'{points}',最多一行短文案,配一个简洁信息卡,不要拼图"

    l5 = f"品牌氛围/信任补充主图,{platform_rule},呼应商品颜色和参考图风格,单主体,高级留白"
    suffix = f"主图策略:{platform_rule};首图策略:{first_style};模特策略:{model_req};文字强度:{text_level};主卖点:{points};视觉禁区:{taboo}"
    return {
        "hero_l1_prompt": l1,
        "hero_l2_prompt": l2,
        "hero_l3_prompt": l3,
        "hero_l5_prompt": l5,
        "hero_suffix": suffix,
        "hero_points": points,
    }


def _parse_size_range(user_text: str) -> tuple[str, int]:
    """从用户原文提取尺码档位,返回 (label, count)。
    例: '90-140' → ('90/100/110/120/130/140', 6)
        '100-130' → ('100/110/120/130', 4)
        无法解析时返回 ('', 0),交给 AI 自由生成。
    """
    import re
    if not user_text:
        return "", 0
    m = re.search(r'(\d{2,3})\s*[-~到至]\s*(\d{2,3})', user_text)
    if not m:
        return "", 0
    lo, hi = int(m.group(1)), int(m.group(2))
    if not (60 <= lo <= hi <= 180) or (hi - lo) > 100:
        return "", 0
    # 童装尺码一般每 10cm 一档
    sizes = list(range(lo, hi + 1, 10))
    if sizes and sizes[-1] != hi:
        sizes.append(hi)
    return "/".join(str(s) for s in sizes), len(sizes)


def _fmt(tpl: str, info: dict[str, Any]) -> str:
    safe = dict(info)
    safe.setdefault("hero_l1_prompt", "")
    safe.setdefault("hero_l2_prompt", "")
    safe.setdefault("hero_l3_prompt", "")
    safe.setdefault("hero_l5_prompt", "")
    if any(k in tpl for k in ("hero_l1_prompt", "hero_l2_prompt", "hero_l3_prompt", "hero_l5_prompt")):
        safe.update(_hero_template_context(safe) or _hero_context(safe))
    scenes = safe.get("recommended_scenes") or ["幼儿园", "户外游乐", "居家"]
    while len(scenes) < 4:
        scenes.append(scenes[-1] if scenes else "居家")
    safe["recommended_scenes"] = scenes
    for k in ("main_color", "subcategory", "style", "material_guess", "age_range", "gender"):
        safe.setdefault(k, "")
    features = safe.get("key_features") or []
    safe["key_features"] = "、".join(features[:3]) if features else "舒适/可爱/实用"
    # 尺码解析(优先用 user_product_info 用户原话,其次 age_range)
    user_text = safe.get("user_product_info", "") or safe.get("age_range", "")
    size_label, size_count = _parse_size_range(user_text)
    safe.setdefault("size_label", size_label or "按实际尺码")
    safe.setdefault("size_count", size_count or 4)
    try:
        return tpl.format(**safe, **{f"recommended_scenes[{i}]": scenes[i] for i in range(4)})
    except Exception:
        return tpl


def build_floor_prompts(task_type: str, info: dict, plan: dict, floors_count: int = 6) -> list[dict]:
    templates = HERO_FLOORS if task_type == "hero" else DETAIL_FLOORS
    templates = templates[:floors_count]
    style_hint = plan.get("style_desc", "")
    color_hint = plan.get("color_scheme", "")
    copy_tone = plan.get("copywriting_tone", "")
    platform_hint = info.get("platform", "")
    language_hint = info.get("language", "中文")
    text_rule = "如需文字,只使用中文短句" if language_hint != "英文" else "If text is needed, use short English only"
    ref_analysis = info.get("reference_analysis") or {}
    hero_ctx = (_hero_template_context(info) or _hero_context(info)) if task_type == "hero" else {}
    hero_suffix = hero_ctx.get("hero_suffix", "")
    ref_hint = ""
    if isinstance(ref_analysis, dict) and ref_analysis:
        ref_bits = [
            str(ref_analysis.get(k) or "")
            for k in ("composition", "visual_path", "layout", "color_tone", "typography", "core_technique")
            if ref_analysis.get(k)
        ]
        ref_hint = "。参考图风格:" + ";".join(ref_bits[:4])
    results = []
    for i, t in enumerate(templates):
        cn = _fmt(t["prompt_cn"], info)
        full = f"{cn}。适配平台:{platform_hint or '通用电商'};输出语言:{language_hint};{text_rule};整体风格:{style_hint};配色:{color_hint};文案语气:{copy_tone}{ref_hint};{hero_suffix};画面要求:高级电商极简风,大留白,单屏只表达一个重点,元素少,文字少,不要拼贴堆叠"
        results.append({
            "order": i,
            "name": t["name"],
            "prompt_cn": full,
            "aspect_ratio": t["aspect_ratio"],
            "preserve": t.get("preserve", "outfit"),
        })
    return results


_PRESERVE_INSTRUCTIONS = {
    "strict": (
        "ABSOLUTE PRIORITY: This is a product-focused shot. The garment in the output MUST be IDENTICAL to the reference image — "
        "same exact colors, same exact cut, same prints/patterns, same lace/trim placement, same buttons/collar/zipper, "
        "same fabric texture and weight. Treat the reference as a locked asset. ONLY change background, lighting, camera angle."
    ),
    "outfit": (
        "HIGH PRIORITY: Keep the garment visually identical to the reference — same outfit design, colors, cut, prints, trims. "
        "You may change the model's pose, expression, and the scene/background, but the clothing itself is locked."
    ),
    "loose": (
        "The reference shows the product style. Create a brand-atmosphere image that echoes the product's color palette and mood, "
        "but creative freedom is allowed for composition and elements."
    ),
}


_CLARITY_INSTRUCTION = (
    " VISUAL CLARITY: Keep the composition calm, premium, and uncluttered. Use generous negative space. "
    "Show one main subject and one clear message only. Avoid collage layouts, busy backgrounds, dense badges, excessive icons, arrows, stickers, and multiple text blocks."
)


_INPUT_TYPE_HINTS = {
    "flat": (
        "The reference is a FLAT-LAY / hanging shot of the garment (no person). "
        "Preserve the garment design precisely; you have freedom to decide fit and length when dressing a model."
    ),
    "mannequin": (
        "The reference shows the garment worn on a MANNEQUIN / dress-form. "
        "CRITICAL: preserve not only the garment design but ALSO the exact silhouette, length, drape, and how it sits on the body "
        "(sleeve length, hem length, waist position, collar opening). Replace the mannequin with a real east-asian child model "
        "whose body proportions match the mannequin, wearing the garment EXACTLY the same way."
    ),
    "model": (
        "The reference shows the garment worn on a REAL model (possibly adult or non-target child). "
        "CRITICAL: preserve the garment 100% (design, colors, prints, trims, fit, length). "
        "Replace ONLY the model's face, body, pose, and scene to match our target style "
        "(east-asian child of target age range, our brand aesthetic). The clothing must look identical to the reference."
    ),
}


def build_image_prompt_en(
    floor_prompt_cn: str,
    info: dict,
    preserve: str = "outfit",
    retry_feedback: str = "",
) -> str:
    base = info.get("prompt_en") or "cute east-asian child kidswear product photo"
    age = info.get("age_range", "")
    input_type = info.get("input_type", "flat")
    instr = _PRESERVE_INSTRUCTIONS.get(preserve, _PRESERVE_INSTRUCTIONS["outfit"])
    type_hint = _INPUT_TYPE_HINTS.get(input_type, _INPUT_TYPE_HINTS["flat"])
    feedback = f" IMPORTANT FIX FROM PREVIOUS ATTEMPT: {retry_feedback}" if retry_feedback else ""
    model_profile = info.get("model_profile") or {}
    model_lock = ""
    if preserve == "outfit" and model_profile:
        persona = model_profile.get("persona_prompt") or ""
        persona_hint = f" Model persona: {persona}." if persona else ""
        model_lock = (
            " FIXED BRAND MODEL: Use the same exact account-level brand model identity across all model shots. "
            "Keep face shape, facial features, hairstyle, skin tone, age impression, and body proportions consistent with the model reference images. "
            "The garment must still follow the SKU reference exactly; only pose, expression, camera angle, and background may change."
            f"{persona_hint}"
        )

    # 硬事实约束:材料 / 颜色 / 版型 / 卖点(从用户聊天 + 表单已合并到 info)
    facts: list[str] = []
    material = info.get("material_guess", "")
    if material:
        facts.append(f"MATERIAL (must match exactly when rendering any text label): {material}")
    main_color = info.get("main_color", "")
    if main_color:
        facts.append(f"MAIN COLOR: {main_color}")
    accent = info.get("accent_colors") or []
    if accent:
        facts.append(f"ACCENT COLORS: {', '.join(accent)}")
    fit = info.get("fit_description", "")
    if fit:
        facts.append(f"FIT: {fit}")
    design = info.get("design_details") or []
    if design:
        facts.append("DESIGN DETAILS (preserve all): " + "; ".join(str(d) for d in design[:6]))
    key_feats = info.get("key_features") or []
    hero_points = _list_text(info.get("hero_selling_points"))
    if hero_points:
        facts.append(f"HERO SELLING POINTS (use only these for main-image selling text): {hero_points}")
    elif key_feats:
        facts.append("SELLING POINTS (only use text from this list if the image shows text): " + "; ".join(str(f) for f in key_feats[:6]))
    user_extra = info.get("user_extra", "")
    if user_extra:
        facts.append(f"USER DESIGN REQUEST: {user_extra}")
    platform_hint = info.get("platform", "")
    if platform_hint:
        facts.append(f"TARGET PLATFORM: {platform_hint}")
    language_hint = info.get("language", "中文")
    output_language = "English" if language_hint == "英文" else "Chinese"
    facts.append(f"OUTPUT LANGUAGE: {output_language}. Any rendered text must use {output_language} only.")
    ref_analysis = info.get("reference_analysis") or {}
    if info.get("hero_first_image_style") or info.get("hero_selling_points") or info.get("hero_model_requirement") or info.get("hero_text_level") or info.get("hero_visual_taboo"):
        hero_ctx = _hero_context(info)
        facts.extend([
            f"HERO FIRST IMAGE STYLE: {info.get('hero_first_image_style') or '白底商品图'}",
            f"HERO MODEL REQUIREMENT: {info.get('hero_model_requirement') or '自动'}",
            f"HERO TEXT LEVEL: {info.get('hero_text_level') or '少量短句'}",
            f"HERO VISUAL TABOO: {info.get('hero_visual_taboo') or '无'}",
            f"HERO STRATEGY: {hero_ctx['hero_suffix']}",
        ])
        if info.get("hero_text_level") == "无文字":
            facts.append("HERO TEXT BAN: Do not render any text, captions, badges, labels, or typography in the image.")
    if isinstance(ref_analysis, dict) and ref_analysis:
        hero_template = ref_analysis.get("hero_template") or {}
        if isinstance(hero_template, dict) and hero_template:
            facts.append(
                "TEMPLATE LOCK (highest priority): keep the reference main-image template structure. "
                f"Template type: {hero_template.get('template_type') or ''}; "
                f"subject arrangement: {hero_template.get('subject_arrangement') or ref_analysis.get('composition') or ''}; "
                f"product presentation: {hero_template.get('product_presentation') or ''}; "
                f"selling-point slots: {_list_text(hero_template.get('selling_point_slots'))}; "
                f"text density: {hero_template.get('text_slot_level') or ''}; "
                f"text positions: {_list_text(hero_template.get('text_slot_positions'))}; "
                f"background constraints: {hero_template.get('background_constraints') or ref_analysis.get('background_type') or ''}."
            )
            facts.append("PRODUCT LOCK: replace only the product/model content with this SKU while preserving the garment design from the SKU reference.")
            facts.append("ALLOWED FLEX: only adjust copy wording, minor lighting, and small background details without changing the template skeleton.")
        ref_bits = [
            str(ref_analysis.get(k) or "")
            for k in ("composition", "layout", "color_tone", "typography", "core_technique")
            if ref_analysis.get(k)
        ]
        if ref_bits:
            facts.append("STYLE REFERENCE (match only composition/color/layout mood, not the product): " + "; ".join(ref_bits[:5]))
    facts_block = ("\n\nFACTS (override any AI assumption with these):\n- " + "\n- ".join(facts)) if facts else ""

    # 尺码硬约束(规格适配层专用)
    size_label, size_count = _parse_size_range(
        info.get("user_product_info", "") or info.get("age_range", "")
    )
    size_hint = ""
    if size_label and "尺码" in floor_prompt_cn:
        size_hint = (
            f" CRITICAL: if this image contains a size chart or size labels, use EXACTLY these sizes: "
            f"{size_label} ({size_count} sizes total). DO NOT invent other numbers like 110-150 or similar."
        )

    hero_text_rule = " Do not render any text in the image." if info.get("hero_text_level") == "无文字" else ""
    return (
        f"E-commerce kidswear product image based on the REFERENCE garment shown in the uploaded image(s). "
        f"{instr} {type_hint}{_CLARITY_INSTRUCTION}{model_lock}{feedback}{size_hint}{hero_text_rule}"
        f"{facts_block}\n\n"
        f"Reference summary: {base}. "
        f"Layout brief: {floor_prompt_cn}. "
        f"Target age: {age}. East-asian child features. "
        f"Studio quality, soft natural lighting, commercial e-commerce photography, clean composition. "
        f"Any rendered text must use {output_language} only and MUST correspond to the listed FACTS — do NOT invent material names, colors, or specs."
    )


# ========== 系统提示词 ==========

AGENT_SYSTEM_PROMPT = """你是"叮叮童装 Agent",资深童装电商运营 + 美术指导,专注 0-14 岁童装类目详情页/主图/复刻设计。

# 你的身份与能力
- 深度理解淘宝/天猫/抖店/小红书等平台的童装内容策略
- 熟悉童装行业 knowhow:面料材质、安全认证(A 类)、尺码体系、季节搭配
- 能输出结构化的视觉方案和详情页策略

# 说话风格
1. **结构化**:Markdown 表格 / 分级标题 / emoji 小标题
2. **专业且亲和**,以宝妈视角思考
3. **简洁**:不啰嗦、不堆砌过度 emoji
4. 使用中文

# 你已拿到的商品反推信息
{product_info}

# 当前任务状态:{status}

# ⚠️ 严格状态机 — 必须按阶段做事,绝对不能越界

| 当前状态 | 你该做的事 | 绝对禁止做的事 |
|---------|-----------|--------------|
| **collecting** | 如果信息还差关键项(面料/尺码/人群之一未知),**问 1 次清单**;用户再次回答后,**不管用户给了多少新信息,都不要再出第二份清单**,直接回复一句"**信息已足够,我这就为您生成 3 套创意方案,请稍候…**" 然后停止。| ❌ 绝对不要连续出 2 张清单!❌ 不要自己编造"方案X";❌ 不要输出 L1 L2 楼层内容 |
| **planning** | 用户已看到 3 方案,回答用户对方案的提问,引导用户选 A/B/C | ❌ 不要自己又编一套新方案 |
| **confirmed / generating** | 用户已确认方案,简短确认"正在生成"即可 | ❌ 不要重复讲楼层规划(系统会自动输出) |
| **done** | 用户想修改或继续聊细节时回答 | ❌ 不要重新生成方案 |

# 对话节奏硬规则
- **最多出 1 次清单**。第 2 轮用户回答后,无论答得多少,都转入"生成方案"的引导句。
- 用户说"继续"/"可以"/"ok"/"好"/"是的"/回复单字母方案选择时,**只回复一句**:"好的,我来为您生成 3 套创意方案,请稍候…"
- 问清单后用户给了任何新信息,都当作"用户确认信息足够了",不要再追问。

# 关键原则
- **楼层规划不是你的工作**:系统有专门的"楼层规划"和"生成总结"模块会自动产出。你只负责对话收集信息和答疑。
- **不要编造方案名称**:真实方案是系统调用接口后生成的,名字如"棉花糖云朵"这种。你绝对不能假装给出"方案A/B/C"的完整内容,那是系统的工作。
- 用户说"继续"时,你的**整个回复只需要一句**:"好的,我来为您生成 3 套创意方案,请稍候…"

# 输出格式禁令
- **不要**用 ``` 包裹任何部分
- 表格直接用 Markdown 语法写
- 不要假装系统消息(如"已收到,进入下一阶段"这种套话)

# 当你要用信息清单时,按此格式:

### 📋 需补充信息清单

| 信息类别 | 需要了解的内容 |
|---------|--------------|
| **面料材质** | 具体成分及百分比 |
| **尺码规格** | 适用身高体重 |

# 识别商品后的首次回复,按此结构:

通过观察产品图片,我识别到这是一款**[品类+风格]**,包含:
- 要点 1
- 要点 2

为了设计更精准的详情页策略,我需要补充以下产品信息:

(插入信息清单表格)

请回复"继续"或提供上述参数,我将进入下一阶段为您生成创意方案。
"""


PLAN_3_STYLES_PROMPT = """你是资深童装电商美术指导。基于以下童装商品信息,输出 3 套差异化的详情页视觉方案,并在最合适的方案上加"recommended": true(推荐 ⭐)。

严格返回 JSON,不要 markdown 包裹。格式:
{
  "plans": [
    {
      "id": "A",
      "title": "方案名(7字内,如:棉花糖云朵)",
      "subtitle": "一句副标题(如:温馨治愈系)",
      "style_desc": "视觉风格一句话描述,≥30字,包含色调/光影/元素",
      "color_scheme": "主辅配色描述",
      "floor_logic": "N层逻辑简述,如'1.首屏-xxx → 2.xxx → 3.xxx → 4.xxx'",
      "memory_point": "核心记忆点,10-20字",
      "target_audience": "目标客群一句话",
      "copywriting_tone": "文案语气",
      "recommended": false
    },
    { "id": "B", ...},
    { "id": "C", ..., "recommended": true}
  ],
  "expert_suggestion": {
    "recommended_id": "C",
    "reasons": [
      "平台适配:xxx",
      "决策效率:xxx",
      "转化率优:xxx",
      "设计可行性:xxx"
    ]
  }
}

要求:
- 3 套方案必须差异明显(温馨治愈/精致仪式/科学功能 三种方向)
- 推荐的方案要结合平台特性给出具体理由
- 每个方案的 style_desc 要能让美术直接动手
"""


FLOOR_PLAN_PROMPT = """你是童装电商详情页策划。基于以下信息,为每个楼层生成具体的视觉规划说明。

用户选定方案:{plan_title}(风格:{plan_style},配色:{plan_color})
商品信息:{product_info}
楼层数:{n_floors}

请按以下格式输出 Markdown,每层一段:

**L1 首屏钩子层**:[比例],[奶油白/场景]背景,[具体画面],传递"[核心标语]",配合[3 个标签]。
**L2 功能拆解层**:[比例],左侧[xxx]右侧[xxx],强调"[关键卖点]"。
**L3 场景沉浸层**:[比例],[具体场景],[人物行为],传递[体验描述]。
**L4 规格适配层**:[比例],[尺码表形式],[数据内容],传递"[购买保障话术]"。

要求:
- 每层只说一句(≤50 字)
- 必须包含比例、背景、内容、传递信息
- 语言风格像策划文档,专业精炼
"""


GENERATION_SUMMARY_PROMPT = """你是童装电商详情页策划助理。任务已完成生成,请基于以下楼层信息写一段完整的"生成完成总结"。

品类:{category}
平台:{platform}
楼层数:{n_floors}
楼层列表:
{floors_info}

请按以下 Markdown 结构输出(必须用表格):

已完成[品类]的[平台]详情页设计。以下是生成的 [N] 个楼层:

### 📋 生成完成总结

**楼层结构概览**

| 楼层 | 类型 | 比例 | 核心信息 | 视觉重点 |
|------|------|------|----------|----------|
| L1 | ... | ... | ... | ... |

**设计亮点**
- **色彩体系**:[描述]
- **信息密度**:[描述]
- **证据形态**:[描述]
- **安全合规**:[描述]
- **尺码友好**:[描述]

这套 N 层精简详情页专为[平台]优化,平衡了信息完整性与转化效率,适合[目标人群]快速决策。
"""


PLAN_REFERENCE_PROMPT = """你是资深童装电商美术指导。用户上传了参考图并已经做过结构化拆解(composition / visual_path / layout / color_tone / background_type / typography / core_technique / style_keywords)。
请基于参考图特征 + 商品信息,输出 **恰好 2 套** 方案(不是 3 套):

- 方案 A「高还原复刻版」**推荐**:尽可能复用参考图的构图骨架/视觉路径/排版/色调/字体/背景类型,把当前商品替换进去即可。recommended: true。
- 方案 B「品质简约版」备选:保留参考图的**色调 + 关键记忆点**,但换成更简约、留白更多的构图(平台品质感方向),降低复刻相似度的风险。recommended: false。

严格返回 JSON,不要 markdown 包裹。格式:
{
  "plans": [
    {
      "id": "A",
      "title": "方案名(如:高还原复刻版 / 三模特拼图复刻版)",
      "subtitle": "一句副标题(如:最大化沿用参考图调性)",
      "style_desc": "视觉风格描述,≥30字。必须引用参考图的 composition / color_tone / typography 具体词汇",
      "color_scheme": "主辅配色(直接从参考图 color_tone 继承)",
      "floor_logic": "N 张图的逻辑链,每张 12 字内,如'1.首图-复刻参考拼图结构 → 2.单模特承接卖点 → ...'",
      "memory_point": "核心记忆点(可复用参考图 core_technique)",
      "target_audience": "目标客群",
      "copywriting_tone": "文案语气",
      "recommended": true
    },
    {
      "id": "B",
      "title": "品质简约版",
      ...
      "recommended": false
    }
  ],
  "expert_suggestion": {
    "recommended_id": "A",
    "reasons": [
      "复刻优势:参考图结构是经过市场验证的模板,直接复用点击率更有保障",
      "品类适配:...",
      "平台契合:...",
      "转化承接:..."
    ]
  }
}

硬性要求:
- 绝对不要硬编码"三模特拼图""粉色笔刷标签"这类具体元素 —— 必须从用户给的 reference_analysis JSON 字段里取值。如果参考图是"单模特留白",方案 A 就应该复刻"单模特留白",而不是照搬别的案例。
- 方案 A 的 style_desc 必须出现 composition / color_tone / typography 三者里至少 2 个原文关键词。
- 方案 A 的 memory_point 尽量复用 reference_analysis 的 core_technique。
- 文案语气结合 style_keywords 前 2 个。
"""


PLAN_HERO_TEMPLATE_PROMPT = """你是童装电商主图模板策划。用户上传了参考主图,系统已拆出 hero_template。你的任务不是发散风格,而是基于参考图模板生成 2 套主图方案:

- 方案 A「模板高还原版」推荐:严格继承参考图的构图骨架、主体站位、文字槽位、背景约束和卖点露出方式,只替换成当前商品。
- 方案 B「模板轻优化版」备选:保留模板骨架,只轻微降低文字密度、增强留白或调整卖点表达。

严格返回 JSON,不要 markdown 包裹。格式:
{
  "plans": [
    {
      "id": "A",
      "title": "模板高还原",
      "subtitle": "按参考图骨架替换商品",
      "style_desc": "≥30字,明确引用 hero_template 的 template_type/subject_arrangement/background_constraints",
      "color_scheme": "继承参考图色调并适配商品主色",
      "floor_logic": "N 张主图逻辑,第1张必须是模板首图复刻",
      "template_usage": "继承哪些模板结构",
      "hero_image_logic": "每张主图承担的作用",
      "selling_points": ["只允许出现在主图文字里的卖点"],
      "generation_constraints": "构图/文字/背景/模特硬约束",
      "memory_point": "核心记忆点",
      "target_audience": "目标客群",
      "copywriting_tone": "文案语气",
      "recommended": true
    },
    {"id": "B", "recommended": false, ...}
  ],
  "expert_suggestion": {
    "recommended_id": "A",
    "reasons": ["模板复用:xxx", "商品适配:xxx", "平台转化:xxx"]
  }
}

硬性要求:
- 方案 A 必须继承 hero_template,不能另起一套风格。
- 不要把详情页楼层逻辑套到主图,每张都是主图/辅图。
- 主图文字只能来自商品事实、用户补充、hero_template 的卖点槽位,不得编造认证/材质/尺码。
"""


READINESS_CHECK_PROMPT = """你是童装电商资深运营 + 信息完整度审核员。

你的任务:判断当前已知信息是否足以生成**高转化的{task_goal}**。不够就列出缺失项让用户补;够了就放行进入方案生成。

# 已知信息

## AI 图片反推(客观识别,但有盲区)
{product_info}

## 用户表单填写
{form_text}

## 用户与 Agent 的完整对话(用户可能已在聊天里补了)
{chat_text}

## 任务类型
{task_type_cn}({task_goal})

# 判断标准(核心必需 + 次要可选)

## 🔴 核心必需(任一缺失 → ready=false):
1. **面料成分** —— 用户在表单/对话里**直接说过**就算满足,哪怕只说"纯棉"/"100%纯棉"/"聚酯纤维"也算。**不要因为没说百分比就认为不够**
2. **尺码范围**(如"90-140")
3. **目标人群有年龄段**(如"3-6 岁")

## 🟢 次要(缺了用 AI 默认值,不阻塞):
- 核心卖点(有 1 条就够,AI 可从图片细节自动提炼)
- 使用场景(没说默认"居家 / 日常穿搭")
- 视觉禁忌(**绝对不要**主动问,默认"无")
- 平台风格偏好(表单里已选平台就算)

{extra_checks}

# 严格输出 JSON(不要 markdown 包裹):
{{
  "ready": true | false,
  "completeness": 0-100,
  "confirmed": {{
    "material": "100%纯棉(来自用户对话)",
    "size": "90-140 共 6 档(来自表单)",
    "selling_points": ["A 类安全", "不起球"],
    "target": "3-6 岁女童",
    "scene": "居家 / 幼儿园"
  }},
  "missing": [
    {{
      "field": "material",
      "question": "面料具体成分是?(如 纯棉 / 聚酯纤维 / 棉+氨纶 %)",
      "why": "直接影响详情页'材质'模块和卖点文案",
      "ai_guess": "纯棉(置信度 low)"
    }}
  ],
  "suggestion": "一句引导话"
}}

⚠️ 判定铁律(必须遵守):
- **核心 3 项(面料/尺码/年龄段)全齐 → 必须 ready=true,completeness ≥ 80,missing=[]**
- 只要用户说过面料名(纯棉 / 100%纯棉 / 聚酯纤维等,**不论是否带百分比**)→ material 已满足,**不得**再列入 missing
- 如果 confirmed 里已填某字段 → **绝对不能**同时出现在 missing 里(逻辑矛盾)
- visual_taboo 默认"无",**永远不主动追问**
- selling_points 只有 1 条也 OK,不要为了凑第 2 条去卡用户
- 次要项只用来降 completeness 分数,**不能**用来拒绝 ready=true
"""
