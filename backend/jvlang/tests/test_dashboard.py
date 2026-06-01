"""Dashboard API 测试"""
import json
import pytest
from datetime import datetime, timedelta
from sqlalchemy import select
from jvlang.models import User, Product, Task, TaskItem


async def _add_user_product(db_session, **kwargs):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    defaults = {
        "user_id": user.id, "title": "P", "price": "10",
        "url": "https://x.com/p", "source": "tmall", "status": "pending",
    }
    defaults.update(kwargs)
    p = Product(**defaults)
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)
    return p


async def _add_user_task(db_session, **kwargs):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    defaults = {"user_id": user.id, "type": "crawl", "status": "pending"}
    defaults.update(kwargs)
    t = Task(**defaults)
    db_session.add(t)
    await db_session.commit()
    await db_session.refresh(t)
    return t


@pytest.mark.asyncio
async def test_stats_empty(async_client, auth_headers):
    r = await async_client.get("/api/jvlang/dashboard/stats", headers=auth_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total_products"] == 0
    assert d["today_crawl"] == 0
    assert d["today_upload"] == 0
    assert d["pending_tasks"] == 0


@pytest.mark.asyncio
async def test_stats_with_products(async_client, auth_headers, db_session):
    await _add_user_product(db_session)
    await _add_user_product(db_session)

    r = await async_client.get("/api/jvlang/dashboard/stats", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["total_products"] == 2


@pytest.mark.asyncio
async def test_stats_today_crawl(async_client, auth_headers, db_session):
    await _add_user_product(db_session, crawled_at=datetime.now())

    r = await async_client.get("/api/jvlang/dashboard/stats", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["today_crawl"] == 1


@pytest.mark.asyncio
async def test_stats_old_crawl_not_counted(async_client, auth_headers, db_session):
    await _add_user_product(db_session, crawled_at=datetime.now() - timedelta(days=2))

    r = await async_client.get("/api/jvlang/dashboard/stats", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["today_crawl"] == 0


@pytest.mark.asyncio
async def test_stats_pending_tasks(async_client, auth_headers, db_session):
    await _add_user_task(db_session, status="pending")
    await _add_user_task(db_session, status="running")
    await _add_user_task(db_session, status="done")

    r = await async_client.get("/api/jvlang/dashboard/stats", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["pending_tasks"] == 2


@pytest.mark.asyncio
async def test_recent_activities_empty(async_client, auth_headers):
    r = await async_client.get("/api/jvlang/dashboard/recent-activities", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.asyncio
async def test_recent_activities_with_tasks(async_client, auth_headers, db_session):
    t = await _add_user_task(db_session, type="upload", status="done")
    ti = TaskItem(task_id=t.id, platform="doudian", url="https://x.com", status="success")
    db_session.add(ti)
    ti2 = TaskItem(task_id=t.id, platform="xhs", url="https://y.com", status="failed", error_msg="timeout")
    db_session.add(ti2)
    await db_session.commit()

    r = await async_client.get("/api/jvlang/dashboard/recent-activities", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["type"] == "upload"
    assert data[0]["total_items"] == 2
    assert data[0]["success_items"] == 1
    assert data[0]["failed_items"] == 1
    assert len(data[0]["errors"]) == 1


@pytest.mark.asyncio
async def test_recent_activities_includes_task_result_error(async_client, auth_headers, db_session):
    await _add_user_task(
        db_session,
        type="tracking-export",
        status="failed",
        result_json=json.dumps({"error": "本地代理未连接"}, ensure_ascii=False),
    )

    r = await async_client.get("/api/jvlang/dashboard/recent-activities", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert data[0]["errors"] == ["本地代理未连接"]


@pytest.mark.asyncio
async def test_recent_activities_unauthorized(async_client):
    r = await async_client.get("/api/jvlang/dashboard/recent-activities")
    assert r.status_code == 401
