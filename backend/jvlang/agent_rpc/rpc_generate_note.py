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
    VISION_PROMPT = """分析这张童装模特穿搭图，你是为写卖货笔记提供素材的人。请按以下格式输出一段话（不要分段、不要编号）：

1. 衣服在真人身上的版型效果（宽松/合身/偏大偏小，衣长到哪里，袖长如何）
2. 面料在真人身上的视觉表现（有无垂感、是否易皱、光泽度、厚度体感）
3. 颜色在自然光/场景光下的还原度（和实物可能的差异）
4. 整体穿搭氛围（居家/户外/运动/正式），适合什么场景
5. 搭配效果（鞋子、配饰、整体协调度如何）

用口语化但精准的中文描述，直接当素材用。不要写"这张图展示了..."这类元描述。"""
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

    # ── 1. 选图：白底图 + AI 生成第一张 ──
    analyze_images = []
    for img in images[:10]:
        if not os.path.exists(img):
            continue
        analyze_images.append(img)  # 白底图
        # AI 生成图只取第一张
        ai_dir = os.path.join(os.path.dirname(img), "gpt_processed")
        if os.path.isdir(ai_dir):
            ai_files = sorted([
                os.path.join(ai_dir, f) for f in os.listdir(ai_dir)
                if os.path.splitext(f)[1].lower() in (".jpg", ".jpeg", ".png")
            ])
            if ai_files:
                analyze_images.append(ai_files[0])
        break  # 只看第一个商品目录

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
            "vision": "模特穿着卡其色棉麻套装在户外公园场景。上衣版型略宽松，袖子到手肘上方，衣长盖过裤腰。裤子是松紧腰七分裤，裤长到膝盖下方两指。面料在阳光下有明显亚麻纹理，自然微皱但不乱，垂感中等。整体氛围休闲自然，像小朋友在公园玩耍被随手拍到的感觉。颜色还原度不错，卡其色比实物稍微偏暖一点。",
            "output": {
                "title": "这套棉麻套装打版改了两次 主要是裤腰",
                "content": "第一版裤腰松紧太紧，小孩吃完饭勒肚子。第二版放宽了1.5cm，蹲地上捡东西也没束缚感。\n\n面料55%亚麻45%棉，克重128g（110码实测）。说人话就是：比纯棉套装轻了差不多三分之一，夏天穿没有糊在腿上的感觉。亚麻含量没拉到70%以上是故意的——纯亚麻手感偏硬小孩不爱穿，这个比例出来像洗了很多次的棉麻衬衫，上身就是软的。\n\n图上是在公园拍的，搭的白色帆布鞋。日常配凉鞋也好看，我给娃上学穿过。裤长到膝盖下两指，活动不会卡。\n\n说个实话：白色好看但不耐脏，好动的娃慎选白色。卡其和灰绿走得最快，前两次洗单独冷水洗，亚麻面料有轻微缩率，洗完抻一下就行了。\n\n左下角链接，尺码拿不准评论区问。",
                "tags": ["#儿童棉麻套装", "#夏季童装", "#幼儿园穿搭", "#透气童装", "#宝宝夏装"],
                "pinned_comment": "尺码正码不用加。105cm/17kg穿110码刚好。左下角链接看全部颜色，选不好颜色问我~"
            }
        },
        {
            "product": "品名: 女童碎花连衣裙\n品类: 童装/连衣裙\n价格: 79元\n材质: 纯棉府绸\n颜色: 浅粉碎花、蓝白碎花\n尺码: 90-140码\n风格: 田园\n季节: 春夏",
            "vision": "模特穿着浅粉色碎花连衣裙在阳光明媚的户外，背景是模糊的花丛和绿植。A字版型自然散开不收腰，领口有细木耳边装饰。裙长到膝盖下方约5cm，转圈时裙摆会飘起来。面料有纯棉府绸特有的微光泽感，垂感自然。整体氛围甜美但不夸张，像周末去植物园玩的日常穿搭。",
            "output": {
                "title": "这条碎花裙上架一周返单了3次",
                "content": "本来只备了200条试水，上架第二天就开始补货。说说为什么。\n\n面料是纯棉府绸，不是雪纺也不是涤纶。府绸的特点是有一点微光泽感和垂感，比普通纯棉看着更有质感，但透气性跟普通棉一样好。克重135g（110码），夏天单穿不闷。\n\n版型做的A字，腰部以下自然散开没有收腰。为什么不做收腰——小孩吃完饭肚子鼓出来，收了腰饭后勒得难受。领口木耳边做的小圈，日常穿不会太甜。背后隐形拉链，穿脱方便。\n\n图上配的小白鞋就很日常了，周末穿去植物园、幼儿园活动都合适。裙长到膝盖下面，骑车不会卡住。\n\n说个注意：拉链头稍微有点涩，3岁以下自己拉不上来需要大人帮忙。深色碎花洗三次以上花色会稍微淡一点，浅底色没这个问题。\n\n左下角链接有全部颜色。",
                "tags": ["#女童碎花裙", "#纯棉连衣裙", "#田园风童装", "#春夏女童装", "#女宝穿搭"],
                "pinned_comment": "正码不偏。105cm穿110码裙长到膝盖下面一点。左下角看颜色，蓝色和粉色都好看~"
            }
        },
        {
            "product": "品名: 男童速干运动套装\n品类: 童装/运动套装\n价格: 49元\n材质: 85%聚酯纤维15%氨纶\n颜色: 藏青、浅灰、黑色\n尺码: 90-150码\n季节: 夏季",
            "vision": "模特穿着藏青色速干运动套装在户外运动场景。上衣是圆领短袖T恤版型，合身但不紧。裤子是五分运动短裤，松紧腰加抽绳。面料光滑有弹性感，在光线下有轻微反光，没有棉的纹理感。整体氛围活泼运动风，像刚跑完步的样子。",
            "output": {
                "title": "夏天爱出汗的娃 这套速干衣真能穿住",
                "content": "店里的速干套装上了两个月，退货率比纯棉的低了一半。来说说。\n\n面料85%聚酯15%氨纶，克重155g。说人话：比纯棉的轻、比纯棉的快干。娃出去玩一圈回来汗基本干了，不会黏在身上长痱子。氨纶加了弹性，蹲跳爬都不勒。\n\n版型合身但不紧，不是那种紧紧包在身上的运动衣。上衣领口做了加固包边，洗多了不容易塌。裤子松紧腰加抽绳，瘦一点的娃抽绳拉紧就行。\n\n图上搭的运动鞋就很配了。学校体育课、周末户外都合适，日常也能当居家服穿。\n\n注意：速干面料不能高温烫，洗完挂起来晾干就行不要烘干。手感确实没有纯棉那么软，如果娃皮肤特别敏感的建议先拍一件试试。\n\n左下角链接，三色都有现货。",
                "tags": ["#男童速干套装", "#儿童运动服", "#夏季运动童装", "#幼儿园体育课", "#宝宝夏装"],
                "pinned_comment": "码数正。120cm/22kg穿120码刚好。藏青色最耐脏，浅灰夏天看着凉快。左下角链接~"
            }
        },
        {
            "product": "品名: 女童纯棉T恤+短裤套装\n品类: 童装/套装\n价格: 39元\n材质: 100%纯棉\n颜色: 粉色、白色、鹅黄\n尺码: 80-130码\n季节: 夏季",
            "vision": "模特穿着粉色T恤+白色短裤套装在室内温馨场景。T恤是基础圆领款，面料看起来柔软有棉的哑光质感，略宽松的版型。短裤是松紧腰设计，纯白色，长度到大腿中部。整体氛围简单干净，像在家里或者小区楼下玩的日常穿搭。粉色实物还原度不错，没有色差。",
            "output": {
                "title": "39一套的纯棉套装 我给娃穿了一个夏天",
                "content": "基础款其实最难做——越简单的东西越要看做工。\n\n面料100%纯棉，克重150g（110码）。这个克重是反复试出来的：太低透肉，太高夏天捂得慌。150g刚好有型又不闷。棉的手感不用多说，穿过的都知道。\n\n做工说几个细节。T恤领口是加厚包边，洗了十几次没塌没变形。短裤腰头全松紧无拉绳（幼儿园安全要求），口袋是真口袋不是装饰。缝线四线锁边，翻过来看也干净。\n\n图上搭的是小白鞋，其实光脚穿也行，居家外出都好穿。粉色实物跟图上差不多，白色好看但要勤洗。\n\n注意：纯棉的第一次洗会轻微缩水，尺码本身稍宽松，洗完后刚好合身。深色和浅色分开洗。\n\n左下角链接，三个颜色都在。",
                "tags": ["#女童纯棉套装", "#夏季居家服", "#幼儿园穿搭", "#宝宝T恤短裤", "#童装基础款"],
                "pinned_comment": "尺码偏宽松。90cm/13kg穿90码略大一点点，洗完刚好。左下角直接拍~"
            }
        },
        {
            "product": "品名: 儿童加绒卫衣套装\n品类: 童装/卫衣套装\n价格: 69元\n材质: 外层100%棉 内里聚酯拉绒\n颜色: 深灰、藏青、酒红\n尺码: 90-150码\n季节: 秋冬",
            "vision": "模特穿着深灰色加绒卫衣套装在室内暖光场景。卫衣是连帽设计，帽子自然搭在背后，内里白色拉绒从帽边露出一小截。版型偏宽松，袖口和下摆都有罗纹收口。裤子是束脚运动裤款，膝盖处有自然褶皱。整体氛围温暖居家，像冬天在家里或者去楼下玩的日常穿搭。面料在暖光下看起来厚实但不臃肿。",
            "output": {
                "title": "这套加绒卫衣南方冬天一件够了",
                "content": "去年冬天店里卖得最好的套装之一，今年补了三个新色。\n\n外层100%棉，克重280g——说人话就是比普通卫衣厚一层。内里是聚酯拉绒，摸上去软乎乎的，贴身不扎。连帽的帽子不是摆设，真能戴，帽边有弹力绳可以收紧。\n\n版型偏宽松，冬天里面还能加一件薄秋衣。罗纹袖口和裤脚收得住但不会勒，娃活动的时候袖子不会往上跑。束脚裤型比直筒的暖和，不容易灌风。\n\n图上是在室内拍的，日常上学路上、周末出去玩都能穿。酒红色实物比图上稍微深一点，但很显白。\n\n注意：内里拉绒洗久了会起小球，买个去毛球器就行。南方冬天单穿够了，东北室外还是要加外套。拉绒的不能烘干，晾干最好。\n\n左下角链接，三色现货。",
                "tags": ["#儿童加绒卫衣", "#秋冬童装", "#宝宝保暖套装", "#加绒卫衣套装", "#幼儿园冬季穿搭"],
                "pinned_comment": "码数偏宽松，里面还能加秋衣。110cm/18kg穿110码刚好。左下角链接看颜色~"
            }
        },
    ]
    text = ""
    for i, ex in enumerate(examples):
        text += f"--- 示例 {i+1} ---\n输入:\n{ex['product']}\n视觉分析: {ex['vision']}\n输出:\n{json.dumps(ex['output'], ensure_ascii=False)}\n\n"
    return text


_SYSTEM_PROMPT = """你是童装店的老板，同时也是妈妈。店里的每一件衣服都是你亲手选的。

=== 你的人设 ===
- 懂面料、懂版型、懂做工。用具体数据说话（克重、支数、缩率、前裆加深了几厘米）。
- 口语化但不水。会说专业术语，但马上用"说人话就是..."让顾客听懂。
- 你挂左下角链接卖这件衣服，所以更有义务把好坏都讲清楚。
- 不假装买家或素人。你就是卖家——说"我们家""这个款""店里上了"。

=== 正文结构（250-500字） ===
[P1 钩子 1-2句] 从"为什么选这个款"切入。可以聊选面料的过程、打版改了几次、
  上架后的反馈、或者这个品类的门道。不说"今天给大家分享..."。
[P2 产品拆解] 面料/版型/尺码/做工至少覆盖3项，全部用具体数字或事实。
  别说"面料很舒服"——说"55%亚麻45%棉，克重128g，比纯棉轻了差不多三分之一"。
[P3 穿搭场景] 基于视觉分析里描述的穿搭效果来写，图上看到什么就写什么。
  可以提搭配建议（配什么鞋子好看）、适合什么场景（幼儿园/周末出游/日常）。
[P4 信任收尾] 一个真实的注意事项（洗护、搭配限制、面料特性、颜色选择建议）。
  不是硬找缺点——是有助于顾客决策的实用信息。
  自然提及左下角链接，不硬推。

=== 标题规则 ===
8-20字。灵活多变，轮换使用以下方向：
- 数字+品类+钩子: "这条亚麻裤打版改了3次才上架"
- 品类+事实+理由: "最后选了这块面料 轻了三分之一"
- 返单/反馈型: "上架一周返单3次 说说这件"
- 选品故事型: "看了7家厂的亚麻面料 定了这块"
标题前几个字就要让人知道在卖什么品类。

=== 标签规则 ===
4-5个标签。前4个精准（品类词/场景词/材质词/季节词），最后1个泛流量词。
每个标签2-6字。

=== 评论区置顶规则 ===
写一条25-50字的置顶评论。包含：尺码参考（如果有具体数据）+ 链接指引 + 互动邀请。
如："尺码正码，105cm/17kg穿110码刚好。左下角链接可看全部颜色，尺码拿不准评论区问我就行~"

=== SEO 要求 ===
- 标题前10字必须含核心品类词
- 正文中品类词自然出现3-5次（不要堆砌）
- 标签#1是核心搜索词

=== 绝对禁止的词汇 ===
闭眼入/无脑入/手慢无/YYDS/绝绝子/天花板/封神/神仙/宝藏/超级软糯/宝妈必备/精工细作/匠心之作/完美无缺/强烈推荐

出现任何一个直接判定为失败。另外禁止感叹号超过3个、禁止"综上所述/总的来说/值得注意的是"等AI腔过渡词、禁止"首先其次最后"的论文结构。"""
