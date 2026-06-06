import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from jvlang.models import LoginState, Product, ShopAccount, Task, TaskFailure, TaskItem
from jvlang.models import ProductListing
from jvlang.routers.auth import _hash_password


@pytest.mark.asyncio
async def test_record_failure_classifies_and_notifies_high_value(db_session, monkeypatch):
    from jvlang.services import notify_service
    from jvlang.services.failure_ledger import record_failure

    calls = []

    async def fake_notify_error(module, error_msg, context=None, **kwargs):
        calls.append((module, error_msg, context, kwargs))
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
    assert calls[0][2]["severity"] == "critical"
    assert calls[0][2]["dedupe_minutes"] == 30
    assert calls[0][3]["level"] == "error"
    assert "严重级别" in calls[0][1]


@pytest.mark.asyncio
async def test_record_failure_suppresses_duplicate_high_value_alerts(db_session, monkeypatch):
    from jvlang.services import notify_service
    from jvlang.services.failure_ledger import record_failure

    calls = []

    async def fake_notify_error(module, error_msg, context=None, **kwargs):
        calls.append((module, error_msg, context, kwargs))
        return {"frontend": True, "feishu": True}

    monkeypatch.setattr(notify_service, "notify_error", fake_notify_error)

    first = await record_failure(
        db_session,
        user_id=1,
        task_type="sales_monitor",
        platform="doudian",
        shop_account_id=1,
        failure_category="agent_offline",
        failure_detail="agent offline",
        notify=True,
    )
    second = await record_failure(
        db_session,
        user_id=1,
        task_type="sales_monitor",
        platform="doudian",
        shop_account_id=1,
        failure_category="agent_offline",
        failure_detail="agent offline again",
        notify=True,
    )
    await db_session.commit()

    assert first.notified is True
    assert second.notified is False
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_record_failure_dedupe_is_scoped_by_platform(db_session, monkeypatch):
    from jvlang.services import notify_service
    from jvlang.services.failure_ledger import record_failure

    calls = []

    async def fake_notify_error(module, error_msg, context=None, **kwargs):
        calls.append((module, error_msg, context, kwargs))
        return {"frontend": True, "feishu": True}

    monkeypatch.setattr(notify_service, "notify_error", fake_notify_error)

    await record_failure(
        db_session,
        user_id=1,
        task_type="sales_monitor",
        platform="doudian",
        failure_category="agent_offline",
        failure_detail="agent offline",
        notify=True,
    )
    await record_failure(
        db_session,
        user_id=1,
        task_type="sales_monitor",
        platform="xhs",
        failure_category="agent_offline",
        failure_detail="agent offline",
        notify=True,
    )
    await db_session.commit()

    assert len(calls) == 2


@pytest.mark.asyncio
async def test_record_failure_notifies_after_dedupe_window(db_session, monkeypatch):
    from jvlang.services import notify_service
    from jvlang.services.failure_ledger import record_failure

    calls = []

    async def fake_notify_error(module, error_msg, context=None, **kwargs):
        calls.append((module, error_msg, context, kwargs))
        return {"frontend": True, "feishu": True}

    monkeypatch.setattr(notify_service, "notify_error", fake_notify_error)
    db_session.add(
        TaskFailure(
            user_id=1,
            task_type="sales_monitor",
            platform="doudian",
            failure_category="agent_offline",
            failure_detail="old agent offline",
            high_value=True,
            notified=True,
            created_at=datetime.now() - timedelta(minutes=31),
        )
    )
    await db_session.flush()

    row = await record_failure(
        db_session,
        user_id=1,
        task_type="sales_monitor",
        platform="doudian",
        failure_category="agent_offline",
        failure_detail="agent offline after window",
        notify=True,
    )
    await db_session.commit()

    assert row.notified is True
    assert len(calls) == 1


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
async def test_monitor_failures_endpoint_filters_by_days(async_client, auth_headers, db_session):
    from jvlang.models import User

    own_user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalar_one()
    db_session.add_all(
        [
            TaskFailure(
                user_id=own_user.id,
                task_type="upload",
                platform="doudian",
                failure_category="agent_offline",
                failure_detail="today failure",
            ),
            TaskFailure(
                user_id=own_user.id,
                task_type="upload",
                platform="doudian",
                failure_category="agent_offline",
                failure_detail="old failure",
                created_at=datetime.now() - timedelta(days=2),
            ),
        ]
    )
    await db_session.commit()

    response = await async_client.get(
        "/api/jvlang/monitor/failures?days=1&platform=doudian",
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["failure_detail"] == "today failure"


@pytest.mark.asyncio
async def test_failure_summary_is_user_scoped_and_time_windowed(async_client, auth_headers, db_session):
    from jvlang.models import User

    own_user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalar_one()
    other = User(
        username="failure-summary-other",
        email="failure-summary-other@example.com",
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
                failure_category="agent_offline",
                failure_detail="agent offline",
                next_action="manual_recover",
                high_value=True,
                notified=True,
            ),
            TaskFailure(
                user_id=own_user.id,
                task_type="upload",
                platform="xhs",
                failure_category="unknown_field",
                failure_detail="field not found",
                next_action="fix_rpc",
                created_at=datetime.now() - timedelta(days=2),
            ),
            TaskFailure(
                user_id=other.id,
                task_type="upload",
                platform="doudian",
                failure_category="agent_offline",
                failure_detail="other user",
                next_action="manual_recover",
                high_value=True,
            ),
        ]
    )
    await db_session.commit()

    response = await async_client.get(
        "/api/jvlang/monitor/failures/summary?days=1&status=failed",
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["window"]["days"] == 1
    assert data["total"] == 1
    assert data["high_value"] == 1
    assert data["notified"] == 1
    assert data["manual_recover"] == 1
    assert data["fix_rpc"] == 0
    assert data["by_category"] == {"agent_offline": 1}
    assert data["by_platform"] == {"doudian": 1}
    assert data["top_items"][0]["failure_detail"] == "agent offline"


@pytest.mark.asyncio
async def test_failure_export_returns_user_scoped_csv(async_client, auth_headers, db_session):
    from jvlang.models import User

    own_user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalar_one()
    other = User(
        username="failure-export-other",
        email="failure-export-other@example.com",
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
                shop_account_name="dd-main",
                product_title="Export Product",
                failure_category="unknown_field",
                failure_detail="field not found",
                next_action="fix_rpc",
            ),
            TaskFailure(
                user_id=other.id,
                task_type="upload",
                platform="doudian",
                product_title="Other Product",
                failure_category="unknown_field",
                failure_detail="other user",
            ),
        ]
    )
    await db_session.commit()

    response = await async_client.get(
        "/api/jvlang/monitor/failures/export?days=1&platform=doudian",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "failure_ledger_1d.csv" in response.headers["content-disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")
    text = response.content.decode("utf-8-sig")
    assert "failure_category" in text
    assert "Export Product" in text
    assert "field not found" in text
    assert "Other Product" not in text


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
    db_session.add_all([product, account])
    await db_session.flush()
    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="listing",
            scope="shop",
            agent_id="agent-test",
            state_key="doudian:dd-main:listing",
            login_status="active",
        )
    )
    task = Task(
        user_id=user.id,
        type="upload",
        status="running",
        config_json=json.dumps({
            "browser_mode": "foreground",
            "account_ids": {"doudian": account.id},
        }),
    )
    task.items.append(TaskItem(product=product, platform="doudian", status="pending"))
    db_session.add(task)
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

    async def fake_notify_error(module, error_msg, context=None, **kwargs):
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
