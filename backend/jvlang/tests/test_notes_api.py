import json
from datetime import datetime

import pytest
from sqlalchemy import select

from jvlang.models import ImageTextContent, LoginState, Product, ProductListing, ShopAccount, User


async def _current_user(db_session):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    return result.scalar_one()


async def _add_product(
    db_session,
    user_id: int,
    title: str,
    listed: bool,
    platform_product_id: str = "",
    platform_code: str = "xhs",
    login_capability: str | None = None,
) -> Product:
    product = Product(
        user_id=user_id,
        title=title,
        price="39.9",
        source="selection",
        status="listed" if listed else "pending",
        main_images="image.jpg",
        created_at=datetime.now(),
    )
    db_session.add(product)
    await db_session.flush()

    if listed:
        account = ShopAccount(
            user_id=user_id,
            platform_code=platform_code,
            account_name=f"{platform_code}-note-shop-{product.id}",
        )
        db_session.add(account)
        await db_session.flush()
        db_session.add(ProductListing(
            product_id=product.id,
            shop_account_id=account.id,
            sale_title=title,
            sale_price="39.9",
            platform_product_id=platform_product_id,
        ))
        if login_capability:
            db_session.add(LoginState(
                user_id=user_id,
                shop_account_id=account.id,
                platform_code="xhs" if platform_code in {"xhs", "xhs_note", "xiaohongshu"} else platform_code,
                capability=login_capability,
                scope="shop",
                agent_id="agent-test",
                state_key=f"{platform_code}:{account.account_name}:{login_capability}",
                login_status="active",
                last_login_at=datetime.now(),
                last_verified_at=datetime.now(),
            ))

    await db_session.commit()
    await db_session.refresh(product)
    return product


@pytest.mark.asyncio
async def test_notes_generate_copy_returns_saved_draft_without_xhs_listing(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(db_session, user.id, "Unlisted Note Product", listed=False)
    product.ai_features_json = json.dumps({
        "xhs_note_draft": {
            "title": "Reusable title",
            "content": "Reusable content",
            "tags": ["#shared"],
            "copy_quality": {"quality_score": 90, "quality_reasons": ["cached ok"]},
            "updated_at": "2026-06-02T12:00:00",
        }
    })
    await db_session.commit()

    response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["cached"] is True
    assert data["title"] == "Reusable title"


@pytest.mark.asyncio
async def test_notes_publish_rejects_unlisted_product(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(db_session, user.id, "Unlisted Publish Product", listed=False)

    response = await async_client.post(
        "/api/jvlang/notes/publish",
        headers=auth_headers,
        json={
            "product_id": product.id,
            "title": "Title",
            "content": "Content",
            "tags": [],
            "images": ["image.jpg"],
            "dry_run": True,
        },
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_notes_publish_rejects_listed_product_without_platform_id(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(db_session, user.id, "Listed Without Platform ID", listed=True)

    response = await async_client.post(
        "/api/jvlang/notes/publish",
        headers=auth_headers,
        json={
            "product_id": product.id,
            "title": "Title",
            "content": "Content",
            "tags": [],
            "images": ["image.jpg"],
            "dry_run": True,
        },
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_notes_publish_doudian_creates_image_text_content(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    from jvlang.routers import notes as notes_router

    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Doudian Image Text Product",
        listed=True,
        platform_product_id="dd-123",
        platform_code="doudian",
        login_capability="listing",
    )
    launched = {}

    def fake_background(**kwargs):
        launched.update(kwargs)

    monkeypatch.setattr(notes_router, "_execute_content_publish_background", fake_background)

    response = await async_client.post(
        "/api/jvlang/notes/publish",
        headers=auth_headers,
        json={
            "platform": "doudian",
            "product_id": product.id,
            "title": "儿童套装 夏季幼儿园日常出门穿搭",
            "content": (
                "这款儿童套装适合幼儿园、日常出门，夏季穿比较实用。\n"
                "面料信息按详情页为准，页面重点看材质、版型和细节图。\n"
                "上下装搭在一起省心，搭配运动鞋或凉鞋都比较顺手。\n"
                "尺码和颜色按详情页可选项为准。"
            ),
            "tags": ["tag1"],
            "images": ["image.jpg"],
            "dry_run": True,
            "review_seconds": 300,
            "copy_quality_score": 90,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["task_id"].startswith("note_doudian_")
    assert launched["platform"] == "doudian"
    assert launched["dry_run"] is True
    assert launched["review_seconds"] == 300

    result = await db_session.execute(
        select(ImageTextContent).where(ImageTextContent.product_id == product.id)
    )
    content = result.scalar_one()
    assert content.platform == "doudian"
    assert "儿童套装" in content.title
    assert content.status == "pending"


@pytest.mark.asyncio
async def test_notes_publish_rejects_low_quality_xhs_copy(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Low Quality XHS Copy Product",
        listed=True,
        platform_product_id="xhs-low-quality",
        platform_code="xhs",
        login_capability="content",
    )

    response = await async_client.post(
        "/api/jvlang/notes/publish",
        headers=auth_headers,
        json={
            "platform": "xhs",
            "product_id": product.id,
            "title": "bad title",
            "content": "bad content",
            "tags": ["tag1"],
            "images": ["image.jpg"],
            "dry_run": True,
            "copy_quality_score": 40,
        },
    )
    assert response.status_code == 400
    assert "文案评分未达到" in response.json()["detail"]


@pytest.mark.asyncio
async def test_notes_publish_requires_login_state(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "No Login Note Product",
        listed=True,
        platform_product_id="xhs-no-login",
        platform_code="xhs",
    )

    response = await async_client.post(
        "/api/jvlang/notes/publish",
        headers=auth_headers,
        json={
            "platform": "xhs",
            "product_id": product.id,
            "title": "儿童套装 夏季幼儿园日常穿搭",
            "content": "这款儿童套装适合幼儿园日常出门穿，面料信息按详情页为准。",
            "tags": ["tag1"],
            "images": ["image.jpg"],
            "dry_run": True,
            "copy_quality_score": 90,
        },
    )

    assert response.status_code == 400
    assert "未登录" in response.json()["detail"]


@pytest.mark.asyncio
async def test_notes_generate_copy_returns_saved_draft(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Cached Copy Product",
        listed=True,
        platform_product_id="xhs-123",
    )
    product.ai_features_json = json.dumps({
        "xhs_note_draft": {
            "title": "Saved title",
            "content": "Saved content",
            "tags": ["#saved", "#tag"],
            "pinned_comment": "Saved pin",
            "copy_quality": {"quality_score": 90, "quality_reasons": ["cached ok"]},
            "updated_at": "2026-05-31T12:00:00",
        }
    })
    await db_session.commit()

    response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["cached"] is True
    assert data["title"] == "Saved title"
    assert data["content"] == "Saved content"
    assert data["tags"] == ["#saved", "#tag"]
    assert data["pinned_comment"] == "Saved pin"


@pytest.mark.asyncio
async def test_notes_generate_copy_returns_platform_saved_drafts(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Multi Platform Cached Copy Product",
        listed=True,
        platform_product_id="dd-platform-cache",
        platform_code="doudian",
    )
    product.ai_features_json = json.dumps({
        "doudian_note_draft": {
            "title": "Doudian saved title",
            "content": "Doudian saved content",
            "tags": ["#doudian"],
            "copy_quality": {"quality_score": 90, "quality_reasons": ["doudian cached ok"]},
            "updated_at": "2026-06-02T12:00:00",
        },
        "qianniu_note_draft": {
            "title": "Qianniu saved title",
            "content": "Qianniu saved content",
            "tags": ["#qianniu"],
            "copy_quality": {"quality_score": 92, "quality_reasons": ["qianniu cached ok"]},
            "updated_at": "2026-06-02T12:05:00",
        },
    })
    await db_session.commit()

    doudian_response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id, "platform": "doudian"},
    )
    qianniu_response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id, "platform": "qianniu"},
    )

    assert doudian_response.status_code == 200
    assert qianniu_response.status_code == 200
    doudian = doudian_response.json()
    qianniu = qianniu_response.json()
    assert doudian["cached"] is True
    assert doudian["title"] == "Doudian saved title"
    assert doudian["tags"] == ["#doudian"]
    assert qianniu["cached"] is True
    assert qianniu["title"] == "Qianniu saved title"
    assert qianniu["tags"] == ["#qianniu"]


@pytest.mark.asyncio
async def test_notes_generate_copy_regenerates_low_quality_cached_draft(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    from jvlang.ai import doudian_copywriter

    async def fake_generate_doudian_copy(product_dict):
        return {
            "title": "儿童短袖套装 100%棉夏季幼儿园日常穿搭",
            "content": "这款儿童短袖套装适合幼儿园、日常出门，夏季穿比较实用。\n面料信息是100%棉，页面重点看材质、版型和细节图。\n上下装搭在一起省心，搭配运动鞋或凉鞋都比较顺手。\n尺码段：90cm 100cm 110cm，下单前先按身高体重选。\n颜色可先看黄色，实际可选颜色以详情页为准。",
            "tags": ["#短袖套装", "#夏季童装", "#100%棉", "#幼儿园穿搭"],
            "pinned_comment": "",
            "title_candidates": ["儿童短袖套装 100%棉夏季幼儿园日常穿搭"],
            "facts_used": ["儿童短袖套装", "100%棉", "夏季"],
            "quality_score": 100,
            "quality_reasons": ["通过抖店图文基础检查"],
        }

    monkeypatch.setattr(doudian_copywriter, "generate_doudian_copy", fake_generate_doudian_copy)

    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Low Cached Copy Product",
        listed=True,
        platform_product_id="dd-low-cache",
        platform_code="doudian",
    )
    product.ai_features_json = json.dumps({
        "doudian_note_draft": {
            "title": "Low cached title",
            "content": "Low cached content",
            "tags": ["#bad"],
            "copy_quality": {"quality_score": 20, "quality_reasons": ["too short"]},
            "updated_at": "2026-06-02T12:00:00",
        }
    }, ensure_ascii=False)
    product.material = "100%棉"
    product.season = "夏季"
    product.height = "90cm 100cm 110cm"
    await db_session.commit()

    response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id, "platform": "doudian"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["cached"] is False
    assert data["quality_score"] >= 85
    assert data["title"] != "Low cached title"


@pytest.mark.asyncio
async def test_notes_history_returns_unified_image_text_contents(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "History Product",
        listed=True,
        platform_product_id="dd-history",
        platform_code="doudian",
    )
    db_session.add(ImageTextContent(
        product_id=product.id,
        platform="doudian",
        title="Doudian published content",
        body="content",
        tags=json.dumps(["#doudian"], ensure_ascii=False),
        image_urls=json.dumps(["https://cdn.example/doudian.jpg"]),
        status="published",
        platform_content_id="dd-content-1",
        published_at=datetime.now(),
    ))
    db_session.add(ImageTextContent(
        product_id=product.id,
        platform="qianniu",
        title="Qianniu failed content",
        body="content",
        tags=json.dumps(["#qianniu"], ensure_ascii=False),
        image_urls=json.dumps(["https://cdn.example/qianniu.jpg"]),
        status="failed",
        error_msg="publish button not found",
        created_at=datetime.now(),
    ))
    await db_session.commit()

    response = await async_client.get("/api/jvlang/notes/history", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2
    items = data["items"]
    by_title = {item["title"]: item for item in items}

    published = by_title["Doudian published content"]
    assert published["platform"] == "doudian"
    assert published["product_id"] == product.id
    assert published["product_title"] == "History Product"
    assert published["status"] == "published"
    assert published["success"] is True
    assert published["platform_content_id"] == "dd-content-1"
    assert published["tags"] == ["#doudian"]
    assert published["images"] == ["https://cdn.example/doudian.jpg"]

    failed = by_title["Qianniu failed content"]
    assert failed["platform"] == "qianniu"
    assert failed["status"] == "failed"
    assert failed["success"] is False
    assert failed["error"] == "publish button not found"


@pytest.mark.asyncio
async def test_notes_republish_failed_content_uses_existing_content_record(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    from jvlang.routers import notes as notes_router

    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Republish Content Product",
        listed=True,
        platform_product_id="qn-retry-1",
        platform_code="qianniu",
        login_capability="listing",
    )
    content = ImageTextContent(
        product_id=product.id,
        platform="qianniu",
        title="Retry title",
        body="Retry body",
        tags=json.dumps(["#retry"], ensure_ascii=False),
        image_urls=json.dumps(["retry.jpg"], ensure_ascii=False),
        status="failed",
        error_msg="button missing",
        platform_content_id="stale-id",
        published_at=datetime.now(),
    )
    db_session.add(content)
    await db_session.commit()
    await db_session.refresh(content)

    launched = {}

    def fake_background(**kwargs):
        launched.update(kwargs)

    monkeypatch.setattr(notes_router, "_execute_content_publish_background", fake_background)

    response = await async_client.post(
        f"/api/jvlang/notes/history/{content.id}/republish",
        headers=auth_headers,
        json={"dry_run": True, "browser_mode": "hidden"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["task_id"].startswith("content_retry_qianniu_")
    assert launched["content_id"] == content.id
    assert launched["platform"] == "qianniu"
    assert launched["dry_run"] is True
    assert launched["browser_mode"] == "hidden"

    await db_session.refresh(content)
    assert content.status == "pending"
    assert content.error_msg == ""
    assert content.platform_content_id == ""
    assert content.published_at is None


@pytest.mark.asyncio
async def test_notes_republish_requires_login_state(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Republish No Login Product",
        listed=True,
        platform_product_id="qn-no-login",
        platform_code="qianniu",
    )
    content = ImageTextContent(
        product_id=product.id,
        platform="qianniu",
        title="Retry title",
        body="Retry body",
        tags=json.dumps(["#retry"], ensure_ascii=False),
        image_urls=json.dumps(["retry.jpg"], ensure_ascii=False),
        status="failed",
    )
    db_session.add(content)
    await db_session.commit()
    await db_session.refresh(content)

    response = await async_client.post(
        f"/api/jvlang/notes/history/{content.id}/republish",
        headers=auth_headers,
        json={"dry_run": True},
    )

    assert response.status_code == 400
    assert "未登录" in response.json()["detail"]


@pytest.mark.asyncio
async def test_notes_republish_rejects_published_content(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Published Content Product",
        listed=True,
        platform_product_id="dd-published-1",
        platform_code="doudian",
    )
    content = ImageTextContent(
        product_id=product.id,
        platform="doudian",
        title="Published title",
        body="Published body",
        tags=json.dumps(["#published"], ensure_ascii=False),
        image_urls=json.dumps(["published.jpg"], ensure_ascii=False),
        status="published",
        platform_content_id="remote-published",
        published_at=datetime.now(),
    )
    db_session.add(content)
    await db_session.commit()
    await db_session.refresh(content)

    response = await async_client.post(
        f"/api/jvlang/notes/history/{content.id}/republish",
        headers=auth_headers,
        json={},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_notes_doudian_copy_uses_platform_specific_draft(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Platform Copy Product",
        listed=True,
        platform_product_id="xhs-789",
    )
    product.ai_features_json = json.dumps({
        "xhs_note_draft": {
            "images": [{"url": "https://cdn.example/shared.jpg"}],
            "title": "XHS title",
            "content": "XHS content",
            "tags": ["#xhs"],
            "updated_at": "2026-06-02T12:00:00",
        },
        "doudian_note_draft": {
            "title": "Doudian title",
            "content": "Doudian content",
            "tags": ["#doudian"],
            "updated_at": "2026-06-02T12:01:00",
        },
        "qianniu_note_draft": {
            "title": "Qianniu title",
            "content": "Qianniu content",
            "tags": ["#qianniu"],
            "updated_at": "2026-06-02T12:02:00",
        },
    }, ensure_ascii=False)
    await db_session.commit()

    for platform, title, content, tags in (
        ("doudian", "Doudian title", "Doudian content", ["#doudian"]),
        ("qianniu", "Qianniu title", "Qianniu content", ["#qianniu"]),
    ):
        response = await async_client.get(
            f"/api/jvlang/notes/draft/{product.id}?platform={platform}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["images"] == ["https://cdn.example/shared.jpg"]
        assert data["title"] == title
        assert data["content"] == content
        assert data["tags"] == tags


@pytest.mark.asyncio
async def test_notes_generate_doudian_copy_saves_doudian_draft(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    from jvlang.ai import doudian_copywriter

    async def fake_generate_doudian_copy(product_dict):
        return {
            "title": "儿童短袖套装 夏季幼儿园穿",
            "content": "这款儿童短袖套装适合幼儿园和日常出门。\n面料信息是100%棉，夏季穿更看重舒适和好打理。\n尺码段90-140，颜色尺码按详情页为准。",
            "tags": ["#短袖套装", "#夏季童装", "#100%棉", "#幼儿园穿搭"],
            "pinned_comment": "",
            "title_candidates": ["儿童短袖套装 夏季幼儿园穿"],
            "facts_used": ["儿童短袖套装", "100%棉", "夏季"],
            "quality_score": 96,
            "quality_reasons": ["通过抖店图文基础检查"],
        }

    monkeypatch.setattr(doudian_copywriter, "generate_doudian_copy", fake_generate_doudian_copy)

    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "儿童短袖套装",
        listed=True,
        platform_product_id="dd-789",
        platform_code="doudian",
    )
    product.material = "100%棉"
    product.season = "夏季"
    product.height = "90-140"
    await db_session.commit()

    response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id, "platform": "doudian", "force": True},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["pinned_comment"] == ""
    assert "短袖" in data["title"] or "套装" in data["title"]

    await db_session.refresh(product)
    features = json.loads(product.ai_features_json)
    assert "doudian_note_draft" in features
    assert features["doudian_note_draft"]["title"] == data["title"]
    assert features.get("xhs_note_draft", {}).get("title") != data["title"]


@pytest.mark.asyncio
async def test_notes_generate_qianniu_copy_saves_qianniu_draft(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    from jvlang.ai import qianniu_copywriter

    async def fake_generate_qianniu_copy(product_dict):
        return {
            "title": "儿童短袖套装 100%棉夏季日常穿",
            "content": "这款儿童短袖套装适合幼儿园和日常出门。\n面料信息是100%棉，页面重点可以看材质和版型。\n尺码段90-140，下单前建议按身高体重对照尺码表。",
            "tags": ["#短袖套装", "#夏季童装", "#100%棉", "#幼儿园穿搭"],
            "pinned_comment": "",
            "title_candidates": ["儿童短袖套装 100%棉夏季日常穿"],
            "facts_used": ["儿童短袖套装", "100%棉", "夏季"],
            "quality_score": 96,
            "quality_reasons": ["通过千牛图文基础检查"],
        }

    monkeypatch.setattr(qianniu_copywriter, "generate_qianniu_copy", fake_generate_qianniu_copy)

    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "儿童短袖套装",
        listed=True,
        platform_product_id="qn-789",
        platform_code="qianniu",
    )
    product.ai_features_json = json.dumps({
        "xhs_note_draft": {"title": "XHS title", "content": "XHS content", "tags": ["#xhs"]},
        "doudian_note_draft": {"title": "Doudian title", "content": "Doudian content", "tags": ["#doudian"]},
    }, ensure_ascii=False)
    product.material = "100%棉"
    product.season = "夏季"
    product.height = "90-140"
    await db_session.commit()

    response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id, "platform": "qianniu", "force": True},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["pinned_comment"] == ""
    assert "短袖" in data["title"] or "套装" in data["title"]

    await db_session.refresh(product)
    features = json.loads(product.ai_features_json)
    assert "qianniu_note_draft" in features
    assert features["qianniu_note_draft"]["title"] == data["title"]
    assert features["xhs_note_draft"]["title"] == "XHS title"
    assert features["doudian_note_draft"]["title"] == "Doudian title"


def test_doudian_copy_falls_back_on_unverified_promotion_words():
    from jvlang.ai.doudian_copywriter import _normalize_note

    product = {
        "name": "儿童短袖套装",
        "material": "100%棉",
        "season": "夏季",
        "sizes": "90-140",
        "color": "蓝白条纹",
    }

    note = _normalize_note(product, {
        "title": "儿童短袖套装 夏季幼儿园穿",
        "content": "这款儿童短袖套装柔软亲肤，透气不闷热，适合夏季出门。",
        "tags": ["#童装"],
    })

    assert "不闷热" not in note["content"]
    assert "亲肤" not in note["content"]
    assert "100%棉" in note["content"]


def test_doudian_copy_normalizes_material_and_preserves_size_values():
    from jvlang.ai.doudian_copywriter import generate_doudian_copy_sync

    note = generate_doudian_copy_sync({
        "name": "条纹小马短袖套装",
        "material": "其他材质(100%)",
        "fabric": "棉",
        "season": "夏季",
        "sizes": "90cm 100cm 110cm 120cm 130cm",
        "color": "黄色 蓝色",
        "gender": "女童",
        "style": "条纹套装",
    })

    assert note["quality_score"] == 100
    assert len(note["title"]) >= 18
    assert "其他材质" not in note["content"]
    combined = note["title"] + note["content"] + " ".join(note["tags"])
    assert "100%棉" not in combined
    assert "纯棉" not in combined
    assert "棉类面料" in combined
    assert "90cm 100cm 110cm" in note["content"]
    assert "舒适度" not in note["content"]


def test_doudian_copy_uses_category_specific_outerwear_copy():
    from jvlang.ai.doudian_copywriter import generate_doudian_copy_sync

    note = generate_doudian_copy_sync({
        "name": "男童防晒衣夏季轻薄外套",
        "material": "聚酯纤维",
        "season": "夏季",
        "sizes": "100cm 110cm 120cm 130cm",
        "color": "白色 灰色",
        "gender": "男童",
        "style": "防晒衣",
    })

    assert note["quality_score"] == 100
    assert "防晒衣" in note["title"]
    assert "外搭短袖" in note["content"]
    assert "搭配运动鞋或凉鞋" not in note["content"]


def test_qianniu_copy_falls_back_on_unverified_promotion_words():
    from jvlang.ai.qianniu_copywriter import _normalize_note

    product = {
        "name": "儿童短袖套装",
        "material": "100%棉",
        "season": "夏季",
        "sizes": "90-140",
        "color": "蓝白条纹",
    }

    note = _normalize_note(product, {
        "title": "儿童短袖套装 夏季幼儿园穿",
        "content": "这款儿童短袖套装有A类认证，抗菌不掉色，透气柔软，适合夏季出门。",
        "tags": ["#童装"],
    })

    assert "A类认证" not in note["content"]
    assert "抗菌" not in note["content"]
    assert "不掉色" not in note["content"]
    assert "透气" not in note["content"]
    assert "柔软" not in note["content"]
    assert "100%棉" in note["content"]


def test_qianniu_copy_uses_category_specific_single_item_copy():
    from jvlang.ai.qianniu_copywriter import generate_qianniu_copy_sync

    dress = generate_qianniu_copy_sync({
        "name": "女童碎花连衣裙公主裙",
        "material": "棉混纺",
        "season": "夏季",
        "sizes": "90cm 100cm 110cm",
        "color": "粉色",
        "gender": "女童",
        "style": "连衣裙",
    })
    outerwear = generate_qianniu_copy_sync({
        "name": "男童防晒衣夏季轻薄外套",
        "material": "聚酯纤维",
        "season": "夏季",
        "sizes": "100cm 110cm 120cm 130cm",
        "color": "白色 灰色",
        "gender": "男童",
        "style": "防晒衣",
    })

    assert "一件式穿搭" in dress["content"]
    assert "上衣和下装搭在一起" not in dress["content"]
    assert "外搭短袖" in outerwear["content"]
    assert "上衣和下装搭在一起" not in outerwear["content"]


def test_qianniu_copy_falls_back_when_content_has_no_line_breaks():
    from jvlang.ai.qianniu_copywriter import _normalize_note

    product = {
        "name": "儿童短袖套装",
        "material": "100%棉",
        "season": "夏季",
        "sizes": "90-140",
        "color": "蓝白条纹",
    }

    note = _normalize_note(product, {
        "title": "儿童短袖套装 夏季幼儿园穿",
        "content": "这款儿童短袖套装适合幼儿园和日常出门，面料信息是100%棉，尺码段90-140，颜色尺码按详情页为准。",
        "tags": ["#童装"],
    })

    assert "\n" in note["content"]
    assert "页面重点可以看材质" in note["content"]


def test_qianniu_copy_normalizes_generic_material_with_fabric():
    from jvlang.ai.qianniu_copywriter import generate_qianniu_copy_sync

    note = generate_qianniu_copy_sync({
        "name": "猫咪背带短裤套装",
        "material": "其他材质(100%)",
        "fabric": "棉",
        "season": "夏季",
        "sizes": "90cm 100cm 110cm",
        "color": "粉色 黄色 蓝色",
        "gender": "女",
    })

    assert "其他材质" not in note["content"]
    combined = note["title"] + note["content"] + " ".join(note["tags"])
    assert "100%棉" not in combined
    assert "纯棉" not in combined
    assert "棉类面料" in combined


@pytest.mark.asyncio
async def test_notes_draft_and_generate_images_return_saved_images(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Cached Image Product",
        listed=True,
        platform_product_id="xhs-456",
    )
    product.ai_features_json = json.dumps({
        "xhs_note_draft": {
            "images": [
                {"url": "https://cdn.example/a.jpg", "created_at": "2026-05-31T12:00:00"},
                {"url": "https://cdn.example/b.jpg", "created_at": "2026-05-31T12:00:00"},
            ],
            "title": "Saved title",
            "content": "Saved content",
            "tags": ["#saved"],
            "updated_at": "2026-05-31T12:00:00",
        }
    })
    await db_session.commit()

    draft_response = await async_client.get(
        f"/api/jvlang/notes/draft/{product.id}",
        headers=auth_headers,
    )
    assert draft_response.status_code == 200
    draft = draft_response.json()
    assert draft["images"] == ["https://cdn.example/a.jpg", "https://cdn.example/b.jpg"]
    assert draft["title"] == "Saved title"

    image_response = await async_client.post(
        "/api/jvlang/notes/generate-images",
        headers=auth_headers,
        json={"product_id": product.id},
    )
    assert image_response.status_code == 200
    data = image_response.json()
    assert data["success"] is True
    assert data["cached"] is True
    assert data["generated"] == ["https://cdn.example/a.jpg", "https://cdn.example/b.jpg"]


@pytest.mark.asyncio
async def test_notes_generate_images_force_uses_unique_oss_keys(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    from jvlang.agent_registry import agent_registry
    from jvlang.utils import oss_upload

    user = await _current_user(db_session)
    product = await _add_product(
        db_session,
        user.id,
        "Force Image Product",
        listed=True,
        platform_product_id="xhs-force-images",
    )
    product.ai_features_json = json.dumps({
        "xhs_note_draft": {
            "images": [
                {"url": "https://cdn.example/old-ai-1.jpg", "created_at": "2026-05-31T12:00:00"},
                {"url": "https://cdn.example/old-ai-2.jpg", "created_at": "2026-05-31T12:00:00"},
                {"url": "https://cdn.example/old-ai-3.jpg", "created_at": "2026-05-31T12:00:00"},
            ],
        }
    }, ensure_ascii=False)
    await db_session.commit()

    class Conn:
        agent_id = "test-agent"

    def fake_get_any_for_user(user_id):
        assert user_id == user.id
        return Conn()

    async def fake_call(agent_id, method, params, timeout=300.0):
        assert agent_id == "test-agent"
        assert method == "generate_images"
        assert timeout == 600.0
        return {
            "success": True,
            "generated_b64": ["AQ==", "Ag==", "Aw=="],
            "failed": 0,
            "total": 3,
        }

    uploaded_suffixes = []

    def fake_upload_image(local_path, product_id, suffix):
        uploaded_suffixes.append(suffix)
        return f"https://cdn.example/products/{product_id}/{suffix}.jpg"

    monkeypatch.setattr(agent_registry, "get_any_for_user", fake_get_any_for_user)
    monkeypatch.setattr(agent_registry, "call", fake_call)
    monkeypatch.setattr(oss_upload, "_upload_image", fake_upload_image)

    response = await async_client.post(
        "/api/jvlang/notes/generate-images",
        headers=auth_headers,
        json={"product_id": product.id, "force": True},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["cached"] is False
    assert data["generated"] == [
        f"https://cdn.example/products/{product.id}/{suffix}.jpg"
        for suffix in uploaded_suffixes
    ]
    assert uploaded_suffixes != ["ai_1", "ai_2", "ai_3"]
    suffix_parts = [suffix.split("_") for suffix in uploaded_suffixes]
    assert all(parts[0] == "ai" and parts[2] in {"1", "2", "3"} for parts in suffix_parts)
    assert len({parts[1] for parts in suffix_parts}) == 1

    await db_session.refresh(product)
    features = json.loads(product.ai_features_json)
    saved_urls = [item["url"] for item in features["xhs_note_draft"]["images"]]
    assert saved_urls == data["generated"]
