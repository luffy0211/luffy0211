from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from jvlang.models import Product, User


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
async def test_get_kpi_with_auth(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "efficiency" in data
    assert "business" in data
    assert "platform_health" in data


@pytest.mark.asyncio
async def test_get_kpi_unauthorized(async_client):
    response = await async_client.get("/api/jvlang/kpi")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_kpi_efficiency_fields(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    efficiency = response.json()["efficiency"]
    assert "total_products" in efficiency
    assert "listed_count" in efficiency
    assert "hot_count" in efficiency
    assert "hot_rate" in efficiency
    assert isinstance(efficiency["total_products"], int)
    assert isinstance(efficiency["listed_count"], int)
    assert isinstance(efficiency["hot_count"], int)
    assert isinstance(efficiency["hot_rate"], (int, float))


@pytest.mark.asyncio
async def test_kpi_business_fields(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    business = response.json()["business"]
    assert "month_gmv" in business
    assert "return_rate" in business
    assert isinstance(business["month_gmv"], (int, float))
    assert isinstance(business["return_rate"], (int, float))


@pytest.mark.asyncio
async def test_kpi_product_counts(async_client, auth_headers, db_session):
    await _add_product(db_session, title="Listed 1", status="listed")
    await _add_product(db_session, title="Listed 2", status="listed")
    await _add_product(db_session, title="Hot 1", status="hot")
    await _add_product(db_session, title="Pending 1", status="pending")
    await _add_product(db_session, title="Delisted 1", status="delisted")

    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    eff = response.json()["efficiency"]
    assert eff["total_products"] == 5
    assert eff["listed_count"] == 2
    assert eff["hot_count"] == 1
    assert eff["delisted_count"] == 1


@pytest.mark.asyncio
async def test_kpi_empty_db(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    eff = response.json()["efficiency"]
    assert eff["total_products"] == 0
    assert eff["listed_count"] == 0
    assert eff["hot_count"] == 0
    assert eff["hot_rate"] == 0.0
    assert eff["delisted_count"] == 0


@pytest.mark.asyncio
async def test_kpi_platform_health_fields(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    ph = response.json()["platform_health"]
    assert "doudian" in ph
    assert "xhs" in ph
    assert "pinduoduo" in ph
    assert ph["doudian"]["score"] == 4.5
    assert ph["doudian"]["status"] == "ok"


@pytest.mark.asyncio
async def test_kpi_hot_rate_calculation(async_client, auth_headers, db_session):
    eight_days_ago = datetime.now() - timedelta(days=8)
    await _add_product(db_session, title="Hot 1", status="hot", created_at=eight_days_ago)
    await _add_product(db_session, title="Hot 2", status="hot", created_at=eight_days_ago)
    await _add_product(db_session, title="Listed 1", status="listed", created_at=eight_days_ago)

    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    eff = response.json()["efficiency"]
    assert eff["hot_rate"] == round(2 / 3 * 100, 1)


@pytest.mark.asyncio
async def test_kpi_hot_rate_no_mature(async_client, auth_headers, db_session):
    await _add_product(db_session, title="Just Listed", status="listed")

    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    eff = response.json()["efficiency"]
    assert eff["hot_rate"] == 0.0


@pytest.mark.asyncio
async def test_kpi_sell_through_rate(async_client, auth_headers, db_session):
    await _add_product(db_session, title="Listed 1", status="listed")
    await _add_product(db_session, title="Listed 2", status="listed")
    await _add_product(db_session, title="Pending 1", status="pending")
    await _add_product(db_session, title="Pending 2", status="pending")

    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    biz = response.json()["business"]
    assert biz["sell_through_rate"] == 50.0


@pytest.mark.asyncio
async def test_kpi_sell_through_rate_empty(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    biz = response.json()["business"]
    assert biz["sell_through_rate"] == 0


@pytest.mark.asyncio
async def test_kpi_other_user_products_not_counted(async_client, auth_headers, db_session):
    from jvlang.routers.auth import _hash_password as hp
    other = User(
        username="otheruser_kpi",
        email="otherkpi@example.com",
        password_hash=hp("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()
    await db_session.refresh(other)

    default_user = (await db_session.execute(
        select(User).where(User.username == "testuser")
    )).scalars().first()

    await _add_product(db_session, title="My Listed", status="listed", user_id=default_user.id)
    await _add_product(db_session, title="Other Listed", status="listed", user_id=other.id)

    response = await async_client.get("/api/jvlang/kpi", headers=auth_headers)
    assert response.status_code == 200
    eff = response.json()["efficiency"]
    assert eff["total_products"] == 1
    assert eff["listed_count"] == 1
