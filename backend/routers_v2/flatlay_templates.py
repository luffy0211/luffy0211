"""账号级平铺模板库 API。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from services_v2.auth_service import get_current_user
from services_v2.db import FlatlayTemplate, UserAccount, get_session

router = APIRouter(prefix="/api/flatlay-templates", tags=["flatlay-templates"])

SHOOT_TYPES = {"flatlay", "hanger"}
SKU_TYPES = {"single", "multi"}


class FlatlayTemplateReq(BaseModel):
    name: str
    reference_image_ids: list[str] = []
    description: Optional[str] = None
    shoot_type: str = "flatlay"
    sku_type: str = "single"
    is_default: bool = False


class FlatlayTemplateUpdateReq(BaseModel):
    name: Optional[str] = None
    reference_image_ids: Optional[list[str]] = None
    description: Optional[str] = None
    shoot_type: Optional[str] = None
    sku_type: Optional[str] = None
    is_default: Optional[bool] = None
    status: Optional[str] = None


def flatlay_template_to_dict(t: FlatlayTemplate) -> dict:
    return {
        "id": t.id,
        "owner_user_id": t.owner_user_id,
        "name": t.name,
        "reference_image_ids": json.loads(t.reference_image_ids or "[]"),
        "description": t.description,
        "shoot_type": getattr(t, "shoot_type", "flatlay") or "flatlay",
        "sku_type": getattr(t, "sku_type", "single") or "single",
        "is_default": t.is_default,
        "status": t.status,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


def flatlay_template_snapshot(t: FlatlayTemplate) -> dict:
    data = flatlay_template_to_dict(t)
    data.pop("owner_user_id", None)
    data.pop("status", None)
    return data


def get_auto_template(owner_user_id: int, shoot_type: str, sku_type: str, s) -> Optional[FlatlayTemplate]:
    """按分类自动选默认模板，无默认则取同分类最新。"""
    return s.exec(
        select(FlatlayTemplate).where(
            FlatlayTemplate.owner_user_id == owner_user_id,
            FlatlayTemplate.status == "active",
            FlatlayTemplate.shoot_type == shoot_type,
            FlatlayTemplate.sku_type == sku_type,
        ).order_by(FlatlayTemplate.is_default.desc(), FlatlayTemplate.id.desc())
    ).first()


def _clear_category_defaults(owner_user_id: int, shoot_type: str, sku_type: str, exclude_id: Optional[int], s) -> None:
    """清除同分类内其他模板的 is_default 标记。"""
    others = s.exec(
        select(FlatlayTemplate).where(
            FlatlayTemplate.owner_user_id == owner_user_id,
            FlatlayTemplate.shoot_type == shoot_type,
            FlatlayTemplate.sku_type == sku_type,
            *([] if exclude_id is None else [FlatlayTemplate.id != exclude_id]),
        )
    ).all()
    for other in others:
        if other.is_default:
            other.is_default = False
            other.updated_at = datetime.utcnow()
            s.add(other)


@router.get("")
async def list_flatlay_templates(user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        templates = s.exec(
            select(FlatlayTemplate)
            .where(FlatlayTemplate.owner_user_id == user.id, FlatlayTemplate.status == "active")
            .order_by(FlatlayTemplate.shoot_type, FlatlayTemplate.sku_type, FlatlayTemplate.is_default.desc(), FlatlayTemplate.id.desc())
        ).all()
        return {"templates": [flatlay_template_to_dict(t) for t in templates]}


@router.post("")
async def create_flatlay_template(req: FlatlayTemplateReq, user: UserAccount = Depends(get_current_user)):
    if not req.name.strip():
        raise HTTPException(400, "模板名称不能为空")
    if not req.reference_image_ids:
        raise HTTPException(400, "请至少上传一张风格参考图")
    if req.shoot_type not in SHOOT_TYPES:
        raise HTTPException(400, f"shoot_type 必须是 {SHOOT_TYPES}")
    if req.sku_type not in SKU_TYPES:
        raise HTTPException(400, f"sku_type 必须是 {SKU_TYPES}")
    with get_session() as s:
        # 分类内是否有默认：无默认时自动设为默认
        existing_default = s.exec(
            select(FlatlayTemplate).where(
                FlatlayTemplate.owner_user_id == user.id,
                FlatlayTemplate.status == "active",
                FlatlayTemplate.shoot_type == req.shoot_type,
                FlatlayTemplate.sku_type == req.sku_type,
                FlatlayTemplate.is_default == True,
            )
        ).first()
        make_default = req.is_default or existing_default is None
        if make_default:
            _clear_category_defaults(user.id, req.shoot_type, req.sku_type, None, s)
        tmpl = FlatlayTemplate(
            owner_user_id=user.id,
            name=req.name.strip(),
            reference_image_ids=json.dumps(req.reference_image_ids, ensure_ascii=False),
            description=req.description,
            shoot_type=req.shoot_type,
            sku_type=req.sku_type,
            is_default=make_default,
        )
        s.add(tmpl)
        s.commit()
        s.refresh(tmpl)
        return flatlay_template_to_dict(tmpl)


@router.patch("/{template_id}")
async def update_flatlay_template(template_id: int, req: FlatlayTemplateUpdateReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        tmpl = s.get(FlatlayTemplate, template_id)
        if not tmpl or tmpl.owner_user_id != user.id:
            raise HTTPException(404, "模板不存在")
        if req.name is not None:
            if not req.name.strip():
                raise HTTPException(400, "模板名称不能为空")
            tmpl.name = req.name.strip()
        if req.reference_image_ids is not None:
            if not req.reference_image_ids:
                raise HTTPException(400, "请至少保留一张风格参考图")
            tmpl.reference_image_ids = json.dumps(req.reference_image_ids, ensure_ascii=False)
        if req.description is not None:
            tmpl.description = req.description
        if req.shoot_type is not None:
            if req.shoot_type not in SHOOT_TYPES:
                raise HTTPException(400, f"shoot_type 必须是 {SHOOT_TYPES}")
            tmpl.shoot_type = req.shoot_type
        if req.sku_type is not None:
            if req.sku_type not in SKU_TYPES:
                raise HTTPException(400, f"sku_type 必须是 {SKU_TYPES}")
            tmpl.sku_type = req.sku_type
        if req.status is not None:
            tmpl.status = req.status
        if req.is_default is not None:
            tmpl.is_default = req.is_default
            if req.is_default:
                _clear_category_defaults(user.id, tmpl.shoot_type, tmpl.sku_type, template_id, s)
        tmpl.updated_at = datetime.utcnow()
        s.add(tmpl)
        s.commit()
        s.refresh(tmpl)
        return flatlay_template_to_dict(tmpl)


@router.delete("/{template_id}")
async def delete_flatlay_template(template_id: int, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        tmpl = s.get(FlatlayTemplate, template_id)
        if not tmpl or tmpl.owner_user_id != user.id:
            raise HTTPException(404, "模板不存在")
        tmpl.status = "inactive"
        tmpl.is_default = False
        tmpl.updated_at = datetime.utcnow()
        s.add(tmpl)
        s.commit()
    return {"ok": True}
