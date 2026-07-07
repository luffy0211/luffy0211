import asyncio
import json
import time
from uuid import uuid4

import pytest

from jvlang.models import LoginState, ShopAccount, Task, TaskItem, User


async def _create_after_sale_task_with_login(
    db_session,
    task_type: str,
    config: dict | None = None,
) -> Task:
    suffix = uuid4().hex[:8]
    user = User(
        username=f"executor-{task_type}-{suffix}",
        email=f"executor-{suffix}@example.test",
        password_hash="x",
        email_verified=True,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    account = ShopAccount(
        user_id=user.id,
        platform_code="doudian",
        account_name=f"{task_type}-shop",
        status="active",
    )
    db_session.add(account)
    await db_session.flush()
    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="after_sale",
            scope="shop",
            agent_id="agent-test",
            state_key=f"doudian:{account.account_name}:after_sale",
            login_status="active",
        )
    )
    payload = {
        "account_id": account.id,
        "account_name": account.account_name,
        "browser_mode": "foreground",
    }
    payload.update(config or {})
    task = Task(
        user_id=user.id,
        type=task_type,
        status="running",
        config_json=json.dumps(payload),
    )
    db_session.add(task)
    await db_session.commit()
    await db_session.refresh(task)
    return task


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

    task = await _create_after_sale_task_with_login(
        db_session,
        "after-sale-query",
        {"keywords": ["x"]},
    )

    class Conn:
        agent_id = "agent-test"

    monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())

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

    task = await _create_after_sale_task_with_login(
        db_session,
        "after-sale-query",
        {"keywords": ["x"]},
    )

    class Conn:
        agent_id = "agent-test"

    in_transaction_at_call = []

    monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())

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

    task = await _create_after_sale_task_with_login(db_session, "tracking-export")

    class Conn:
        agent_id = "agent-test"

    in_transaction_at_call = []

    monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())

    async def fake_call(agent_id, method, params, timeout=0):
        in_transaction_at_call.append(db_session.in_transaction())
        return {"ok": True, "total_new": 0}

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_tracking_export(db_session, task)

    assert in_transaction_at_call == [False]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("task_type", "runner_name", "rpc_method"),
    [
        ("tracking-export", "_run_tracking_export", "tracking_export"),
        ("tracking-export-unmarked", "_run_tracking_export_unmarked", "tracking_export_unmarked"),
        ("after-sale-query", "_run_after_sale_query", "after_sale_query"),
    ],
)
async def test_after_sale_tasks_use_db_account_name_not_config(
    db_session,
    monkeypatch,
    task_type,
    runner_name,
    rpc_method,
):
    from jvlang.agent_registry import agent_registry
    import jvlang.services.task_executor as task_executor

    task = await _create_after_sale_task_with_login(
        db_session,
        task_type,
        {"account_name": "poisoned-config-name"},
    )

    class Conn:
        agent_id = "agent-test"

    calls = []

    monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())

    async def fake_call(agent_id, method, params, timeout=0):
        calls.append((agent_id, method, params, timeout))
        return {"ok": True, "matched": []}

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await getattr(task_executor, runner_name)(db_session, task)

    assert calls[0][1] == rpc_method
    assert calls[0][2]["account_name"] == f"{task_type}-shop"
    assert calls[0][2]["shop_account_id"] == json.loads(task.config_json)["account_id"]
    assert calls[0][2]["capability"] == "after_sale"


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
    assert calls[0][2]["shop_account_id"] == account.id
    assert calls[0][2]["capability"] == "collect"
    assert item.status == "success"


@pytest.mark.asyncio
async def test_run_crawl_passes_taobao_collect_account_from_tmall_config(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry
    from jvlang.services.task_executor import _run_crawl

    user = User(username="crawl-tmall-user", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    account = ShopAccount(user_id=user.id, platform_code="taobao", account_name="tb-shop", status="active")
    db_session.add(account)
    await db_session.flush()
    task = Task(
        user_id=user.id,
        type="crawl",
        status="running",
        config_json=json.dumps({
            "source": "tmall",
            "browser_mode": "foreground",
            "collect_platform": "taobao",
            "collect_shop_account_id": account.id,
            "collect_account_name": "poisoned-config-name",
        }),
    )
    db_session.add(task)
    await db_session.flush()
    item = TaskItem(task_id=task.id, url="https://detail.tmall.com/item.htm?id=1", status="pending")
    db_session.add(item)
    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="taobao",
            capability="collect",
            scope="collector",
            agent_id="agent-test",
            state_key="taobao:tb-shop",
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
            "title": "tmall product",
            "price": "1",
            "main_images": "",
            "sku_images": "",
        }

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_crawl(db_session, task)
    await db_session.refresh(item)

    assert calls[0][1] == "crawl_url"
    assert calls[0][2]["source"] == "tmall"
    assert calls[0][2]["account_name"] == "tb-shop"
    assert calls[0][2]["shop_account_id"] == account.id
    assert calls[0][2]["capability"] == "collect"
    assert item.status == "success"


@pytest.mark.asyncio
async def test_run_crawl_rejects_persisted_collect_account_on_other_agent(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry
    from jvlang.services.task_executor import _run_crawl

    user = User(username="crawl-other-agent-user", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    account = ShopAccount(user_id=user.id, platform_code="taobao", account_name="tb-shop", status="active")
    db_session.add(account)
    await db_session.flush()
    task = Task(
        user_id=user.id,
        type="crawl",
        status="running",
        config_json=json.dumps({
            "source": "taobao",
            "browser_mode": "foreground",
            "collect_platform": "taobao",
            "collect_shop_account_id": account.id,
        }),
    )
    db_session.add(task)
    await db_session.flush()
    item = TaskItem(task_id=task.id, url="https://item.taobao.com/item.htm?id=1", status="pending")
    db_session.add(item)
    db_session.add(
        LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="taobao",
            capability="collect",
            scope="collector",
            agent_id="other-agent",
            state_key="taobao:tb-shop",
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
        return {}

    monkeypatch.setattr(agent_registry, "call", fake_call)

    await _run_crawl(db_session, task)
    await db_session.refresh(item)

    assert calls == []
    assert item.status == "failed"
    assert "登录态" in item.error_msg


@pytest.mark.asyncio
async def test_resolve_collect_account_requires_matching_shop_account(db_session):
    from jvlang.services.task_executor import _resolve_collect_account_name_for_agent

    user = User(username="collect-user", password_hash="x")
    other = User(username="collect-other", password_hash="x")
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

    account_name = await _resolve_collect_account_name_for_agent(
        db_session,
        user_id=user.id,
        platform_code="3e3e",
        agent_id="agent-test",
    )

    assert account_name is None
