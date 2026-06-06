from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.models import Tenant, TenantMember, User
from jvlang.services.app_config_service import make_default_tenant_config_json


async def get_or_create_default_tenant(
    db: AsyncSession,
    user: User,
) -> tuple[Tenant, TenantMember]:
    """Resolve the user's default tenant, creating one for legacy accounts."""
    try:
        tenant, member, changed = await ensure_default_tenant_for_user(db, user)
        if changed:
            await db.commit()
        else:
            await db.flush()
        await db.refresh(tenant)
        await db.refresh(member)
        return tenant, member
    except IntegrityError:
        await db.rollback()
        tenant, member, changed = await ensure_default_tenant_for_user(db, user)
        if changed:
            await db.commit()
        await db.refresh(tenant)
        await db.refresh(member)
        return tenant, member


async def ensure_default_tenant_for_user(
    db: AsyncSession,
    user: User,
    *,
    repair_active_default_owner: bool = False,
) -> tuple[Tenant, TenantMember, bool]:
    row = await _select_active_membership(db, user)
    if row:
        tenant, member = row[0], row[1]
        changed = False
        if tenant.slug == f"user-{user.id}" and repair_active_default_owner:
            if member.role != "owner":
                member.role = "owner"
                changed = True
            if not member.is_default:
                member.is_default = True
                changed = True
        if tenant.slug == f"user-{user.id}":
            if not (tenant.app_config_json or "").strip():
                tenant.app_config_json = make_default_tenant_config_json()
                changed = True
        return tenant, member, changed

    changed = False
    slug = f"user-{user.id}"
    tenant = (
        await db.execute(select(Tenant).where(Tenant.slug == slug).limit(1))
    ).scalar_one_or_none()
    if tenant:
        if tenant.status != "active":
            tenant.status = "active"
            changed = True
        if not tenant.name:
            tenant.name = f"{user.username} workspace"
            changed = True
        if not tenant.plan:
            tenant.plan = "default"
            changed = True
        if not tenant.agent_channel:
            tenant.agent_channel = "stable"
            changed = True
        if not (tenant.app_config_json or "").strip():
            tenant.app_config_json = make_default_tenant_config_json()
            changed = True
    else:
        tenant = Tenant(
            name=f"{user.username} workspace",
            slug=slug,
            status="active",
            plan="default",
            agent_channel="stable",
            app_config_json=make_default_tenant_config_json(),
        )
        db.add(tenant)
        await db.flush()
        changed = True

    member = (
        await db.execute(
            select(TenantMember)
            .where(TenantMember.tenant_id == tenant.id, TenantMember.user_id == user.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if member:
        if member.status != "active":
            member.status = "active"
            changed = True
        if not member.is_default:
            member.is_default = True
            changed = True
        if member.role != "owner":
            member.role = "owner"
            changed = True
    else:
        member = TenantMember(
            tenant_id=tenant.id,
            user_id=user.id,
            role="owner",
            status="active",
            is_default=True,
        )
        db.add(member)
        changed = True

    return tenant, member, changed


async def _select_active_membership(
    db: AsyncSession,
    user: User,
) -> tuple[Tenant, TenantMember] | None:
    result = await db.execute(
        select(Tenant, TenantMember)
        .join(TenantMember, TenantMember.tenant_id == Tenant.id)
        .where(
            TenantMember.user_id == user.id,
            TenantMember.status == "active",
            Tenant.status == "active",
        )
        .order_by(TenantMember.is_default.desc(), TenantMember.id)
        .limit(1)
    )
    row = result.first()
    if not row:
        return None
    return row[0], row[1]
