"""Shop Accounts API 测试"""
import json

import pytest
from sqlalchemy import select

from jvlang.models import LoginState, ShopAccount, User
from jvlang.services.app_config_service import default_tenant_config
from jvlang.services.tenant_service import get_or_create_default_tenant


async def _current_user(db_session) -> User:
    user = (
        await db_session.execute(select(User).where(User.username == "testuser"))
    ).scalars().first()
    assert user is not None
    return user


async def _update_app_config(db_session, mutator):
    user = await _current_user(db_session)
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    mutator(config)
    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()


def _disable_platform(config, code: str) -> None:
    for platform in config["platforms"]:
        if platform["code"] == code:
            platform["enabled"] = False


def _set_platform_capabilities(config, code: str, capabilities: list[str]) -> None:
    for platform in config["platforms"]:
        if platform["code"] == code:
            platform["capabilities"] = capabilities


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


@pytest.mark.asyncio
async def test_shop_accounts_feature_can_disable_api(async_client, auth_headers, db_session):
    await _update_app_config(
        db_session,
        lambda config: config["features"].update({"shop_accounts": False}),
    )

    r = await async_client.get("/api/jvlang/shop-accounts", headers=auth_headers)

    assert r.status_code == 403
    assert "shop_accounts" in r.json()["detail"]


@pytest.mark.asyncio
async def test_list_accounts_filters_disabled_platform(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    db_session.add(ShopAccount(user_id=user.id, platform_code="doudian", account_name="blocked"))
    db_session.add(ShopAccount(user_id=user.id, platform_code="xhs", account_name="visible"))
    await db_session.commit()
    await _update_app_config(
        db_session,
        lambda config: _disable_platform(config, "doudian"),
    )

    r = await async_client.get("/api/jvlang/shop-accounts", headers=auth_headers)

    assert r.status_code == 200
    assert [item["platform_code"] for item in r.json()] == ["xhs"]


@pytest.mark.asyncio
async def test_create_account_rejects_disabled_platform(async_client, auth_headers, db_session):
    await _update_app_config(
        db_session,
        lambda config: _disable_platform(config, "doudian"),
    )

    r = await async_client.post(
        "/api/jvlang/shop-accounts",
        headers=auth_headers,
        json={"platform_code": "doudian", "account_name": "blocked"},
    )

    assert r.status_code == 403
    assert "doudian" in r.json()["detail"]


@pytest.mark.asyncio
async def test_list_accounts_ignores_legacy_virtual_state(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    class FakeConn:
        agent_id = "agent-review"

    class FakeRegistry:
        def get_any_for_user(self, user_id):
            return FakeConn()

        async def call(self, agent_id, method, params, timeout):
            return {
                "_discovered": {
                    "doudian": ["blocked-state"],
                    "xhs": ["visible-state"],
                    "xhs_note": ["visible-note-state"],
                }
            }

    import jvlang.agent_registry as registry_module

    monkeypatch.setattr(registry_module, "agent_registry", FakeRegistry())
    await _update_app_config(
        db_session,
        lambda config: _disable_platform(config, "doudian"),
    )

    r = await async_client.get("/api/jvlang/shop-accounts", headers=auth_headers)

    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.asyncio
async def test_list_accounts_uses_only_db_login_state(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    xhs_account = ShopAccount(
        user_id=user.id,
        platform_code="xhs",
        account_name="xhs-shop",
        status="active",
    )
    db_session.add(xhs_account)
    await db_session.commit()
    await db_session.refresh(xhs_account)

    r = await async_client.get("/api/jvlang/shop-accounts?platform_code=xhs", headers=auth_headers)

    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["login_active"] is False
    assert data[0]["login_capabilities"] == {"listing": False, "content": False}

    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=xhs_account.id,
            platform_code="xhs",
            capability="content",
            scope="shop",
            agent_id="agent-test",
            state_key="xhs_note:xhs-shop",
            login_status="active",
        )
    )
    await db_session.commit()

    r = await async_client.get("/api/jvlang/shop-accounts?platform_code=xhs", headers=auth_headers)

    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["login_active"] is True
    assert data[0]["login_capabilities"] == {"listing": False, "content": True}


@pytest.mark.asyncio
async def test_list_accounts_ignores_wrong_platform_or_unsupported_login_state(
    async_client,
    auth_headers,
    db_session,
):
    user = await _current_user(db_session)
    xhs_account = ShopAccount(
        user_id=user.id,
        platform_code="xhs",
        account_name="xhs-wrong-state",
        status="active",
    )
    db_session.add(xhs_account)
    await db_session.flush()
    db_session.add_all([
        LoginState(
            user_id=user.id,
            shop_account_id=xhs_account.id,
            platform_code="doudian",
            capability="after_sale",
            scope="shop",
            agent_id="agent-test",
            state_key="doudian:xhs-wrong-state:after_sale",
            login_status="active",
        ),
        LoginState(
            user_id=user.id,
            shop_account_id=xhs_account.id,
            platform_code="xhs",
            capability="after_sale",
            scope="shop",
            agent_id="agent-test",
            state_key="xhs:xhs-wrong-state:after_sale",
            login_status="active",
        ),
    ])
    await db_session.commit()

    r = await async_client.get("/api/jvlang/shop-accounts?platform_code=xhs", headers=auth_headers)

    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["login_active"] is False
    assert data[0]["login_capabilities"] == {"listing": False, "content": False}


@pytest.mark.asyncio
async def test_list_accounts_ignores_active_state_without_agent_id(
    async_client,
    auth_headers,
    db_session,
):
    user = await _current_user(db_session)
    account = ShopAccount(
        user_id=user.id,
        platform_code="xhs",
        account_name="xhs-empty-agent",
        status="active",
    )
    db_session.add(account)
    await db_session.flush()
    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="xhs",
            capability="content",
            scope="shop",
            agent_id="",
            state_key="xhs_note:xhs-empty-agent:content",
            login_status="active",
        )
    )
    await db_session.commit()

    r = await async_client.get("/api/jvlang/shop-accounts?platform_code=xhs", headers=auth_headers)

    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["login_active"] is False
    assert data[0]["login_capabilities"] == {"listing": False, "content": False}


@pytest.mark.asyncio
async def test_login_account_rejects_disabled_business_capability(
    async_client,
    auth_headers,
    db_session,
):
    user = await _current_user(db_session)
    acc = ShopAccount(user_id=user.id, platform_code="doudian", account_name="blocked-capability")
    db_session.add(acc)
    await db_session.commit()
    await db_session.refresh(acc)
    await _update_app_config(
        db_session,
        lambda config: _set_platform_capabilities(config, "doudian", ["login", "listing"]),
    )

    r = await async_client.post(
        f"/api/jvlang/shop-accounts/{acc.id}/login?capability=after_sale",
        headers=auth_headers,
    )

    assert r.status_code == 403
    assert "after_sale" in r.json()["detail"]
