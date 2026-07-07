"""
标题关键词匹配引擎 — 仅标题 Jaccard 相似度归组。
"""

import re

# 营销词/噪音词，匹配前去除
MARKETING_WORDS = {
    "2026", "2025", "新款", "爆款", "特价", "清仓", "促销",
    "限时", "秒杀", "包邮", "正品", "专柜", "正版",
    "现货", "批发", "一件代发", "厂家直销", "源头",
    "ins", "韩版", "日系", "欧美", "潮流", "百搭",
    "实拍", "原图", "无滤镜", "小红书同款", "抖音同款",
    "推荐", "热卖", "好评", "回头客", "加厚", "加绒",
}

# 停用词 — 对匹配无区分力的泛词
STOP_WORDS = {
    "童装", "女童", "男童", "儿童", "宝宝", "小孩", "中小童",
    "套装", "两件套", "三件套", "一件", "上衣", "裤子", "裙子",
    "夏装", "春装", "秋装", "冬装", "春秋", "四季",
    "纯棉", "棉", "舒适", "柔软", "透气", "宽松",
    "新品", "上架", "到货", "现货", "品质", "优质",
    "2026", "2025", "的", "和", "与", "及", "款", "色",
}


def extract_keywords(title: str) -> set[str]:
    """提取核心关键词：去标点 → 分词 → 去营销词和停用词。"""
    # 去标点符号
    cleaned = re.sub(r'[，。！？、；：""''【】《》（）\s\-/\\·\.\,\!]+', ' ', title)
    # 分词（按空格 + 二字以上词）
    tokens = [t.strip() for t in cleaned.split() if len(t.strip()) >= 2]
    # 去噪
    keywords = set()
    for token in tokens:
        if token in MARKETING_WORDS or token in STOP_WORDS:
            continue
        keywords.add(token)
    return keywords


def jaccard_similarity(set_a: set[str], set_b: set[str]) -> float:
    """Jaccard 相似度：交集 / 并集。"""
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def match_products(products: list[dict], threshold: float = 0.6) -> list[dict]:
    """
    对商品列表按标题关键词相似度归组，返回分组汇总结果。

    每个 product dict 需包含至少: title, sales_30d, shop_name
    """
    # 为每个商品预计算关键词
    product_keywords = []
    for p in products:
        kw = extract_keywords(p.get("title", ""))
        product_keywords.append(kw)

    # 贪心归组
    groups: list[list[int]] = []  # 每个组是 product 下标的列表

    for idx, kw in enumerate(product_keywords):
        matched_group = None
        best_sim = threshold

        for gi, group in enumerate(groups):
            # 取组内第一个商品的关键词做比较（组代表）
            group_kw = product_keywords[group[0]]
            sim = jaccard_similarity(kw, group_kw)
            if sim > best_sim:
                best_sim = sim
                matched_group = gi

        if matched_group is not None:
            groups[matched_group].append(idx)
        else:
            groups.append([idx])

    # 汇总每组
    results = []
    for group in groups:
        members = [products[i] for i in group]
        titles = [m.get("title", "") for m in members]
        master_title = _pick_master_title(titles)

        results.append({
            "match_key": _build_group_key(titles),
            "master_title": master_title,
            "shop_count": len(members),
            "total_sales_30d": sum(m.get("sales_30d", 0) or 0 for m in members),
            "total_sales_7d": sum(m.get("sales_7d", 0) or 0 for m in members),
            "members": members,
        })

    # 按总销量降序
    results.sort(key=lambda g: g["total_sales_30d"], reverse=True)
    return results


def _pick_master_title(titles: list[str]) -> str:
    """选最短但足够长的标题作为组代表。"""
    candidates = [t for t in titles if len(t) >= 10]
    if not candidates:
        candidates = titles
    return min(candidates, key=len)


def _build_group_key(titles: list[str]) -> str:
    """生成组指纹：各标题共有的前 3 个关键词拼接。"""
    all_kw = [extract_keywords(t) for t in titles]
    if not all_kw:
        return "unknown"
    common = all_kw[0]
    for kw in all_kw[1:]:
        common = common & kw
    key_parts = sorted(common)[:3]
    return "_".join(key_parts) if key_parts else titles[0][:20]
