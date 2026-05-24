"""Prompt 模板系统 — 4 种场景 + per-product 随机模特参数"""
import json
import random

# ── 随机词库 ──
EYE_TYPES = ["灵动双眼皮大眼睛", "圆圆的杏眼", "细长丹凤眼", "明亮大圆眼"]
FACE_TYPES = ["鹅蛋脸肉嘟嘟", "圆脸婴儿肥", "瓜子脸精致", "小圆脸软萌"]
HAIR_STYLES_GIRL = [
    "长发自然微卷扎双马尾", "齐刘海短发波波头", "长发编蓬松麻花辫垂胸前",
    "高马尾发尾微卷", "短发齐耳别发卡", "长发披肩自然直"
]
HAIR_STYLES_BOY = [
    "自然黑棕色短发", "清爽碎发", "韩系纹理烫短发", "齐刘海短发"
]
EXPRESSIONS = [
    "甜美开心大笑", "自然放松微笑", "好奇张望", "俏皮眨眼",
    "阳光灿烂笑容", "安静温柔注视镜头"
]


def height_to_age(height_str: str) -> str:
    """身高→年龄映射"""
    try:
        h = int(height_str.replace("cm", "").split(";")[0].strip())
    except (ValueError, IndexError):
        return "5"
    if h <= 90:
        return "3"
    if h <= 110:
        return "5"
    if h <= 130:
        return "8"
    return "12"


def generate_model_params(gender: str) -> dict:
    """per-product 随机模特参数，同一商品多图复用"""
    is_boy = "男" in gender
    return {
        "eye": random.choice(EYE_TYPES),
        "face": random.choice(FACE_TYPES),
        "hair": random.choice(HAIR_STYLES_BOY if is_boy else HAIR_STYLES_GIRL),
        "expression": random.choice(EXPRESSIONS),
    }


# ── 四种场景模板 ──

OUTDOOR_TEMPLATE = """帮我生成图片：将参考图中的童装整套穿搭穿在{age}岁{gender}童模身上。
模特描述：{gender}童，皮肤白皙冷白皮，{eye}，{face}，{hair}，{expression}，体型匀称自然，五官精致，真实不假人，有儿童的自然神态。
服装要求：严格保留参考图中服装的所有设计细节——颜色({colors})、图案印花({pattern})、领口版型({collar})、袖口设计({sleeve})、面料质感({fabric})、纽扣/拉链/装饰位置完全一致，不可改变，自然穿着效果，布料褶皱和垂坠感自然。
场景：户外{scene_detail}，春日晴天，柔和自然光+金色逆光，绿色草地，周围有花丛树木。
构图：全身照，平视视角，人物居中，上下左右留环境空间，浅景深背景微虚化，突出人物和服装。
配件：{shoes}。
风格：甜美清新童装摄影，自然柔光，8K超高清，写实风格，发丝与面料纹理清晰可见，高质量，真实逼真，商业童装摄影标准。
负面约束：不加水印、不加logo、不扭曲服装款式、不改变图案颜色、不生成多余文字、不出现变形肢体、不出现成人、不出现其他儿童、去除原图水印和文字叠加。
比例 {ratio}。"""

STUDIO_TEMPLATE = """帮我生成图片：将参考图中的童装给{age}岁{gender}童模穿着，生成标准电商白底主图。
模特：{age}岁{gender}童模，白皙冷白皮皮肤，{eye}，{face}，{hair}，{expression}，五官精致，真实自然。
服装：参照参考图中的童装——{garment_type}，严格保留细节：颜色({colors})、图案({pattern})、领口({collar})、袖口({sleeve})、面料({fabric})、{key_features}完全一致，版型自然贴合儿童体型。
场景：纯白背景#FFFFFF，标准电商产品摄影棚，三点柔光均匀照明，底部5%透明度自然投影，无其他阴影。
构图：正面全身照，模特自然站立，双手自然垂放两侧，平视角度，商品居中占画面60-70%，上下留白。
风格：干净简约电商主图风，韩系童装摄影风格，色彩还原准确，8K超高清，面料质感真实，写实摄影。
负面约束：不加水印、不加logo、不出现品牌标识、背景保持纯白、不扭曲服装版型、不改变面料颜色质感、不生成多余元素、去除原图水印和文字叠加。
比例 1:1。"""

INDOOR_TEMPLATE = """帮我生成图片：将参考图中的童装穿搭穿在{age}岁{gender}童模身上，在温馨明亮的{scene_detail}中拍摄。
模特：{age}岁{gender}童模，白皙冷白皮，{eye}，{face}，{hair}，{expression}，真实自然的儿童神态。
服装：严格保留参考图中服装的所有设计细节——颜色({colors})、图案({pattern})、版型({collar}、{sleeve})、面料({fabric})完全一致，不可改变，自然的穿着褶皱和垂坠感。
场景：{scene_detail}，大窗户柔光+暖灯照明，浅色木地板，简约家具，窗外绿树或街景。
构图：中景全身照，平视视角，人物自然融入场景，有生活气息但不杂乱，适度景深。
配件：{shoes}。
风格：温馨生活感童装摄影，自然光为主，日系简约风，8K高清，细节丰富，色彩温暖柔和，真实家庭氛围感。
负面约束：不加水印、不加logo、不扭曲服装款式、服装细节不可变、不出现成人、不出现文字、去除原图水印和文字叠加。
比例 3:4。"""

STORE_TEMPLATE = """帮我生成图片：将参考图中的童装整套穿搭穿在{age}岁{gender}童模身上，在精致的童装店内拍摄。
模特：{age}岁{gender}童模，白皙冷白皮，{eye}，{face}，{hair}，{expression}，时尚精致，有镜头感。
服装：严格保留参考图中服装的所有设计细节——颜色({colors})、图案({pattern})、版型({collar}、{sleeve})、面料({fabric})完全一致，不可改变。
场景：高端童装店内，暖白光射灯照明，左侧展示架陈列同款不同色服装，右侧落地窗，窗外冬日街景，地面浅色木地板，背景墙暖色调，整体时尚雅致。
构图：中景全身照，平视微仰视角，人物居中偏左，右侧留出店铺空间，景深适中。
配件：{shoes}。
风格：高级感童装品牌摄影，商业棚拍+自然窗光混合，8K超高清，服装细节清晰，质感高级。
负面约束：不加水印、不加logo、不扭曲服装、不出现其他顾客、不出现收银台/价格牌、去除原图水印和文字叠加。
比例 3:4。"""

TEMPLATES = {
    "outdoor": OUTDOOR_TEMPLATE,
    "studio": STUDIO_TEMPLATE,
    "indoor": INDOOR_TEMPLATE,
    "store": STORE_TEMPLATE,
}


def build_prompt(scene: str, product, model_params: dict, image_index: int) -> str:
    """组装完整 prompt"""
    features = json.loads(product.ai_features_json or "{}")
    gender = "男童" if ("男" in (product.gender or "")) else "女童"
    age = height_to_age(product.height or "")
    colors = features.get("colors_detail") or (product.color or "")
    pattern = features.get("pattern_detail", "同原图")
    collar = features.get("collar", "")
    sleeve = features.get("sleeve", "")
    fabric = features.get("fabric_texture") or (product.fabric or product.material or "")
    key_features = features.get("key_features", "")
    garment_type = features.get("garment_type") or product.title or ""
    shoes = "白色帆布鞋" if gender == "女童" else "白色运动鞋"

    pose_hints = ["模特自然站立", "模特开心互动姿势", "模特侧身回眸", "模特轻提裙摆", "模特双手自然展开"]
    pose = pose_hints[image_index % len(pose_hints)]

    indoor_scenes = ["明亮的儿童房", "温馨的客厅", "阳光书房", "简约卧室"]
    outdoor_scenes = ["阳光草地公园", "花园小径", "户外草坪游乐场", "郊野花海"]

    template = TEMPLATES[scene]
    prompt = template.format(
        age=age, gender=gender,
        eye=model_params["eye"], face=model_params["face"],
        hair=model_params["hair"], expression=model_params["expression"],
        colors=colors, pattern=pattern, collar=collar, sleeve=sleeve,
        fabric=fabric, key_features=key_features, garment_type=garment_type,
        shoes=shoes,
        scene_detail=random.choice(indoor_scenes if scene == "indoor" else outdoor_scenes),
        ratio={"studio": "1:1", "outdoor": "1:1", "indoor": "3:4", "store": "3:4"}[scene],
    )
    prompt = prompt.replace("模特自然站立", pose)
    return prompt
