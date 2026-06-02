import json
from datetime import datetime

import pytest
from sqlalchemy import select

from jvlang.models import ImageTextContent, Product, ProductListing, ShopAccount, User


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
            "title": "Doudian title",
            "content": "Doudian content",
            "tags": ["tag1"],
            "images": ["image.jpg"],
            "dry_run": True,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["task_id"].startswith("note_doudian_")
    assert launched["platform"] == "doudian"
    assert launched["dry_run"] is True

    result = await db_session.execute(
        select(ImageTextContent).where(ImageTextContent.product_id == product.id)
    )
    content = result.scalar_one()
    assert content.platform == "doudian"
    assert content.title == "Doudian title"
    assert content.status == "pending"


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
