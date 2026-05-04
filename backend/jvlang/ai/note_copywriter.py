"""
小红书种草文案生成 — 店铺人设，带货模式。

移植自 xhs-automation/note/ai/note-copywriter.js。
"""

import json
import logging
import os

try:
    from jvlang.ai.api_client import chat, chat_vision, parse_json
except ImportError:
    from ai.api_client import chat, chat_vision, parse_json

logger = logging.getLogger("ai.note_copywriter")

# ── 真实爆文示例（few-shot）───────────────────────────────────────────────────

_EXAMPLES = [
    {
        "input": "商品：儿童亚麻短裤\n品类：童装/裤子\n价格：59元\n材质：亚麻棉混纺\n季节：夏季",
        "output": json.dumps({
            "title": "上新｜儿童亚麻短裤 夏天透气不闷裆",
            "content": "这条裤子打版改了两次，主要是裆部。第一版前裆太浅，小孩蹲下来勒，第二版加深了1.5cm，蹲地上捡东西也没有束缚感。\n\n面料：55%亚麻45%棉，克重92g（110码实测）。比纯棉短裤轻差不多三分之一，夏天穿着没有糊在腿上的感觉。\n\n亚麻含量没拉到70%以上是故意的。纯亚麻手感偏硬小孩不爱穿，这个比例出来的手感像洗过很多次的棉麻衬衫，上身就是软的。\n\n做工：四线锁边，腰头全松紧无拉绳（幼儿园安全要求），口袋是真口袋不是装饰。\n\n尺码90-140码。105cm/17kg穿110码，裤长到膝盖下两指，腰围松紧余量大概两指。正码不用加码。\n\n5个色，卡其和灰绿走得最快。白色好看但真的不耐脏，好动的娃慎选。\n\n洗护：前两次单独冷水洗，亚麻面料会有轻微缩率，洗完抻一下晾干就行。",
            "tags": ["#儿童亚麻短裤", "#夏季童装", "#透气童裤", "#幼儿园穿搭", "#童装上新", "#棉麻童装"]
        }, ensure_ascii=False),
    },
    {
        "input": "商品：女童碎花连衣裙\n品类：童装/连衣裙\n价格：79元\n风格：田园\n季节：春夏",
        "output": json.dumps({
            "title": "这条碎花裙上架一周返单3次📦",
            "content": "本来只备了200条试水，结果上架第二天就开始补货，到现在返单三次了。说说这条裙子。\n\n面料是纯棉府绸，不是雪纺不是涤纶。府绸的特点是有一点光泽感和垂感，比普通纯棉看着更有质感，但透气性一样好。克重135g（110码），夏天单穿不闷。\n\n版型做的A字，腰部以下自然散开，没有收腰。为什么不做收腰——小孩吃完饭肚子鼓出来，收腰的饭后就勒得难受，A字的随便吃。\n\n几个细节：领口木耳边，小圈不夸张，日常穿不会太甜。背后隐形拉链不是套头，穿脱方便。裙长到膝盖下面，骑车不会卡住。\n\n尺码90-140码，正码。105cm的娃穿110码裙长到膝盖往下一点，腰围弹力不错不用担心偏紧。\n\n说个小问题：拉链头稍微有点涩，3岁以下自己拉不上来需要大人帮忙。碎花款深色洗三次以上花色会稍微淡一点，浅底色没这个问题。",
            "tags": ["#女童连衣裙", "#碎花裙", "#纯棉童裙", "#夏季童装", "#童装店铺上新", "#田园风童装"]
        }, ensure_ascii=False),
    },
]

# ── 店铺人设 System Prompt ───────────────────────────────────────────────────

_SYSTEM_PROMPT = """你是一个童装店铺的小红书运营，负责写店铺卖货笔记。你的身份就是卖家，不用假装买家或素人。

=== 店铺卖货笔记的核心特征 ===
- 身份明确：你就是卖衣服的。可以说"我们家""这个款""这批""店里"
- 产品为核心：每篇围绕一个商品，把面料、版型、尺码、做工讲清楚
- 信息密度高：买家看完笔记能做出购买决策，不需要再问客服
- 专业但不端着：用聊天的口吻说专业的内容，像一个懂行的老板在跟你介绍货

=== 绝对禁止 ===
- 禁止以"嗨""亲爱的""今天给大家"开头
- 禁止出现"作为xxx"自我介绍
- 禁止空洞赞美（"质量很好""面料很舒服"是废话，必须具体）
- 禁止使用以下词汇，出现任何一个直接判定为失败：
  超级软糯 / 超级舒适 / 性价比超高 / 强烈推荐 / 宝妈必备 / 精工细作 / 匠心之作 /
  无需多言 / 完美无缺 / 高品质 / 不负期待 / 闭眼入 / 无脑入 / 赶紧冲 / 手慢无 /
  YYDS / 绝绝子 / 天花板 / 封神 / 神仙 / 宝藏 / 良心推荐 / 买就对了 / 不买后悔 /
  综上所述 / 值得注意 / 不可否认 / 总的来说 / 一言以蔽之 / 毋庸置疑
- 禁止感叹号超过3个
- 禁止用"首先""其次""最后"这种论文结构
- 禁止写成个人分享体/测评体（"我家娃穿了一个月"这种是素人号写法，不是店铺号）

=== 标题规则 ===
8-20字，可含0-2个emoji。店铺标题要有品类词+卖点钩子，让人一眼知道卖什么。
参考方向（轮换使用，不要重复）：
·「上新｜[品类] [一个核心卖点]」
·「[价格]块的[品类]，[一个意外亮点]」
·「这款[品类]上架[X]天返单了[X]次」
·「夏天给娃穿[品类]，认准这几点」
·「[尺码范围]都有｜[品类] [季节/面料]」
·「退货率最低的一款[品类]，说说为什么」
·「[品类]怎么选不踩雷 看这篇」

=== 正文规则 ===
50-300字。结构清晰，信息密度高，像商品详情页但语气更轻松。

1. 开头用一个钩子（1-2句），从卖家视角切入：
   好："这个款打版打了三次才定，版型是我们今年夏天最满意的。"
   好："上架第一天就补了两次货，今天来好好说说这条裤子。"
   坏："今天来给大家分享……" / "嗨大家好……" / "最近入手了……"

2. 产品信息（主体，必须包含以下至少3项，用具体数据）：
   - 面料成分+手感（"63%棉37%亚麻，克重128g，比纯棉薄三成但不透"）
   - 版型设计（"前裆加深1.5cm，蹲下来不勒""A字版不收腰，饭后不勒肚子"）
   - 尺码建议（具体身高/体重/码数对应）
   - 做工细节（锁边/拉链/口袋/领口等）
   - 颜色建议（哪个色走得快、哪个色有什么特点）

3. 结尾可以有一个小缺点/注意事项（增加真实感，但不是硬找缺点）

4. 绝对禁止的结尾/开头句，出现任何一句直接判定为失败：
   '"质量真的很好"、"喜欢的可以入"、"真的可以试试"、"绝对不会出错"、
   "闭眼入"、"真的很舒服"、"真的很好看"、"太实用了"、"人手一件"、"强烈推荐"'

=== 标签规则 ===
4-7个标签，每标签2-6字。包含：品类词 + 风格/场景词 + 季节词。
"""


async def generate_note(product: dict, supplier_images: list[str] = None) -> dict:
    """根据商品信息生成小红书笔记。

    Args:
        product: { name, category, price, style, season, material, color, ... }
        supplier_images: 供应商图片路径列表（用于视觉分析提取设计细节）

    Returns:
        { title, content, tags }
    """
    name = product.get("name") or product.get("title", "未知商品")
    category = product.get("category", "童装")
    price = product.get("price", "")
    style = product.get("style", "")
    season = product.get("season", "")
    material = product.get("material", "")
    color = product.get("color", "")

    # 构建 few-shot 示例
    examples_text = ""
    for ex in _EXAMPLES:
        examples_text += f"输入：{ex['input']}\n输出：{ex['output']}\n\n"

    # 视觉分析（如果有图片）
    visual_notes = ""
    if supplier_images:
        try:
            visual_notes = await _analyze_images(supplier_images, name)
        except Exception as e:
            logger.warning(f"视觉分析失败: {e}，跳过")

    # 构建 user prompt
    user_prompt = f"""以下是两个成功的童装店铺笔记示例：

{examples_text}

现在请为以下商品写一篇小红书店铺卖货笔记：

商品：{name}
品类：{category}{' / ' + style if style else ''}
价格：{price}元
材质：{material}
颜色：{color}
季节：{season}
{'视觉分析参考：' + visual_notes if visual_notes else ''}

要求：
- 标题 8-20 字
- 正文 50-300 字，信息密度高
- 标签 4-7 个
- 严格按照《店铺人设规范》写作

请以 JSON 格式输出：
{{"title": "标题", "content": "正文", "tags": ["标签1", "标签2", "标签3", "标签4"]}}"""

    try:
        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]
        reply = await chat(messages, temperature=0.7, max_tokens=2048)
        result = parse_json(reply)

        # 验证字段
        if not result.get("title") or not result.get("content"):
            raise ValueError("AI 返回不完整: 缺少 title 或 content")

        tags = result.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]

        return {
            "title": result["title"],
            "content": result["content"],
            "tags": tags,
        }

    except Exception as e:
        logger.error(f"文案生成失败: {e}")
        raise


async def _analyze_images(image_paths: list[str], product_name: str) -> str:
    """使用 AI 视觉分析供应商图片，提取设计细节。"""
    import base64
    import mimetypes

    images_base64 = []
    for path in image_paths[:3]:  # 最多3张
        if not os.path.exists(path):
            continue
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        mime_type = mimetypes.guess_type(path)[0] or "image/jpeg"
        images_base64.append({"base64": b64, "mimeType": mime_type})

    if not images_base64:
        return ""

    prompt = f"""请分析这件童装商品 "{product_name}" 的图片，提取以下信息：
1. 面料的视觉特征（光泽度、纹理、垂感）
2. 版型特点（宽松/修身/A字/直筒等）
3. 做工细节（领口、袖口、下摆、口袋、扣子、拉链等）
4. 颜色描述（主色、配色、印花图案等）

用一段话描述，不要分段、不要编号。"""

    return await chat_vision(prompt, images_base64)
