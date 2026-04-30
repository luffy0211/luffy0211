import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from luffy.database import get_db
from luffy.models import User

router = APIRouter()

SECRET_KEY = os.environ.get("LUFFY_SECRET_KEY", secrets.token_hex(32)).encode()
TOKEN_TTL = 86400 * 7
REFRESH_TTL = 86400 * 30


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return f"{salt}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
        return hmac.compare_digest(dk.hex(), expected)
    except Exception:
        return False


def _sign_token(payload: dict) -> str:
    body = json.dumps(payload, separators=(",", ":")).encode()
    sig = hmac.digest(SECRET_KEY, body, "sha256")
    return body.hex() + "." + sig.hex()


def _verify_token(token: str) -> dict | None:
    try:
        bhex, shex = token.split(".")
        body = bytes.fromhex(bhex)
        sig = bytes.fromhex(shex)
        expected = hmac.digest(SECRET_KEY, body, "sha256")
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(body)
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


async def get_current_user(authorization: str = Header(default=""), db: AsyncSession = Depends(get_db)) -> User:
    token = ""
    if authorization.startswith("Bearer "):
        token = authorization[7:]
    if not token:
        raise HTTPException(401, "未登录")
    payload = _verify_token(token)
    if not payload:
        raise HTTPException(401, "登录已过期，请重新登录")
    if payload.get("type") != "access":
        raise HTTPException(401, "token 类型错误")
    user = await db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "账号不可用")
    return user


async def get_current_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "需要管理员权限")
    return user


class LoginBody(BaseModel):
    username: str
    password: str


class RegisterBody(BaseModel):
    username: str
    password: str


class RefreshBody(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthOut(BaseModel):
    access_token: str
    refresh_token: str
    user: UserOut


@router.post("/login", response_model=AuthOut)
async def login(body: LoginBody, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.username == body.username))
    user = result.scalars().first()
    if not user or not _verify_password(body.password, user.password_hash):
        raise HTTPException(401, "用户名或密码错误")
    if not user.is_active:
        raise HTTPException(403, "账号已被禁用")

    now = time.time()
    access_token = _sign_token({"sub": str(user.id), "exp": now + TOKEN_TTL, "type": "access"})
    refresh_token = _sign_token({"sub": str(user.id), "exp": now + REFRESH_TTL, "type": "refresh"})
    return AuthOut(access_token=access_token, refresh_token=refresh_token, user=UserOut.model_validate(user))


@router.post("/register", response_model=AuthOut)
async def register(body: RegisterBody, db: AsyncSession = Depends(get_db)):
    if len(body.username) < 2 or len(body.password) < 4:
        raise HTTPException(400, "用户名至少2位，密码至少4位")

    existing = (await db.execute(select(User).where(User.username == body.username))).scalars().first()
    if existing:
        raise HTTPException(409, "用户名已存在")

    # First user gets admin
    count_result = await db.execute(select(User))
    is_first = count_result.scalars().first() is None
    role = "admin" if is_first else "user"

    user = User(username=body.username, password_hash=_hash_password(body.password), role=role)
    db.add(user)
    await db.commit()
    await db.refresh(user)

    now = time.time()
    access_token = _sign_token({"sub": str(user.id), "exp": now + TOKEN_TTL, "type": "access"})
    refresh_token = _sign_token({"sub": str(user.id), "exp": now + REFRESH_TTL, "type": "refresh"})
    return AuthOut(access_token=access_token, refresh_token=refresh_token, user=UserOut.model_validate(user))


@router.post("/refresh")
async def refresh(body: RefreshBody):
    payload = _verify_token(body.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(401, "refresh token 无效或已过期")
    now = time.time()
    access_token = _sign_token({"sub": payload["sub"], "exp": now + TOKEN_TTL, "type": "access"})
    return {"access_token": access_token}


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)
