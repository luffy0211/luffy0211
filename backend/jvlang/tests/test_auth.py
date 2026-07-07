import pytest
from sqlalchemy import select
from jvlang.models import User
import time
from jvlang.routers.auth import _hash_password, _make_tokens, _sign_token


# ── Register tests ──

@pytest.mark.asyncio
async def test_register_validation(async_client, db_session):
    response = await async_client.post("/api/jvlang/auth/register", json={
        "username": "ab",
        "email": "shortname@example.com",
        "password": "testpass123",
    })
    assert response.status_code == 400
    assert "用户名至少3个字符" in response.json()["detail"]

    user = User(
        username="existinguser",
        email="existing@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    response = await async_client.post("/api/jvlang/auth/register", json={
        "username": "existinguser",
        "email": "another@example.com",
        "password": "testpass123",
    })
    assert response.status_code == 409
    assert "用户名已存在" in response.json()["detail"]

    response = await async_client.post("/api/jvlang/auth/register", json={
        "username": "newuser",
        "email": "existing@example.com",
        "password": "testpass123",
    })
    assert response.status_code == 409
    assert "邮箱已被注册" in response.json()["detail"]


# ── Login tests ──

@pytest.mark.asyncio
async def test_login_success(async_client, db_session):
    user = User(
        username="logintest",
        email="logintest@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    response = await async_client.post("/api/jvlang/auth/login", json={
        "username": "logintest",
        "password": "testpass123",
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["user"]["username"] == "logintest"


@pytest.mark.asyncio
async def test_login_wrong_password(async_client, db_session):
    user = User(
        username="wrongpwtest",
        email="wrongpw@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    response = await async_client.post("/api/jvlang/auth/login", json={
        "username": "wrongpwtest",
        "password": "wrongpassword",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_user(async_client):
    response = await async_client.post("/api/jvlang/auth/login", json={
        "username": "nonexistent_user_xyz",
        "password": "testpass123",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_inactive_user(async_client, db_session):
    user = User(
        username="inactiveuser",
        email="inactive@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="user",
        is_active=False,
    )
    db_session.add(user)
    await db_session.commit()

    response = await async_client.post("/api/jvlang/auth/login", json={
        "username": "inactiveuser",
        "password": "testpass123",
    })
    assert response.status_code == 403


# ── /me tests ──

@pytest.mark.asyncio
async def test_me_valid_token(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "testuser"
    assert data["email"] == "test@example.com"
    assert data["role"] == "admin"
    assert data["is_active"] is True


@pytest.mark.asyncio
async def test_me_without_token(async_client):
    response = await async_client.get("/api/jvlang/auth/me")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_me_invalid_token(async_client):
    response = await async_client.get("/api/jvlang/auth/me", headers={
        "Authorization": "Bearer invalid-token-xyz",
    })
    assert response.status_code == 401


# ── Refresh token tests ──

@pytest.mark.asyncio
async def test_refresh_valid_token(async_client, db_session):
    user = User(
        username="refreshtest",
        email="refresh@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    _, refresh_token = _make_tokens(user.id)

    response = await async_client.post("/api/jvlang/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data


@pytest.mark.asyncio
async def test_refresh_invalid_token(async_client):
    response = await async_client.post("/api/jvlang/auth/refresh", json={
        "refresh_token": "invalid-refresh-token",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_with_access_token(async_client, auth_headers):
    access_token = auth_headers["Authorization"].replace("Bearer ", "")
    response = await async_client.post("/api/jvlang/auth/refresh", json={
        "refresh_token": access_token,
    })
    assert response.status_code == 401


# ── Edge case tests ──

@pytest.mark.asyncio
async def test_me_expired_token(async_client, auth_headers, db_session):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    expired_token = _sign_token({"sub": str(user.id), "exp": time.time() - 3600, "type": "access"})

    response = await async_client.get("/api/jvlang/auth/me", headers={
        "Authorization": f"Bearer {expired_token}",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_me_with_refresh_token(async_client, auth_headers):
    payload = {"sub": "1", "exp": time.time() + 3600, "type": "refresh"}
    refresh_token = _sign_token(payload)

    response = await async_client.get("/api/jvlang/auth/me", headers={
        "Authorization": f"Bearer {refresh_token}",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_sql_injection_safe(async_client):
    response = await async_client.post("/api/jvlang/auth/login", json={
        "username": "'; DROP TABLE users;--",
        "password": "testpass123",
    })
    assert response.status_code == 401
