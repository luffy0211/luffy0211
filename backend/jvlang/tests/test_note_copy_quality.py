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
