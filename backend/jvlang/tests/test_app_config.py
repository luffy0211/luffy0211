import json

import pytest
from sqlalchemy import select

from jvlang.models import Platform, Tenant, TenantMember, User
from jvlang.services.app_config_service import default_tenant_config
from jvlang.services.tenant_service import ensure_default_tenant_for_user, get_or_create_default_tenant


async def _current_user(db_session) -> User:
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    assert user is not None
    return user


async def _update_app_config(db_session, mutator):
    user = await _current_user(db_session)
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    mutator(config)
    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()


@pytest.mark.asyncio
async def test_app_config_creates_default_tenant(async_client, auth_headers, db_session):
    response = await async_client.get("/api/jvlang/app-config", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()

    assert data["tenant"]["slug"].startswith("user-")
    assert data["features"]["batch_image"] is True
    assert data["limits"]["batch_image.worker_concurrency"] == 5
    assert any(group["key"] == "ai" for group in data["nav_groups"])

    tenants = (await db_session.execute(select(Tenant))).scalars().all()
    assert len(tenants) == 1


@pytest.mark.asyncio
async def test_default_tenant_repairs_inactive_slug_without_member(auth_headers, db_session):
    user = await _current_user(db_session)
    stale_tenant = Tenant(
        name="",
        slug=f"user-{user.id}",
        status="disabled",
        plan="",
        agent_channel="",
        app_config_json="",
    )
    db_session.add(stale_tenant)
    await db_session.commit()

    tenant, member = await get_or_create_default_tenant(db_session, user)

    assert tenant.id == stale_tenant.id
    assert tenant.status == "active"
    assert tenant.name
    assert tenant.plan == "default"
    assert tenant.agent_channel == "stable"
    assert tenant.app_config_json
    assert member.tenant_id == tenant.id
    assert member.user_id == user.id
    assert member.role == "owner"
    assert member.status == "active"
    assert member.is_default is True


@pytest.mark.asyncio
async def test_default_tenant_repairs_inactive_member(auth_headers, db_session):
    user = await _current_user(db_session)
    tenant = Tenant(
        name="Legacy",
        slug=f"user-{user.id}",
        status="active",
        plan="default",
        agent_channel="stable",
        app_config_json=json.dumps(default_tenant_config(), ensure_ascii=False),
    )
    db_session.add(tenant)
    await db_session.flush()
    member = TenantMember(
        tenant_id=tenant.id,
        user_id=user.id,
        role="member",
        status="disabled",
        is_default=False,
    )
    db_session.add(member)
    await db_session.commit()

    resolved_tenant, resolved_member = await get_or_create_default_tenant(db_session, user)

    assert resolved_tenant.id == tenant.id
    assert resolved_member.id == member.id
    assert resolved_member.role == "owner"
    assert resolved_member.status == "active"
    assert resolved_member.is_default is True


@pytest.mark.asyncio
async def test_default_tenant_repairs_active_default_member_role(auth_headers, db_session):
    user = await _current_user(db_session)
    tenant = Tenant(
        name="Legacy",
        slug=f"user-{user.id}",
        status="active",
        plan="default",
        agent_channel="stable",
        app_config_json="",
    )
    db_session.add(tenant)
    await db_session.flush()
    member = TenantMember(
        tenant_id=tenant.id,
        user_id=user.id,
        role="member",
        status="active",
        is_default=True,
    )
    db_session.add(member)
    await db_session.commit()

    resolved_tenant, resolved_member, changed = await ensure_default_tenant_for_user(
        db_session,
        user,
        repair_active_default_owner=True,
    )

    assert changed is True
    assert resolved_tenant.id == tenant.id
    assert resolved_tenant.app_config_json
    assert resolved_member.id == member.id
    assert resolved_member.role == "owner"
    assert resolved_member.is_default is True


@pytest.mark.asyncio
async def test_platforms_show_taobao_collect_login_but_hide_tmall_alias(async_client, auth_headers, db_session):
    db_session.add_all(
        [
            Platform(name="抖店", code="doudian", login_active=False),
            Platform(name="淘宝", code="taobao", login_active=False),
            Platform(name="天猫", code="tmall", login_active=False),
        ]
    )
    await db_session.commit()

    response = await async_client.get("/api/jvlang/platforms", headers=auth_headers)
    assert response.status_code == 200
    codes = {item["code"] for item in response.json()}

    assert "doudian" in codes
    assert "taobao" in codes
    assert "tmall" not in codes


@pytest.mark.asyncio
async def test_app_config_backfills_taobao_collect_login_for_existing_tenant(
    async_client,
    auth_headers,
    db_session,
):
    user = await _current_user(db_session)
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    for platform in config["platforms"]:
        if platform["code"] == "taobao":
            platform["label"] = "淘宝"
            platform["visible"] = False
            platform["capabilities"] = ["collect"]
    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()

    response = await async_client.get("/api/jvlang/app-config", headers=auth_headers)

    assert response.status_code == 200
    taobao = next(item for item in response.json()["platforms"] if item["code"] == "taobao")
    assert taobao["label"] == "淘宝 / 天猫"
    assert taobao["visible"] is True
    assert taobao["capabilities"] == ["collect", "login"]


@pytest.mark.asyncio
async def test_disabled_batch_image_feature_rejects_api(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    config["features"]["batch_image"] = False
    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()

    response = await async_client.post(
        "/api/jvlang/batch-image/tasks",
        headers=auth_headers,
        json={
            "clothing_folder": "C:/tmp/cl",
            "ref_folder": "C:/tmp/ref",
            "output_dir": "C:/tmp/out",
        },
    )

    assert response.status_code == 403
    assert "batch_image" in response.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "feature,path,payload",
    [
        ("selection", "/api/jvlang/selection/tasks", {}),
        ("notes", "/api/jvlang/notes/generate-copy", {"product_id": 999}),
        ("content_monitor", "/api/jvlang/content-monitor/snapshot", {}),
        ("content_monitor", "/api/jvlang/xhs-note-monitor/scrape/all", {}),
        ("risk_monitor", "/api/jvlang/monitor/daily-batch", {}),
        ("platform_monitor", "/api/jvlang/platform-monitor/debug/xhs/sales-snapshot", {}),
    ],
)
async def test_disabled_side_effect_features_reject_api(
    async_client,
    auth_headers,
    db_session,
    feature,
    path,
    payload,
):
    await _update_app_config(
        db_session,
        lambda config: config["features"].update({feature: False}),
    )

    response = await async_client.post(path, headers=auth_headers, json=payload)

    assert response.status_code == 403
    assert feature in response.json()["detail"]


@pytest.mark.asyncio
async def test_app_config_omits_groups_when_all_items_are_disabled(
    async_client,
    auth_headers,
    db_session,
):
    user = await _current_user(db_session)
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    config["features"]["batch_image"] = False
    config["features"]["seedance"] = False
    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()

    response = await async_client.get("/api/jvlang/app-config", headers=auth_headers)

    assert response.status_code == 200
    assert {group["key"] for group in response.json()["nav_groups"]}.isdisjoint({"ai"})


@pytest.mark.asyncio
async def test_disabled_platform_rejects_upload_task(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    for platform in config["platforms"]:
        if platform["code"] == "doudian":
            platform["enabled"] = False
    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()

    response = await async_client.post(
        "/api/jvlang/tasks/upload",
        headers=auth_headers,
        json={
            "product_ids": [],
            "platforms": ["doudian"],
            "schedule_type": "once",
            "scheduled_at": "2099-01-01T00:00:00",
        },
    )

    assert response.status_code == 403
    assert "doudian" in response.json()["detail"]


@pytest.mark.asyncio
async def test_owner_can_update_app_config(async_client, auth_headers):
    response = await async_client.put(
        "/api/jvlang/app-config",
        headers=auth_headers,
        json={
            "features": {"seedance": False},
            "brand": {"name": "Custom Brand", "logo_text": "C"},
            "agent_channel": "private-demo",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["features"]["seedance"] is False
    assert data["brand"]["name"] == "Custom Brand"
    assert data["brand"]["logo_text"] == "C"
    assert data["tenant"]["agent_channel"] == "private-demo"

    response = await async_client.get("/api/jvlang/app-config", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["features"]["seedance"] is False
    assert data["brand"]["name"] == "Custom Brand"


@pytest.mark.asyncio
async def test_plain_member_cannot_update_app_config(
    async_client,
    auth_headers,
    db_session,
):
    user = await _current_user(db_session)
    user.role = "member"
    _tenant, member = await get_or_create_default_tenant(db_session, user)
    member.role = "member"
    await db_session.commit()

    response = await async_client.put(
        "/api/jvlang/app-config",
        headers=auth_headers,
        json={"brand": {"name": "Forbidden Update"}},
    )

    assert response.status_code == 403
    await db_session.refresh(member)
    assert member.role == "member"


@pytest.mark.asyncio
async def test_app_config_rejects_invalid_platform_shape(async_client, auth_headers):
    response = await async_client.put(
        "/api/jvlang/app-config",
        headers=auth_headers,
        json={"platforms": [{"enabled": True, "capabilities": ["login"]}]},
    )

    assert response.status_code == 422
    assert "code" in response.json()["detail"]


@pytest.mark.asyncio
async def test_app_config_rejects_unknown_platform_capability(async_client, auth_headers):
    config = default_tenant_config()
    config["platforms"][0]["capabilities"] = ["login", "listing", "super_admin"]

    response = await async_client.put(
        "/api/jvlang/app-config",
        headers=auth_headers,
        json={"platforms": config["platforms"]},
    )

    assert response.status_code == 422
    assert "super_admin" in response.json()["detail"]


@pytest.mark.asyncio
async def test_app_config_rejects_invalid_limits(async_client, auth_headers):
    response = await async_client.put(
        "/api/jvlang/app-config",
        headers=auth_headers,
        json={"limits": {"batch_image.worker_concurrency": 0}},
    )

    assert response.status_code == 422
    assert "Limit" in response.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload, expected",
    [
        ({"brand": {"name": 123}}, "Brand name"),
        ({"brand": {"logo_text": "TOO-LONG-LOGO"}}, "logo_text"),
        ({"brand": {"tagline": "unsupported"}}, "Unsupported brand field"),
        ({"agent_channel": "private/demo"}, "Agent channel"),
        ({"agent_channel": "   "}, "Agent channel"),
    ],
)
async def test_app_config_rejects_invalid_brand_and_channel(
    async_client,
    auth_headers,
    payload,
    expected,
):
    response = await async_client.put(
        "/api/jvlang/app-config",
        headers=auth_headers,
        json=payload,
    )

    assert response.status_code == 422
    assert expected in response.json()["detail"]
