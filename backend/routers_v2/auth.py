"""账号认证 API。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from services_v2.auth_service import create_session, current_token, delete_session, get_current_user, register_with_invite, verify_password
from services_v2.db import UserAccount, get_session

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginReq(BaseModel):
    username: str
    password: str


def _user_to_dict(user: UserAccount) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "created_at": user.created_at.isoformat(),
    }


class RegisterReq(BaseModel):
    username: str
    password: str
    display_name: str = ""
    invite_code: str


@router.post("/register")
async def register(req: RegisterReq):
    try:
        user = register_with_invite(req.username, req.password, req.display_name, req.invite_code)
    except ValueError as e:
        raise HTTPException(400, str(e))
    token = create_session(user.id)
    return {"ok": True, "token": token, "user": _user_to_dict(user)}


@router.post("/login")
async def login(req: LoginReq):
    with get_session() as s:
        user = s.exec(select(UserAccount).where(UserAccount.username == req.username)).first()
        if not user or not user.is_active or not verify_password(req.password, user.password_hash):
            raise HTTPException(401, "账号或密码错误")
        token = create_session(user.id)
        return {"token": token, "user": _user_to_dict(user)}


@router.post("/logout")
async def logout(token: str = Depends(current_token)):
    delete_session(token)
    return {"ok": True}


@router.get("/me")
async def me(user: UserAccount = Depends(get_current_user)):
    return {"user": _user_to_dict(user)}
