"""Shop Accounts API 测试"""
import pytest
from jvlang.models import ShopAccount


@pytest.mark.asyncio
async def test_list_accounts_empty(async_client, auth_headers):
    r = await async_client.get("/api/jvlang/shop-accounts", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.asyncio
async def test_create_account(async_client, auth_headers):
    r = await async_client.post("/api/jvlang/shop-accounts", json={
        "platform_code": "doudian", "account_name": "我的抖店"
    }, headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["platform_code"] == "doudian"
    assert data["account_name"] == "我的抖店"
    assert data["supported_capabilities"] == ["after_sale", "listing"]
    assert data["login_capabilities"] == {}
    assert "id" in data


@pytest.mark.asyncio
async def test_list_accounts(async_client, auth_headers, db_session):
    from sqlalchemy import select
    from jvlang.models import User
    user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalars().first()
    db_session.add(ShopAccount(user_id=user.id, platform_code="xhs", account_name="小红书账号"))
    db_session.add(ShopAccount(user_id=user.id, platform_code="doudian", account_name="抖店账号"))
    await db_session.commit()

    r = await async_client.get("/api/jvlang/shop-accounts", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2


@pytest.mark.asyncio
async def test_list_accounts_filter_platform(async_client, auth_headers, db_session):
    from sqlalchemy import select
    from jvlang.models import User
    user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalars().first()
    db_session.add(ShopAccount(user_id=user.id, platform_code="xhs", account_name="红书"))
    db_session.add(ShopAccount(user_id=user.id, platform_code="doudian", account_name="抖店"))
    await db_session.commit()

    r = await async_client.get("/api/jvlang/shop-accounts?platform_code=xhs", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["platform_code"] == "xhs"
    assert data[0]["supported_capabilities"] == ["listing", "content"]


@pytest.mark.asyncio
async def test_login_rejects_unsupported_capability(async_client, auth_headers, db_session):
    from sqlalchemy import select
    from jvlang.models import User
    user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalars().first()
    acc = ShopAccount(user_id=user.id, platform_code="doudian", account_name="抖店")
    db_session.add(acc)
    await db_session.commit()
    await db_session.refresh(acc)

    r = await async_client.post(
        f"/api/jvlang/shop-accounts/{acc.id}/login?capability=content",
        headers=auth_headers,
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_delete_account(async_client, auth_headers, db_session):
    from sqlalchemy import select
    from jvlang.models import User
    user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalars().first()
    acc = ShopAccount(user_id=user.id, platform_code="shipinhao", account_name="视频号")
    db_session.add(acc)
    await db_session.commit()
    await db_session.refresh(acc)

    r = await async_client.delete(f"/api/jvlang/shop-accounts/{acc.id}", headers=auth_headers)
    assert r.status_code == 200
    assert "已删除" in r.json()["message"]


@pytest.mark.asyncio
async def test_delete_nonexistent(async_client, auth_headers):
    r = await async_client.delete("/api/jvlang/shop-accounts/99999", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_unauthorized(async_client):
    r = await async_client.get("/api/jvlang/shop-accounts")
    assert r.status_code == 401
