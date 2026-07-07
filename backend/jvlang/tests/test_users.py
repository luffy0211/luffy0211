"""Users API 测试 (admin)"""
import pytest
from sqlalchemy import select
from jvlang.models import User
from jvlang.routers.auth import _hash_password


async def _get_admin_headers(async_client, db_session):
    """Create a second admin user and return their auth headers."""
    from jvlang.routers.auth import _make_tokens
    admin = User(username="admin2", email="admin2@test.com",
                 password_hash=_hash_password("adminpass"), role="admin", is_active=True, email_verified=True)
    db_session.add(admin)
    await db_session.commit()
    await db_session.refresh(admin)
    token, _ = _make_tokens(admin.id)
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_list_users_admin(async_client, auth_headers, db_session):
    r = await async_client.get("/api/jvlang/users", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    assert data[0]["username"] == "testuser"


@pytest.mark.asyncio
async def test_list_users_unauthorized(async_client):
    r = await async_client.get("/api/jvlang/users")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_delete_user(async_client, db_session):
    headers = await _get_admin_headers(async_client, db_session)
    # Create a user to delete
    victim = User(username="victim", email="victim@test.com",
                  password_hash=_hash_password("pass"), role="user", is_active=True, email_verified=True)
    db_session.add(victim)
    await db_session.commit()
    await db_session.refresh(victim)

    r = await async_client.delete(f"/api/jvlang/users/{victim.id}", headers=headers)
    assert r.status_code == 200
    assert r.json()["message"] == "已删除"

    # Verify deleted
    r2 = await async_client.get("/api/jvlang/users", headers=headers)
    ids = [u["id"] for u in r2.json()]
    assert victim.id not in ids


@pytest.mark.asyncio
async def test_delete_self_rejected(async_client, auth_headers, db_session):
    # testuser is admin, try to delete self
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    r = await async_client.delete(f"/api/jvlang/users/{user.id}", headers=auth_headers)
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_delete_nonexistent(async_client, auth_headers):
    r = await async_client.delete("/api/jvlang/users/99999", headers=auth_headers)
    assert r.status_code == 404
