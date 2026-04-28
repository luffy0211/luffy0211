"""楼层模板数据：详情页、主图、平铺/挂拍模板及场景描述。"""
from __future__ import annotations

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
     "prompt_cn": "温馨童装信任氛围图,柔色系,围绕适穿人群/易打理/日常陪伴写一句中文短文案(字号中等清晰可读),商品局部或叠放展示在画面一侧,只使用用户已提供的商品事实,不得编造认证/检测/销量/晒单/材质",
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


# 平铺楼层模板（plan A，全部无人物无衣架）— 2大场景 + 3细节特写
# floor 0: 大场景主图（深色木桌，精确跟随模板）
# floor 1: 大场景变体（浅色桌面，换道具组合，同样大场景）
# floor 2: 细节一（微距局部，聚焦1处工艺/印花，不露完整商品）
# floor 3: 细节二（面料质感，亚麻布衬底，侧光纹理感）
# floor 4: 廓形白底（纯白背景，完整廓形居中，无道具）
_FLATLAY_FLOORS = [
    {"name": "平铺主图", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}平铺生活氛围主图，深色亚光木桌面（深炭灰/近黑木纹，非白底），50-60度斜上方拍摄（非正俯拍，有轻微透视感），商品占画面65%左右居中，衣身顺直领口平展无褶皱堆叠，旁边点缀2个小道具（翻开的书刊/陶瓷杯/小玩偶任选，道具放画面边缘不遮挡商品），温暖左侧窗边自然光，无人体无手部无衣架，无文字水印，商品廓形/版型/印花/面料纹理全部清晰"},
    {"name": "平铺场景变体", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}平铺生活氛围图第二视角，铺在浅色原木桌面（浅桦木/白蜡木色调，非深色），斜线构图增加动感，俯视角，旁边点缀2-3个小道具（干花束/小绿植盆栽/素色陶瓷杯任选，与第一张道具组合不同），道具尺寸明显小于服装不遮挡细节，商品完整可见占画面60%以上，温暖窗边自然光，无人体无衣架"},
    {"name": "平铺细节一", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}局部平铺微距特写，聚焦最具辨识度的一处细节（领口工艺/印花图案/袖口设计/面料纹理任选一），铺在天然米白亚麻布或浅色棉布上，该细节占画面75-85%，不需要露出商品全貌，大幅留白，无人体无衣架，侧方柔光营造轻微立体感"},
    {"name": "平铺细节二", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}面料质感平铺特写，商品局部铺在天然亚麻布或粗纹棉布表面，聚焦面料编织纹理/布料手感质感/材质特色（与细节一聚焦点不同），侧方单向柔光强调材质立体感，占画面75-80%，无人体无衣架，高清质感呈现"},
    {"name": "平铺廓形", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}平铺廓形全貌，纯白背景，明亮均匀影棚光，商品正面完整居中占画面70%，展示整体廓形/版型/下摆长度/领型，衣身顺直无褶皱，无人体无衣架，无道具，商品所有设计细节全部清晰可见"},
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

# 单色套装版:把第 4 张"面料质感"替换为"套装组成图",
# 强调"几件凑一整套"的决策力(多色版灵魂图是色版矩阵,单色版靠组成感)。
# 其余 4 张沿用 _FLATLAY_FLOORS,共享同一引用避免漂移。
_FLATLAY_FLOORS_SINGLE = [
    _FLATLAY_FLOORS[0],  # 平铺主图
    _FLATLAY_FLOORS[1],  # 平铺场景变体
    _FLATLAY_FLOORS[2],  # 平铺细节一
    {"name": "平铺套装组成", "preserve": "strict", "aspect_ratio": "1:1",
     "prompt_cn_tpl": "{subcategory}套装全件构成图,套装所有件并排平铺在浅米色亚麻布或纯棉布背景上,以网格或柔和斜线方式排列让每件独立成块,每件旁边或上方加一行简短中文标签(如'上衣'/'裤子'/'外套',字号中等清晰可读),垂直俯拍,商品占总画面 70% 以上,所有件配色完全一致,均匀柔和影棚光,无人体无衣架无道具,强调'几件凑一整套'的整体性"},
    _FLATLAY_FLOORS[4],  # 平铺廓形
]

# 按颜色变体维度查表:set_analysis.color_variant 来自 qwen_vision.analyze_sku_set
FLATLAY_FLOORS_BY_VARIANT = {
    "multi": _FLATLAY_FLOORS,
    "single": _FLATLAY_FLOORS_SINGLE,
}

# 向后兼容别名（旧代码引用保留），默认指向多色版（用户最常见场景）
FLATLAY_ONLY_FLOORS = _FLATLAY_FLOORS


# 平铺/挂拍各楼层专属英文场景描述（用于 _build_flatlay_image_prompt_en）
_FLATLAY_SCENE_EN = {
    "平铺主图": (
        "SHOT: Lifestyle flat-lay on a dark charcoal matte wood surface "
        "(deep gray-black wood grain texture — NOT white, cream, or light colored surface). "
        "Camera angle: approximately 50-60° overhead with gentle downward perspective "
        "(NOT strict 90° top-down — this reveals the surface depth and adds lifestyle feel). "
        "Garment centered, filling approximately 65% of the frame. "
        "Place exactly 2 small lifestyle props at the EDGES of the frame, "
        "NOT touching or covering any part of the garment: choose TWO from — "
        "(a) an open fashion magazine or hardcover art book, "
        "(b) a small ceramic coffee cup, "
        "(c) a small stuffed plush toy. "
        "Lighting: warm natural daylight entering from upper-left; "
        "gentle soft directional shadows; no harsh flash or blown highlights."
    ),
    "平铺场景变体": (
        "SHOT: Lifestyle flat-lay on a light natural wood surface (pale birch or ash — NOT dark or gray). "
        "Camera angle: 90° overhead (strict top-down bird's eye view). "
        "Garment arranged diagonally across the frame for visual dynamism. "
        "Garment fills approximately 60-65% of the frame. "
        "Place 2-3 small props in the negative space around the garment — "
        "choose a DIFFERENT prop set from the main shot: "
        "(a) small dried flower bouquet + linen ribbon, "
        "(b) miniature potted succulent + pebble, or "
        "(c) sprig of eucalyptus + small ceramic dish. "
        "Props clearly smaller than the garment; none covering any part of it. "
        "Warm soft window light from one side."
    ),
    "平铺细节一": (
        "SHOT: Macro flat-lay close-up. ONE distinctive garment detail section laid on a natural off-white linen or cotton fabric surface. "
        "Camera directly above. TIGHT CROP — the full garment is NOT visible; only this detail area fills the frame. "
        "Focus on: print pattern, collar stitching, cuff construction, or fabric weave — choose the most distinctive one. "
        "This detail fills 75-85% of the frame. Generous negative space around it. "
        "Soft side light from one direction for gentle texture depth and shadow definition. No hard shadows."
    ),
    "平铺细节二": (
        "SHOT: Fabric texture macro flat-lay. Garment section laid on a natural linen or coarse-weave cotton surface. "
        "Camera directly above, slightly angled. Focus on the fabric's weave structure, material texture, and tactile quality. "
        "Choose a DIFFERENT detail area from shot floor 2 (e.g., if floor 2 showed collar, show fabric body or sleeve material here). "
        "Single directional side lighting to emphasize material depth and tactile feel. "
        "Fills 75-80% of the frame. Clean negative space."
    ),
    "平铺廓形": (
        "SHOT: Full-silhouette flat-lay on a pure white background. "
        "Camera directly overhead (90°). Bright, even studio lighting — no shadows, no harsh flash. "
        "Garment centered, filling approximately 70% of the frame. "
        "The complete garment is fully visible: collar, sleeves, body, hem — every edge razor-sharp. "
        "NO props. NO surface texture visible. Pure white seamless background. "
        "This is the clean, catalog-grade silhouette shot."
    ),
    "平铺套装组成": (
        "SHOT: Set-composition flat-lay showing every piece of the matching outfit. "
        "All pieces (top, bottom, and any additional layers) laid out side-by-side "
        "in a clean grid or gentle diagonal arrangement on a natural off-white linen "
        "or cotton background. Camera directly overhead (90°). "
        "Each piece occupies its own balanced section of the frame. "
        "Place a small minimal Chinese text label beside or above each piece naming it "
        "(e.g., '上衣' next to the top, '裤子' next to the pants, '外套' next to outerwear). "
        "All pieces share IDENTICAL colorway. "
        "Garments fill approximately 70% of the frame. "
        "Even soft studio lighting, no harsh shadows. "
        "NO props, NO model, NO hanger — focus purely on set completeness "
        "and the visible piece count."
    ),
    # 旧名称保留向后兼容（会被 floor_idx 逻辑覆盖）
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
        "SHOT: Front Hanger shot. Garment hung on a simple wooden or white metal hanger. "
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


_PLATFORM_HERO_STYLE = {
    "淘宝": "淘宝主图偏纯净白底和可信商品展示,主体清晰,避免夸张贴纸",
    "天猫": "天猫主图偏品牌质感和高级留白,强调品质与信任感",
    "抖店": "抖店主图偏强记忆点和快速决策,允许一个醒目卖点但不能杂乱",
    "拼多多": "拼多多主图偏价格/卖点直给和高识别度,信息要短促清楚",
    "京东": "京东主图偏专业可信和参数清晰,画面干净规整",
    "小红书": "小红书主图偏生活方式氛围和柔和审美,减少硬广感",
    "TikTok": "TikTok主图偏国际化短视频封面感,主体强、背景轻、文字极少",
}
