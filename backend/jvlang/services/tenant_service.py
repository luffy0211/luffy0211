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

    row = await _select_active_membership(db, user)
    if row:
        return row[0], row[1]

    tenant = Tenant(
        name=f"{user.username} workspace",
        slug=f"user-{user.id}",
        status="active",
        plan="default",
        agent_channel="stable",
        app_config_json=make_default_tenant_config_json(),
    )
    try:
        db.add(tenant)
        await db.flush()

        member = TenantMember(
            tenant_id=tenant.id,
            user_id=user.id,
            role="owner",
            status="active",
            is_default=True,
        )
        db.add(member)
        await db.commit()
        await db.refresh(tenant)
        await db.refresh(member)
        return tenant, member
    except IntegrityError:
        await db.rollback()
        row = await _select_active_membership(db, user)
        if row:
            return row[0], row[1]
        raise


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
