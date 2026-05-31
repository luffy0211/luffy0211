from datetime import datetime

import pytest
from sqlalchemy import select

from jvlang.models import Product, ProductListing, ShopAccount, User


async def _current_user(db_session):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    return result.scalar_one()


async def _add_product(db_session, user_id: int, title: str, listed: bool, platform_product_id: str = "") -> Product:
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
            platform_code="doudian",
            account_name=f"note-shop-{product.id}",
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
async def test_notes_generate_copy_rejects_unlisted_product(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = await _add_product(db_session, user.id, "Unlisted Note Product", listed=False)

    response = await async_client.post(
        "/api/jvlang/notes/generate-copy",
        headers=auth_headers,
        json={"product_id": product.id},
    )
    assert response.status_code == 404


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
