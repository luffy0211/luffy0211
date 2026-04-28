"""童装电商楼层 Prompt 构造入口（slim 版）。

拆分模块说明：
  floor_templates.py  — 楼层模板数据、平台风格映射
  prompt_rules.py     — 风险评分、安全模式应用、文本工具
  hero_context.py     — 主图 hero context 构造
  system_prompts.py   — LLM 系统提示词常量
"""
from __future__ import annotations

import re
from typing import Any

# ── 从子模块重新导出，保持向后兼容 ──────────────────────────────────────────
from services_v2.floor_templates import (  # noqa: F401
    DETAIL_FLOORS,
    HERO_FLOORS,
    _FLATLAY_FLOORS,
    _FLATLAY_FLOORS_SINGLE,
    _HANGER_FLOORS,
    FLATLAY_ONLY_FLOORS,
    FLATLAY_FLOORS_BY_VARIANT,
    _FLATLAY_SCENE_EN,
    _PLATFORM_HERO_STYLE,
)
from services_v2.prompt_rules import (  # noqa: F401
    _list_text,
    _normalize_marketing_text,
    _compressed_points,
    score_floor_generation_risk,
    _apply_prompt_mode,
)
from services_v2.hero_context import (  # noqa: F401
    _hero_context,
    _hero_template_context,
    _hero_text_slots_block,
)
from services_v2.system_prompts import (  # noqa: F401
    AGENT_SYSTEM_PROMPT,
    PLAN_HERO_STYLES_PROMPT,
    PLAN_3_STYLES_PROMPT,
    FLOOR_PLAN_PROMPT,
    GENERATION_SUMMARY_PROMPT,
    PLAN_REFERENCE_PROMPT,
    PLAN_HERO_TEMPLATE_PROMPT,
    SUGGESTION_SCHEMA_PROMPT,
    HERO_SUGGESTION_RULES,
    DETAIL_SUGGESTION_RULES,
    REPLICA_SUGGESTION_RULES,
    READINESS_CHECK_PROMPT,
    build_dynamic_suggestion_prompt,
)

# ── 尺码解析 ─────────────────────────────────────────────────────────────────

def _parse_size_range(user_text: str) -> tuple[str, int]:
    """从用户原文提取尺码档位，返回 (label, count)。
    例: '90-140' → ('90/100/110/120/130/140', 6)
    """
    if not user_text:
        return "", 0
    m = re.search(r'(\d{2,3})\s*[-~到至]\s*(\d{2,3})', user_text)
    if not m:
        return "", 0
    lo, hi = int(m.group(1)), int(m.group(2))
    if not (60 <= lo <= hi <= 180) or (hi - lo) > 100:
        return "", 0
    sizes = list(range(lo, hi + 1, 10))
    if sizes and sizes[-1] != hi:
        sizes.append(hi)
    return "/".join(str(s) for s in sizes), len(sizes)


# ── 平铺/挂拍专用楼层构造 ─────────────────────────────────────────────────────

def _build_flatlay_only_floors(info: dict, floors_count: int, plan_id: str = "A") -> list[dict]:
    """平铺模式：plan_id='A' 全平铺，plan_id='B' 全挂拍。
    平铺时按 set_analysis.color_variant 选 multi/single 模板;读不到默认走 multi。
    """
    subcategory = info.get("subcategory") or info.get("name") or "商品"
    if (plan_id or "A").upper() == "B":
        pool = _HANGER_FLOORS
    else:
        analysis = info.get("set_analysis") or {}
        variant = analysis.get("color_variant") or info.get("color_variant") or "multi"
        pool = FLATLAY_FLOORS_BY_VARIANT.get(variant, FLATLAY_FLOORS_BY_VARIANT["multi"])
    templates = pool[:floors_count]
    results = []
    for i, t in enumerate(templates):
        prompt_cn = t["prompt_cn_tpl"].format(subcategory=subcategory)
        results.append({
            "order": i,
            "name": t["name"],
            "prompt_cn": prompt_cn,
            "aspect_ratio": t["aspect_ratio"],
            "preserve": t["preserve"],
            "risk_score": 0,
            "risk_reasons": [],
            "prompt_mode": "normal",
        })
    return results


# ── 模板格式化 ────────────────────────────────────────────────────────────────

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
    user_text = safe.get("user_product_info", "") or safe.get("age_range", "")
    size_label, size_count = _parse_size_range(user_text)
    safe.setdefault("size_label", size_label or "按实际尺码")
    safe.setdefault("size_count", size_count or 4)
    try:
        return tpl.format(**safe, **{f"recommended_scenes[{i}]": scenes[i] for i in range(4)})
    except Exception:
        return tpl


# ── 楼层 Prompt 批量构造 ──────────────────────────────────────────────────────

def build_floor_prompts(task_type: str, info: dict, plan: dict, floors_count: int = 6) -> list[dict]:
    if task_type == "hero" and (info.get("hero_flatlay_mode") or "none") == "only":
        plan_id = info.get("hero_flatlay_plan") or plan.get("id") or "A"
        return _build_flatlay_only_floors(info, floors_count, plan_id=plan_id)
    templates = HERO_FLOORS if task_type == "hero" else DETAIL_FLOORS
    templates = templates[:floors_count]
    style_hint = plan.get("style_desc", "")
    color_hint = plan.get("color_scheme", "")
    copy_tone = plan.get("copywriting_tone", "")
    floor_logic = plan.get("floor_logic", "")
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
        risk = score_floor_generation_risk(task_type, t["name"], cn, info, preserve=t.get("preserve", "outfit"))
        preferred_mode = t.get("safe_first_strategy") or risk["prompt_mode"]
        prompt_mode = preferred_mode if risk["risk_score"] >= 35 else risk["prompt_mode"]
        cn = _apply_prompt_mode(cn, info, t["name"], prompt_mode)
        full = f"{cn}。适配平台:{platform_hint or '通用电商'};输出语言:{language_hint};{text_rule};整体风格:{style_hint};配色:{color_hint}{ref_hint};{hero_suffix};"
        if task_type == "hero":
            if i == 0:
                full += "画面要求:主图一背景有柔和层次但不杂乱,不要纯空白;保留一个中等字号、手机端可读的短中文卖点标签,不要大标题海报化和密集文字"
            elif i == 1:
                full += "画面要求:主图二严格参考模板布局和卖点槽位,人物动作与主图一不同,标签清晰可读,不要普通模特照,不要密集堆字"
            elif i == 2:
                full += "画面要求:保持自然摄影感卖点主图,延续当前核心卖点效果,文字克制但清晰,不要拼贴堆叠"
            else:
                full += "画面要求:高级电商极简风,元素适量,文字少,不要拼贴堆叠"
        else:
            full += "画面要求:详情页成交结构优先,单屏只表达一个购买决策点,不要拼贴堆叠;每张图必须有至少一处简短中文功能文字(卖点/场景标签/工艺说明/尺码信息),字号中等手机端清晰可读;商品主体占画面50%以上不要大留白;必须围绕当前商品事实组织画面,材质/尺码/场景/工艺/保障各司其职"
            if floor_logic:
                full += f";所选方案楼层逻辑:{floor_logic}"
        if task_type != "hero" and copy_tone:
            full += f";文案语气:{copy_tone}"
        results.append({
            "order": i,
            "name": t["name"],
            "prompt_cn": full,
            "aspect_ratio": t["aspect_ratio"],
            "preserve": t.get("preserve", "outfit"),
            "risk_score": risk["risk_score"],
            "risk_reasons": risk["risk_reasons"],
            "prompt_mode": prompt_mode,
        })
    return results


# ── 图像 Prompt 常量 ──────────────────────────────────────────────────────────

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
        "whose styling stays child-safe, fully clothed, neutral, and non-adultized, while matching the mannequin body proportions and wearing the garment EXACTLY the same way."
    ),
    "model": (
        "The reference shows the garment worn on a REAL model (possibly adult or non-target child). "
        "CRITICAL: preserve the garment 100% (design, colors, prints, trims, fit, length). "
        "Replace ONLY the model's face, body, pose, and scene to match our target style "
        "(east-asian child of target age range, child-safe catalog presentation, our brand aesthetic). The clothing must look identical to the reference. "
        "Keep the child presentation fully clothed, natural, neutral, and non-sexualized."
    ),
}


# ── 平铺/挂拍专用英文 Prompt ──────────────────────────────────────────────────

def _hero_prompt_slot(floor_prompt_cn: str) -> str:
    text = floor_prompt_cn or ""
    if "主图 1" in text or "主图一" in text or "首图" in text:
        return "l1"
    if "主图 2" in text or "主图二" in text or "穿着效果" in text:
        return "l2"
    if "主图 3" in text or "主图三" in text or "核心卖点" in text:
        return "l3"
    return ""


def _build_flatlay_image_prompt_en(floor_name: str, info: dict, preserve: str, retry_feedback: str, floor_idx: int = 0) -> str:
    """平铺/挂拍楼层专用 English prompt — 完全无人物，纯商品展示。
    Floor 0/1: 大场景（单 SKU 65% fill；多 SKU 2 个并排）
    Floor 2/3: 细节特写微距（仅 1 个 SKU）
    Floor 4: 廓形白底（仅 1 个 SKU）
    """
    feedback = f"\n\nIMPORTANT FIX FROM PREVIOUS ATTEMPT: {retry_feedback}" if retry_feedback else ""
    subcategory = info.get("subcategory") or info.get("name") or "garment"
    raw_sku_count = int(info.get("sku_count") or 1)

    # 按楼层 index 决定有效 sku_count：细节楼层（2/3/4）只聚焦 1 个 SKU
    if raw_sku_count >= 2:
        if floor_idx in (0, 1):
            sku_count = min(2, raw_sku_count)  # 大场景：最多展示 2 个 SKU 并排
        else:
            sku_count = 1  # 细节楼层：单 SKU 聚焦
    else:
        sku_count = raw_sku_count
    is_multi = sku_count >= 2

    # ── PRESERVE block ─────────────────────────────────────────────────────────
    preserve_details: list[str] = []
    main_color = info.get("main_color", "")
    if main_color:
        preserve_details.append(f"main color: {main_color}")
    accent = info.get("accent_colors") or []
    if accent:
        preserve_details.append(f"accent colors: {', '.join(accent)}")
    material = info.get("material_guess", "")
    if material:
        preserve_details.append(f"fabric/material: {material}")
    design = info.get("design_details") or []
    for d in design[:6]:
        preserve_details.append(str(d))

    if is_multi:
        preserve_block = (
            f"PRESERVE — MUST NOT CHANGE (reproduce every uploaded reference garment exactly):\n"
            f"- Each color variant must match its reference image: exact colors, prints, cuts, and construction\n"
            "- Garment silhouette and cut (collar shape, sleeve type, hem length, waist line)\n"
            "- Every print, pattern, motif on each variant: exact colors, scale, placement\n"
            "- All construction details: buttons, stitching, cuffs, pockets, waistband, trims\n"
            "- Fabric texture and weight appearance\n"
        )
        if preserve_details:
            preserve_block += "- Shared SKU details: " + "; ".join(preserve_details) + "\n"
        preserve_block += (
            "Do NOT redesign or alter any variant. "
            "Each garment in the output must be IDENTICAL to its reference — only placement, surface, props, and lighting change."
        )
    else:
        preserve_block = (
            "PRESERVE — MUST NOT CHANGE (match reference image exactly):\n"
            "- Garment silhouette and cut (collar shape, sleeve type, hem length and shape, waist line)\n"
            "- Every print, pattern, motif: exact colors, scale, placement, and density on the fabric\n"
            "- All construction details: buttons, stitching, cuffs, hems, pockets, waistband, any trims\n"
            "- Fabric texture and weight appearance\n"
        )
        if preserve_details:
            preserve_block += "- Specific details from this SKU: " + "; ".join(preserve_details) + "\n"
        preserve_block += (
            "Do NOT redesign, simplify, stylize, or alter any part of the garment. "
            "The garment in the output must be IDENTICAL to the reference — only the surface, background, props, and lighting change."
        )

    # ── ARRANGEMENT block — varies by floor_idx ───────────────────────────────
    is_set = any(k in subcategory for k in ("套装", "套", "两件"))
    is_top = any(k in subcategory for k in ("T恤", "衬衫", "上衣", "外套", "卫衣", "Polo", "polo"))
    is_dress = any(k in subcategory for k in ("连衣裙", "裙"))
    is_pants = any(k in subcategory for k in ("裤", "短裤", "长裤"))

    if floor_idx == 2:
        # 细节一：微距特写，不露完整商品
        arrangement_block = (
            "ARRANGEMENT:\n"
            "- TIGHT MACRO CROP: do NOT show the full garment — only one detail section is visible\n"
            "- Focus on ONE distinctive feature: print pattern, collar stitching, cuff, or fabric weave\n"
            "- This single detail fills 75-85% of the frame with generous negative space around it\n"
            "- All visible fabric must lie completely flat with no folds or bunching"
        )
    elif floor_idx == 3:
        # 细节二：面料质感特写，不露完整商品
        arrangement_block = (
            "ARRANGEMENT:\n"
            "- FABRIC TEXTURE CLOSE-UP: only the main fabric body section is visible — NOT the full garment, NOT collar, NOT decorative trim\n"
            "- Focus on the chest/torso panel or largest fabric area to show material weave and texture quality\n"
            "- The fabric texture/weave fills 75-80% of the frame\n"
            "- Single side lighting angle to emphasize tactile texture depth"
        )
    elif floor_idx == 4:
        # 廓形白底：完整商品居中，无道具
        arrangement_block = (
            "ARRANGEMENT:\n"
            "- FULL SILHOUETTE: complete garment centered on pure white background\n"
            "- Garment fills approximately 70% of the frame; even negative space on all sides\n"
            "- All fabric panels completely flat — no folds, creases, or bunching\n"
            "- Every edge of the silhouette (collar, sleeves, hem) clearly visible against white"
        )
    elif is_multi:
        # 大场景，2 SKU 并排
        arrangement_lines = [
            f"Arrange both {subcategory} color variants side by side in a natural parallel layout.",
            "Place them with a small natural gap between them to show each garment clearly.",
            "Both garments fully visible — no variant hidden behind the other.",
            "Together they fill approximately 70-75% of the frame.",
            "All fabric panels lie completely flat — no visible folds, creases, or bunching.",
        ]
        arrangement_block = "ARRANGEMENT:\n" + "\n".join(f"- {line}" for line in arrangement_lines)
    else:
        # 大场景，单 SKU
        arrangement_lines = [
            "Garment fills approximately 65% of the frame; keep even negative space on all sides.",
            "All fabric panels must lie completely flat — no visible folds, creases, or bunching.",
        ]
        if is_set:
            arrangement_lines.append(
                "Set layout: place the top garment in the upper-center area and the bottom garment directly below "
                "with a small gap or very slight overlap to show the complete outfit proportions. "
                "Both pieces must be fully visible."
            )
        elif is_top or is_dress:
            arrangement_lines.append(
                "Collar/neckline opened flat and fully visible. "
                "Both sleeves spread symmetrically left and right at a natural relaxed angle. "
                "Hem lies flat and straight."
            )
        elif is_pants:
            arrangement_lines.append(
                "Both legs laid parallel and symmetrically. Waistband flat at the top, "
                "pant legs straight and even, FULL leg length visible from waistband to hem — do NOT crop or truncate the legs. "
                "No twisting or overlapping legs."
            )
        else:
            arrangement_lines.append(
                "All parts of the garment arranged neatly and symmetrically. "
                "Any collar or neckline lying flat. Hemline straight."
            )
        arrangement_block = "ARRANGEMENT:\n" + "\n".join(f"- {line}" for line in arrangement_lines)

    # ── Scene / Shot setup ──────────────────────────────────────────────────────
    scene_en = _FLATLAY_SCENE_EN.get(floor_name, "")
    if not scene_en:
        if "挂拍" in floor_name:
            scene_en = (
                "SHOT: Hanger shot. Garment hung on a simple wooden or white metal hanger. "
                "Pure white or very light gray background. Natural drape. Even soft studio light."
            )
        elif is_multi:
            scene_en = (
                f"SHOT: Lifestyle flat-lay showing {sku_count} color variants on a dark charcoal matte wood surface. "
                "Camera angle approximately 50-60° overhead (gentle perspective, not strict 90°). "
                "Props: 2 small lifestyle items at outer corners — open magazine/book + small ceramic cup — "
                "NOT covering any garment. Warm natural daylight from upper-left."
            )
        else:
            scene_en = (
                "SHOT: Lifestyle flat-lay on a dark charcoal matte wood surface "
                "(deep gray-black — NOT white or light). "
                "Camera ~50-60° overhead. Garment centered. "
                "2 small props at frame edges. Warm natural daylight from upper-left."
            )

    # For 平铺主图 with multi SKU (floor 0), describe side-by-side pair arrangement
    if is_multi and floor_idx == 0:
        scene_en = (
            f"SHOT: Lifestyle flat-lay showing both {subcategory} color variants side by side on a dark charcoal "
            "matte wood surface (deep gray-black wood grain — NOT white or light surface). "
            "Camera angle approximately 50-60° overhead with gentle downward perspective "
            "(NOT strict 90° top-down). "
            "Both garments laid parallel with a small natural gap between them — fully visible, nothing hidden. "
            "2 small lifestyle props at the outer corners of the frame — "
            "open fashion magazine or hardcover art book + small ceramic coffee cup — "
            "NOT touching or covering any garment. "
            "Lighting: warm natural daylight from upper-left; gentle soft shadows; no harsh flash."
        )

    # floor 1: 场景变体 — explicitly call for a lighter surface to differ from floor 0
    if floor_idx == 1 and "平铺" in floor_name:
        scene_en += (
            " SCENE VARIATION: This must look DIFFERENT from the main scene shot. "
            "Use a LIGHTER surface — pale birch wood, ash wood, or light stone — NOT the dark charcoal surface. "
            "Use a different prop combination from the main shot "
            "(e.g., if main shot used a book + cup, use dried flowers + a pebble here). "
            "Keep the same flat-lay overhead angle and neat garment arrangement."
        )

    # floor 4: white background — override any scene description
    if floor_idx == 4 and "平铺" in floor_name:
        scene_en = (
            "SHOT: Pure white seamless background. "
            "Bright, even studio lighting — no shadows, no colored surface, no props. "
            "Camera directly overhead (90° top-down). "
            "Garment centered, all edges sharp against white."
        )

    constraints = (
        "CONSTRAINTS:\n"
        "- NO HUMAN FIGURES, no person, NO body parts, NO hands, NO face anywhere in the frame\n"
        "- NO clothing hanger or mannequin visible in flat-lay shots\n"
        "- NO readable text, labels, badges, watermarks, or typography rendered in the image\n"
        "- NO extra props beyond what is specified in the shot description above\n"
        "- NO shoes, footwear, or accessories not specified above\n"
        "- NO distortion, warping, or AI artifacts on the garment\n"
        "- Garment must be clean, wrinkle-free, and neatly arranged"
    )

    if info.get("flatlay_has_template"):
        # ── Template 模式：按楼层 index 给出差异化的换衣指令 ─────────────────────
        # Image #1 = 模板（场景参考），Image #2+ = 商品图（要换的衣服）
        garment_preserve = (
            "The replacement garment's colors, print patterns, design details, fabric texture, and silhouette "
            "MUST be reproduced exactly as shown in the reference image — do not simplify, alter, recolor, or invent any detail. "
            "Reproduce the garment at its FULL, COMPLETE length — do NOT shorten, crop, or distort the garment; "
            "the entire hem edge and all garment edges must be faithful to the reference proportions. "
        )
        if floor_idx == 0:
            return (
                "Replace the clothing/garment in the first image with the garment shown in the second image. "
                + garment_preserve
                + "Use the first image as the scene reference: EXACTLY match its surface material, camera angle, "
                "lighting direction, prop positions, and overall composition. "
                "The output should look like the same scene photo but with different clothing. "
                "Flat-lay only — no people, no mannequins, no hangers, no visible text or labels."
                f"{feedback}"
            )
        elif floor_idx == 1:
            return (
                "Replace the clothing/garment in the first image with the garment shown in the second image. "
                + garment_preserve
                + "Use the first image as the scene reference for surface texture, camera angle, and lighting mood. "
                "MAKE THIS SHOT VISUALLY DIFFERENT from the main scene by doing BOTH of the following: "
                "(1) SWAP THE PROPS — replace all props with a completely different set "
                "(e.g., if the original had shoes + scrunchie, use a small open book + ceramic cup + dried flowers instead); "
                "(2) CHANGE THE GARMENT LAYOUT — rearrange how the garment is laid out "
                "(e.g., if original had top above pants vertically, offset them diagonally, or fan out the pants legs differently). "
                "Keep the same surface material and overall lighting direction from the template. "
                "The garment must remain fully visible and fill approximately 65% of the frame. "
                "Flat-lay only — no people, no mannequins, no hangers, no visible text or labels."
                f"{feedback}"
            )
        elif floor_idx == 2:
            return (
                "Create a tight macro flat-lay close-up product photo. "
                "Use the SECOND image as the garment reference — reproduce its design details exactly. "
                + garment_preserve
                + "COMPOSITION: show only ONE distinctive detail section of the garment (do NOT show the full garment). "
                "Choose the most visually distinctive feature: print pattern, collar stitching, cuff construction, or fabric weave. "
                "This detail fills 75-85% of the frame with generous negative space around it. "
                "Lay the garment section on a surface matching the first image's texture. "
                "Use soft side lighting for gentle depth. "
                "Flat-lay only — no people, no mannequins, no text, no full-garment view."
                f"{feedback}"
            )
        elif floor_idx == 3:
            return (
                "Create a fabric texture macro flat-lay product photo. "
                "Use the SECOND image as the garment reference — reproduce its fabric color and texture exactly. "
                + garment_preserve
                + "COMPOSITION: show a close-up of the MAIN FABRIC BODY of the garment — "
                "specifically the chest/torso panel or largest fabric area (NOT collar, NOT decorative trim, NOT buttons). "
                "The fabric texture fills 70-80% of the frame; full garment NOT visible. "
                "Lay the fabric section on a natural linen or cotton cloth surface. "
                "Single soft side light to reveal the fabric weave depth and material quality. "
                "Flat-lay only — no people, no mannequins, no text."
                f"{feedback}"
            )
        else:  # floor_idx == 4
            return (
                "Replace the clothing/garment in the first image with the garment shown in the second image. "
                + garment_preserve
                + "Place the replaced garment on a PURE WHITE seamless background — "
                "completely disregard the template scene, surface, and props. "
                "Use bright, even studio lighting. Garment centered and fully visible. "
                "This is a clean catalog-grade silhouette shot. "
                "Flat-lay only — no people, no mannequins, no hangers, no visible text."
                f"{feedback}"
            )

    # ── 无模板：走原有 scene_en 文字描述场景 ─────────────────────────────────
    intro = (
        f"Photorealistic e-commerce lifestyle flat-lay product photography "
        f"of {'all ' + str(sku_count) + ' color variants of ' if is_multi else 'a '}"
        f"{subcategory} kidswear garment{'s' if is_multi else ''}. "
        f"Generate a commercial product image based on the REFERENCE garment{'s' if is_multi else ''} "
        f"in the uploaded image(s)."
    )
    scene_block = f"SHOT SETUP:\n{scene_en}\n"

    return (
        f"{intro}\n\n"
        f"{preserve_block}\n\n"
        f"{arrangement_block}\n\n"
        f"{scene_block}"
        f"{constraints}"
        f"{feedback}\n\n"
        f"{_CLARITY_INSTRUCTION} "
        f"Studio quality, premium commercial e-commerce photography. "
        f"Do NOT render any readable text in the image."
    )


# ── 主 Prompt 构造（模特/详情页楼层） ─────────────────────────────────────────

def build_image_prompt_en(
    floor_prompt_cn: str,
    info: dict,
    preserve: str = "outfit",
    retry_feedback: str = "",
    risk_mode: str = "normal",
    prompt_mode: str = "normal",
    floor_name: str = "",
    floor_idx: int = 0,
) -> str:
    if "平铺" in floor_name or "挂拍" in floor_name:
        return _build_flatlay_image_prompt_en(floor_name, info, preserve, retry_feedback, floor_idx=floor_idx)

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

    hero_slot = _hero_prompt_slot(floor_prompt_cn)
    hero_layout = hero_slot in {"l1", "l3"}
    hero_readable_text = hero_slot in {"l1", "l2"}
    softened_text = risk_mode == "safety_softened"

    facts: list[str] = []
    material = info.get("material_guess", "")
    if material:
        facts.append(f"MATERIAL (must match exactly when rendering any text label): {material}. Use careful wording based only on this exact material and user-provided selling points; do not imply any other fiber, certification, function, or unprovided claim.")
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
    if not softened_text:
        if hero_points:
            facts.append(f"HERO SELLING POINTS (use only these for tiny on-image wording if any text appears): {hero_points}")
        elif key_feats and not hero_layout:
            facts.append("SELLING POINTS (only use text from this list if the image shows text): " + "; ".join(str(f) for f in key_feats[:4]))
    user_extra = info.get("user_extra", "")
    if user_extra:
        facts.append(f"USER DESIGN REQUEST: {user_extra}")
    platform_hint = info.get("platform", "")
    if platform_hint:
        facts.append(f"TARGET PLATFORM: {platform_hint}")
    scenes = info.get("recommended_scenes") or []
    if scenes:
        facts.append("USER SCENES (use these scenes only when showing lifestyle usage): " + "; ".join(str(s) for s in scenes[:4]))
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
        elif hero_layout or softened_text:
            facts.append("HERO TEXT GUARD: keep any on-image wording extremely short, secondary to the child model, and never turn the image into a poster, collage, or dense typography layout.")
    if isinstance(ref_analysis, dict) and ref_analysis:
        hero_template = ref_analysis.get("hero_template") or {}
        if isinstance(hero_template, dict) and hero_template:
            facts.append(
                "TEMPLATE LOCK (highest priority): follow the reference main-image structure closely, but do not aggressively replicate the original ad text or decorative stickers. "
                "Keep the composition, subject positions, background structure, product presentation, and text slot hierarchy stable. "
                f"Template type: {hero_template.get('template_type') or ''}; "
                f"subject arrangement: {hero_template.get('subject_arrangement') or ref_analysis.get('composition') or ''}; "
                f"product presentation: {hero_template.get('product_presentation') or ''}; "
                f"selling-point slots: {_list_text(hero_template.get('selling_point_slots'))}; "
                f"text density: {hero_template.get('text_slot_level') or ''}; "
                f"text positions: {_list_text(hero_template.get('text_slot_positions'))}; "
                f"background constraints: {hero_template.get('background_constraints') or ref_analysis.get('background_type') or ''}."
            )
            facts.append("PRODUCT LOCK: replace the reference product with this SKU while preserving the SKU garment color, silhouette, fabric texture, and design details.")
            if hero_readable_text:
                facts.append("TEXT EDIT ONLY: keep the reference text placement and visual style. For hero image 1/2, a short Chinese selling-point label or card may be medium-sized and readable on mobile, while staying secondary to the garment. Avoid huge poster headlines, aggressive marketing slogans, repeated badges, ad-style stickers, dense copy overlays, and invented claims, certifications, materials, sizes, prices, discounts, or brand names. CRITICAL: do NOT render material composition labels (e.g., '棉', 'polyester%', 'spandex', fabric content tags) unless that exact text is present in the reference template or in the TEXT SLOTS above — these are hallucinations that break template fidelity.")
            else:
                facts.append("TEXT EDIT ONLY: keep the reference text placement and visual style, but limit each image to at most one tiny Chinese selling-point line. Avoid aggressive marketing slogans, repeated badges, ad-style stickers, poster layouts, collage structures, and dense copy overlays. Do not invent claims, certifications, materials, sizes, prices, discounts, or brand names. CRITICAL: do NOT render material composition labels (fabric content percentages or fiber names) unless they appear in the reference template — these hallucinations break template fidelity.")
            facts.append("CHILD SAFETY STYLE: for kidswear hero images, keep the child presentation fully clothed, natural, neutral, child-safe, and non-adultized. Avoid provocative, sensational, suggestive, or highly promotional wording and avoid excessive ad-poster feeling.")
            facts.append("ALLOWED FLEX: short wording swap, lighter typography, and tiny lighting adaptation only; the template skeleton must stay stable.")
            color_tone = ref_analysis.get("color_tone") or ""
            bg_type = hero_template.get("background_constraints") or ref_analysis.get("background_type") or ""
            facts.append(
                "BACKGROUND QUALITY: clean up the background from reference imperfections (no wall cracks, stains, or dingy surfaces), "
                f"but STRICTLY preserve the reference's overall luminosity and color tone ({color_tone}). "
                "If the reference background is dark or moody, keep it dark and moody — do NOT brighten to plain white. "
                "Keep warm indoor atmosphere with subtle soft props (light textures, gentle shadows) for depth. "
                f"Background type: {bg_type}. Match the ambient lighting direction and intensity from the reference."
            )
            subject_arr = hero_template.get("subject_arrangement") or ""
            if "右侧" in subject_arr or "right" in subject_arr.lower():
                subcategory = info.get("subcategory") or info.get("category") or ""
                is_set = any(k in subcategory for k in ("套装", "套", "set", "两件"))
                set_hint = (
                    "For a matching set (套装/two-piece), the right panel MUST include BOTH the top-garment detail AND the bottom-garment detail as separate panels — "
                    "one panel showing upper body/top item, one panel showing lower body/bottom item. "
                ) if is_set else ""
                facts.append(
                    "RIGHT PANEL TECHNIQUE: the secondary (smaller) figures in the right panel should follow the reference's composite style — "
                    "if the reference shows figures without a background scene behind them (cutout/silhouette composite), replicate this: "
                    "render those right-panel figures against a clean neutral or very light ground, without placing them in a full environment. "
                    "IMPORTANT: the cutout edge must be smooth and natural — NO harsh white borders, NO visible selection outlines, NO glow artifacts around figures. "
                    "The left main figure keeps the full background scene. "
                    + set_hint
                )
            design_list = info.get("design_details") or []
            if design_list and prompt_mode == "normal":
                detail_str = "; ".join(str(d) for d in design_list[:6])
                facts.append(
                    "GARMENT DETAILS (visible in the SKU reference, preserve when rendering): "
                    f"{detail_str}. "
                    "Match the fabric pattern density, sleeve cuff shape, hemline, and any visible construction seams to the SKU reference image."
                )
            if prompt_mode in ("normal", "compressed"):
                ts_block = _hero_text_slots_block(info)
                if ts_block:
                    facts.append(ts_block)
        ref_bits = [
            str(ref_analysis.get(k) or "")
            for k in ("composition", "layout", "color_tone", "typography", "core_technique")
            if ref_analysis.get(k)
        ]
        if ref_bits:
            facts.append("STYLE REFERENCE (match only composition/color/layout mood, not the product): " + "; ".join(ref_bits[:5]))
    facts_block = ("\n\nFACTS (override any AI assumption with these):\n- " + "\n- ".join(facts)) if facts else ""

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
    if hero_readable_text and info.get("hero_text_level") != "无文字" and not softened_text:
        final_text_rule = " Any on-image Chinese selling-point label/card must be concise, secondary to the garment, medium-sized, and readable on a phone screen. Avoid huge poster headlines, dense copy, fake specs, or invented claims."
    elif (hero_layout or softened_text) and info.get("hero_text_level") != "无文字":
        final_text_rule = " Any on-image text must stay minimal, secondary, and non-poster-like."
    else:
        final_text_rule = (
            f" DETAIL PAGE TEXT RULE: Each detail-page image MUST include at least one short {output_language} functional label"
            " (selling point, scene tag, material note, or size info) rendered in medium-sized readable text."
            " Place it naturally at a corner or bottom strip — do NOT omit text entirely, do NOT invent claims or certifications."
            f" Any rendered text must use {output_language} only and correspond to listed FACTS."
        )
    safe_escalated = prompt_mode in ("textless_safe", "ultra_safe")
    if safe_escalated:
        age_line = "Kidswear child model, natural catalog style."
        layout_line = "Kidswear product catalog image. Show the garment clearly on the model, keep composition clean and commercial."
    else:
        age_line = f"Target age: {age}. East-asian child features."
        layout_line = f"Layout brief: {floor_prompt_cn}."

    return (
        f"E-commerce kidswear product image based on the REFERENCE garment shown in the uploaded image(s). "
        f"{instr} {type_hint}{_CLARITY_INSTRUCTION}{model_lock}{feedback}{size_hint}{hero_text_rule}"
        f"{facts_block}\n\n"
        f"Reference summary: {base}. "
        f"{layout_line} "
        f"{age_line} "
        f"Studio quality, soft natural lighting, commercial e-commerce photography, clean composition.{final_text_rule}"
    )
