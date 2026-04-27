"""主图 hero context 构造：参考模板 context、文字槽位渲染、普通 hero context。"""
from __future__ import annotations

from typing import Any

from services_v2.floor_templates import _PLATFORM_HERO_STYLE
from services_v2.prompt_rules import _list_text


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
        l1 = f"主图一首图,{age}{gender}东亚儿童模特穿着本款,在干净浅色场景中完整展示衣服正面与版型,背景有柔和层次和浅色块/轻道具,不要纯空白;保留一个短中文卖点标签'{points}',中等字号,手机缩略图可读,不要海报式大标题和贴纸堆叠"
    elif first_style == "轻场景商品图":
        l1 = f"主图一首图,{age}{gender}东亚儿童模特穿着本款,{scene}轻场景首图,商品占画面主体,完整展示衣服正面与版型,背景有柔和层次但不杂乱,{style},一个短中文点缀需中等字号且手机端可读"
    else:
        l1 = f"主图一首图,{age}{gender}东亚儿童模特穿着本款,干净浅色生活场景,完整展示衣服正面与版型,电商首图摄影感,{style},自然光,背景不要纯空白,可用柔和色块或少量轻道具增加层次,文字若出现需短且手机端可读"

    if model_req == "不要模特":
        l2 = f"主图二穿着效果,{subcategory}挂拍或平铺穿着效果暗示图,不出现真人模特,通过衣服形态展示版型和长度,按参考式卖点槽位加入1个最多2个短中文标签,中等字号可读"
    elif model_req == "不要真人脸":
        l2 = f"主图二穿着效果,{age}{gender}儿童局部穿着效果,不露正脸,只展示上身或安全自然动作局部,衣服款式保持一致,{scene}自然光,布局分区明确,卖点标签中等字号可读"
    else:
        l2 = f"主图二穿着效果,{age}{gender}东亚儿童模特穿着本款,{scene}场景,自然光,动作与主图一不同,可轻走、微转身、扶袖口/下摆、自然坐姿、看绘本或轻互动;采用电商主图布局分区和卖点槽位,不要普通模特照,短中文标签中等字号可读"

    if text_level == "无文字":
        l3 = f"{age}{gender}东亚儿童模特穿着本款,在{scene}自然活动,用单一画面表达核心卖点'{points}',不要任何文字,不要拼图,保持自然摄影感"
    elif text_level == "强卖点文字":
        l3 = f"{age}{gender}东亚儿童模特穿着本款,在{scene}自然场景中突出核心卖点'{points}',只保留1个极简短词或1行短文案,不要拼图,不要海报风,以摄影感为主"
    else:
        l3 = f"{age}{gender}东亚儿童模特穿着本款,在{scene}自然场景中突出卖点'{points}',最多保留一处简洁短词点缀,不要拼图,不要大面积文案,保持自然摄影感"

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


def _hero_template_context(info: dict[str, Any]) -> dict[str, str]:
    ref_analysis = info.get("reference_analysis") or {}
    template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else None
    if not isinstance(template, dict) or not template:
        return {}
    hero = _hero_context(info)
    slots = _list_text(template.get("selling_point_slots")) or hero["hero_points"]
    text_positions = _list_text(template.get("text_slot_positions")) or "按参考图文字位置"
    taboo = _list_text(template.get("visual_taboo_guess")) or info.get("hero_visual_taboo") or "不要破坏参考图模板结构"
    short_points = [str(v).strip() for v in (info.get("key_features") or []) if str(v).strip()][:2]
    safe_point = "、".join(short_points) or "舒适亲肤"
    l1 = (
        f"参考图结构延续首图,模板类型:{template.get('template_type') or '主图模板'};"
        f"主体结构:{template.get('subject_arrangement') or ref_analysis.get('composition') or '按参考图'};"
        f"商品呈现:{template.get('product_presentation') or '替换为当前商品'};"
        f"文字位置:{text_positions};背景约束:{template.get('background_constraints') or ref_analysis.get('background_type') or '按参考图'};"
        f"改为{info.get('age_range') or ''}{info.get('gender') or ''}东亚儿童模特穿着当前{info.get('subcategory') or '童装商品'},完整展示衣服正面与版型,保留参考图节奏,背景要有柔和层次和浅色块/轻道具,不要纯空白;"
        f"保留一个短中文卖点标签:{safe_point},中等字号,手机缩略图可读,不要海报式大标题、长文案和密集贴纸"
    )
    l2 = (
        f"按参考图模板的{template.get('model_requirement_guess') or '主体展示'}规则展示穿着/使用效果,优先延续参考模板布局骨架、视觉路径、主体块和卖点槽位;"
        f"主体结构:{template.get('subject_arrangement') or '按参考图'};文字位置:{text_positions};"
        f"{info.get('age_range') or ''}{info.get('gender') or ''}东亚儿童模特穿着当前商品,动作与主图一不同,可轻走、微转身、扶袖口/下摆、自然坐姿、看绘本或轻互动;"
        f"卖点标签/卡片使用1个最多2个短中文:{safe_point},中等字号,手机端可读,不要变成普通模特照"
    )
    l3 = f"按参考图卖点槽位制作自然摄影感卖点主图,改为{info.get('age_range') or ''}{info.get('gender') or ''}东亚儿童模特穿着当前商品,只保留1个极简短卖点:{safe_point};文字位置:{text_positions};不要长句,不要拼图,不要海报风和营销贴纸堆叠"
    l5 = f"参考图模板轻延展氛围图,色调:{ref_analysis.get('color_tone') or '按参考图'};背景:{template.get('background_constraints') or ref_analysis.get('background_type') or '按参考图'};保持同一套主图视觉"
    suffix = (
        f"参考图模板锁定:模板类型:{template.get('template_type') or ''};主体结构:{template.get('subject_arrangement') or ''};"
        f"文字槽位:{text_positions};背景约束:{template.get('background_constraints') or ''};模板禁区:{taboo};"
        f"降敏规则:儿童商品图避免夸张营销语、避免大量文字贴片、避免复刻原图文案,每张图最多保留一个短中文卖点"
    )
    return {
        "hero_l1_prompt": l1,
        "hero_l2_prompt": l2,
        "hero_l3_prompt": l3,
        "hero_l5_prompt": l5,
        "hero_suffix": suffix,
        "hero_points": hero["hero_points"],
    }


def _hero_text_slots_block(info: dict[str, Any]) -> str:
    """把 reference_analysis.hero_template.text_slots 翻译成 gpt-image-2 可执行的文字渲染指令。"""
    ra = info.get("reference_analysis") or {}
    template = ra.get("hero_template") if isinstance(ra, dict) else None
    if not isinstance(template, dict):
        return ""
    slots = template.get("text_slots") or []
    if not slots:
        return ""
    points_raw = info.get("hero_selling_points") or info.get("key_features") or []
    if isinstance(points_raw, str):
        points = [p.strip() for p in points_raw.replace("，", "、").replace(",", "、").split("、") if p.strip()]
    else:
        points = [str(p).strip() for p in points_raw if str(p).strip()]
    point_iter = iter(points)
    lines = []
    for s in slots[:6]:
        pos = (s.get("position") or "").strip()
        role = (s.get("role") or "").strip()
        style = (s.get("style") or "").strip()
        old = (s.get("current_text") or "").strip()
        editable = bool(s.get("editable", True))
        if editable and role in ("主标题", "副标题"):
            new_text = next(point_iter, old) or old
        elif role == "英文装饰字" and len(old) >= 15:
            # 长英文装饰语通常描述参考图商品，套用到不同商品会语义错误 → 用通用短语替换
            new_text = "fashion new style"
        else:
            new_text = old
        if not new_text:
            continue
        lines.append(f'  - {pos} | role={role} | text="{new_text}" | style={style}')
    if not lines:
        return ""
    return (
        "TEXT SLOTS (render each text element EXACTLY as specified — preserve content, font style, color, outline, brush base):\n"
        + "\n".join(lines)
        + "\n  All text must be crisp, mobile-readable, visually consistent with the reference template's typography hierarchy. "
        "Do NOT skip any slot, do NOT change font style. "
        "Maintain clear line spacing between each slot — NO overlapping text, no text crowding. Each line should be distinct and separately readable."
    )
