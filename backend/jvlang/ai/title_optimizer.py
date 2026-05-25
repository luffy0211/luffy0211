"""AI 标题优化 — 视觉模型识别商品图片 + 按平台风格改写标题"""
import base64
import logging
import os
import urllib.request

try:
    from jvlang.ai.api_client import chat_vision
except ImportError:
    from ai.api_client import chat_vision

logger = logging.getLogger("ai.title_optimizer")

# Platform-specific title style prompts

PLATFORM_STYLES = {
    "xiaohongshu": {
        "name": "小红书",
        "style": """你是童装店铺的运营，需要为小红书平台写商品标题。
小红书标题风格：
- 种草风，像一个懂行的老板在介绍货
- 口语化，自然不做作，不要像广告
- 可以从面料、版型、设计细节中选一个亮点作为标题钩子
- 15-25字，简短有力
- 禁止：感叹号超过1个、空洞形容词（"超好看""绝美"）、淘宝风关键词堆砌""",
        "max_length": 25,
    },
    "doudian": {
        "name": "抖音",
        "style": """你是童装店铺的运营，需要为抖音/抖店平台写商品标题。
抖音标题风格：
- 短促有力，适合主播念出来，口语化
- 用一个卖点打动人（透气、不闷汗、A类等）
- 10-20字，不要啰嗦
- 像朋友推荐，不要太商业
- 禁止：长串关键词、淘宝风堆砌、夸张营销词汇""",
        "max_length": 20,
    },
    "weixin": {
        "name": "微信小店",
        "style": """你是童装店铺的运营，需要为微信小店/视频号写商品标题。
微信标题风格：
- 朴实直白，像给朋友介绍产品
- 重点突出材质、安全等级（A类）、尺码范围
- 12-20字，信息密度适中
- 信任建设为主，不夸张
- 禁止：淘宝风堆砌、网红用语、夸张感叹号""",
        "max_length": 20,
    },
    "qianniu": {
        "name": "千牛/淘宝",
        "style": """你是童装店铺的运营，需要为千牛/淘宝平台写商品标题。
淘宝标题风格：
- SEO优化，属性词丰富但保持可读性
- 包含：年份季节+适用性别+品类+核心属性+风格
- 20-35字
- 买家搜索什么就写什么，便于搜索命中
- 禁止：无意义的装饰词、纯粹为了凑字数的重复""",
        "max_length": 35,
    },
}


def _get_product_first_image_base64(product) -> dict | None:
    """获取商品第一张图片的 base64 编码，优先 OSS URL。"""
    image_url = None
    if product.oss_image_urls:
        first = product.oss_image_urls.split(";")[0].strip()
        if first:
            image_url = first
    if not image_url and product.main_images:
        first = product.main_images.split(";")[0].strip()
        if first:
            image_url = first

    if not image_url:
        return None

    try:
        if image_url.startswith("http"):
            req = urllib.request.Request(image_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                img_data = resp.read()
        elif os.path.exists(image_url):
            with open(image_url, "rb") as f:
                img_data = f.read()
        else:
            return None

        b64 = base64.b64encode(img_data).decode("utf-8")
        mime = "image/jpeg"
        if image_url.lower().endswith(".png"):
            mime = "image/png"
        elif image_url.lower().endswith(".webp"):
            mime = "image/webp"
        return {"base64": b64, "mimeType": mime}
    except Exception as e:
        logger.error(f"Failed to load product image: {e}")
        return None


async def optimize_title(product, platform_code: str) -> str:
    """为指定平台优化商品标题。"""
    platform = PLATFORM_STYLES.get(platform_code)
    if not platform:
        platform = PLATFORM_STYLES["xiaohongshu"]

    img = _get_product_first_image_base64(product)
    if not img:
        return product.title or ""

    # Build attribute description
    attrs = []
    if product.style:
        attrs.append(f"风格: {product.style}")
    if product.color:
        attrs.append(f"颜色: {product.color}")
    if product.material:
        attrs.append(f"材质: {product.material}")
    if product.fabric:
        attrs.append(f"面料: {product.fabric}")
    if product.season:
        attrs.append(f"季节: {product.season}")
    if product.gender:
        attrs.append(f"性别: {product.gender}")
    if product.height:
        attrs.append(f"尺码范围: {product.height}")

    attr_text = "、".join(attrs) if attrs else "暂无属性信息"

    prompt = f"""{platform['style']}

商品属性信息：
- 原标题：{product.title}
- {attr_text}

请根据商品图片和属性信息，为{platform['name']}平台写一个不超过{platform['max_length']}字的商品标题。

只返回标题文本，不要加引号、不要加解释、不要加平台名。"""

    try:
        result = await chat_vision(prompt, [img])
        title = result.strip().strip('"').strip("'").strip()
        if not title:
            return product.title or ""
        return title
    except Exception as e:
        logger.error(f"Title optimization failed for product {product.id}: {e}")
        raise


async def optimize_title_from_dict(item: dict, platform_code: str = "weixin") -> str:
    """为上架器 dict 格式的商品生成 AI 标题（读本地图片）。"""
    original_title = item.get("title", "")
    image_dir = item.get("image_path", "")

    # 读首张本地图片 → base64
    img = None
    if image_dir and os.path.isdir(image_dir):
        for fname in sorted(os.listdir(image_dir)):
            fpath = os.path.join(image_dir, fname)
            if os.path.isfile(fpath) and fname.lower().endswith(
                (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
            ):
                try:
                    with open(fpath, "rb") as f:
                        img_data = f.read()
                    b64 = base64.b64encode(img_data).decode("utf-8")
                    mime = "image/jpeg"
                    if fname.lower().endswith(".png"):
                        mime = "image/png"
                    elif fname.lower().endswith(".webp"):
                        mime = "image/webp"
                    elif fname.lower().endswith(".gif"):
                        mime = "image/gif"
                    img = {"base64": b64, "mimeType": mime}
                    break
                except Exception:
                    continue

    platform = PLATFORM_STYLES.get(platform_code, PLATFORM_STYLES["weixin"])

    # 构建属性描述
    attrs = item.get("attrs", {})
    attr_parts = []
    if item.get("style"):
        attr_parts.append(f"风格: {item['style']}")
    elif attrs.get("风格"):
        attr_parts.append(f"风格: {attrs['风格']}")
    if item.get("color"):
        attr_parts.append(f"颜色: {item['color']}")
    elif attrs.get("颜色分类"):
        attr_parts.append(f"颜色: {attrs['颜色分类']}")
    if item.get("material"):
        attr_parts.append(f"材质: {item['material']}")
    elif attrs.get("材质成分"):
        attr_parts.append(f"材质: {attrs['材质成分']}")
    if item.get("fabric"):
        attr_parts.append(f"面料: {item['fabric']}")
    elif attrs.get("面料"):
        attr_parts.append(f"面料: {attrs['面料']}")
    if item.get("season"):
        attr_parts.append(f"季节: {item['season']}")
    elif attrs.get("适用季节"):
        attr_parts.append(f"季节: {attrs['适用季节']}")
    if item.get("sizes"):
        attr_parts.append(f"尺码: {item['sizes']}")
    elif attrs.get("身高"):
        attr_parts.append(f"尺码: {attrs['身高']}")
    attr_text = "、".join(attr_parts) if attr_parts else "暂无属性信息"

    prompt = f"""{platform['style']}

商品属性信息：
- 原标题：{original_title}
- {attr_text}

请根据{'商品图片和' if img else ''}属性信息，为{platform['name']}平台写一个不超过{platform['max_length']}字的商品标题。

只返回标题文本，不要加引号、不要加解释、不要加平台名。"""

    try:
        if img:
            result = await chat_vision(prompt, [img])
        else:
            from jvlang.ai.api_client import chat
            result = await chat(prompt)
        title = result.strip().strip('"').strip("'").strip()
        return title if title else original_title
    except Exception as e:
        logger.error(f"optimize_title_from_dict failed: {e}")
        return original_title
