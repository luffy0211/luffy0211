import asyncio
import json
import time

import pytest

from jvlang.models import LoginState, ShopAccount, Task, TaskItem, User


@pytest.mark.asyncio
async def test_finalize_item_task_status_marks_all_failed_task_failed(db_session):
    from jvlang.services.task_executor import _finalize_item_task_status

    task = Task(type="upload", status="running", result_json="{}")
    task.items.append(TaskItem(platform="doudian", status="failed", error_msg="timeout"))
    task.items.append(TaskItem(platform="doudian", status="failed", error_msg="offline"))
    db_session.add(task)
    await db_session.commit()

    await _finalize_item_task_status(db_session, task)
    await db_session.commit()

    assert task.status == "failed"
    result = json.loads(task.result_json)
    assert result["error"] == "all task items failed"
    assert result["summary"] == {
        "total_items": 2,
        "success_count": 0,
        "failed_count": 2,
        "pending_count": 0,
    }


@pytest.mark.asyncio
async def test_finalize_item_task_status_marks_mixed_task_partial(db_session):
    from jvlang.services.task_executor import _finalize_item_task_status

    task = Task(type="crawl", status="running", result_json="{}")
    task.items.append(TaskItem(url="https://example.com/a", status="success"))
    task.items.append(TaskItem(url="https://example.com/b", status="failed", error_msg="bad url"))
    db_session.add(task)
    await db_session.commit()

    await _finalize_item_task_status(db_session, task)
    await db_session.commit()

    assert task.status == "partial"
    result = json.loads(task.result_json)
    assert result["warning"] == "partial task items failed"
    assert result["summary"]["success_count"] == 1
    assert result["summary"]["failed_count"] == 1


@pytest.mark.asyncio
async def test_after_sale_query_ok_false_marks_task_failed(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry
    from jvlang.services.task_executor import _run_after_sale_query

    task = Task(
        type="after-sale-query",
        status="running",
        config_json=json.dumps({"keywords": ["x"], "browser_mode": "foreground"}),
    )
    db_session.add(task)
    await db_session.commit()

    class Conn:
        agent_id = "agent-test"

    monkeypatch.setattr(agent_registry, "get_any", lambda: Conn())

    async def fake_call(agent_id, method, params, timeout=0):
        return {"ok": False, "error": "after-sale entry missing", "matched": []}

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_after_sale_query(db_session, task)

    assert task.status == "failed"
    assert json.loads(task.result_json)["error"] == "after-sale entry missing"


@pytest.mark.asyncio
async def test_after_sale_query_releases_transaction_before_agent_call(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry
    from jvlang.services.task_executor import _run_after_sale_query

    task = Task(
        type="after-sale-query",
        status="running",
        config_json=json.dumps({"keywords": ["x"], "browser_mode": "foreground"}),
    )
    db_session.add(task)
    await db_session.commit()

    class Conn:
        agent_id = "agent-test"

    in_transaction_at_call = []

    monkeypatch.setattr(agent_registry, "get_any", lambda: Conn())

    async def fake_call(agent_id, method, params, timeout=0):
        in_transaction_at_call.append(db_session.in_transaction())
        return {"ok": True, "matched": []}

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_after_sale_query(db_session, task)

    assert in_transaction_at_call == [False]


@pytest.mark.asyncio
async def test_tracking_export_releases_transaction_before_agent_call(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry
    from jvlang.services.task_executor import _run_tracking_export

    task = Task(
        type="tracking-export",
        status="running",
        config_json=json.dumps({"browser_mode": "foreground"}),
    )
    db_session.add(task)
    await db_session.commit()

    class Conn:
        agent_id = "agent-test"

    in_transaction_at_call = []

    monkeypatch.setattr(agent_registry, "get_any", lambda: Conn())

    async def fake_call(agent_id, method, params, timeout=0):
        in_transaction_at_call.append(db_session.in_transaction())
        return {"ok": True, "total_new": 0}

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_tracking_export(db_session, task)

    assert in_transaction_at_call == [False]


@pytest.mark.asyncio
async def test_exclusive_agent_rpc_methods_are_serialized():
    from jvlang.agent_registry import AgentConnection

    sent_at: list[float] = []
    conn = None

    class FakeWebSocket:
        async def send_json(self, payload):
            sent_at.append(time.perf_counter())

            async def finish():
                await asyncio.sleep(0.05)
                conn.dispatch_response({"req_id": payload["req_id"], "result": {"ok": True}})

            asyncio.create_task(finish())

    conn = AgentConnection("agent-test", FakeWebSocket())

    await asyncio.gather(
        conn.call("after_sale_query", {}, timeout=1),
        conn.call("after_sale_query", {}, timeout=1),
    )

    assert len(sent_at) == 2
    assert sent_at[1] - sent_at[0] >= 0.04


@pytest.mark.asyncio
async def test_run_crawl_passes_3e3e_account_name(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry
    from jvlang.services.task_executor import _run_crawl

    user = User(username="crawl-user", password_hash="x")
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    task = Task(
        user_id=user.id,
        type="crawl",
        status="running",
        config_json=json.dumps({"source": "3e3e", "browser_mode": "foreground"}),
    )
    db_session.add(task)
    await db_session.commit()
    await db_session.refresh(task)

    item = TaskItem(task_id=task.id, url="https://www.3e3e.cn/product/cikeckc.html", status="pending")
    account = ShopAccount(user_id=user.id, platform_code="3e3e", account_name="czy", status="active")
    db_session.add_all([item, account])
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

    class Conn:
        agent_id = "agent-test"

    calls = []

    monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())

    async def fake_call(agent_id, method, params, timeout=0):
        calls.append((agent_id, method, params, timeout))
        return {
            "title": "test product",
            "price": "1",
            "main_images": "",
            "sku_images": "",
        }

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_crawl(db_session, task)
    await db_session.refresh(item)

    assert calls[0][1] == "crawl_url"
    assert calls[0][2]["account_name"] == "czy"
    assert item.status == "success"
