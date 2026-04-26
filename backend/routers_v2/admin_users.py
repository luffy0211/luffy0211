"""管理员专用 API：用户管理 + 邀请码。"""
from __future__ import annotations

import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from services_v2.auth_service import get_current_user, hash_password
from services_v2.db import InviteCode, UserAccount, get_session

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _require_owner(user: UserAccount) -> None:
    if user.role != "owner":
        raise HTTPException(403, "需要管理员权限")


@router.post("/invite-codes")
def create_invite_code(user: UserAccount = Depends(get_current_user)):
    _require_owner(user)
    code = secrets.token_urlsafe(6)
    with get_session() as s:
        ic = InviteCode(code=code, created_by_id=user.id)
        s.add(ic)
        s.commit()
        s.refresh(ic)
    return {"code": code, "id": ic.id, "created_at": ic.created_at.isoformat()}


@router.get("/invite-codes")
def list_invite_codes(user: UserAccount = Depends(get_current_user)):
    _require_owner(user)
    with get_session() as s:
        codes = s.exec(select(InviteCode).order_by(InviteCode.id.desc())).all()
        return [
            {
                "id": ic.id,
                "code": ic.code,
                "used": ic.used_by_id is not None,
                "used_at": ic.used_at.isoformat() if ic.used_at else None,
                "expires_at": ic.expires_at.isoformat() if ic.expires_at else None,
                "created_at": ic.created_at.isoformat(),
            }
            for ic in codes
        ]


@router.get("/users")
def list_users(user: UserAccount = Depends(get_current_user)):
    _require_owner(user)
    with get_session() as s:
        users = s.exec(select(UserAccount).order_by(UserAccount.id)).all()
        return [
            {
                "id": u.id,
                "username": u.username,
                "display_name": u.display_name,
                "role": u.role,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat(),
            }
            for u in users
        ]


class UpdateUserReq(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[str] = None
    display_name: Optional[str] = None
    password: Optional[str] = None


@router.patch("/users/{user_id}")
def update_user(user_id: int, req: UpdateUserReq, user: UserAccount = Depends(get_current_user)):
    _require_owner(user)
    with get_session() as s:
        target = s.get(UserAccount, user_id)
        if not target:
            raise HTTPException(404, "用户不存在")
        if req.is_active is not None:
            target.is_active = req.is_active
        if req.role is not None and req.role in ("user", "owner"):
            target.role = req.role
        if req.display_name is not None:
            target.display_name = req.display_name
        if req.password:
            target.password_hash = hash_password(req.password)
        s.add(target)
        s.commit()
    return {"ok": True}
