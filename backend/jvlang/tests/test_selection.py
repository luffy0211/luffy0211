"""Selection API 测试"""
import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select
from jvlang.models import LoginState, SelectionTask, ShopAccount, User


async def _add_selection_task(db_session, **kwargs):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    defaults = {"user_id": user.id, "status": "done", "result_json": "{}"}
    defaults.update(kwargs)
    t = SelectionTask(**defaults)
    db_session.add(t)
    await db_session.commit()
    await db_session.refresh(t)
    return t


async def _create_3e3e_collect_login(db_session) -> ShopAccount:
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    assert user is not None
    suffix = uuid4().hex[:8]
    account = ShopAccount(
        user_id=user.id,
        platform_code="3e3e",
        account_name=f"3e3e-{suffix}",
        status="active",
    )
    db_session.add(account)
    await db_session.flush()
    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="3e3e",
            capability="collect",
            scope="collector",
            agent_id="agent-test",
            state_key=f"3e3e:{account.account_name}:collect",
            login_status="active",
        )
    )
    await db_session.commit()
    await db_session.refresh(account)
    return account


@pytest.mark.asyncio
async def test_list_tasks_empty(async_client, auth_headers):
    r = await async_client.get("/api/jvlang/selection/tasks", headers=auth_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 0
    assert d["items"] == []


@pytest.mark.asyncio
async def test_list_tasks(async_client, auth_headers, db_session):
    await _add_selection_task(db_session, status="done")
    await _add_selection_task(db_session, status="failed", error_msg="timeout")

    r = await async_client.get("/api/jvlang/selection/tasks", headers=auth_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 2
    assert len(d["items"]) == 2


@pytest.mark.asyncio
async def test_list_tasks_filter_status(async_client, auth_headers, db_session):
    await _add_selection_task(db_session, status="done")
    await _add_selection_task(db_session, status="failed")

    r = await async_client.get("/api/jvlang/selection/tasks?status=done", headers=auth_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 1
    assert d["items"][0]["status"] == "done"


@pytest.mark.asyncio
async def test_get_task(async_client, auth_headers, db_session):
    t = await _add_selection_task(db_session, status="done", result_json='{"product_ids":[1,2]}')

    r = await async_client.get(f"/api/jvlang/selection/tasks/{t.id}", headers=auth_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["id"] == t.id
    assert d["status"] == "done"


@pytest.mark.asyncio
async def test_get_task_not_found(async_client, auth_headers):
    r = await async_client.get("/api/jvlang/selection/tasks/99999", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_create_selection_task_passes_browser_mode(async_client, auth_headers, db_session, monkeypatch):
    from jvlang.services.selection import runner

    await _create_3e3e_collect_login(db_session)
    calls = []

    async def fake_run_selection(task_id: int, max_items: int = 0, browser_mode: str = "hidden"):
        calls.append({
            "task_id": task_id,
            "max_items": max_items,
            "browser_mode": browser_mode,
        })

    monkeypatch.setattr(runner, "run_selection", fake_run_selection)

    r = await async_client.post(
        "/api/jvlang/selection/tasks",
        headers=auth_headers,
        json={"max_items": 50, "browser_mode": "foreground"},
    )
    assert r.status_code == 201
    await asyncio.sleep(0)

    assert calls
    assert calls[0]["max_items"] == 50
    assert calls[0]["browser_mode"] == "foreground"


@pytest.mark.asyncio
async def test_create_selection_task_requires_collect_login(async_client, auth_headers):
    r = await async_client.post(
        "/api/jvlang/selection/tasks",
        headers=auth_headers,
        json={"max_items": 50, "browser_mode": "foreground"},
    )

    assert r.status_code == 400
    assert "3e3e" in r.json()["detail"]


@pytest.mark.asyncio
async def test_selection_agent_call_retries_closed_browser_context(monkeypatch):
    from jvlang.agent_registry import AgentCallError
    from jvlang.services.selection import runner

    calls = []
    sleeps = []

    class Conn:
        agent_id = "agent-test"

    async def fake_call(agent_id, method, params, timeout=0):
        calls.append((agent_id, method, params, timeout))
        if len(calls) == 1:
            raise AgentCallError("Browser.new_context: Target page, context or browser has been closed")
        return {"ok": True, "products": []}

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(runner.agent_registry, "call", fake_call)
    monkeypatch.setattr(runner.asyncio, "sleep", fake_sleep)

    result = await runner._call_selection_agent(
        Conn(),
        SimpleNamespace(id=123, user_id=7),
        max_items=20,
        browser_mode="foreground",
    )

    assert result == {"ok": True, "products": []}
    assert len(calls) == 2
    assert sleeps == [2]
    assert calls[0][2]["browser_mode"] == "foreground"


@pytest.mark.asyncio
async def test_selection_agent_call_passes_account_name(monkeypatch):
    from jvlang.services.selection import runner

    calls = []

    class Conn:
        agent_id = "agent-test"

    async def fake_call(agent_id, method, params, timeout=0):
        calls.append((agent_id, method, params, timeout))
        return {"ok": True, "products": []}

    monkeypatch.setattr(runner.agent_registry, "call", fake_call)

    await runner._call_selection_agent(
        Conn(),
        SimpleNamespace(id=123, user_id=7),
        max_items=20,
        browser_mode="foreground",
        account_name="czy",
    )

    assert calls[0][2]["account_name"] == "czy"


@pytest.mark.asyncio
async def test_selection_agent_call_retries_closed_browser_result(monkeypatch):
    from jvlang.services.selection import runner

    calls = []
    sleeps = []

    class Conn:
        agent_id = "agent-test"

    async def fake_call(agent_id, method, params, timeout=0):
        calls.append((agent_id, method, params, timeout))
        if len(calls) == 1:
            return {
                "ok": False,
                "error": "Target page, context or browser has been closed: detail collection returned no results",
            }
        return {"ok": True, "products": []}

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(runner.agent_registry, "call", fake_call)
    monkeypatch.setattr(runner.asyncio, "sleep", fake_sleep)

    result = await runner._call_selection_agent(
        Conn(),
        SimpleNamespace(id=123, user_id=7),
        max_items=20,
        browser_mode="foreground",
    )

    assert result == {"ok": True, "products": []}
    assert len(calls) == 2
    assert sleeps == [2]


@pytest.mark.asyncio
async def test_resolve_selection_account_name_for_current_agent(db_session, monkeypatch):
    from jvlang.services.selection import runner

    @asynccontextmanager
    async def fake_session():
        yield db_session

    monkeypatch.setattr(runner, "async_session", fake_session)

    user = User(username="selection-user", password_hash="x")
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    account = ShopAccount(user_id=user.id, platform_code="3e3e", account_name="czy", status="active")
    db_session.add(account)
    await db_session.commit()
    await db_session.refresh(account)

    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="3e3e",
            capability="collect",
            scope="collector",
            agent_id="agent-test",
            state_key="3e3e:czy",
            login_status="active",
        )
    )
    await db_session.commit()

    assert await runner._resolve_selection_account_name(user.id, "agent-test") == "czy"
    assert await runner._resolve_selection_account_name(user.id, "other-agent") is None


@pytest.mark.asyncio
async def test_resolve_selection_account_name_rejects_mismatched_shop_account(db_session, monkeypatch):
    from jvlang.services.selection import runner

    @asynccontextmanager
    async def fake_session():
        yield db_session

    monkeypatch.setattr(runner, "async_session", fake_session)

    user = User(username="selection-dirty-user", password_hash="x")
    other = User(username="selection-dirty-other", password_hash="x")
    db_session.add_all([user, other])
    await db_session.flush()
    other_account = ShopAccount(
        user_id=other.id,
        platform_code="3e3e",
        account_name="other-czy",
        status="active",
    )
    wrong_platform_account = ShopAccount(
        user_id=user.id,
        platform_code="taobao",
        account_name="tb-shop",
        status="active",
    )
    db_session.add_all([other_account, wrong_platform_account])
    await db_session.flush()
    db_session.add_all([
        LoginState(
            user_id=user.id,
            shop_account_id=other_account.id,
            platform_code="3e3e",
            capability="collect",
            scope="collector",
            agent_id="agent-test",
            state_key="3e3e:other-czy",
            login_status="active",
        ),
        LoginState(
            user_id=user.id,
            shop_account_id=wrong_platform_account.id,
            platform_code="3e3e",
            capability="collect",
            scope="collector",
            agent_id="agent-test",
            state_key="3e3e:tb-shop",
            login_status="active",
        ),
    ])
    await db_session.commit()

    assert await runner._resolve_selection_account_name(user.id, "agent-test") is None


@pytest.mark.asyncio
async def test_resolve_selection_connection_prefers_logged_in_agent(db_session, monkeypatch):
    from jvlang.services.selection import runner

    @asynccontextmanager
    async def fake_session():
        yield db_session

    monkeypatch.setattr(runner, "async_session", fake_session)

    user = User(username="selection-agent-user", password_hash="x")
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    account = ShopAccount(user_id=user.id, platform_code="3e3e", account_name="czy", status="active")
    db_session.add(account)
    await db_session.commit()
    await db_session.refresh(account)

    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="3e3e",
            capability="collect",
            scope="collector",
            agent_id="agent-with-login",
            state_key="3e3e:czy",
            login_status="active",
        )
    )
    await db_session.commit()

    conns = [
        SimpleNamespace(agent_id="agent-without-login"),
        SimpleNamespace(agent_id="agent-with-login"),
    ]
    monkeypatch.setattr(runner.agent_registry, "connections_for_user", lambda user_id: conns)

    conn, account_name = await runner._resolve_selection_connection(user.id)

    assert conn.agent_id == "agent-with-login"
    assert account_name == "czy"


@pytest.mark.asyncio
async def test_delete_task(async_client, auth_headers, db_session):
    t = await _add_selection_task(db_session, status="done")

    r = await async_client.delete(f"/api/jvlang/selection/tasks/{t.id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["message"] == "已删除"

    # 确认已删除
    r2 = await async_client.get(f"/api/jvlang/selection/tasks/{t.id}", headers=auth_headers)
    assert r2.status_code == 404


@pytest.mark.asyncio
async def test_delete_running_task_rejected(async_client, auth_headers, db_session):
    t = await _add_selection_task(db_session, status="running")

    r = await async_client.delete(f"/api/jvlang/selection/tasks/{t.id}", headers=auth_headers)
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_get_task_products(async_client, auth_headers, db_session):
    from jvlang.models import Product
    user = (await db_session.execute(select(User).where(User.username == "testuser"))).scalars().first()
    p = Product(user_id=user.id, title="P1", price="10", url="https://x.com", source="3e3e", status="crawled")
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)

    t = await _add_selection_task(db_session, status="done", result_json=json.dumps({"product_ids": [p.id]}))

    r = await async_client.get(f"/api/jvlang/selection/tasks/{t.id}/products", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["id"] == p.id


@pytest.mark.asyncio
async def test_get_task_products_empty(async_client, auth_headers, db_session):
    t = await _add_selection_task(db_session, status="done", result_json='{"product_ids":[]}')

    r = await async_client.get(f"/api/jvlang/selection/tasks/{t.id}/products", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.asyncio
async def test_unauthorized(async_client):
    r = await async_client.get("/api/jvlang/selection/tasks")
    assert r.status_code == 401
