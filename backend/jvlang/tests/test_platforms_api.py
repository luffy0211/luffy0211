import json

import pytest
from sqlalchemy import select

from jvlang.models import Platform, User
from jvlang.services.app_config_service import default_tenant_config
from jvlang.services.tenant_service import get_or_create_default_tenant


async def _update_app_config(db_session, mutator):
    user = (
        await db_session.execute(select(User).where(User.username == "testuser"))
    ).scalars().first()
    assert user is not None
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    mutator(config)

    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()


def _set_platform_capabilities(config, code: str, capabilities: list[str]) -> None:
    for platform in config["platforms"]:
        if platform["code"] == code:
            platform["capabilities"] = capabilities


@pytest.mark.asyncio
async def test_platforms_codes_limits_agent_status_request(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    db_session.add_all([
        Platform(name="Taobao", code="taobao"),
        Platform(name="XHS Note", code="xhs_note"),
    ])
    await db_session.commit()

    class FakeConn:
        def __init__(self):
            self.params = None

        async def call(self, method, params, timeout):
            self.params = params
            return {"taobao": True, "xhs_note": True}

    fake_conn = FakeConn()

    class FakeRegistry:
        def get_any_for_user(self, user_id):
            return fake_conn

    from jvlang.routers import platforms as platforms_router

    monkeypatch.setattr(platforms_router, "agent_registry", FakeRegistry())

    response = await async_client.get(
        "/api/jvlang/platforms?verify=true&codes=xhs_note&include_hidden=true",
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert [p["code"] for p in data] == ["xhs_note"]
    assert data[0]["login_active"] is True
    assert fake_conn.params["platforms"] == ["xhs_note"]


@pytest.mark.asyncio
async def test_platforms_codes_do_not_expose_hidden_platforms_by_default(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    db_session.add_all([
        Platform(name="Taobao", code="taobao"),
        Platform(name="XHS Note", code="xhs_note"),
    ])
    await db_session.commit()

    class FakeRegistry:
        def get_any_for_user(self, user_id):
            raise AssertionError("hidden platform should not trigger agent status lookup")

    from jvlang.routers import platforms as platforms_router

    monkeypatch.setattr(platforms_router, "agent_registry", FakeRegistry())

    response = await async_client.get(
        "/api/jvlang/platforms?verify=true&codes=xhs_note",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_platforms_member_can_include_hidden_content_platform_by_code(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    db_session.add(Platform(name="XHS Note", code="xhs_note"))
    user = (
        await db_session.execute(select(User).where(User.username == "testuser"))
    ).scalars().first()
    assert user is not None
    user.role = "member"
    _tenant, member = await get_or_create_default_tenant(db_session, user)
    member.role = "member"
    await db_session.commit()

    class FakeConn:
        def __init__(self):
            self.params = None

        async def call(self, method, params, timeout):
            self.params = params
            return {"xhs_note": True}

    fake_conn = FakeConn()

    class FakeRegistry:
        def get_any_for_user(self, user_id):
            return fake_conn

    from jvlang.routers import platforms as platforms_router

    monkeypatch.setattr(platforms_router, "agent_registry", FakeRegistry())

    response = await async_client.get(
        "/api/jvlang/platforms?codes=xhs_note&include_hidden=true",
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert [p["code"] for p in data] == ["xhs_note"]
    assert data[0]["login_active"] is True
    assert fake_conn.params["platforms"] == ["xhs_note"]


@pytest.mark.asyncio
async def test_platforms_member_can_include_visible_taobao_collect_login(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    db_session.add(Platform(name="Taobao", code="taobao"))
    user = (
        await db_session.execute(select(User).where(User.username == "testuser"))
    ).scalars().first()
    assert user is not None
    user.role = "member"
    _tenant, member = await get_or_create_default_tenant(db_session, user)
    member.role = "member"
    await db_session.commit()

    class FakeConn:
        def __init__(self):
            self.params = None

        async def call(self, method, params, timeout):
            self.params = params
            return {"taobao": True}

    fake_conn = FakeConn()

    class FakeRegistry:
        def get_any_for_user(self, user_id):
            return fake_conn

    from jvlang.routers import platforms as platforms_router

    monkeypatch.setattr(platforms_router, "agent_registry", FakeRegistry())

    response = await async_client.get(
        "/api/jvlang/platforms?codes=taobao&include_hidden=true",
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert [item["code"] for item in data] == ["taobao"]
    assert data[0]["login_active"] is True
    assert fake_conn.params["platforms"] == ["taobao"]


@pytest.mark.asyncio
async def test_platform_logout_requires_platform_login_feature(
    async_client,
    auth_headers,
    db_session,
):
    db_session.add(Platform(name="Doudian", code="doudian"))
    await db_session.commit()
    await _update_app_config(
        db_session,
        lambda config: config["features"].update({"platform_login": False}),
    )

    response = await async_client.post("/api/jvlang/platforms/doudian/logout", headers=auth_headers)

    assert response.status_code == 403
    assert "platform_login" in response.json()["detail"]


@pytest.mark.asyncio
async def test_platform_logout_requires_login_capability(
    async_client,
    auth_headers,
    db_session,
):
    db_session.add(Platform(name="Doudian", code="doudian"))
    await db_session.commit()
    await _update_app_config(
        db_session,
        lambda config: _set_platform_capabilities(config, "doudian", ["listing"]),
    )

    response = await async_client.post("/api/jvlang/platforms/doudian/logout", headers=auth_headers)

    assert response.status_code == 403
    assert "login" in response.json()["detail"]
