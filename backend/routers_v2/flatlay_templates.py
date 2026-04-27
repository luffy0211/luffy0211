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


class FlatlayTemplateReq(BaseModel):
    name: str
    reference_image_ids: list[str] = []
    description: Optional[str] = None
    is_default: bool = False


class FlatlayTemplateUpdateReq(BaseModel):
    name: Optional[str] = None
    reference_image_ids: Optional[list[str]] = None
    description: Optional[str] = None
    is_default: Optional[bool] = None
    status: Optional[str] = None


def flatlay_template_to_dict(t: FlatlayTemplate) -> dict:
    return {
        "id": t.id,
        "owner_user_id": t.owner_user_id,
        "name": t.name,
        "reference_image_ids": json.loads(t.reference_image_ids or "[]"),
        "description": t.description,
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


@router.get("")
async def list_flatlay_templates(user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        templates = s.exec(
            select(FlatlayTemplate)
            .where(FlatlayTemplate.owner_user_id == user.id, FlatlayTemplate.status == "active")
            .order_by(FlatlayTemplate.is_default.desc(), FlatlayTemplate.id.desc())
        ).all()
        return {"templates": [flatlay_template_to_dict(t) for t in templates]}


@router.post("")
async def create_flatlay_template(req: FlatlayTemplateReq, user: UserAccount = Depends(get_current_user)):
    if not req.name.strip():
        raise HTTPException(400, "模板名称不能为空")
    if not req.reference_image_ids:
        raise HTTPException(400, "请至少上传一张风格参考图")
    with get_session() as s:
        existing_default = s.exec(
            select(FlatlayTemplate).where(
                FlatlayTemplate.owner_user_id == user.id,
                FlatlayTemplate.status == "active",
                FlatlayTemplate.is_default == True,
            )
        ).first()
        make_default = req.is_default or existing_default is None
        if make_default:
            all_tmpl = s.exec(select(FlatlayTemplate).where(FlatlayTemplate.owner_user_id == user.id)).all()
            for tmpl in all_tmpl:
                tmpl.is_default = False
                tmpl.updated_at = datetime.utcnow()
                s.add(tmpl)
        tmpl = FlatlayTemplate(
            owner_user_id=user.id,
            name=req.name.strip(),
            reference_image_ids=json.dumps(req.reference_image_ids, ensure_ascii=False),
            description=req.description,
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
        if req.status is not None:
            tmpl.status = req.status
        if req.is_default is not None:
            tmpl.is_default = req.is_default
            if req.is_default:
                others = s.exec(select(FlatlayTemplate).where(
                    FlatlayTemplate.owner_user_id == user.id,
                    FlatlayTemplate.id != template_id,
                )).all()
                for other in others:
                    other.is_default = False
                    other.updated_at = datetime.utcnow()
                    s.add(other)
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
