import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import User
from jvlang.routers.auth import get_current_user
from jvlang.services.app_config_service import ALLOWED_PLATFORM_CAPABILITIES, build_app_config, load_tenant_config
from jvlang.services.tenant_service import get_or_create_default_tenant

router = APIRouter()


class UpdateAppConfigBody(BaseModel):
    features: dict[str, bool] | None = None
    limits: dict[str, int | str | bool] | None = None
    platforms: list[dict[str, Any]] | None = None
    nav_groups: list[dict[str, Any]] | None = None
    brand: dict[str, Any] | None = None
    agent_channel: str | None = Field(default=None, max_length=50)


BRAND_FIELD_LIMITS = {
    "name": 80,
    "logo_text": 8,
}


def _reject_invalid_config(message: str) -> None:
    raise HTTPException(422, message)


def _validate_limits(limits: dict[str, int | str | bool] | None) -> None:
    if limits is None:
        return
    for key, value in limits.items():
        if not isinstance(key, str) or not key.strip():
            _reject_invalid_config("Limit keys must be non-empty strings")
        if isinstance(value, bool) or not isinstance(value, int):
            _reject_invalid_config(f"Limit {key} must be a positive integer")
        if value < 1 or value > 100000:
            _reject_invalid_config(f"Limit {key} must be between 1 and 100000")


def _validate_platforms(platforms: list[dict[str, Any]] | None) -> None:
    if platforms is None:
        return
    seen_codes: set[str] = set()
    for index, item in enumerate(platforms):
        if not isinstance(item, dict):
            _reject_invalid_config(f"Platform #{index + 1} must be an object")
        code = item.get("code")
        if not isinstance(code, str) or not code.strip():
            _reject_invalid_config(f"Platform #{index + 1} requires a non-empty code")
        code = code.strip()
        if code in seen_codes:
            _reject_invalid_config(f"Duplicate platform code: {code}")
        seen_codes.add(code)
        for field in ("label", "category"):
            if field in item and not isinstance(item[field], str):
                _reject_invalid_config(f"Platform {code}.{field} must be a string")
        for flag in ("enabled", "visible"):
            if flag in item and not isinstance(item[flag], bool):
                _reject_invalid_config(f"Platform {code}.{flag} must be boolean")
        capabilities = item.get("capabilities", [])
        if not isinstance(capabilities, list) or any(
            not isinstance(capability, str) or not capability.strip()
            for capability in capabilities
        ):
            _reject_invalid_config(f"Platform {code}.capabilities must be a string list")
        for capability in capabilities:
            value = capability.strip()
            if value not in ALLOWED_PLATFORM_CAPABILITIES:
                _reject_invalid_config(f"Unsupported platform capability for {code}: {value}")


def _validate_nav_groups(nav_groups: list[dict[str, Any]] | None) -> None:
    if nav_groups is None:
        return
    for index, group in enumerate(nav_groups):
        if not isinstance(group, dict):
            _reject_invalid_config(f"Nav group #{index + 1} must be an object")
        for field in ("key", "label", "default_path"):
            value = group.get(field)
            if not isinstance(value, str):
                _reject_invalid_config(f"Nav group #{index + 1}.{field} must be a string")
        if "paths" in group and not isinstance(group["paths"], list):
            _reject_invalid_config(f"Nav group {group.get('key')}.paths must be a list")
        items = group.get("items", [])
        if not isinstance(items, list):
            _reject_invalid_config(f"Nav group {group.get('key')}.items must be a list")
        for item_index, item in enumerate(items):
            if not isinstance(item, dict):
                _reject_invalid_config(
                    f"Nav group {group.get('key')} item #{item_index + 1} must be an object"
                )
            for field in ("href", "label", "icon"):
                if field in item and not isinstance(item[field], str):
                    _reject_invalid_config(
                        f"Nav group {group.get('key')} item #{item_index + 1}.{field} must be a string"
                    )


def _validate_brand(brand: dict[str, Any] | None) -> None:
    if brand is None:
        return
    for key, value in brand.items():
        max_len = BRAND_FIELD_LIMITS.get(key)
        if max_len is None:
            _reject_invalid_config(f"Unsupported brand field: {key}")
        if not isinstance(value, str):
            _reject_invalid_config(f"Brand {key} must be a string")
        if len(value.strip()) > max_len:
            _reject_invalid_config(f"Brand {key} must be at most {max_len} characters")
        if any(ch in value for ch in ("\x00", "\r", "\n")):
            _reject_invalid_config(f"Brand {key} cannot contain control characters")


def _validate_agent_channel(agent_channel: str | None) -> str | None:
    if agent_channel is None:
        return None
    value = agent_channel.strip()
    if not value:
        _reject_invalid_config("Agent channel cannot be empty")
    if any(not (ch.isalnum() or ch in {"-", "_", "."}) for ch in value):
        _reject_invalid_config("Agent channel may only contain letters, numbers, dots, hyphens and underscores")
    return value


@router.get("")
async def get_app_config(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tenant, member = await get_or_create_default_tenant(db, user)
    return build_app_config(user, tenant, member.role)


@router.put("")
async def update_app_config(
    body: UpdateAppConfigBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tenant, member = await get_or_create_default_tenant(db, user)
    if user.role != "admin" and member.role != "owner":
        raise HTTPException(403, "Tenant owner permission required")
    _validate_limits(body.limits)
    _validate_platforms(body.platforms)
    _validate_nav_groups(body.nav_groups)
    _validate_brand(body.brand)
    agent_channel = _validate_agent_channel(body.agent_channel)

    config = load_tenant_config(tenant)
    if body.features is not None:
        config["features"].update(body.features)
    if body.limits is not None:
        config["limits"].update(body.limits)
    if body.platforms is not None:
        config["platforms"] = body.platforms
    if body.nav_groups is not None:
        config["nav_groups"] = body.nav_groups
    if body.brand is not None:
        config["brand"].update(body.brand)
    if agent_channel is not None:
        tenant.agent_channel = agent_channel

    tenant.app_config_json = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    tenant.config_version = (tenant.config_version or 1) + 1
    await db.commit()
    await db.refresh(tenant)
    return build_app_config(user, tenant, member.role)
