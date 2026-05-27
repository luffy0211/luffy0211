"""认证相关 Pydantic 模型"""
from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field, EmailStr


class LoginBody(BaseModel):
    username: str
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


class ResendCodeBody(BaseModel):
    email: EmailStr


class ResetPasswordBody(BaseModel):
    email: EmailStr
    code: str
    new_password: str


class RefreshBody(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: int
    username: str
    email: str | None = None
    email_verified: bool = False
    role: str = "user"
    is_active: bool = True
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthOut(BaseModel):
    access_token: str
    refresh_token: str
    user: UserOut


class MessageOut(BaseModel):
    message: str
