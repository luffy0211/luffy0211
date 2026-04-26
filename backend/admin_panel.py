"""starlette-admin 后台面板（挂载在 /admin）。"""
from __future__ import annotations

import os
import secrets as _secrets
from typing import Any, Dict

from sqlmodel import select
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette_admin.auth import AdminUser, AuthProvider, LoginFailed
from starlette_admin.contrib.sqlmodel import Admin, ModelView

from services_v2.auth_service import verify_password
from services_v2.db import InviteCode, UserAccount, engine, get_session

_SECRET_KEY = os.environ.get("ADMIN_SECRET_KEY") or _secrets.token_hex(32)


class _AdminAuthProvider(AuthProvider):
    async def login(self, username: str, password: str, remember_me: bool,
                    request: Request, response: Response) -> Response:
        with get_session() as s:
            user = s.exec(select(UserAccount).where(UserAccount.username == username)).first()
        if not user or user.role != "owner" or not user.is_active or not verify_password(password, user.password_hash):
            raise LoginFailed("账号或密码错误，或无管理员权限")
        request.session.update({"admin_username": username})
        return response

    async def is_authenticated(self, request: Request) -> bool:
        return "admin_username" in request.session

    async def get_admin_user(self, request: Request) -> AdminUser:
        return AdminUser(username=request.session.get("admin_username", ""))

    async def logout(self, request: Request, response: Response) -> Response:
        request.session.clear()
        return response


class _UserAccountAdmin(ModelView):
    exclude_fields_from_list = ["password_hash", "updated_at"]
    exclude_fields_from_create = ["password_hash", "updated_at", "created_at"]
    exclude_fields_from_edit = ["password_hash", "updated_at", "created_at"]
    searchable_fields = ["username", "display_name"]
    sortable_fields = ["id", "created_at", "is_active"]

    def can_create(self, request: Request) -> bool:
        return False

    def can_delete(self, request: Request) -> bool:
        return False


class _InviteCodeAdmin(ModelView):
    exclude_fields_from_list = []
    exclude_fields_from_create = ["used_by_id", "used_at", "created_at", "created_by_id"]
    sortable_fields = ["id", "created_at"]

    def can_edit(self, request: Request) -> bool:
        return False

    async def before_create(self, request: Request, data: Dict[str, Any], obj: Any) -> None:
        import secrets
        if not data.get("code"):
            data["code"] = secrets.token_urlsafe(6)
        with get_session() as s:
            admin_user = s.exec(select(UserAccount).where(
                UserAccount.username == request.session.get("admin_username", "")
            )).first()
            data["created_by_id"] = admin_user.id if admin_user else 1


def create_admin_panel(app) -> None:
    admin = Admin(
        engine,
        title="Ecom 管理后台",
        auth_provider=_AdminAuthProvider(),
        middlewares=[Middleware(SessionMiddleware, secret_key=_SECRET_KEY)],
    )
    admin.add_view(_UserAccountAdmin(UserAccount, icon="fa fa-users", name="用户", label="用户管理"))
    admin.add_view(_InviteCodeAdmin(InviteCode, icon="fa fa-key", name="邀请码", label="邀请码管理"))
    admin.mount_to(app)
    print("[startup] admin panel mounted at /admin")
