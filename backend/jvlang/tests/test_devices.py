"""Devices API 测试"""
import pytest
from datetime import datetime, timedelta
from sqlalchemy import select
from jvlang.models import DevicePair, User


@pytest.mark.asyncio
async def test_register_device(async_client, db_session):
    r = await async_client.post("/api/jvlang/devices/register", json={
        "code": "123456", "agent_id": "test-agent-1", "machine_name": "TestPC"
    })
    assert r.status_code == 201
    assert r.json()["ok"] is True


@pytest.mark.asyncio
async def test_register_duplicate_refreshes_code(async_client, db_session):
    await async_client.post("/api/jvlang/devices/register", json={
        "code": "111111", "agent_id": "test-agent-dup", "machine_name": "PC1"
    })
    r = await async_client.post("/api/jvlang/devices/register", json={
        "code": "222222", "agent_id": "test-agent-dup", "machine_name": "PC1"
    })
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_pair_status_not_found(async_client):
    r = await async_client.get("/api/jvlang/devices/pair-status?code=999999")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_pair_status_not_bound(async_client, db_session):
    await async_client.post("/api/jvlang/devices/register", json={
        "code": "333333", "agent_id": "test-agent-ps", "machine_name": "PC"
    })
    r = await async_client.get("/api/jvlang/devices/pair-status?code=333333")
    assert r.status_code == 200
    assert r.json()["bound"] is False


@pytest.mark.asyncio
async def test_claim_device(async_client, auth_headers, db_session):
    await async_client.post("/api/jvlang/devices/register", json={
        "code": "444444", "agent_id": "test-agent-claim", "machine_name": "PC"
    })
    r = await async_client.post("/api/jvlang/devices/claim", json={"code": "444444"}, headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["ok"] is True


@pytest.mark.asyncio
async def test_claim_invalid_code(async_client, auth_headers):
    r = await async_client.post("/api/jvlang/devices/claim", json={"code": "000000"}, headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_list_devices(async_client, auth_headers, db_session):
    pair = DevicePair(code="555555", agent_id="test-agent-list", machine_name="PC",
                      bound=True, agent_token="tok123", user_id=1)
    db_session.add(pair)
    await db_session.commit()

    r = await async_client.get("/api/jvlang/devices", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 1


@pytest.mark.asyncio
async def test_delete_device(async_client, auth_headers, db_session):
    pair = DevicePair(code="666666", agent_id="test-agent-del", machine_name="PC",
                      bound=True, agent_token="tok456", user_id=1)
    db_session.add(pair)
    await db_session.commit()

    r = await async_client.delete("/api/jvlang/devices/test-agent-del", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["message"] == "已解绑"


@pytest.mark.asyncio
async def test_delete_nonexistent_device(async_client, auth_headers):
    r = await async_client.delete("/api/jvlang/devices/nonexistent", headers=auth_headers)
    assert r.status_code == 404
