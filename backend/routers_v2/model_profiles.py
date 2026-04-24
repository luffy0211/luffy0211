"""账号级模特库 API。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from services_v2.auth_service import get_current_user
from services_v2.db import ModelProfile, UserAccount, get_session

router = APIRouter(prefix="/api/model-profiles", tags=["model-profiles"])


class ModelProfileReq(BaseModel):
    name: str
    reference_image_ids: list[str] = []
    persona_prompt: Optional[str] = None
    gender: Optional[str] = None
    age_group: Optional[str] = None
    style_tags: list[str] = []
    is_default: bool = False


class ModelProfileUpdateReq(BaseModel):
    name: Optional[str] = None
    reference_image_ids: Optional[list[str]] = None
    persona_prompt: Optional[str] = None
    gender: Optional[str] = None
    age_group: Optional[str] = None
    style_tags: Optional[list[str]] = None
    is_default: Optional[bool] = None
    status: Optional[str] = None


def model_profile_to_dict(profile: ModelProfile) -> dict:
    return {
        "id": profile.id,
        "owner_user_id": profile.owner_user_id,
        "name": profile.name,
        "reference_image_ids": json.loads(profile.reference_image_ids or "[]"),
        "persona_prompt": profile.persona_prompt,
        "gender": profile.gender,
        "age_group": profile.age_group,
        "style_tags": json.loads(profile.style_tags or "[]"),
        "is_default": profile.is_default,
        "status": profile.status,
        "created_at": profile.created_at.isoformat(),
        "updated_at": profile.updated_at.isoformat(),
    }


def model_profile_snapshot(profile: ModelProfile) -> dict:
    data = model_profile_to_dict(profile)
    data.pop("owner_user_id", None)
    data.pop("status", None)
    return data


def _clear_default_profiles(owner_user_id: int, exclude_id: Optional[int] = None) -> None:
    with get_session() as s:
        profiles = s.exec(select(ModelProfile).where(ModelProfile.owner_user_id == owner_user_id)).all()
        for profile in profiles:
            if exclude_id is not None and profile.id == exclude_id:
                continue
            if profile.is_default:
                profile.is_default = False
                profile.updated_at = datetime.utcnow()
                s.add(profile)
        s.commit()


@router.get("")
async def list_model_profiles(user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        profiles = s.exec(
            select(ModelProfile)
            .where(ModelProfile.owner_user_id == user.id, ModelProfile.status == "active")
            .order_by(ModelProfile.is_default.desc(), ModelProfile.id.desc())
        ).all()
        return {"profiles": [model_profile_to_dict(p) for p in profiles]}


@router.post("")
async def create_model_profile(req: ModelProfileReq, user: UserAccount = Depends(get_current_user)):
    if not req.name.strip():
        raise HTTPException(400, "模特名称不能为空")
    if not req.reference_image_ids:
        raise HTTPException(400, "请至少上传一张模特参考图")
    with get_session() as s:
        existing_default = s.exec(
            select(ModelProfile).where(
                ModelProfile.owner_user_id == user.id,
                ModelProfile.status == "active",
                ModelProfile.is_default == True,
            )
        ).first()
        make_default = req.is_default or existing_default is None
        if make_default:
            profiles = s.exec(select(ModelProfile).where(ModelProfile.owner_user_id == user.id)).all()
            for profile in profiles:
                profile.is_default = False
                profile.updated_at = datetime.utcnow()
                s.add(profile)
        profile = ModelProfile(
            owner_user_id=user.id,
            name=req.name.strip(),
            reference_image_ids=json.dumps(req.reference_image_ids, ensure_ascii=False),
            persona_prompt=req.persona_prompt,
            gender=req.gender,
            age_group=req.age_group,
            style_tags=json.dumps(req.style_tags, ensure_ascii=False),
            is_default=make_default,
        )
        s.add(profile)
        s.commit()
        s.refresh(profile)
        return model_profile_to_dict(profile)


@router.patch("/{profile_id}")
async def update_model_profile(profile_id: int, req: ModelProfileUpdateReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        profile = s.get(ModelProfile, profile_id)
        if not profile or profile.owner_user_id != user.id:
            raise HTTPException(404, "模特不存在")
        if req.name is not None:
            if not req.name.strip():
                raise HTTPException(400, "模特名称不能为空")
            profile.name = req.name.strip()
        if req.reference_image_ids is not None:
            if not req.reference_image_ids:
                raise HTTPException(400, "请至少保留一张模特参考图")
            profile.reference_image_ids = json.dumps(req.reference_image_ids, ensure_ascii=False)
        if req.persona_prompt is not None:
            profile.persona_prompt = req.persona_prompt
        if req.gender is not None:
            profile.gender = req.gender
        if req.age_group is not None:
            profile.age_group = req.age_group
        if req.style_tags is not None:
            profile.style_tags = json.dumps(req.style_tags, ensure_ascii=False)
        if req.status is not None:
            profile.status = req.status
        if req.is_default is not None:
            profile.is_default = req.is_default
            if req.is_default:
                others = s.exec(select(ModelProfile).where(ModelProfile.owner_user_id == user.id, ModelProfile.id != profile_id)).all()
                for other in others:
                    other.is_default = False
                    other.updated_at = datetime.utcnow()
                    s.add(other)
        profile.updated_at = datetime.utcnow()
        s.add(profile)
        s.commit()
        s.refresh(profile)
        return model_profile_to_dict(profile)


@router.delete("/{profile_id}")
async def delete_model_profile(profile_id: int, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        profile = s.get(ModelProfile, profile_id)
        if not profile or profile.owner_user_id != user.id:
            raise HTTPException(404, "��特不存在")
        profile.status = "inactive"
        profile.is_default = False
        profile.updated_at = datetime.utcnow()
        s.add(profile)
        s.commit()
    return {"ok": True}
