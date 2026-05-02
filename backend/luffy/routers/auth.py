import hashlib
import hmac
import os
import random
import secrets
import string
import time
from datetime import datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from passlib.hash import bcrypt
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from zxcvbn_rs_py import zxcvbn

from luffy.database import get_db
from luffy.limiter import limiter
from luffy.models import User

router = APIRouter()

_SECRET_KEY_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".secret_key")
_SECRET_KEY = os.environ.get("LUFFY_SECRET_KEY")


def _read_key_file() -> str | None:
    try:
        st = os.stat(_SECRET_KEY_FILE)
    except FileNotFoundError:
        return None
    if hasattr(os, "geteuid"):
        if st.st_mode & 0o077:
            print(f"[auth] WARN: {_SECRET_KEY_FILE} 权限过宽 (mode={oct(st.st_mode)}), 已修正为 0600")
            try:
                os.chmod(_SECRET_KEY_FILE, 0o600)
            except Exception:
                pass
    with open(_SECRET_KEY_FILE) as f:
        return f.read().strip() or None


def _write_key_file(key: str) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(_SECRET_KEY_FILE, flags, 0o600)
    try:
        os.write(fd, key.encode("ascii"))
    finally:
        os.close(fd)


if not _SECRET_KEY:
    _SECRET_KEY = _read_key_file()

if not _SECRET_KEY:
    _SECRET_KEY = secrets.token_hex(32)
    _write_key_file(_SECRET_KEY)
    print(f"[auth] 已生成持久化 SECRET_KEY → {_SECRET_KEY_FILE} (mode 0600)")

SECRET_KEY = _SECRET_KEY
JWT_ALGORITHM = "HS256"
TOKEN_TTL = 3600
REFRESH_TTL = 86400 * 7
CODE_TTL_MINUTES = 10

RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
EMAIL_FROM = os.environ.get("EMAIL_FROM", "巨浪商品分发 <noreply@jvlangai.com>")

# 阿里云 DirectMail SMTP（也可换其他 SMTP 服务）
DM_SMTP_HOST = os.environ.get("DM_SMTP_HOST", "smtpdm.aliyun.com")
DM_SMTP_PORT = int(os.environ.get("DM_SMTP_PORT", "465"))
DM_SMTP_USER = os.environ.get("DM_SMTP_USER", "")
DM_SMTP_PASS = os.environ.get("DM_SMTP_PASS", "")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/luffy/auth/login", auto_error=False)

LOCK_THRESHOLDS: list[tuple[int, int]] = [(5, 1), (10, 5), (15, 15), (20, 60)]
FAILED_ATTEMPT_WINDOW = 3600


def _generate_code() -> str:
    # 用 secrets 而非 random — 防止可预测的验证码
    return "".join(secrets.choice(string.digits) for _ in range(6))


def _send_email_via_resend(to: str, subject: str, html: str) -> bool:
    """通过 Resend API 发邮件。需要 RESEND_API_KEY + EMAIL_FROM。

    Resend 走 Cloudflare，默认 Python-urllib UA 会被 bot fight 拒（CF 1010）。
    必须显式带一个正常 UA。
    """
    if not RESEND_API_KEY:
        return False
    try:
        import urllib.request
        import urllib.error
        import json as _json
        body = _json.dumps({
            "from": EMAIL_FROM,
            "to": [to],
            "subject": subject,
            "html": html,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {RESEND_API_KEY}",
                "User-Agent": "luffy-distribution/1.0 (+https://jvlangai.com)",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            if 200 <= resp.status < 300:
                return True
            print(f"[auth] Resend non-2xx: HTTP {resp.status}")
            return False
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            err_body = ""
        print(f"[auth] Resend HTTP {e.code}: {err_body}")
        return False
    except Exception as e:
        print(f"[auth] Resend send failed: {type(e).__name__}: {e}")
        return False


def _send_email_via_smtp(to: str, subject: str, html: str) -> bool:
    """通过 DirectMail / 任意 SMTP 发邮件。"""
    if not (DM_SMTP_USER and DM_SMTP_PASS and DM_SMTP_HOST):
        return False
    try:
        import smtplib
        from email.mime.text import MIMEText

        msg = MIMEText(html, "html", "utf-8")
        msg["Subject"] = subject
        msg["From"] = DM_SMTP_USER
        msg["To"] = to

        server = smtplib.SMTP_SSL(DM_SMTP_HOST, DM_SMTP_PORT, timeout=10)
        server.login(DM_SMTP_USER, DM_SMTP_PASS)
        server.sendmail(DM_SMTP_USER, [to], msg.as_string())
        server.quit()
        return True
    except Exception as e:
        print(f"[auth] SMTP send failed: {e}")
        return False


def _send_email(to: str, subject: str, html: str) -> bool:
    """优先 SMTP（DirectMail），降级到 Resend API。两者都没配则跳过。"""
    if DM_SMTP_USER and DM_SMTP_PASS:
        if _send_email_via_smtp(to, subject, html):
            return True
    if RESEND_API_KEY:
        if _send_email_via_resend(to, subject, html):
            return True
    print(f"[auth] 无可用邮件通道（SMTP / Resend 均未配置或都失败），to={to}")
    return False


def _hash_password(password: str) -> str:
    return bcrypt.hash(password)


def _verify_password(password: str, stored: str) -> bool:
    try:
        return bcrypt.verify(password, stored)
    except ValueError:
        return _verify_password_legacy(password, stored)


def _verify_password_legacy(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
        return hmac.compare_digest(dk.hex(), expected)
    except Exception:
        return False


def _sign_token(payload: dict) -> str:
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


def _verify_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def _make_tokens(user_id: int) -> tuple[str, str]:
    now = time.time()
    access = _sign_token({"sub": str(user_id), "exp": now + TOKEN_TTL, "type": "access"})
    refresh = _sign_token({"sub": str(user_id), "exp": now + REFRESH_TTL, "type": "refresh"})
    return access, refresh


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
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


# ── Pydantic models ──

class LoginBody(BaseModel):
    username: str  # username or email
    password: str


class RegisterBody(BaseModel):
    username: str
    email: EmailStr
    password: str


class VerifyEmailBody(BaseModel):
    email: EmailStr
    code: str


class ForgotPasswordBody(BaseModel):
    email: EmailStr


class ResetPasswordBody(BaseModel):
    email: EmailStr
    code: str
    new_password: str


class ResendCodeBody(BaseModel):
    email: EmailStr


class RefreshBody(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: int
    username: str
    email: str | None = None
    email_verified: bool = False
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthOut(BaseModel):
    access_token: str
    refresh_token: str
    user: UserOut


class MessageOut(BaseModel):
    message: str


# ── Endpoints ──

@router.post("/register", response_model=MessageOut)
@limiter.limit("3/hour")
async def register(request: Request, body: RegisterBody, db: AsyncSession = Depends(get_db)):
    if len(body.username) < 3:
        raise HTTPException(400, "用户名至少3个字符")
    if len(body.password) < 8:
        raise HTTPException(400, "密码至少8个字符")

    strength = zxcvbn(body.password)
    if int(strength.score) < 3:
        fb = strength.feedback
        warning = str(fb.warning) if fb.warning else ""
        suggestions = [str(s) for s in (fb.suggestions or [])]
        hint = warning + ("; " + "; ".join(suggestions) if suggestions else "")
        raise HTTPException(400, f"密码强度不足: {hint.strip() or '请使用更强的密码'}")

    existing = (await db.execute(
        select(User).where(or_(User.username == body.username, User.email == body.email))
    )).scalars().first()
    if existing:
        if existing.username == body.username:
            raise HTTPException(409, "用户名已存在")
        raise HTTPException(409, "邮箱已被注册")

    code = _generate_code()
    code_expires = datetime.utcnow() + timedelta(minutes=CODE_TTL_MINUTES)

    count_result = await db.execute(select(User))
    is_first = count_result.scalars().first() is None
    role = "admin" if is_first else "user"

    user = User(
        username=body.username,
        email=body.email,
        password_hash=_hash_password(body.password),
        verification_code=code,
        verification_code_expires=code_expires,
        verification_failed=0,
        role=role,
    )
    db.add(user)
    await db.commit()

    email_html = (
        '<div style="font-family:sans-serif;max-width:400px;margin:0 auto;padding:24px;'
        'border:1px solid #e5e7eb;border-radius:12px">'
        '<h2 style="color:#4158d0">' + "巨浪商品分发" + '</h2>'
        '<p>' + "您的验证码是：" + '</p>'
        '<div style="font-size:32px;font-weight:bold;letter-spacing:8px;text-align:center;'
        'padding:16px;background:#f3f4f6;border-radius:8px;margin:16px 0">' + code + '</div>'
        '<p style="color:#6b7280;font-size:14px">' + "10分钟内有效。如非本人操作请忽略。" + '</p>'
        '</div>'
    )
    email_sent = _send_email(body.email, "验证码 - 巨浪商品分发", email_html)

    if not email_sent:
        raise HTTPException(500, "邮件发送失败，请稍后重试")

    return MessageOut(message="验证码已发送到您的邮箱，请查收")


MAX_CODE_ATTEMPTS = 5


@router.post("/verify-email", response_model=AuthOut)
@limiter.limit("10/hour")
async def verify_email(request: Request, body: VerifyEmailBody, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalars().first()
    if not user:
        raise HTTPException(404, "该邮箱未注册")
    if user.email_verified:
        raise HTTPException(400, "邮箱已验证，请直接登录")

    if (user.verification_failed or 0) >= MAX_CODE_ATTEMPTS:
        # 已超失败次数；强制作废现有 code
        user.verification_code = None
        user.verification_code_expires = None
        await db.commit()
        raise HTTPException(429, "验证码尝试过多，请点击「重新发送」")

    if not user.verification_code or not user.verification_code_expires \
            or datetime.utcnow() > user.verification_code_expires:
        raise HTTPException(400, "验证码已过期，请重新发送")

    if not hmac.compare_digest(user.verification_code, body.code):
        user.verification_failed = (user.verification_failed or 0) + 1
        await db.commit()
        raise HTTPException(400, "验证码错误")

    user.email_verified = True
    user.verification_code = None
    user.verification_code_expires = None
    user.verification_failed = 0
    await db.commit()
    await db.refresh(user)

    access_token, refresh_token = _make_tokens(user.id)
    return AuthOut(access_token=access_token, refresh_token=refresh_token, user=UserOut.model_validate(user))


@router.post("/resend-code", response_model=MessageOut)
@limiter.limit("1/minute")
async def resend_code(request: Request, body: ResendCodeBody, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalars().first()
    if not user:
        raise HTTPException(404, "该邮箱未注册")
    if user.email_verified:
        raise HTTPException(400, "邮箱已验证，请直接登录")

    code = _generate_code()
    user.verification_code = code
    user.verification_code_expires = datetime.utcnow() + timedelta(minutes=CODE_TTL_MINUTES)
    user.verification_failed = 0
    await db.commit()

    html = (
        '<div style="font-family:sans-serif;max-width:400px;margin:0 auto;padding:24px;'
        'border:1px solid #e5e7eb;border-radius:12px">'
        '<h2 style="color:#4158d0">' + "巨浪商品分发" + '</h2>'
        '<p>' + "您的新验证码是：" + '</p>'
        '<div style="font-size:32px;font-weight:bold;letter-spacing:8px;text-align:center;'
        'padding:16px;background:#f3f4f6;border-radius:8px;margin:16px 0">' + code + '</div>'
        '<p style="color:#6b7280;font-size:14px">' + "10分钟内有效。" + '</p>'
        '</div>'
    )
    if not _send_email(body.email, "验证码 - 巨浪商品分发（重发）", html):
        raise HTTPException(500, "邮件发送失败，请稍后重试")

    return MessageOut(message="新验证码已发送")


@router.post("/login", response_model=AuthOut)
@limiter.limit("10/minute")
async def login(request: Request, body: LoginBody, db: AsyncSession = Depends(get_db)):
    # Allow login with username or email
    result = await db.execute(
        select(User).where(or_(User.username == body.username, User.email == body.username))
    )
    user = result.scalars().first()

    if not user:
        raise HTTPException(401, "用户名或密码错误")

    # Check lockout
    if user.locked_until and datetime.utcnow() < user.locked_until:
        remaining = int((user.locked_until - datetime.utcnow()).total_seconds() // 60) + 1
        raise HTTPException(429, f"账号已锁定，请{remaining}分钟后重试")

    # Auto-reset if attempt window expired
    if user.last_failed_attempt:
        elapsed = (datetime.utcnow() - user.last_failed_attempt).total_seconds()
        if elapsed > FAILED_ATTEMPT_WINDOW:
            user.failed_login_attempts = 0

    if not _verify_password(body.password, user.password_hash):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        user.last_failed_attempt = datetime.utcnow()
        for threshold, minutes in LOCK_THRESHOLDS:
            if user.failed_login_attempts >= threshold:
                user.locked_until = datetime.utcnow() + timedelta(minutes=minutes)
        await db.commit()
        raise HTTPException(401, "用户名或密码错误")

    if not user.is_active:
        raise HTTPException(403, "账号已被禁用")

    if user.email and not user.email_verified:
        raise HTTPException(403, "请先验证邮箱后再登录")

    # Re-hash legacy password
    if not user.password_hash.startswith("$2b$"):
        user.password_hash = _hash_password(body.password)

    # Reset lockout counters on success
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_failed_attempt = None
    await db.commit()

    access_token, refresh_token = _make_tokens(user.id)
    return AuthOut(access_token=access_token, refresh_token=refresh_token, user=UserOut.model_validate(user))


@router.post("/forgot-password", response_model=MessageOut)
@limiter.limit("3/hour")
async def forgot_password(request: Request, body: ForgotPasswordBody, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalars().first()
    if not user:
        return MessageOut(message="如果该邮箱已注册，验证码已发送")

    code = _generate_code()
    user.verification_code = code
    user.verification_code_expires = datetime.utcnow() + timedelta(minutes=CODE_TTL_MINUTES)
    user.verification_failed = 0
    await db.commit()

    html = (
        '<div style="font-family:sans-serif;max-width:400px;margin:0 auto;padding:24px;'
        'border:1px solid #e5e7eb;border-radius:12px">'
        '<h2 style="color:#4158d0">' + "巨浪商品分发" + '</h2>'
        '<p>' + "您的密码重置验证码是：" + '</p>'
        '<div style="font-size:32px;font-weight:bold;letter-spacing:8px;text-align:center;'
        'padding:16px;background:#f3f4f6;border-radius:8px;margin:16px 0">' + code + '</div>'
        '<p style="color:#6b7280;font-size:14px">' + "10分钟内有效。如非本人操作请忽略。" + '</p>'
        '</div>'
    )
    if not _send_email(body.email, "密码重置 - 巨浪商品分发", html):
        raise HTTPException(500, "邮件发送失败，请稍后重试")

    return MessageOut(message="如果该邮箱已注册，验证码已发送")


@router.post("/reset-password", response_model=MessageOut)
@limiter.limit("5/hour")
async def reset_password(request: Request, body: ResetPasswordBody, db: AsyncSession = Depends(get_db)):
    if len(body.new_password) < 8:
        raise HTTPException(400, "密码至少8个字符")

    strength = zxcvbn(body.new_password)
    if int(strength.score) < 3:
        raise HTTPException(400, "密码强度不足，请使用更强的密码")

    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalars().first()
    if not user:
        raise HTTPException(404, "该邮箱未注册")

    if (user.verification_failed or 0) >= MAX_CODE_ATTEMPTS:
        user.verification_code = None
        user.verification_code_expires = None
        await db.commit()
        raise HTTPException(429, "验证码尝试过多，请重新申请")

    if not user.verification_code or not user.verification_code_expires \
            or datetime.utcnow() > user.verification_code_expires:
        raise HTTPException(400, "验证码已过期，请重新申请")

    if not hmac.compare_digest(user.verification_code, body.code):
        user.verification_failed = (user.verification_failed or 0) + 1
        await db.commit()
        raise HTTPException(400, "验证码错误")

    user.password_hash = _hash_password(body.new_password)
    user.verification_code = None
    user.verification_code_expires = None
    user.verification_failed = 0
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_failed_attempt = None
    await db.commit()

    return MessageOut(message="密码已重置，请用新密码登录")


@router.post("/refresh")
async def refresh(body: RefreshBody, db: AsyncSession = Depends(get_db)):
    payload = _verify_token(body.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(401, "refresh token 无效或已过期")
    user = await db.get(User, payload["sub"])
    if not user or not user.is_active:
        raise HTTPException(401, "用户不存在或已禁用")
    now = time.time()
    access_token = _sign_token({"sub": payload["sub"], "exp": now + TOKEN_TTL, "type": "access"})
    return {"access_token": access_token}


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)
