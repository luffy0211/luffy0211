from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from jvlang.models import Product, ProductListing, ShopAccount, User


async def _add_product(db_session, **kwargs):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    defaults = {
        "user_id": user.id,
        "title": "Test Product",
        "price": "99.00",
        "url": "https://example.com/product",
        "source": "tmall",
        "status": "pending",
    }
    defaults.update(kwargs)
    product = Product(**defaults)
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)
    return product


@pytest.mark.asyncio
async def test_list_products_empty(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/products", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


@pytest.mark.asyncio
async def test_list_products_pagination(async_client, auth_headers, db_session):
    for i in range(25):
        await _add_product(db_session, title=f"Product {i}")

    response = await async_client.get("/api/jvlang/products", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 25
    assert len(data["items"]) == 20

    response = await async_client.get("/api/jvlang/products?page=2", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 5


@pytest.mark.asyncio
async def test_list_products_search(async_client, auth_headers, db_session):
    await _add_product(db_session, title="Summer Dress")
    await _add_product(db_session, title="Winter Jacket")

    response = await async_client.get("/api/jvlang/products?search=Dress", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["title"] == "Summer Dress"


@pytest.mark.asyncio
async def test_list_products_filter_source(async_client, auth_headers, db_session):
    await _add_product(db_session, title="A", source="taobao")
    await _add_product(db_session, title="B", source="doudian")

    response = await async_client.get("/api/jvlang/products?source=taobao", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["source"] == "taobao"


@pytest.mark.asyncio
async def test_list_products_filter_status(async_client, auth_headers, db_session):
    await _add_product(db_session, title="A", status="pending")
    await _add_product(db_session, title="B", status="done")

    response = await async_client.get("/api/jvlang/products?status=done", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["status"] == "done"


@pytest.mark.asyncio
async def test_list_products_listed_only_uses_listing_records(async_client, auth_headers, db_session):
    listed = await _add_product(db_session, title="Listed Product", status="pending")
    await _add_product(db_session, title="Unlisted Product", status="listed")

    account = ShopAccount(
        user_id=listed.user_id,
        platform_code="doudian",
        account_name="listed-shop",
    )
    db_session.add(account)
    await db_session.flush()
    db_session.add(ProductListing(
        product_id=listed.id,
        shop_account_id=account.id,
        sale_title="Listed Sale Title",
        sale_price="99.00",
    ))
    await db_session.commit()

    response = await async_client.get("/api/jvlang/products?listed_only=true", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == listed.id


@pytest.mark.asyncio
async def test_list_products_has_platform_id_filters_empty_listing_ids(async_client, auth_headers, db_session):
    with_id = await _add_product(db_session, title="Listed With Platform ID", status="pending")
    without_id = await _add_product(db_session, title="Listed Without Platform ID", status="pending")

    account = ShopAccount(
        user_id=with_id.user_id,
        platform_code="xhs",
        account_name="xhs-shop",
    )
    db_session.add(account)
    await db_session.flush()
    db_session.add_all([
        ProductListing(
            product_id=with_id.id,
            shop_account_id=account.id,
            sale_title="Listed With Platform ID",
            sale_price="99.00",
            platform_product_id="6a1bb2fac4095100012198ca",
        ),
        ProductListing(
            product_id=without_id.id,
            shop_account_id=account.id,
            sale_title="Listed Without Platform ID",
            sale_price="88.00",
            platform_product_id="",
        ),
    ])
    await db_session.commit()

    response = await async_client.get(
        "/api/jvlang/products?listed_only=true&has_platform_id=true",
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == with_id.id


@pytest.mark.asyncio
async def test_list_products_note_listable_filters_before_pagination(async_client, auth_headers, db_session):
    base_time = datetime(2026, 1, 1, 12, 0, 0)
    note_product = await _add_product(db_session, title="Older Note Product", created_at=base_time)
    non_note_products = [
        await _add_product(
            db_session,
            title=f"Newer Non Note Product {i}",
            created_at=base_time + timedelta(minutes=i + 1),
        )
        for i in range(12)
    ]

    note_account = ShopAccount(
        user_id=note_product.user_id,
        platform_code="xhs",
        account_name="xhs-note-shop",
    )
    non_note_account = ShopAccount(
        user_id=note_product.user_id,
        platform_code="shipinhao",
        account_name="shipinhao-shop",
    )
    db_session.add_all([note_account, non_note_account])
    await db_session.flush()
    db_session.add(
        ProductListing(
            product_id=note_product.id,
            shop_account_id=note_account.id,
            sale_title="Older Note Product",
            sale_price="99.00",
            platform_product_id="xhs-123456",
        )
    )
    db_session.add_all(
        [
            ProductListing(
                product_id=product.id,
                shop_account_id=non_note_account.id,
                sale_title=product.title,
                sale_price="88.00",
                platform_product_id=f"spu-{product.id}",
            )
            for product in non_note_products
        ]
    )
    await db_session.commit()

    response = await async_client.get(
        "/api/jvlang/products?note_listable_only=true&page_size=12",
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == note_product.id
    assert data["items"][0]["listed_note_platforms"] == ["xhs"]


@pytest.mark.asyncio
async def test_get_product(async_client, auth_headers, db_session):
    product = await _add_product(db_session, title="My Product")

    response = await async_client.get(f"/api/jvlang/products/{product.id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "My Product"
    assert data["id"] == product.id


@pytest.mark.asyncio
async def test_get_product_not_found(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/products/99999", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_product(async_client, auth_headers, db_session):
    product = await _add_product(db_session, title="To Delete")

    response = await async_client.delete(f"/api/jvlang/products/{product.id}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["message"] == "已删除"

    response = await async_client.get(f"/api/jvlang/products/{product.id}", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_product_not_found(async_client, auth_headers):
    response = await async_client.delete("/api/jvlang/products/99999", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_batch_delete_products(async_client, auth_headers, db_session):
    p1 = await _add_product(db_session, title="Batch 1")
    p2 = await _add_product(db_session, title="Batch 2")

    response = await async_client.request(
        "DELETE", "/api/jvlang/products",
        headers=auth_headers,
        json={"ids": [p1.id, p2.id]}
    )
    assert response.status_code == 200
    assert "已删除 2 条" in response.json()["message"]


@pytest.mark.asyncio
async def test_products_unauthorized(async_client):
    response = await async_client.get("/api/jvlang/products")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_product_image_accepts_authorization_header(
    async_client, auth_headers, db_session, tmp_path
):
    image_path = tmp_path / "product.jpg"
    image_path.write_bytes(b"\xff\xd8\xff\xd9")
    product = await _add_product(db_session, main_images=str(image_path))

    response = await async_client.get(
        f"/api/jvlang/products/images/{product.id}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.content == b"\xff\xd8\xff\xd9"


# ── Edge case tests ──

@pytest.mark.asyncio
async def test_list_products_large_page(async_client, auth_headers, db_session):
    for i in range(3):
        await _add_product(db_session, title=f"Product {i}")

    response = await async_client.get("/api/jvlang/products?page=99999", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert data["items"] == []


@pytest.mark.asyncio
async def test_batch_delete_empty_ids(async_client, auth_headers):
    response = await async_client.request(
        "DELETE", "/api/jvlang/products",
        headers=auth_headers,
        json={"ids": []}
    )
    assert response.status_code == 200
    assert "已删除 0 条" in response.json()["message"]


@pytest.mark.asyncio
async def test_products_search_sql_injection_safe(async_client, auth_headers, db_session):
    await _add_product(db_session, title="Normal Product")

    response = await async_client.get(
        "/api/jvlang/products?search='; DROP TABLE products;--",
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_get_product_other_user(async_client, auth_headers, db_session):
    from jvlang.models import User as U
    from jvlang.routers.auth import _hash_password as hp
    other = U(
        username="otheruser_edge",
        email="otheredge@example.com",
        password_hash=hp("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()
    await db_session.refresh(other)
    product = await _add_product(db_session, user_id=other.id)

    response = await async_client.get(
        f"/api/jvlang/products/{product.id}", headers=auth_headers
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_product_image_keeps_query_token_compatibility(
    async_client, auth_headers, db_session, tmp_path
):
    image_path = tmp_path / "product.jpg"
    image_path.write_bytes(b"\xff\xd8\xff\xd9")
    product = await _add_product(db_session, main_images=str(image_path))
    token = auth_headers["Authorization"].split(" ", 1)[1]

    response = await async_client.get(
        f"/api/jvlang/products/images/{product.id}?token={token}",
    )

    assert response.status_code == 200
    assert response.content == b"\xff\xd8\xff\xd9"


@pytest.mark.asyncio
async def test_product_image_rejects_invalid_bearer_token(
    async_client, auth_headers, db_session, tmp_path
):
    image_path = tmp_path / "product.jpg"
    image_path.write_bytes(b"\xff\xd8\xff\xd9")
    product = await _add_product(db_session, main_images=str(image_path))

    response = await async_client.get(
        f"/api/jvlang/products/images/{product.id}",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
