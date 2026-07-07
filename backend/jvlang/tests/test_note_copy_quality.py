from jvlang.services.note_copy_quality import optimize_note_copy


def test_optimize_note_copy_softens_risky_claims_and_preserves_facts():
    product = {
        "name": "女童条纹短袖套装",
        "category": "童装",
        "style": "韩系休闲",
        "season": "夏季",
        "material": "聚酯纤维",
        "color": "粉色、蓝色",
        "sizes": "90-140cm",
        "gender": "女童",
        "safety_level": "B类",
    }
    raw_note = {
        "title": "闭眼入的纯棉A类童装天花板",
        "content": "这套真的必买，纯棉不起球不掉色。首先版型很好，总的来说绝绝子。",
        "tags": ["#童装", " 女童穿搭 ", "#纯棉", "夏季童装"],
        "pinned_comment": "",
    }

    note = optimize_note_copy(product, raw_note, "粉色条纹，适合幼儿园日常穿")

    combined = note["title"] + note["content"]
    assert "闭眼入" not in combined
    assert "必买" not in combined
    assert "纯棉" not in combined
    assert "A类" not in combined
    assert 8 <= len(note["title"]) <= 20
    assert 80 <= len(note["content"]) <= 220
    assert "条纹" in note["facts_used"]
    assert "夏季" in note["facts_used"]
    assert all("#" not in tag for tag in note["tags"])
    assert "纯棉" not in note["tags"]
    assert len(note["tags"]) >= 5
    assert note["quality_score"] < 100
    assert note["quality_reasons"]


def test_optimize_note_copy_builds_publish_ready_copy_from_sparse_raw_note():
    product = {
        "name": "男童连帽卫衣套装",
        "category": "童装",
        "style": "运动风",
        "season": "春秋",
        "material": "棉混纺",
        "color": "灰色",
        "sizes": "100-150cm",
        "gender": "男童",
    }

    note = optimize_note_copy(product, {"title": "", "content": "", "tags": []}, "周末出游，连帽设计")

    assert note["title"]
    assert note["content"].endswith("。")
    assert "左下角" in note["content"]
    assert "问我" in note["content"]
    assert len(note["title_candidates"]) >= 1
    assert len(note["tags"]) >= 5
    assert note["quality_score"] >= 80


def test_optimize_note_copy_rewrites_adult_fashion_language_for_childrenswear():
    product = {
        "name": "韩嘟服饰&条纹小马短袖套装",
        "category": "童装",
        "style": "韩式",
        "season": "夏季",
        "material": "聚酯纤维",
        "color": "粉色",
        "sizes": "90-140cm",
        "gender": "女",
        "safety_level": "B类",
    }
    raw_note = {
        "title": "条纹小马短袖套装 这个粉色不显黑",
        "content": (
            "这套的设计亮点在条纹和小马的搭配。"
            "条纹是细条纹，间距均匀，视觉上显瘦。"
            "小马图案是刺绣的，不是印花，洗多了不会裂开。"
            "粉色选的是柔和的粉，不荧光，黄皮娃穿也不显黑。"
        ),
        "tags": ["女童短袖套装", "韩式童装", "夏季女童装", "显瘦套装"],
        "pinned_comment": "",
    }

    note = optimize_note_copy(product, raw_note, "粉色条纹，小马刺绣，适合幼儿园日常穿")
    combined = note["title"] + note["content"] + " ".join(note["tags"])

    assert "显瘦" not in combined
    assert "不显黑" not in combined
    assert "黄皮" not in combined
    assert "不会裂开" not in combined
    assert "洗多了" not in combined
    assert "幼儿园" in note["title"] or "幼儿园" in note["content"]
    assert "周末出门" in note["content"]
    assert "拍照" in note["content"]
    assert "小马" in note["content"]
    assert "条纹" in note["content"]
    assert "显瘦套装" not in note["tags"]
    assert len(note["tags"]) >= 6
    assert note["quality_score"] >= 90


def test_optimize_note_copy_cleans_real_childrenswear_generation_edges():
    product = {
        "name": "韩嘟服饰&条纹小马短袖套装",
        "category": "童装",
        "style": "韩式",
        "season": "夏季",
        "material": "棉(100%)",
        "color": "粉色",
        "sizes": "90-140cm",
        "gender": "女",
        "safety_level": "B类",
    }
    raw_note = {
        "title": "纯棉条纹+小马刺绣 这套夏天穿真不闷",
        "content": "纯棉材质很舒服，粉色条纹和小马细节适合幼儿园，娃穿上就不想脱。",
        "tags": ["女宝穿搭", "夏季童装", "幼儿园穿搭", "透气童装"],
        "pinned_comment": "",
    }

    note = optimize_note_copy(product, raw_note, "粉色条纹，小马细节，幼儿园日常")
    combined = note["title"] + note["content"] + " ".join(note["tags"]) + " ".join(note["title_candidates"])

    assert "娃" not in combined
    assert "不想脱" not in combined
    assert "女宝" not in combined
    assert "不闷" not in combined
    assert "透气" not in combined
    assert "棉(100%)" not in note["content"]
    assert "棉100" not in " ".join(note["tags"])
    assert "棉质面料" in note["content"]
    assert "棉质童装" in note["tags"]
    assert "女童穿搭" in note["tags"]
    assert "女童" in note["facts_used"]
    assert "纯棉未在商品字段确认" not in note["quality_reasons"]
    assert note["quality_score"] >= 90


def test_optimize_note_copy_rejects_unconfirmed_title_detail_and_hype():
    product = {
        "name": "韩嘟服饰&条纹小马短袖套装",
        "category": "童装",
        "style": "韩式",
        "season": "夏季",
        "material": "棉(100%)",
        "color": "粉色",
        "sizes": "90-140cm",
        "gender": "女",
        "safety_level": "B类",
    }
    raw_note = {
        "title": "条纹+蝴蝶结 这套套装穿去幼儿园被追着问",
        "content": "粉色条纹和小马细节适合幼儿园日常穿，整体不是夸张的款。",
        "tags": ["女童条纹套装", "幼儿园穿搭", "夏季童装"],
        "pinned_comment": "",
    }

    note = optimize_note_copy(product, raw_note, "粉色条纹，小马细节，幼儿园日常")
    combined_titles = note["title"] + " ".join(note["title_candidates"])

    assert "蝴蝶结" not in combined_titles
    assert "被追着问" not in combined_titles
    assert "条纹小马" in note["title"]
    assert "标题装饰词未在商品字段确认: 蝴蝶结" in note["quality_reasons"]
    assert "标题表达过度夸张: 被追着问" in note["quality_reasons"]
    assert note["quality_score"] >= 90


def test_optimize_note_copy_cleans_latest_bad_generation():
    product = {
        "name": "韩嘟服饰&条纹小马短袖套装",
        "category": "童装",
        "style": "韩式",
        "season": "夏季",
        "material": "棉(100%)",
        "color": "粉色",
        "sizes": "90-140cm",
        "gender": "女",
        "safety_level": "B类",
    }
    raw_note = {
        "title": "条纹小马短袖套装 这个设计娃活动不勒肚子",
        "content": (
            "这套的设计我第一眼就看中了\n\n"
            "说人话就是：娃吃完饭肚子鼓鼓的也不勒，蹲下捡玩具、跑跳都舒服\n\n"
            "面料是100%棉感，夏天穿不闷\n\n"
            "左下角链接看颜色，尺码拿不准评论区问我。"
        ),
        "tags": ["女童短袖套装", "韩式童装", "夏季纯棉套装", "宝宝穿搭", "童装上新"],
        "pinned_comment": "",
    }

    note = optimize_note_copy(product, raw_note, "无")
    combined = note["title"] + note["content"] + " ".join(note["tags"]) + " ".join(note["title_candidates"])

    assert "娃" not in combined
    assert "宝宝" not in combined
    assert "不勒肚子" not in combined
    assert "勒肚子" not in combined
    assert "100%" not in combined
    assert "不闷" not in combined
    assert "不挑身材" not in combined
    assert "纯棉套装" not in note["tags"]
    assert "条纹小马" in note["title"]
    assert note["quality_score"] >= 85


def test_optimize_note_copy_does_not_infer_pure_cotton_from_generic_material():
    product = {
        "name": "舒衣阁&兔子警官防蚊裤套装",
        "category": "童装",
        "style": "韩式",
        "season": "夏季",
        "material": "其他材质(100%)",
        "fabric": "棉",
        "color": "粉",
        "sizes": "90cm 100cm 110cm 120cm 130cm 140cm",
        "gender": "女",
        "safety_level": "B类",
    }
    raw_note = {
        "title": "儿童套装 兔子警官防蚊裤女童夏季纯棉",
        "content": "这套是100%棉材质，纯棉夏季穿很合适，适合幼儿园日常出门。",
        "tags": ["女童套装", "夏季纯棉套装", "100%棉", "幼儿园穿搭"],
        "pinned_comment": "",
    }

    note = optimize_note_copy(product, raw_note, "粉色套装，适合幼儿园日常")
    combined = note["title"] + note["content"] + " ".join(note["tags"]) + " ".join(note["title_candidates"])

    assert "100%棉" not in combined
    assert "纯棉" not in combined
    assert "其他材质" not in combined
    assert "棉类面料" in note["content"] or "棉类童装" in note["tags"]
    assert "棉类童装" in note["tags"]
