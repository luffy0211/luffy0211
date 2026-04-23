"""楼层规划 / 生成 / 重生成 / 编辑 路由。"""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from services_v2 import generate_service
from services_v2.db import Floor, Task, Variant, get_session

router = APIRouter(prefix="/api/generate", tags=["generate"])


class PlanFloorsReq(BaseModel):
    task_id: int
    floors_count: int = 6


class GenerateAllReq(BaseModel):
    task_id: int
    model: Optional[str] = None


class RegenerateReq(BaseModel):
    floor_id: int
    model: Optional[str] = None
    extra_prompt: Optional[str] = None


class EditReq(BaseModel):
    variant_id: int
    instruction: str


@router.post("/plan-floors")
async def plan_floors(req: PlanFloorsReq):
    floors = await generate_service.plan_floors(req.task_id, floors_count=req.floors_count)
    return {"ok": True, "floors": [{"id": f.id, "order": f.order, "name": f.name, "prompt": f.prompt} for f in floors]}


@router.post("/all")
async def generate_all(req: GenerateAllReq):
    return await generate_service.generate_all_floors(req.task_id, model=req.model)


@router.post("/regenerate")
async def regenerate(req: RegenerateReq):
    with get_session() as s:
        f = s.get(Floor, req.floor_id)
        if not f:
            raise HTTPException(404, "楼层不存在")
        task = s.get(Task, f.task_id)
        info = json.loads(task.product_info or "{}") if task else {}
        upload_ids = json.loads(task.upload_ids or "[]") if task else []
        if req.extra_prompt:
            f.prompt = (f.prompt or "") + f" 追加要求:{req.extra_prompt}"
            s.add(f); s.commit(); s.refresh(f)
        floor_copy = Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns})

    import os as _os
    UPLOAD_DIR = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), "uploads")
    ref_images = [
        _os.path.join(UPLOAD_DIR, uid)
        for uid in upload_ids
        if _os.path.isfile(_os.path.join(UPLOAD_DIR, uid))
    ]
    v = await generate_service._generate_one_floor(floor_copy, info, ref_images=ref_images, model=req.model)
    return {"ok": True, "variant": {"id": v.id, "image_url": v.image_url, "quality_score": v.quality_score}}


@router.post("/edit")
async def edit_variant(req: EditReq):
    with get_session() as s:
        v = s.get(Variant, req.variant_id)
        if not v:
            raise HTTPException(404, "变体不存在")
        f = s.get(Floor, v.floor_id)
        task = s.get(Task, f.task_id)
        info = json.loads(task.product_info or "{}") if task else {}
        upload_ids = json.loads(task.upload_ids or "[]") if task else []
        f.prompt = (f.prompt or "") + f" 修改要求:{req.instruction}"
        s.add(f); s.commit(); s.refresh(f)
        floor_copy = Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns})

    import os as _os
    UPLOAD_DIR = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), "uploads")
    ref_images = [
        _os.path.join(UPLOAD_DIR, uid)
        for uid in upload_ids
        if _os.path.isfile(_os.path.join(UPLOAD_DIR, uid))
    ]
    new_v = await generate_service._generate_one_floor(floor_copy, info, ref_images=ref_images)
    return {"ok": True, "variant": {"id": new_v.id, "image_url": new_v.image_url, "quality_score": new_v.quality_score}}


@router.get("/floor/{floor_id}/variants")
async def list_variants(floor_id: int):
    with get_session() as s:
        vs = s.exec(select(Variant).where(Variant.floor_id == floor_id).order_by(Variant.id)).all()
        return [{"id": v.id, "image_url": v.image_url, "is_current": v.is_current,
                 "quality_score": v.quality_score,
                 "quality": json.loads(v.quality_json) if v.quality_json else None,
                 "created_at": v.created_at.isoformat()} for v in vs]
