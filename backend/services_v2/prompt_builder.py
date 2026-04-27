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
     "prompt_cn": "成交首屏,奶油白或浅灰渐变背景,{subcategory}正面完整居中展示占画面55%以上,背景有轻柔色块层次不要纯空白;画面下方或一侧用中等字号中文写明核心卖点'{key_features}'(1-2行,手机端清晰可读),不做密集多标签堆叠",
     "aspect_ratio": "3:4"},
    {"name": "面料证据", "preserve": "strict",
     "prompt_cn": "单一面料微距特写,右下角一张小信息卡片,材质必须写{material_guess},卖点只围绕{key_features}中最可信的一项做可视化证据,卡片文字清晰可读,不要写未提供认证",
     "aspect_ratio": "3:4"},
    {"name": "场景说服", "preserve": "outfit", "safe_first_strategy": "compressed",
     "prompt_cn": "{age_range}{gender}东亚儿童模特穿着本款,在{recommended_scenes[0]}场景中自然活动,画面干净温馨;画面右上角或底部加一个简短中文场景标签(如'日常穿搭'/'户外游玩',不超过6字),字号中等清晰可读,突出穿着舒适感",
     "aspect_ratio": "3:4"},
    {"name": "尺码决策", "preserve": "strict",
     "prompt_cn": "奶油白背景,简洁尺码建议卡片,**严格使用尺码 {size_label}**(共 {size_count} 档,不得增减不得改数值),呈现身高/体重/测量提示三类购买决策信息,文字清晰可读",
     "aspect_ratio": "3:4"},
    {"name": "结构细节", "preserve": "strict",
     "prompt_cn": "只展示一个关键结构或工艺细节近景,优先选择领口/袖口/纽扣/腰头/裤型中与当前{subcategory}最相关的一项,轻柔留白但商品占画面50%以上,右下角或左下角加一行简短中文工艺说明文字,突出真实做工",
     "aspect_ratio": "1:1"},
    {"name": "穿搭承接", "preserve": "outfit", "safe_first_strategy": "compressed",
     "prompt_cn": "{age_range}{gender}东亚儿童模特穿着本款在{recommended_scenes[1]}场景中自然站立或行走,单场景单主体;底部或右侧用中文写一句穿搭理由(如'轻盈透气,适合{recommended_scenes[1]}',1行清晰可读),不做拼图",
     "aspect_ratio": "3:4"},
    {"name": "信任补充", "preserve": "loose",
     "prompt_cn": "温馨童装信任氛围图,柔色系,围绕适穿人群/易打理/日常陪伴写一句中文短文案(字号中等清晰可读),商品局部或叠放展示在画面一侧,只使用用户已提供的商品事实,不得编造认证/检测/销量",
     "aspect_ratio": "3:4"},
    {"name": "购买承接", "preserve": "loose",
     "prompt_cn": "极简购买决策收尾卡片,围绕适用年龄/尺码范围/使用场景/已确认卖点做清爽总结,关键数据字号大清晰可读,不得编造七天无理由/包邮/品质承诺/官方认证等未提供权益",
     "aspect_ratio": "3:4"},
]

HERO_FLOORS = [
    {"name": "主图 1 · 首图", "preserve": "outfit", "risk_base": "medium", "text_density": "light", "safe_first_strategy": "compressed",
     "prompt_cn": "{hero_l1_prompt}",
     "aspect_ratio": "1:1"},
    {"name": "主图 2 · 穿着效果", "preserve": "outfit", "risk_base": "medium", "text_density": "none", "safe_first_strategy": "normal",
     "prompt_cn": "{hero_l2_prompt}",
     "aspect_ratio": "1:1"},
    {"name": "主图 3 · 核心卖点", "preserve": "outfit", "risk_base": "medium", "text_density": "light", "safe_first_strategy": "compressed",
     "prompt_cn": "{hero_l3_prompt}",
     "aspect_ratio": "1:1"},
    {"name": "主图 4 · 细节质感", "preserve": "strict", "risk_base": "low", "text_density": "none", "safe_first_strategy": "normal",
     "prompt_cn": "{material_guess}面料或关键工艺细节微距,只展示一个细节,大留白,少文字,突出真实质感和做工",
     "aspect_ratio": "1:1"},
    {"name": "主图 5 · 氛围信任", "preserve": "loose", "risk_base": "medium", "text_density": "light", "safe_first_strategy": "compressed",
     "prompt_cn": "{hero_l5_prompt}",
     "aspect_ratio": "1:1"},
]


# 平铺楼层模板（plan A，全部无人物无衣架）— 每张场景差异化
_FLATLAY_FLOORS = [
    {"name": "平铺主图", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}整件正面平铺居中，纯白或奶油白背景，正上方俯拍，商品完整可见，廓形/版型/印花/面料纹理全部清晰，无人体无手部无衣架，柔和均匀散射光，无硬阴影，电商白底产品主图"},
    {"name": "平铺细节", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}局部平铺特写，铺在天然米白亚麻布上，微距聚焦最具辨识度的一处细节（领口/印花图案/袖口/面料纹理任选一），大幅留白，无人体无衣架，侧方柔光营造轻微立体感"},
    {"name": "平铺场景", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}平铺生活氛围图，铺在浅色原木桌面上，旁边点缀2-3个小道具（干花束/小绿植盆栽/素色陶瓷杯任选其一），道具尺寸明显小于服装不遮挡细节，斜线构图增加动感，俯视角，无人体无衣架，温暖窗边自然光"},
    {"name": "平铺叠搭", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}套装完整平铺展示，上衣与下装平行摆放展示整套配色与比例关系，浅灰或浅蓝棉布背景，45度斜角构图，商品完整居中，无人体无衣架，均匀柔光，展示套装整体协调感"},
    {"name": "平铺卖点", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}设计亮点平铺特写，纯白背景，明亮均匀影棚光，聚焦最有特色的设计元素（印花分布/版型廓形/领型/袖型），商品正面居中，无人体无衣架，高清细节全部清晰呈现"},
]

# 挂拍楼层模板（plan B，全部无人物）— 每张场景差异化
_HANGER_FLOORS = [
    {"name": "挂拍正面", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}挂拍正面，简洁木质或白色金属衣架，纯白或极浅灰背景，正面完整展示廓形/版型/下摆长度，自然悬垂无褶皱，无人体无手部，均匀柔光，电商标准产品主图"},
    {"name": "挂拍侧面", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}挂拍侧45度，悬挂在衣架上，浅灰背景，展示侧面廓形/衣身厚度/下摆弧度，无人体无手部，自然悬垂，单侧柔光，突出版型立体感"},
    {"name": "挂拍细节", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}挂拍局部特写，铺在浅色背景前聚焦最有辨识度的工艺细节（领口/袖型/印花/纽扣/裤脚任选一），微距感，无人体，精致质感"},
    {"name": "挂拍全身", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}挂拍远景全身展示，完整套装比例与整体搭配效果，极简白色或浅灰背景，上到下完整呈现，无人体，均匀光，突出版型比例"},
    {"name": "挂拍场景", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}挂拍居家氛围图，悬挂在木质衣帽钩或原木衣架杆上，背景为浅色木墙或白色砖墙，旁边点缀少量生活道具（绿植/藤编篮筐/木质托盘），自然光，温馨居家感，无人体"},
]

# 向后兼容别名（旧代码引用保留）
FLATLAY_ONLY_FLOORS = _FLATLAY_FLOORS


# 平铺/挂拍各楼层专属英文场景描述（用于 _build_flatlay_image_prompt_en）
_FLATLAY_SCENE_EN = {
    "平铺主图": (
        "SHOT: Overhead flat-lay hero shot. Garment laid completely flat, face-up, centered on a pure white or cream-white seamless background. "
        "Camera directly above (90°). Full garment visible — entire silhouette, hem, collar, and print. "
        "Soft, even, diffused studio light. No hard shadows. Clean minimal presentation."
    ),
    "平铺细节": (
        "SHOT: Macro flat-lay close-up. Garment section laid on a natural off-white linen or cotton fabric surface. "
        "Camera above, slightly angled. Tight crop on the most distinctive detail: print pattern, collar stitching, cuff, or fabric weave. "
        "Generous negative space around the detail. Soft side light for gentle texture depth. No hard shadows."
    ),
    "平铺场景": (
        "SHOT: Lifestyle flat-lay. Garment laid flat on a light natural wood surface (pale oak or birch). "
        "2–3 small props placed BESIDE the garment without covering it: choose ONE set — (a) small dried flower bouquet + pebble, "
        "(b) tiny ceramic cup + sprig of eucalyptus, or (c) miniature potted succulent + linen ribbon. "
        "Props are clearly smaller than the garment. Diagonal composition. Camera 90° overhead. Warm soft window light from one side."
    ),
    "平铺叠搭": (
        "SHOT: Full-outfit flat-lay. Top and bottom garments laid flat side by side or slightly overlapping to show the complete set's color coordination and proportions. "
        "Light gray or pale blue cotton/linen background. Camera at 45° angle overhead for slight perspective. "
        "Full set visible. Even soft studio light. Composition emphasizes the outfit relationship."
    ),
    "平铺卖点": (
        "SHOT: Design-feature flat-lay close-up. Garment laid flat on pure white background. "
        "Bright, even studio lighting. Camera overhead. Frame tightly on the most visually distinctive design element: "
        "print distribution, silhouette outline, collar shape, or sleeve construction. "
        "Every design detail razor-sharp and fully visible."
    ),
    "挂拍正面": (
        "SHOT: Front hanger shot. Garment hung on a simple wooden or white metal hanger. "
        "Pure white or very light gray seamless background. Camera straight-on at garment level. "
        "Full garment visible — complete silhouette, hem length, collar, all prints. Natural drape, no wrinkles. "
        "Even soft frontal lighting. Standard e-commerce product white background."
    ),
    "挂拍侧面": (
        "SHOT: Side-angle hanger shot. Garment hung on hanger, rotated 45° to camera. "
        "Light gray background. Shows garment depth, fabric body, and hem arc from the side. "
        "Natural drape. Soft side lighting to reveal garment thickness and structure."
    ),
    "挂拍细节": (
        "SHOT: Hanger close-up detail. Camera zoomed in on the single most distinctive construction detail "
        "(collar, cuff, print section, button, or pant hem) while garment hangs. "
        "Clean pale background. Macro-style crop. Soft diffused light. Sharp clarity on fabric texture and stitching."
    ),
    "挂拍全身": (
        "SHOT: Full-length hanger shot. Full outfit (top + bottom if applicable) hung and visible from top to bottom. "
        "Pure white or very light gray background. Camera pulls back to show complete proportions. "
        "Even studio lighting. Entire hem and collar visible."
    ),
    "挂拍场景": (
        "SHOT: Lifestyle hanger shot. Garment hung on a wooden wall hook or natural wood clothing rail. "
        "Background: light wood-panel wall or white brick wall. "
        "1–2 small props placed nearby (small potted plant, woven basket, or wooden tray) — none blocking the garment. "
        "Natural daylight from the side. Warm, clean home atmosphere."
    ),
}


def _build_flatlay_only_floors(info: dict, floors_count: int, plan_id: str = "A") -> list[dict]:
    """平铺模式：plan_id='A' 全平铺，plan_id='B' 全挂拍。"""
    subcategory = info.get("subcategory") or info.get("name") or "商品"
    pool = _HANGER_FLOORS if (plan_id or "A").upper() == "B" else _FLATLAY_FLOORS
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


def _normalize_marketing_text(text: str) -> str:
    if not text:
        return ""
    swaps = {
        "爆款": "热门",
        "必买": "推荐",
        "怒推": "推荐",
        "顶级": "优选",
        "医用级": "安全材质",
        "母婴级": "亲肤材质",
        "权威认证": "可信信息",
    }
    for old, new in swaps.items():
        text = text.replace(old, new)
    return text.strip()


def _compressed_points(info: dict[str, Any], limit: int = 2) -> list[str]:
    raw = info.get("key_features") or []
    if not isinstance(raw, list):
        raw = [raw]
    points: list[str] = []
    for item in raw:
        text = _normalize_marketing_text(str(item or "").strip())
        if not text:
            continue
        text = text[:18]
        points.append(text)
        if len(points) >= limit:
            break
    return points


def score_floor_generation_risk(task_type: str, floor_name: str, prompt_cn: str, info: dict[str, Any], preserve: str = "outfit") -> dict[str, Any]:
    score = 0
    reasons: list[str] = []
    text = f"{floor_name} {prompt_cn} {info.get('user_extra', '')} {info.get('hero_selling_points', '')}"
    if task_type == "hero" and info.get("reference_analysis"):
        score += 15
        reasons.append("参考模板主图")
    if "儿童" in text or "童装" in text or info.get("age_range"):
        score += 10
        reasons.append("儿童商品")
    marketing_tokens = ["卖点", "标签", "文案", "海报", "A类", "母婴", "认证", "保障", "热推", "上新"]
    hits = sum(1 for token in marketing_tokens if token in text)
    if hits:
        score += min(30, hits * 5)
        reasons.append("营销文案密度高")
    if preserve == "loose":
        score += 10
        reasons.append("创意自由度高")
    if "主图 3" in floor_name or "核心卖点" in floor_name:
        score += 20
        reasons.append("卖点主图高风险")
    if "主图 1" in floor_name or "首图" in floor_name:
        score += 10
        reasons.append("首图含文案")
    if len(text) > 220:
        score += 15
        reasons.append("提示词过长")

    score = min(score, 100)
    if score >= 80:
        mode = "ultra_safe"
    elif score >= 60:
        mode = "textless_safe"
    elif score >= 35:
        mode = "compressed"
    else:
        mode = "normal"
    return {"risk_score": score, "risk_reasons": reasons, "prompt_mode": mode}


def _apply_prompt_mode(prompt_cn: str, info: dict[str, Any], floor_name: str, prompt_mode: str) -> str:
    safe_points = _compressed_points(info, limit=1)
    safe_point = safe_points[0] if safe_points else "舒适亲肤"
    if prompt_mode == "normal":
        return prompt_cn
    if prompt_mode == "compressed":
        return f"{prompt_cn}。降敏要求:保留原商品与结构,减少营销措辞与贴纸感,最多保留一个短卖点『{safe_point}』,不要长句堆叠"
    if prompt_mode == "textless_safe":
        return f"{prompt_cn}。降敏要求:保留原商品与结构,不要渲染可读长中文,不做多标签贴片,以无字或极少字方式表达『{safe_point}』"
    return f"{prompt_cn}。超安全模式:优先生成稳定商品图,不渲染可读文字,不使用营销贴纸,不做海报化堆叠,只保留当前商品主体与参考图结构"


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
    """把 reference_analysis.hero_template.text_slots 完整翻译成给 gpt-image-2 的文字渲染指令。
    每个 slot 包含 position / role / text(content) / style，让模型知道要渲染什么字、用什么字体、什么底色。
    editable 的主/副标题用我们的卖点替换原文；装饰英文/英文小字保持原 current_text。
    """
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
            # 长英文装饰语通常描述参考图商品（如"WEAR CUT UP JEANS"），
            # 套用到不同商品会语义错误 → 用通用短语替换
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
    if task_type == "hero" and (info.get("hero_flatlay_mode") or "none") == "only":
        return _build_flatlay_only_floors(info, floors_count, plan_id=plan.get("id", "A"))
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
            full += "画面要求:详情页成交结构优先,单屏只表达一个购买决策点,不要拼贴堆叠;每张图必须有至少一处简短中文功能文字(卖点/场景标签/工艺说明/尺码信息),字号中等手机端清晰可读;商品主体占画面50%以上不要过度留白;必须围绕当前商品事实组织画面,材质/尺码/场景/工艺各司其职"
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


def _hero_prompt_slot(floor_prompt_cn: str) -> str:
    text = floor_prompt_cn or ""
    if "主图 1" in text or "主图一" in text or "首图" in text:
        return "l1"
    if "主图 2" in text or "主图二" in text or "穿着效果" in text:
        return "l2"
    if "主图 3" in text or "主图三" in text or "核心卖点" in text:
        return "l3"
    return ""


def _build_flatlay_image_prompt_en(floor_name: str, info: dict, preserve: str, retry_feedback: str) -> str:
    """平铺/挂拍楼层专用 English prompt — 完全无人物，纯商品展示。
    使用 GPT Image 2 推荐的 Change/Preserve/Constraints 模式强锁服装细节。
    """
    feedback = f"\n\nIMPORTANT FIX FROM PREVIOUS ATTEMPT: {retry_feedback}" if retry_feedback else ""
    subcategory = info.get("subcategory") or info.get("name") or "garment"

    # ── 1. 服装细节锁定列表（Preserve 块）──────────────────────────────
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

    # ── 2. 场景描述（Change 块）——每张楼层各不相同 ───────────────────────
    scene_en = _FLATLAY_SCENE_EN.get(floor_name, "")
    if not scene_en:
        # fallback: generic
        if "挂拍" in floor_name:
            scene_en = (
                "SHOT: Hanger shot. Garment hung on a simple wooden or white metal hanger. "
                "Pure white or very light gray background. Natural drape. Even soft studio light."
            )
        else:
            scene_en = (
                "SHOT: Flat-lay. Garment laid completely flat face-up on a clean light surface. "
                "Camera overhead. Natural soft light. Full garment visible."
            )

    # ── 3. Constraints 块 ─────────────────────────────────────────────
    constraints = (
        "CONSTRAINTS:\n"
        "- NO human figures, NO body parts, NO hands, NO face anywhere in the frame\n"
        "- NO clothing hanger or mannequin visible in flat-lay shots\n"
        "- NO readable text, labels, badges, watermarks, or typography rendered in the image\n"
        "- NO extra props beyond what is specified in the shot description above\n"
        "- NO distortion, warping, or AI artifacts on the garment\n"
        "- Garment must be clean, wrinkle-free, and neatly arranged"
    )

    return (
        f"E-commerce product photography for a {subcategory} kidswear garment. "
        f"Generate a clean, commercial product image based on the REFERENCE garment in the uploaded image(s).\n\n"
        f"{preserve_block}\n\n"
        f"CHANGE (only these elements):\n"
        f"{scene_en}\n\n"
        f"{constraints}"
        f"{feedback}\n\n"
        f"{_CLARITY_INSTRUCTION} "
        f"Studio quality, premium commercial e-commerce photography. "
        f"Do NOT render any readable text in the image."
    )


def build_image_prompt_en(
    floor_prompt_cn: str,
    info: dict,
    preserve: str = "outfit",
    retry_feedback: str = "",
    risk_mode: str = "normal",
    prompt_mode: str = "normal",
    floor_name: str = "",
) -> str:
    # 平铺/挂拍楼层：完全无人物，走专用 prompt 路径
    if "平铺" in floor_name or "挂拍" in floor_name:
        return _build_flatlay_image_prompt_en(floor_name, info, preserve, retry_feedback)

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

    # 硬事实约束:材料 / 颜色 / 版型 / 卖点(从用户聊天 + 表单已合并到 info)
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
            # 背景升级：清洁化但严格匹配参考图明暗/色调
            color_tone = ref_analysis.get("color_tone") or ""
            bg_type = hero_template.get("background_constraints") or ref_analysis.get("background_type") or ""
            facts.append(
                "BACKGROUND QUALITY: clean up the background from reference imperfections (no wall cracks, stains, or dingy surfaces), "
                f"but STRICTLY preserve the reference's overall luminosity and color tone ({color_tone}). "
                "If the reference background is dark or moody, keep it dark and moody — do NOT brighten to plain white. "
                "Keep warm indoor atmosphere with subtle soft props (light textures, gentle shadows) for depth. "
                f"Background type: {bg_type}. Match the ambient lighting direction and intensity from the reference."
            )
            # 右侧剪影技法：参考图右侧小图通常是抠图/剪影风，需明确告知模型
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
            # SKU 细节保留（仅 normal 模式启用，避免叠加 compressed 后过审失败）
            design_list = info.get("design_details") or []
            if design_list and prompt_mode == "normal":
                detail_str = "; ".join(str(d) for d in design_list[:6])
                facts.append(
                    "GARMENT DETAILS (visible in the SKU reference, preserve when rendering): "
                    f"{detail_str}. "
                    "Match the fabric pattern density, sleeve cuff shape, hemline, and any visible construction seams to the SKU reference image."
                )
            # 文字渲染：把 text_slots 完整翻译成 gpt-image-2 可执行的文字渲染指令（仅 normal/compressed 启用）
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
    # textless_safe / ultra_safe：去掉年龄指定 + 简化 layout，降低 edit 接口被拒概率
    safe_escalated = prompt_mode in ("textless_safe", "ultra_safe")
    if safe_escalated:
        # 不指定年龄，用通用措辞；layout brief 只保留"服装+商品展示"核心意图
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


PLAN_HERO_STYLES_PROMPT = """你是资深童装电商主图美术指导。基于以下童装商品信息,输出 3 套差异化的主图/辅图视觉方案,并在最合适的方案上加"recommended": true(推荐 ⭐)。

严格返回 JSON,不要 markdown 包裹。格式:
{
  "plans": [
    {
      "id": "A",
      "title": "方案名(7字内,如:夏日小精灵)",
      "subtitle": "一句副标题(如:真实轻场景首图)",
      "style_desc": "主图视觉风格一句话描述,≥30字,包含主体、背景、光影、商品展示方式",
      "color_scheme": "主辅配色描述",
      "floor_logic": "5张主图分工,如'1.首图-完整展示+短卖点 → 2.穿着效果-xxx → 3.核心卖点-xxx → 4.细节质感-xxx → 5.氛围信任-xxx'",
      "memory_point": "核心记忆点,10-20字",
      "target_audience": "目标客群一句话",
      "copywriting_tone": "图上短文案语气",
      "recommended": false
    },
    { "id": "B", ...},
    { "id": "C", ..., "recommended": true}
  ],
  "expert_suggestion": {
    "recommended_id": "C",
    "reasons": [
      "平台适配:xxx",
      "首图抓眼:xxx",
      "卖点聚焦:xxx",
      "设计可行性:xxx"
    ]
  }
}

要求:
- 3 套方案必须是主图策略,不是详情页楼层策略;不要输出材质证据层、尺码决策层、购买保障层这类详情页结构
- floor_logic 必须按 5 张主图/辅图分工组织:首图完整展示 → 穿着效果 → 核心卖点 → 细节质感 → 氛围信任
- 首图必须 1 秒内看懂商品品类、套装结构、目标人群和 1 个最强短卖点;主体要大,背景有层次但不抢商品
- 图上文字最多 1-2 个短卖点,不得长文案、多标签、海报式大标题、密集贴纸
- 必须吃透商品事实:商品品类、颜色/图案、版型结构、目标年龄、核心卖点、使用场景和平台;floor_logic 至少写入一个用户提供的使用场景原文
- 材质只在细节/质感图或很短事实标签里出现;如果商品信息提供了材质原文,floor_logic 的第4张细节质感必须写入该材质原文
- 结构细节必须来自商品信息原文,如领口/袖口/纽扣/腰头/裤型/花型等,不要泛泛写“细节特写”
- 严禁编造检测数据、实验百分比、检测报告、官方认证、销量、买家晒单、售后权益、价格促销和品牌背书;除非商品信息或用户补充里明确提供
- 材质表达必须谨慎:只能基于用户提供的材质原文和已确认卖点组织表达,不得把一种材质写成另一种材质,不得编造认证、功能或未提供的成分属性
- 推荐方案要结合平台特性说明为什么首图更容易获得点击和停留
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
- 3 套方案必须差异明显(温馨治愈/精致仪式/科学功能 三种方向),但都必须服务详情页成交,不能只追求好看
- 每个方案的 floor_logic 必须按购买决策链组织:首屏利益点 → 材质/功能证据 → 场景使用 → 尺码决策 → 结构细节 → 信任/保障承接
- floor_logic 必须吃透商品事实:写入用户提供的材质原文、尺码范围、核心卖点、使用场景和目标年龄段;没有提供的信息不要编造
- 严禁编造检测数据、实验百分比、检测报告、官方认证、销量、买家晒单、售后权益、价格促销、品牌背书;除非商品信息或用户补充里明确提供
- 功能卖点只能做视觉化说明,不能生成具体数值(如透气率85%)、检测结论(如无刺激)或报告截图
- 材质表达必须谨慎:只能基于用户提供的材质原文和已确认卖点组织表达,不得把一种材质写成另一种材质,不得编造认证、功能或未提供的成分属性
- 尺码信息必须进入至少一个楼层,并说明它如何帮助下单决策
- 推荐的方案要结合平台特性给出具体理由
- 每个方案的 style_desc 要能让美术直接动手,避免空泛概念和与商品无关的场景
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
- 详情页必须按成交链路表达:首屏利益点 → 材质/功能证据 → 场景使用 → 尺码决策 → 结构细节 → 信任/保障承接
- 必须使用商品信息里的材质原文、尺码范围、核心卖点、使用场景和年龄段,不得编造认证、材质、价格、促销
- 严禁编造检测数据、实验百分比、检测报告、官方认证、销量、买家晒单、售后权益和品牌背书;功能卖点只能做视觉化说明,不能写具体测试数值或报告截图
- 材质表达只能引用商品信息中的材质原文和已确认卖点,不要套用固定材质话术,不要写成另一种面料的触感或属性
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
- 即使参考图主导视觉,详情页 floor_logic 仍必须服务成交链路:首屏利益点 → 材质/功能证据 → 场景使用 → 尺码决策 → 结构细节 → 信任/保障承接。
- floor_logic 必须写入商品材质原文、尺码范围、核心卖点、使用场景和目标年龄段;不要因复刻参考图而遗漏购买决策信息。
- 严禁编造检测数据、实验百分比、检测报告、官方认证、销量、买家晒单、售后权益、价格促销和品牌背书;除非用户明确提供。
- 材质表达必须谨慎,不得编造认证、价格、促销或未提供的成分属性。
"""


PLAN_HERO_TEMPLATE_PROMPT = """你是童装电商主图文字策划。用户上传了参考主图,系统已拆出 hero_template。你的任务不是重新设计主图,而是在参考图版式完全锁定的前提下,生成 2 套图片文字方案:

- 方案 A「文字高还原版」推荐:文字数量、位置、层级、语气尽量贴近参考图,只把文字内容替换成当前商品卖点。
- 方案 B「文字轻优化版」备选:版式和文字槽位不变,只让文字更短、更清晰或更符合平台转化。

严格返回 JSON,不要 markdown 包裹。格式:
{
  "plans": [
    {
      "id": "A",
      "title": "文字高还原",
      "subtitle": "按参考图文字槽位替换文案",
      "style_desc": "≥30字,说明布局完全继承参考图,只调整图上文字内容和文字语气",
      "color_scheme": "继承参考图色调并适配商品主色",
      "floor_logic": "N 张主图的文字分工,第1张必须按参考图首图文字槽位替换",
      "template_usage": "布局/构图/主体位置/背景/文字槽位均继承参考图",
      "hero_image_logic": "每张主图的文字表达重点",
      "selling_points": ["只允许出现在图片文字里的短卖点"],
      "generation_constraints": "版式不改;文字位置、字重、层级参考原图;只替换文字内容和轻微文字样式",
      "memory_point": "核心文案记忆点",
      "target_audience": "目标客群",
      "copywriting_tone": "文案语气",
      "recommended": true
    },
    {"id": "B", "recommended": false, ...}
  ],
  "expert_suggestion": {
    "recommended_id": "A",
    "reasons": ["模板锁定:xxx", "文字转化:xxx", "商品适配:xxx"]
  }
}

硬性要求:
- 不要引导修改布局、构图、主体站位、背景、商品呈现方式;这些全部按 hero_template/参考图继承。
- 两套方案的差异只能体现在图片文字内容、文字长短、语气和轻微文字样式上。
- 主图文字只能来自商品事实、用户补充、hero_template 的卖点槽位,不得编造认证/材质/尺码/价格/促销。
- 不要把详情页楼层逻辑套到主图,每张都是主图/辅图的文字分工。
"""


SUGGESTION_SCHEMA_PROMPT = """严格返回 JSON,不要 markdown 包裹。schema:
{
  "version": 1,
  "task_type": "hero | detail | replica",
  "stage": "planning | plan_adjust | post_generation_summary",
  "summary": "一句话总结当前最重要的建议",
  "focus": ["本阶段最该关注的 2-4 个方向"],
  "suggestions": [
    {
      "id": "sg_1",
      "scope": "task | plan | floor | variant",
      "category": "strategy | optimization | risk | action",
      "priority": "high | medium | low",
      "title": "短标题",
      "reason": "为什么要这样建议",
      "advice": "具体怎么做",
      "applies_to": {"plan_ids": ["A"], "floor_ids": [], "variant_ids": [], "task_type": "hero"},
      "action": {
        "type": "plan_adjust | regenerate | edit | manual_only",
        "target_type": "task | plan | floor | variant",
        "target_id": "A",
        "prompt_patch": "可直接作为调整/重生/修改要求的一句话",
        "confidence": 0.8
      }
    }
  ]
}
要求:
- suggestions 最多 4 条,必须可执行,不要空泛夸奖
- 不得编造商品事实、认证、材质、价格、促销
- action.prompt_patch 必须是中文短指令,不能超过 60 字
- 如果不适合执行,action.type 用 manual_only
"""

HERO_SUGGESTION_RULES = """# 主图动态建议规则
- 首图抓眼:缩略图 1 秒内能看懂商品和卖点
- 卖点聚焦:最多 1-2 个强卖点,不要堆长文案
- 主体突出:商品/模特不能被贴纸、道具、背景抢走
- 平台适配:淘宝偏信任,抖店偏冲击,小红书偏氛围
- 文字可读:图上字短、中等字号、手机端可读
- 参考图模板模式:布局锁定,只建议改文案/文字强度/轻微样式,不要建议改构图
"""

DETAIL_SUGGESTION_RULES = """# 详情图动态建议规则
- 信息结构:每层只讲一个重点,顺序帮助下单决策
- 面料证据:材质、触感、安全感要有可视化证据
- 尺码可读:尺码表/年龄身高信息必须规整清晰
- 场景说服:场景层承接使用情境,不要抢商品主体
- 工艺信任:细节近景要可信,避免泛泛而谈
- 转化承接:后段补信任/保障/适用人群,不只是好看
"""

REPLICA_SUGGESTION_RULES = """# 复刻动态建议规则
- 优先保护参考图中用户明确要复用的构图、视觉路径和商品呈现
- 明确哪些元素可变、哪些不可变
- 建议必须降低侵权式照搬风险,保留结构而非复制品牌/文案/Logo
"""


def build_dynamic_suggestion_prompt(task_type: str, stage: str, context: dict) -> str:
    import json

    rules = {
        "hero": HERO_SUGGESTION_RULES,
        "detail": DETAIL_SUGGESTION_RULES,
        "replica": REPLICA_SUGGESTION_RULES,
    }.get(task_type, DETAIL_SUGGESTION_RULES)
    stage_hint = {
        "planning": "方案刚生成,请判断用户最该怎么选、每个方案的机会点和风险点。",
        "plan_adjust": "方案刚按用户反馈微调,请判断改动是否命中反馈、下一步该选哪类方向。",
        "post_generation_summary": "图片已经生成,请基于楼层、质检和点评给出保留/重生/修改建议。",
    }.get(stage, "请给出当前阶段最有帮助的动态建议。")
    return f"""你是童装电商 AI 美术总监,正在为用户提供 Qwen 动态建议。

当前阶段:{stage}
阶段任务:{stage_hint}
任务类型:{task_type}

{rules}

{SUGGESTION_SCHEMA_PROMPT}

# 当前上下文 JSON
{json.dumps(context, ensure_ascii=False, indent=2)}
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
