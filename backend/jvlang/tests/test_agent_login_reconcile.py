from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from jvlang.models import LoginState, ShopAccount, User


class FakeConn:
    def __init__(self, *, user_id: int, agent_id: str, result: dict):
        self.user_id = user_id
        self.agent_id = agent_id
        self.result = result
        self.calls = []

    async def call(self, method, params, timeout=0):
        self.calls.append((method, params, timeout))
        return self.result


async def _user(db_session) -> User:
    suffix = uuid4().hex[:8]
    user = User(
        username=f"reconcile-{suffix}",
        email=f"reconcile-{suffix}@example.com",
        password_hash="x",
        email_verified=True,
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def _add_collect_account(db_session, user: User, *, agent_id: str = "old-agent"):
    account = ShopAccount(
        user_id=user.id,
        platform_code="3e3e",
        account_name="czy",
        status="active",
    )
    db_session.add(account)
    await db_session.flush()
    state = LoginState(
        user_id=user.id,
        shop_account_id=account.id,
        platform_code="3e3e",
        capability="collect",
        scope="collector",
        agent_id=agent_id,
        state_key="3e3e:czy",
        login_status="active",
        last_error="",
    )
    db_session.add(state)
    await db_session.commit()
    return account, state


def _patch_session(monkeypatch, db_session):
    from jvlang.services import agent_login_reconcile

    @asynccontextmanager
    async def fake_session():
        yield db_session

    monkeypatch.setattr(agent_login_reconcile, "async_session", fake_session)
    return agent_login_reconcile


@pytest.mark.asyncio
async def test_reconcile_binds_existing_local_state_to_current_agent(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry

    service = _patch_session(monkeypatch, db_session)
    user = await _user(db_session)
    account, _state = await _add_collect_account(db_session, user, agent_id="old-agent")
    conn = FakeConn(user_id=user.id, agent_id="new-agent", result={"3e3e_czy": True})
    monkeypatch.setattr(
        agent_registry,
        "connections_for_user",
        lambda user_id: [SimpleNamespace(agent_id="new-agent")],
    )

    result = await service.reconcile_agent_login_states(conn)

    assert result["activated"] == 1
    assert conn.calls[0][0] == "get_login_status"
    assert conn.calls[0][1]["account_names"] == {"3e3e": ["czy"]}
    assert conn.calls[0][1]["verify_account_platforms"] == ["3e3e"]
    assert conn.calls[0][2] == 120.0

    state = (
        await db_session.execute(
            select(LoginState).where(LoginState.shop_account_id == account.id)
        )
    ).scalars().first()
    assert state.agent_id == "new-agent"
    assert state.login_status == "active"
    assert state.last_error == ""


@pytest.mark.asyncio
async def test_reconcile_marks_disconnected_stale_state_missing(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry

    service = _patch_session(monkeypatch, db_session)
    user = await _user(db_session)
    account, _state = await _add_collect_account(db_session, user, agent_id="old-agent")
    conn = FakeConn(user_id=user.id, agent_id="new-agent", result={"3e3e_czy": False})
    monkeypatch.setattr(
        agent_registry,
        "connections_for_user",
        lambda user_id: [SimpleNamespace(agent_id="new-agent")],
    )

    result = await service.reconcile_agent_login_states(conn)

    assert result["activated"] == 0
    assert result["missing"] == 1
    state = (
        await db_session.execute(
            select(LoginState).where(LoginState.shop_account_id == account.id)
        )
    ).scalars().first()
    assert state.agent_id == "old-agent"
    assert state.login_status == "missing"
    assert "重新登录" in state.last_error


@pytest.mark.asyncio
async def test_reconcile_keeps_state_for_other_connected_agent(db_session, monkeypatch):
    from jvlang.agent_registry import agent_registry

    service = _patch_session(monkeypatch, db_session)
    user = await _user(db_session)
    account, _state = await _add_collect_account(db_session, user, agent_id="old-agent")
    conn = FakeConn(user_id=user.id, agent_id="new-agent", result={"3e3e_czy": False})
    monkeypatch.setattr(
        agent_registry,
        "connections_for_user",
        lambda user_id: [
            SimpleNamespace(agent_id="new-agent"),
            SimpleNamespace(agent_id="old-agent"),
        ],
    )

    result = await service.reconcile_agent_login_states(conn)

    assert result["activated"] == 0
    assert result["missing"] == 0
    state = (
        await db_session.execute(
            select(LoginState).where(LoginState.shop_account_id == account.id)
        )
    ).scalars().first()
    assert state.agent_id == "old-agent"
    assert state.login_status == "active"
