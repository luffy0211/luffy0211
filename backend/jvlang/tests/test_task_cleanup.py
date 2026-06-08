import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jvlang.models import BatchImageTask, SeedanceTask, SelectionTask, Task, User


def _patch_cleanup_session(monkeypatch, db_session):
    import jvlang.services.task_cleanup as task_cleanup

    session_factory = async_sessionmaker(
        db_session.bind,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    monkeypatch.setattr(task_cleanup, "async_session", session_factory)
    return task_cleanup


async def _current_user(db_session) -> User:
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    return result.scalar_one()


@pytest.mark.asyncio
async def test_cleanup_keeps_long_running_tasks_within_rpc_budget(
    db_session, auth_headers, monkeypatch
):
    task_cleanup = _patch_cleanup_session(monkeypatch, db_session)
    user = await _current_user(db_session)
    started_at = datetime.now() - timedelta(minutes=45)
    rows = [
        Task(
            user_id=user.id,
            type="tracking-export",
            status="running",
            started_at=started_at,
            config_json="{}",
            result_json="{}",
        ),
        Task(
            user_id=user.id,
            type="tracking-export-unmarked",
            status="running",
            started_at=started_at,
            config_json="{}",
            result_json="{}",
        ),
        Task(
            user_id=user.id,
            type="after-sale-query",
            status="running",
            started_at=started_at,
            config_json="{}",
            result_json="{}",
        ),
        SelectionTask(user_id=user.id, status="running", started_at=started_at),
        BatchImageTask(user_id=user.id, status="running", started_at=started_at),
        SeedanceTask(user_id=user.id, status="running", started_at=started_at),
    ]
    db_session.add_all(rows)
    await db_session.commit()

    await task_cleanup.cleanup_stuck_tasks()

    for row in rows:
        await db_session.refresh(row)
        assert row.status == "running"
        assert row.finished_at is None


@pytest.mark.asyncio
async def test_cleanup_fails_task_after_its_own_timeout_budget(
    db_session, auth_headers, monkeypatch
):
    task_cleanup = _patch_cleanup_session(monkeypatch, db_session)
    user = await _current_user(db_session)
    task = Task(
        user_id=user.id,
        type="tracking-export",
        status="running",
        started_at=datetime.now() - timedelta(minutes=131),
        config_json="{}",
        result_json="{}",
    )
    db_session.add(task)
    await db_session.commit()

    await task_cleanup.cleanup_stuck_tasks()

    await db_session.refresh(task)
    assert task.status == "failed"
    assert task.finished_at is not None
    result = json.loads(task.result_json)
    assert "timed out" in result["error"]
    assert result["cleanup"]["timeout_minutes"] == 130


@pytest.mark.asyncio
async def test_cleanup_fails_selection_task_with_error_message(
    db_session, auth_headers, monkeypatch
):
    task_cleanup = _patch_cleanup_session(monkeypatch, db_session)
    user = await _current_user(db_session)
    task = SelectionTask(
        user_id=user.id,
        status="running",
        started_at=datetime.now() - timedelta(minutes=71),
    )
    db_session.add(task)
    await db_session.commit()

    await task_cleanup.cleanup_stuck_tasks()

    await db_session.refresh(task)
    assert task.status == "failed"
    assert task.finished_at is not None
    assert task.error_msg == "Task timed out after 70min"
