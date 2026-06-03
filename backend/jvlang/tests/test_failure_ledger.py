import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from jvlang.models import Product, ShopAccount, Task, TaskFailure, TaskItem
from jvlang.models import ProductListing
from jvlang.routers.auth import _hash_password


@pytest.mark.asyncio
async def test_record_failure_classifies_and_notifies_high_value(db_session, monkeypatch):
    from jvlang.services import notify_service
    from jvlang.services.failure_ledger import record_failure

    calls = []

    async def fake_notify_error(module, error_msg, context=None):
        calls.append((module, error_msg, context))
        return {"frontend": True, "feishu": True}

    monkeypatch.setattr(notify_service, "notify_error", fake_notify_error)

    row = await record_failure(
        db_session,
        user_id=1,
        task_type="upload",
        platform="doudian",
        failure_detail="本地代理未连接",
        context={"batch": True},
    )
    await db_session.commit()

    assert row.failure_category == "agent_offline"
    assert row.high_value is True
    assert row.notified is True
    assert calls
    assert calls[0][0] == "failure_ledger"
    assert calls[0][2]["failure_id"] == row.id


@pytest.mark.asyncio
async def test_monitor_failures_endpoint_returns_user_scoped_rows(async_client, auth_headers, db_session):
    from jvlang.models import User

    own_user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalar_one()
    other = User(
        username="failure-other",
        email="failure-other@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(other)
    await db_session.flush()
    db_session.add_all(
        [
            TaskFailure(
                user_id=own_user.id,
                task_type="upload",
                platform="doudian",
                failure_category="unknown_field",
                failure_detail="字段 not found",
            ),
            TaskFailure(
                user_id=other.id,
                task_type="upload",
                platform="doudian",
                failure_category="unknown_field",
                failure_detail="other user",
            ),
        ]
    )
    await db_session.commit()

    response = await async_client.get(
        "/api/jvlang/monitor/failures?platform=doudian&failure_category=unknown_field",
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["failure_detail"] == "字段 not found"


@pytest.mark.asyncio
async def test_upload_failure_writes_failure_ledger(db_session, auth_headers, monkeypatch):
    from jvlang.agent_registry import agent_registry
    from jvlang.models import User
    from jvlang.services.task_executor import _run_upload

    user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalar_one()
    product = Product(
        user_id=user.id,
        title="Failure Ledger Product",
        price="19.9",
        sale_price="39",
        source="selection",
        status="pending",
        main_images="local.jpg",
    )
    account = ShopAccount(user_id=user.id, platform_code="doudian", account_name="dd-main")
    task = Task(user_id=user.id, type="upload", status="running", config_json=json.dumps({"browser_mode": "foreground"}))
    task.items.append(TaskItem(product=product, platform="doudian", status="pending"))
    db_session.add_all([product, account, task])
    await db_session.commit()
    task = (
        await db_session.execute(
            select(Task).options(selectinload(Task.items)).where(Task.id == task.id)
        )
    ).scalar_one()

    class Conn:
        agent_id = "agent-test"

    async def fake_call(agent_id, method, params, timeout=0):
        return {"results": [{"ok": False, "error": "未知字段 foo not found"}]}

    monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())
    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_upload(db_session, task)

    failures = (await db_session.execute(select(TaskFailure))).scalars().all()
    assert len(failures) == 1
    assert failures[0].failure_category == "unknown_field"
    assert failures[0].task_id == task.id
    assert failures[0].product_id == product.id


@pytest.mark.asyncio
async def test_sales_monitor_agent_offline_writes_failure_ledger(db_session, auth_headers, monkeypatch):
    from jvlang.agent_registry import agent_registry, AgentNotConnected
    from jvlang.models import User
    from jvlang.services import notify_service
    from jvlang.services.sales_monitor import take_snapshot_for_platform

    async def fake_notify_error(module, error_msg, context=None):
        return {"frontend": True, "feishu": True}

    monkeypatch.setattr(notify_service, "notify_error", fake_notify_error)
    monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: (_ for _ in ()).throw(AgentNotConnected("offline")))

    user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalar_one()
    product = Product(user_id=user.id, title="Monitor Product", status="listed")
    account = ShopAccount(user_id=user.id, platform_code="doudian", account_name="dd-monitor")
    db_session.add_all([product, account])
    await db_session.flush()
    db_session.add(ProductListing(product_id=product.id, shop_account_id=account.id, sale_title="Monitor Product"))
    await db_session.commit()

    result = await take_snapshot_for_platform(db_session, "doudian", user_id=user.id)

    assert result["skipped_reason"] == "rpc_no_products"
    failure = (await db_session.execute(select(TaskFailure))).scalars().one()
    assert failure.task_type == "sales_monitor"
    assert failure.failure_category == "agent_offline"
    assert failure.high_value is True
    assert failure.notified is True
