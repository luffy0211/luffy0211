import pytest
import json
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from jvlang.models import LoginState, ShopAccount, User
from jvlang.services.app_config_service import default_tenant_config
from jvlang.services.tenant_service import get_or_create_default_tenant

FUTURE = (datetime.utcnow() + timedelta(days=30)).isoformat()


async def _current_user(db_session) -> User:
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    assert user is not None
    return user


async def _create_logged_in_account(
    db_session,
    platform: str = "doudian",
    capability: str = "listing",
) -> ShopAccount:
    user = await _current_user(db_session)
    suffix = uuid4().hex[:8]
    account = ShopAccount(
        user_id=user.id,
        platform_code=platform,
        account_name=f"{platform}-{capability}-{suffix}",
        status="active",
    )
    db_session.add(account)
    await db_session.flush()
    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code=platform,
            capability=capability,
            scope="collector" if capability == "collect" else "shop",
            agent_id="agent-test",
            state_key=f"{platform}:{account.account_name}:{capability}",
            login_status="active",
            last_login_at=datetime.utcnow(),
            last_verified_at=datetime.utcnow(),
        )
    )
    await db_session.commit()
    await db_session.refresh(account)
    return account


async def _add_task_via_api(async_client, auth_headers, task_type="crawl", db_session=None, **kwargs):
    if task_type == "crawl":
        defaults = {
            "urls": ["https://example.com/item1"],
            "source": "",
            "schedule_type": "once",
            "scheduled_at": FUTURE,
        }
        defaults.update(kwargs)
        return await async_client.post(
            "/api/jvlang/tasks/crawl", headers=auth_headers, json=defaults
        )
    elif task_type == "upload":
        defaults = {
            "product_ids": [],
            "platforms": ["doudian"],
            "schedule_type": "once",
            "scheduled_at": FUTURE,
        }
        defaults.update(kwargs)
        if "account_ids" not in defaults and db_session is not None:
            account = await _create_logged_in_account(db_session, "doudian", "listing")
            defaults["account_ids"] = {"doudian": account.id}
        return await async_client.post(
            "/api/jvlang/tasks/upload", headers=auth_headers, json=defaults
        )
    elif task_type == "tracking-export":
        defaults = {
            "schedule_type": "once",
            "scheduled_at": FUTURE,
        }
        defaults.update(kwargs)
        if "account_id" not in defaults and db_session is not None:
            account = await _create_logged_in_account(db_session, "doudian", "after_sale")
            defaults["account_id"] = account.id
        return await async_client.post(
            "/api/jvlang/tasks/tracking-export", headers=auth_headers, json=defaults
        )
    elif task_type == "tracking-export-unmarked":
        defaults = {
            "schedule_type": "once",
            "scheduled_at": FUTURE,
        }
        defaults.update(kwargs)
        if "account_id" not in defaults and db_session is not None:
            account = await _create_logged_in_account(db_session, "doudian", "after_sale")
            defaults["account_id"] = account.id
        return await async_client.post(
            "/api/jvlang/tasks/tracking-export-unmarked", headers=auth_headers, json=defaults
        )
    elif task_type == "after-sale-query":
        defaults = {
            "keywords": ["test"],
            "schedule_type": "once",
            "scheduled_at": FUTURE,
        }
        defaults.update(kwargs)
        if "account_id" not in defaults and db_session is not None:
            account = await _create_logged_in_account(db_session, "doudian", "after_sale")
            defaults["account_id"] = account.id
        return await async_client.post(
            "/api/jvlang/tasks/after-sale-query", headers=auth_headers, json=defaults
        )


async def _update_app_config(db_session, mutator):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    assert user is not None
    tenant, _member = await get_or_create_default_tenant(db_session, user)
    config = default_tenant_config()
    mutator(config)
    tenant.app_config_json = json.dumps(config, ensure_ascii=False)
    await db_session.commit()


# -- List tests --


@pytest.mark.asyncio
async def test_list_tasks_empty(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/tasks", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


@pytest.mark.asyncio
async def test_list_tasks_filter_type(async_client, auth_headers, db_session):
    await _add_task_via_api(async_client, auth_headers, "crawl")
    await _add_task_via_api(async_client, auth_headers, "upload", db_session=db_session)

    response = await async_client.get(
        "/api/jvlang/tasks?type=crawl", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["type"] == "crawl"


@pytest.mark.asyncio
async def test_list_tasks_filter_status(async_client, auth_headers, db_session):
    await _add_task_via_api(async_client, auth_headers, "crawl")
    await _add_task_via_api(async_client, auth_headers, "upload", db_session=db_session)

    response = await async_client.get(
        "/api/jvlang/tasks?status=pending", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2
    for item in data["items"]:
        assert item["status"] == "pending"


@pytest.mark.asyncio
async def test_list_tasks_pagination(async_client, auth_headers, db_session):
    for i in range(25):
        await _add_task_via_api(
            async_client,
            auth_headers,
            "tracking-export",
            db_session=db_session,
        )

    response = await async_client.get("/api/jvlang/tasks", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 25
    assert len(data["items"]) == 20

    response = await async_client.get(
        "/api/jvlang/tasks?page=2", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 5


# -- Create task tests --


@pytest.mark.asyncio
async def test_create_crawl_task(async_client, auth_headers):
    response = await _add_task_via_api(async_client, auth_headers, "crawl")
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "crawl"
    assert data["status"] == "pending"
    assert len(data["items"]) == 1
    assert data["items"][0]["url"] == "https://example.com/item1"


@pytest.mark.asyncio
async def test_create_crawl_task_requires_3e3e_collect_login_for_source(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "crawl",
        source="3e3e",
        urls=["https://www.3e3e.cn/product/cikeckc.html"],
    )

    assert response.status_code == 400
    assert "3e3e" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_crawl_task_requires_3e3e_collect_login_for_auto_url(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "crawl",
        source="",
        urls=["https://www.3e3e.cn/product/cikeckc.html"],
    )

    assert response.status_code == 400
    assert "3e3e" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_crawl_task_requires_taobao_collect_login_for_source(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "crawl",
        source="taobao",
        urls=["https://item.taobao.com/item.htm?id=123"],
    )

    assert response.status_code == 400
    assert "taobao" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_crawl_task_requires_taobao_collect_login_for_auto_url(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "crawl",
        source="",
        urls=["https://detail.tmall.com/item.htm?id=123"],
    )

    assert response.status_code == 400
    assert "taobao" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_crawl_task_stores_taobao_collect_account_for_tmall_source(
    async_client,
    auth_headers,
    db_session,
):
    account = await _create_logged_in_account(db_session, "taobao", "collect")

    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "crawl",
        source="tmall",
        urls=["https://detail.tmall.com/item.htm?id=123"],
    )

    assert response.status_code == 200
    config = json.loads(response.json()["config_json"])
    assert config["source"] == "tmall"
    assert config["collect_platform"] == "taobao"
    assert config["collect_shop_account_id"] == account.id
    assert config["collect_account_name"] == account.account_name


@pytest.mark.asyncio
async def test_create_upload_task(async_client, auth_headers, db_session):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        db_session=db_session,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "upload"
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_create_upload_task_requires_logged_in_account(async_client, auth_headers):
    response = await _add_task_via_api(async_client, auth_headers, "upload")

    assert response.status_code == 400
    assert "店铺" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_upload_task_rejects_account_without_login_state(
    async_client,
    auth_headers,
    db_session,
):
    user = await _current_user(db_session)
    account = ShopAccount(
        user_id=user.id,
        platform_code="doudian",
        account_name="not-logged-in",
        status="active",
    )
    db_session.add(account)
    await db_session.commit()
    await db_session.refresh(account)

    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        platforms=["doudian"],
        account_ids={"doudian": account.id},
    )

    assert response.status_code == 400
    assert "未登录" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_upload_task_rejects_default_hidden_tmall(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        platforms=["tmall"],
    )

    assert response.status_code == 403
    assert "tmall" in response.json()["detail"]
    assert "listing" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_tracking_export_task(async_client, auth_headers, db_session):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "tracking-export",
        db_session=db_session,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "tracking-export"
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_create_tracking_export_unmarked_task(async_client, auth_headers, db_session):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "tracking-export-unmarked",
        db_session=db_session,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "tracking-export-unmarked"
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_tracking_export_requires_logged_in_account(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "tracking-export",
        account_id=None,
    )

    assert response.status_code == 400
    assert "店铺" in response.json()["detail"]


@pytest.mark.asyncio
async def test_tracking_export_does_not_require_after_sale_query_feature(
    async_client,
    auth_headers,
    db_session,
):
    await _update_app_config(
        db_session,
        lambda config: config["features"].update({"tasks.after_sale_query": False}),
    )

    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "tracking-export",
        db_session=db_session,
    )

    assert response.status_code == 200
    assert response.json()["type"] == "tracking-export"


@pytest.mark.asyncio
async def test_after_sale_query_feature_can_be_disabled(
    async_client,
    auth_headers,
    db_session,
):
    await _update_app_config(
        db_session,
        lambda config: config["features"].update({"tasks.after_sale_query": False}),
    )

    response = await _add_task_via_api(async_client, auth_headers, "after-sale-query")

    assert response.status_code == 403
    assert "tasks.after_sale_query" in response.json()["detail"]


@pytest.mark.asyncio
async def test_crawl_task_respects_tenant_url_limit(
    async_client,
    auth_headers,
    db_session,
):
    await _update_app_config(
        db_session,
        lambda config: config["limits"].update({"tasks.crawl.max_urls": 1}),
    )

    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "crawl",
        urls=["https://example.com/item1", "https://example.com/item2"],
    )

    assert response.status_code == 400
    assert "URL" in response.json()["detail"]


@pytest.mark.asyncio
async def test_upload_task_respects_tenant_platform_limit(
    async_client,
    auth_headers,
    db_session,
):
    await _update_app_config(
        db_session,
        lambda config: config["limits"].update({"tasks.upload.max_platforms": 1}),
    )

    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        platforms=["doudian", "xhs"],
    )

    assert response.status_code == 400
    assert "平台数量" in response.json()["detail"]


@pytest.mark.asyncio
async def test_crawl_task_browser_mode_foreground(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "crawl",
        browser_mode="foreground",
    )
    assert response.status_code == 200
    config = json.loads(response.json()["config_json"])
    assert config["browser_mode"] == "foreground"


@pytest.mark.asyncio
async def test_crawl_task_browser_mode_defaults_foreground(async_client, auth_headers):
    response = await _add_task_via_api(async_client, auth_headers, "crawl")
    assert response.status_code == 200
    config = json.loads(response.json()["config_json"])
    assert config["browser_mode"] == "foreground"


@pytest.mark.asyncio
async def test_upload_task_respects_hidden_browser_mode(async_client, auth_headers, db_session):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        db_session=db_session,
        browser_mode="hidden",
    )
    assert response.status_code == 200
    config = json.loads(response.json()["config_json"])
    assert config["browser_mode"] == "hidden"


@pytest.mark.asyncio
async def test_upload_task_defaults_foreground_browser(async_client, auth_headers, db_session):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        db_session=db_session,
    )
    assert response.status_code == 200
    config = json.loads(response.json()["config_json"])
    assert config["browser_mode"] == "foreground"


@pytest.mark.asyncio
async def test_upload_task_stores_workflow_source(async_client, auth_headers, db_session):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        db_session=db_session,
        workflow_source="hot",
    )
    assert response.status_code == 200
    config = json.loads(response.json()["config_json"])
    assert config["workflow_source"] == "hot"


@pytest.mark.asyncio
async def test_upload_task_infers_hot_workflow_from_legacy_flags(async_client, auth_headers, db_session):
    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        db_session=db_session,
        auto_pricing=False,
        auto_title=False,
    )
    assert response.status_code == 200
    config = json.loads(response.json()["config_json"])
    assert config["workflow_source"] == "hot"


@pytest.mark.asyncio
async def test_tracking_and_after_sale_browser_mode(async_client, auth_headers, db_session):
    tracking = await _add_task_via_api(
        async_client,
        auth_headers,
        "tracking-export",
        db_session=db_session,
        browser_mode="foreground",
    )
    unmarked = await _add_task_via_api(
        async_client,
        auth_headers,
        "tracking-export-unmarked",
        db_session=db_session,
        browser_mode="foreground",
    )
    refund = await _add_task_via_api(
        async_client,
        auth_headers,
        "after-sale-query",
        db_session=db_session,
        browser_mode="foreground",
    )

    assert json.loads(tracking.json()["config_json"])["browser_mode"] == "foreground"
    assert json.loads(unmarked.json()["config_json"])["browser_mode"] == "foreground"
    assert json.loads(refund.json()["config_json"])["browser_mode"] == "foreground"


def test_long_running_agent_task_timeouts():
    from jvlang.services.task_executor import (
        AFTER_SALE_QUERY_TIMEOUT_SECONDS,
        TRACKING_EXPORT_TIMEOUT_SECONDS,
    )

    assert TRACKING_EXPORT_TIMEOUT_SECONDS == 7200.0
    assert AFTER_SALE_QUERY_TIMEOUT_SECONDS == 3600.0


@pytest.mark.asyncio
async def test_create_crawl_task_invalid_schedule(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client, auth_headers, "crawl", schedule_type="invalid_type"
    )
    assert response.status_code == 400


# -- Get task detail --


@pytest.mark.asyncio
async def test_get_task(async_client, auth_headers):
    r = await _add_task_via_api(async_client, auth_headers, "crawl")
    task_id = r.json()["id"]

    response = await async_client.get(
        f"/api/jvlang/tasks/{task_id}", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == task_id
    assert data["type"] == "crawl"


@pytest.mark.asyncio
async def test_get_task_not_found(async_client, auth_headers):
    response = await async_client.get(
        "/api/jvlang/tasks/99999", headers=auth_headers
    )
    assert response.status_code == 404


# -- Unauth tests --


@pytest.mark.asyncio
async def test_tasks_unauthorized(async_client):
    response = await async_client.get("/api/jvlang/tasks")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_task_unauthorized(async_client):
    response = await async_client.post("/api/jvlang/tasks/crawl", json={
        "urls": ["https://example.com/item1"],
    })
    assert response.status_code == 401


# ── Edge case tests ──

@pytest.mark.asyncio
async def test_create_crawl_task_url_too_long(async_client, auth_headers):
    long_url = "https://example.com/" + "a" * 2000
    response = await _add_task_via_api(
        async_client, auth_headers, "crawl", urls=[long_url]
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_list_tasks_large_page(async_client, auth_headers, db_session):
    for i in range(3):
        await _add_task_via_api(
            async_client,
            auth_headers,
            "tracking-export",
            db_session=db_session,
        )

    response = await async_client.get(
        "/api/jvlang/tasks?page=99999", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert data["items"] == []


@pytest.mark.asyncio
async def test_cancel_nonexistent_task(async_client, auth_headers):
    response = await async_client.put(
        "/api/jvlang/tasks/99999/cancel", headers=auth_headers
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_upload_task_other_user_product(async_client, auth_headers, db_session):
    from jvlang.models import User as U, Product
    from jvlang.routers.auth import _hash_password as hp
    other = U(
        username="othertaskuser",
        email="othertask@example.com",
        password_hash=hp("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()
    await db_session.refresh(other)

    product = Product(
        user_id=other.id, title="Other's Product", price="1.00",
        url="https://example.com/other", source="taobao", status="pending",
    )
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)

    response = await _add_task_via_api(
        async_client, auth_headers, "upload", product_ids=[product.id]
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_create_upload_task_rejects_other_user_account_id(async_client, auth_headers, db_session):
    from sqlalchemy import select
    from jvlang.models import User as U, Product, ShopAccount
    from jvlang.routers.auth import _hash_password as hp

    current = (await db_session.execute(select(U).where(U.username == "testuser"))).scalars().first()
    product = Product(user_id=current.id, title="Own Product", price="1.00", status="pending")
    other = U(
        username="otheraccountuser",
        email="otheraccount@example.com",
        password_hash=hp("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add_all([product, other])
    await db_session.commit()
    await db_session.refresh(product)
    await db_session.refresh(other)

    account = ShopAccount(user_id=other.id, platform_code="doudian", account_name="other-shop")
    db_session.add(account)
    await db_session.commit()
    await db_session.refresh(account)

    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        product_ids=[product.id],
        platforms=["doudian"],
        account_ids={"doudian": account.id},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_create_upload_task_rejects_account_platform_mismatch(async_client, auth_headers, db_session):
    from sqlalchemy import select
    from jvlang.models import User as U, Product, ShopAccount

    current = (await db_session.execute(select(U).where(U.username == "testuser"))).scalars().first()
    product = Product(user_id=current.id, title="Own Product", price="1.00", status="pending")
    account = ShopAccount(user_id=current.id, platform_code="doudian", account_name="own-shop")
    db_session.add_all([product, account])
    await db_session.commit()
    await db_session.refresh(product)
    await db_session.refresh(account)

    response = await _add_task_via_api(
        async_client,
        auth_headers,
        "upload",
        product_ids=[product.id],
        platforms=["xhs"],
        account_ids={"xhs": account.id},
    )
    assert response.status_code == 400
