"""轻量账号认证服务。"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, Header, HTTPException
from sqlmodel import select

from services_v2.db import AuthSession, InviteCode, UserAccount, get_session

SESSION_DAYS = 30


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    iterations = 120_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, iterations_raw, salt, expected = password_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iterations_raw),
        ).hex()
        return secrets.compare_digest(digest, expected)
    except Exception:
        return False


def register_with_invite(username: str, password: str, display_name: str, code: str) -> UserAccount:
    with get_session() as s:
        ic = s.exec(select(InviteCode).where(InviteCode.code == code)).first()
        if not ic:
            raise ValueError("邀请码无效")
        if ic.used_by_id is not None:
            raise ValueError("邀请码已被使用")
        if ic.expires_at and ic.expires_at < datetime.utcnow():
            raise ValueError("邀请码已过期")
        existing = s.exec(select(UserAccount).where(UserAccount.username == username)).first()
        if existing:
            raise ValueError("用户名已存在")
        user = UserAccount(
            username=username,
            password_hash=hash_password(password),
            display_name=display_name or username,
            role="user",
        )
        s.add(user)
        s.flush()
        ic.used_by_id = user.id
        ic.used_at = datetime.utcnow()
        s.add(ic)
        s.commit()
        s.refresh(user)
        return user


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    session = AuthSession(
        user_id=user_id,
        token=token,
        expires_at=datetime.utcnow() + timedelta(days=SESSION_DAYS),
    )
    with get_session() as s:
        s.add(session)
        s.commit()
    return token


def delete_session(token: str) -> None:
    with get_session() as s:
        session = s.exec(select(AuthSession).where(AuthSession.token == token)).first()
        if session:
            s.delete(session)
            s.commit()


def _token_from_header(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "未登录")
    return authorization.split(" ", 1)[1].strip()


def get_current_user(authorization: Optional[str] = Header(default=None)) -> UserAccount:
    token = _token_from_header(authorization)
    with get_session() as s:
        session = s.exec(select(AuthSession).where(AuthSession.token == token)).first()
        if not session or session.expires_at < datetime.utcnow():
            raise HTTPException(401, "登录已过期")
        user = s.get(UserAccount, session.user_id)
        if not user or not user.is_active:
            raise HTTPException(401, "账号不可用")
        return user


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[UserAccount]:
    if not authorization:
        return None
    return get_current_user(authorization)


def current_token(authorization: Optional[str] = Header(default=None)) -> str:
    return _token_from_header(authorization)
