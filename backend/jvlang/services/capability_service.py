from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.models import User
from jvlang.services.app_config_service import enabled_platform_map, load_tenant_config
from jvlang.services.tenant_service import get_or_create_default_tenant


async def get_effective_config(db: AsyncSession, user: User) -> dict[str, Any]:
    tenant, _member = await get_or_create_default_tenant(db, user)
    return load_tenant_config(tenant)


async def require_feature(db: AsyncSession, user: User, feature: str) -> None:
    config = await get_effective_config(db, user)
    if not config.get("features", {}).get(feature, False):
        raise HTTPException(403, f"当前客户未开通功能：{feature}")


async def require_platform(
    db: AsyncSession,
    user: User,
    platform_code: str,
    capability: str | None = None,
) -> None:
    code = (platform_code or "").strip()
    if not code:
        raise HTTPException(400, "平台不能为空")

    config = await get_effective_config(db, user)
    platform = enabled_platform_map(config).get(code)
    if not platform:
        raise HTTPException(403, f"当前客户未开通平台：{code}")
    if capability and capability not in set(platform.get("capabilities", [])):
        raise HTTPException(403, f"平台 {code} 未开通能力：{capability}")


async def require_platforms(
    db: AsyncSession,
    user: User,
    platform_codes: list[str],
    capability: str | None = None,
) -> None:
    for code in platform_codes:
        await require_platform(db, user, code, capability)


async def get_limit(db: AsyncSession, user: User, key: str, default: int) -> int:
    config = await get_effective_config(db, user)
    value = config.get("limits", {}).get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
