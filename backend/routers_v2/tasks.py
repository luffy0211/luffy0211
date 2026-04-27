"""任务 CRUD。"""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from services_v2 import qwen_vision
from services_v2.auth_service import get_current_user
from services_v2.db import Floor, FlatlayTemplate, Message, ModelProfile, Task, UserAccount, Variant, get_session
from routers_v2.model_profiles import model_profile_snapshot
from routers_v2.flatlay_templates import flatlay_template_snapshot

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskCreateReq(BaseModel):
    type: str  # hero | detail | replica
    title: str = "新任务"
    upload_ids: list[str] = []  # uploads/ 下相对路径
    settings: dict = {}
    model_profile_id: Optional[int] = None
    model_mode: str = "auto"  # auto | none
    flatlay_template_id: Optional[int] = None
    flatlay_mode: str = "auto"  # auto | none


class TaskUpdateReq(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    settings: Optional[dict] = None
    upload_ids: Optional[list[str]] = None


def _loads_json(value):
    if not value:
        return None
    try:
        return json.loads(value)
    except Exception:
        return value


def _task_to_dict(t: Task, floors: list[Floor] = None, variants_map: dict = None, messages: list[Message] = None) -> dict:
    d = {
        "id": t.id,
        "owner_user_id": t.owner_user_id,
        "model_profile_id": t.model_profile_id,
        "model_profile_snapshot": _loads_json(t.model_profile_snapshot),
        "flatlay_template_id": getattr(t, "flatlay_template_id", None),
        "flatlay_template_snapshot": _loads_json(getattr(t, "flatlay_template_snapshot", None)),
        "type": t.type,
        "title": t.title,
        "status": t.status,
        "plan_selected": t.plan_selected,
        "upload_ids": _loads_json(t.upload_ids) or [],
        "settings": _loads_json(t.settings) or {},
        "product_info": _loads_json(t.product_info),
        "plans": _loads_json(t.plans_json),
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }
    if floors is not None:
        d["floors"] = [
            {
                "id": f.id, "order": f.order, "name": f.name, "prompt": f.prompt,
                "aspect_ratio": f.aspect_ratio, "resolution": f.resolution,
                "media_type": getattr(f, "media_type", "image"),
                "duration_sec": getattr(f, "duration_sec", None),
                "scene_brief": getattr(f, "scene_brief", None),
                "variants": [
                    {
                        "id": v.id,
                        "image_url": v.image_url,
                        "is_current": v.is_current,
                        "quality_score": v.quality_score,
                        "quality": _loads_json(v.quality_json),
                        "video_url": getattr(v, "video_url", None),
                        "duration_sec": getattr(v, "duration_sec", None),
                        "audio_url": getattr(v, "audio_url", None),
                    }
                    for v in (variants_map or {}).get(f.id, [])
                ],
            }
            for f in floors
        ]
    if messages is not None:
        d["messages"] = [
            {"id": m.id, "role": m.role, "content": m.content, "meta": _loads_json(m.meta), "created_at": m.created_at.isoformat()}
            for m in messages
        ]
    return d


def _require_owned_task(s, task_id: int, user: UserAccount) -> Task:
    t = s.get(Task, task_id)
    if not t or t.owner_user_id != user.id:
        raise HTTPException(404, "任务不存在")
    return t


def _resolve_flatlay_template(s, req: TaskCreateReq, user: UserAccount) -> Optional[FlatlayTemplate]:
    if req.flatlay_mode == "none":
        return None
    if req.flatlay_template_id:
        tmpl = s.get(FlatlayTemplate, req.flatlay_template_id)
        if not tmpl or tmpl.owner_user_id != user.id or tmpl.status != "active":
            raise HTTPException(404, "平铺模板不存在")
        return tmpl
    return s.exec(
        select(FlatlayTemplate).where(
            FlatlayTemplate.owner_user_id == user.id,
            FlatlayTemplate.status == "active",
            FlatlayTemplate.is_default == True,
        )
    ).first()


def _resolve_model_profile(s, req: TaskCreateReq, user: UserAccount) -> Optional[ModelProfile]:
    if req.model_mode == "none":
        return None
    if req.model_profile_id:
        profile = s.get(ModelProfile, req.model_profile_id)
        if not profile or profile.owner_user_id != user.id or profile.status != "active":
            raise HTTPException(404, "模特不存在")
        return profile
    return s.exec(
        select(ModelProfile).where(
            ModelProfile.owner_user_id == user.id,
            ModelProfile.status == "active",
            ModelProfile.is_default == True,
        )
    ).first()


@router.get("")
async def list_tasks(q: Optional[str] = None, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        stmt = select(Task).where(Task.owner_user_id == user.id).order_by(Task.id.desc())
        tasks = s.exec(stmt).all()
    if q:
        tasks = [t for t in tasks if q.lower() in (t.title or "").lower()]
    return {"tasks": [_task_to_dict(t) for t in tasks]}


@router.post("")
async def create_task(req: TaskCreateReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        profile = _resolve_model_profile(s, req, user)
        flat_tmpl = _resolve_flatlay_template(s, req, user)
        settings = dict(req.settings or {})
        if profile:
            snapshot = model_profile_snapshot(profile)
            settings["model_reference_ids"] = snapshot.get("reference_image_ids") or []
            if snapshot.get("persona_prompt"):
                settings["persona_prompt"] = snapshot["persona_prompt"]
        else:
            snapshot = None
        if flat_tmpl:
            ft_snapshot = flatlay_template_snapshot(flat_tmpl)
            settings["flatlay_reference_ids"] = ft_snapshot.get("reference_image_ids") or []
        else:
            ft_snapshot = None
        t = Task(
            owner_user_id=user.id,
            model_profile_id=profile.id if profile else None,
            model_profile_snapshot=json.dumps(snapshot, ensure_ascii=False) if snapshot else None,
            flatlay_template_id=flat_tmpl.id if flat_tmpl else None,
            flatlay_template_snapshot=json.dumps(ft_snapshot, ensure_ascii=False) if ft_snapshot else None,
            type=req.type,
            title=req.title,
            status="collecting",
            upload_ids=json.dumps(req.upload_ids),
            settings=json.dumps(settings, ensure_ascii=False),
        )
        s.add(t); s.commit(); s.refresh(t)

    # 异步反推(阻塞等待,让前端拿到 product_info)
    if req.upload_ids:
        from utils.path_safety import safe_upload_path
        paths = [p for p in (safe_upload_path(uid) for uid in req.upload_ids) if p]
        if paths:
            try:
                info = await qwen_vision.describe_product(paths)
                with get_session() as s:
                    tt = s.get(Task, t.id)
                    tt.product_info = json.dumps(info, ensure_ascii=False)
                    s.add(tt); s.commit(); s.refresh(tt)
                    t = tt
            except Exception as e:
                print(f"[tasks] 反推失败: {e}")

    # 参考图结构拆解(hero/detail 场景,提供"高还原复刻版"依据)
    ref_ids = (settings or {}).get("reference_ids") or []
    if ref_ids:
        from utils.path_safety import safe_upload_path
        ref_paths = [p for p in (safe_upload_path(r) for r in ref_ids) if p]
        if ref_paths:
            try:
                analysis = await qwen_vision.describe_reference(ref_paths)
                with get_session() as s:
                    tt = s.get(Task, t.id)
                    settings = json.loads(tt.settings or "{}")
                    settings["reference_analysis"] = analysis
                    if req.type == "hero" and isinstance(analysis, dict):
                        hero_template = analysis.get("hero_template") or {}
                        settings["hero_mode"] = "template_reference"
                        if hero_template:
                            text_level = hero_template.get("text_slot_level") or "少字"
                            model_guess = hero_template.get("model_requirement_guess") or "自动"
                            settings["hero_text_level"] = "无文字" if text_level == "无字" else "强卖点文字" if text_level == "强文案" else "少量短句"
                            settings["hero_model_requirement"] = "不要模特" if model_guess == "无模特" else "不要真人脸" if "不露脸" in model_guess else "必须有模特" if "模特" in model_guess else "自动"
                            settings["hero_visual_taboo"] = "、".join(map(str, hero_template.get("visual_taboo_guess") or []))
                            settings["hero_template_summary"] = ";".join(str(hero_template.get(k) or "") for k in ("template_type", "subject_arrangement", "background_constraints") if hero_template.get(k))
                    tt.settings = json.dumps(settings, ensure_ascii=False)
                    s.add(tt); s.commit(); s.refresh(tt)
                    t = tt
                print(f"[tasks] 参考图拆解完成: {list(analysis.keys()) if isinstance(analysis, dict) else '?'}")
            except Exception as e:
                print(f"[tasks] 参考图拆解失败: {e}")

    # 反推完成后,Agent 主动发第一条开场白(识别 + 需补充清单)
    try:
        from services_v2 import agent_orchestrator
        await agent_orchestrator.kickoff_intro(t.id)
    except Exception as e:
        print(f"[tasks] kickoff 失败: {e}")

    return _task_to_dict(t)


@router.get("/{task_id}")
async def get_task(task_id: int, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        t = _require_owned_task(s, task_id, user)
        floors = s.exec(select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)).all()
        floor_ids = [f.id for f in floors]
        variants = s.exec(select(Variant).where(Variant.floor_id.in_(floor_ids))).all() if floor_ids else []
        vmap: dict = {}
        for v in variants:
            vmap.setdefault(v.floor_id, []).append(v)
        msgs = s.exec(select(Message).where(Message.task_id == task_id).order_by(Message.id)).all()
        return _task_to_dict(t, floors=floors, variants_map=vmap, messages=msgs)


@router.patch("/{task_id}")
async def update_task(task_id: int, req: TaskUpdateReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        t = _require_owned_task(s, task_id, user)
        if req.title is not None: t.title = req.title
        if req.status is not None: t.status = req.status
        if req.settings is not None: t.settings = json.dumps(req.settings)
        if req.upload_ids is not None: t.upload_ids = json.dumps(req.upload_ids)
        s.add(t); s.commit(); s.refresh(t)
        return _task_to_dict(t)


@router.delete("/{task_id}")
async def delete_task(task_id: int, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        t = _require_owned_task(s, task_id, user)
        # 级联删除：先 flush variants，再 flush floors，最后 commit
        floors = s.exec(select(Floor).where(Floor.task_id == task_id)).all()
        floor_ids = [f.id for f in floors]
        if floor_ids:
            variants = s.exec(select(Variant).where(Variant.floor_id.in_(floor_ids))).all()
            for v in variants:
                s.delete(v)
            s.flush()  # variants 先落库
            for f in floors:
                s.delete(f)
            s.flush()  # floors 再落库
        msgs = s.exec(select(Message).where(Message.task_id == task_id)).all()
        for m in msgs: s.delete(m)
        s.delete(t)
        s.commit()
    return {"ok": True}


@router.post("/{task_id}/copy")
async def copy_task(task_id: int, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        src = _require_owned_task(s, task_id, user)
        dup = Task(
            owner_user_id=user.id,
            model_profile_id=src.model_profile_id,
            model_profile_snapshot=src.model_profile_snapshot,
            type=src.type,
            title=f"{src.title}(副本)",
            status="collecting",
            product_info=src.product_info,
            upload_ids=src.upload_ids,
            settings=src.settings,
        )
        s.add(dup); s.commit(); s.refresh(dup)
        return _task_to_dict(dup)


@router.patch("/{task_id}/floors/reorder")
async def reorder_floors(task_id: int, payload: dict, user: UserAccount = Depends(get_current_user)):
    """重新排序楼层。payload: {"floor_ids": [id1, id2, ...]} 按新顺序。"""
    ids = payload.get("floor_ids") or []
    if not ids:
        raise HTTPException(400, "floor_ids 为空")
    with get_session() as s:
        _require_owned_task(s, task_id, user)
        for idx, fid in enumerate(ids):
            f = s.get(Floor, fid)
            if f and f.task_id == task_id:
                f.order = idx
                s.add(f)
        s.commit()
    return {"ok": True}


@router.patch("/{task_id}/variant/{variant_id}/current")
async def set_current_variant(task_id: int, variant_id: int, user: UserAccount = Depends(get_current_user)):
    """切换楼层当前显示的变体。必须验证该 variant 确实属于 task_id 的某个 floor,
    否则任何人可以传任意 variant_id 改别人任务的状态。"""
    with get_session() as s:
        _require_owned_task(s, task_id, user)
        v = s.get(Variant, variant_id)
        if not v:
            raise HTTPException(404, "变体不存在")
        # 验证 variant → floor → task 归属链
        floor = s.get(Floor, v.floor_id)
        if not floor or floor.task_id != task_id:
            raise HTTPException(403, "变体不属于该任务")
        siblings = s.exec(select(Variant).where(Variant.floor_id == v.floor_id)).all()
        for sv in siblings:
            sv.is_current = (sv.id == variant_id)
            s.add(sv)
        s.commit()
    return {"ok": True}


@router.get("/{task_id}/export")
async def export_task(task_id: int, user: UserAccount = Depends(get_current_user)):
    """导出任务完整数据(含 QC 原文、prompt、meta 等)用于调试/复现。"""
    from datetime import datetime
    from fastapi.responses import JSONResponse

    def _loads(s):
        if not s: return None
        try: return json.loads(s)
        except Exception: return s  # 保留原文,便于排查序列化坏数据

    with get_session() as s:
        t = _require_owned_task(s, task_id, user)
        floors = s.exec(select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)).all()
        msgs = s.exec(select(Message).where(Message.task_id == task_id).order_by(Message.id)).all()
        floor_ids = [f.id for f in floors]
        vmap: dict = {}
        if floor_ids:
            for v in s.exec(select(Variant).where(Variant.floor_id.in_(floor_ids))).all():
                vmap.setdefault(v.floor_id, []).append(v)

        payload = {
            "export_version": 1,
            "exported_at": datetime.utcnow().isoformat(),
            "task": {
                "id": t.id,
                "owner_user_id": t.owner_user_id,
                "model_profile_id": t.model_profile_id,
                "model_profile_snapshot": _loads(t.model_profile_snapshot),
                "type": t.type,
                "title": t.title,
                "status": t.status,
                "plan_selected": t.plan_selected,
                "upload_ids": _loads(t.upload_ids) or [],
                "settings": _loads(t.settings) or {},
                "product_info": _loads(t.product_info),
                "plans": _loads(t.plans_json),
                "created_at": t.created_at.isoformat(),
                "updated_at": t.updated_at.isoformat(),
            },
            "floors": [
                {
                    "id": f.id,
                    "order": f.order,
                    "name": f.name,
                    "prompt": f.prompt,
                    "aspect_ratio": f.aspect_ratio,
                    "resolution": f.resolution,
                    "preserve": f.preserve,
                    "created_at": f.created_at.isoformat(),
                    "variants": [
                        {
                            "id": v.id,
                            "image_url": v.image_url,
                            "is_current": v.is_current,
                            "quality_score": v.quality_score,
                            "quality": _loads(v.quality_json),
                            "created_at": v.created_at.isoformat(),
                        }
                        for v in vmap.get(f.id, [])
                    ],
                }
                for f in floors
            ],
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "meta": _loads(m.meta),
                    "created_at": m.created_at.isoformat(),
                }
                for m in msgs
            ],
        }

    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="task_{task_id}_export.json"',
        },
    )


@router.get("/{task_id}/download")
async def download_zip(task_id: int, user: UserAccount = Depends(get_current_user)):
    import io, os, zipfile
    from fastapi.responses import StreamingResponse

    with get_session() as s:
        t = _require_owned_task(s, task_id, user)
        floors = s.exec(select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)).all()
        file_map: list = []
        from utils.path_safety import safe_output_path
        for f in floors:
            vs = s.exec(select(Variant).where(Variant.floor_id == f.id, Variant.is_current == True)).all()
            for v in vs:
                p = safe_output_path(v.image_url)
                if p:
                    arc = f"{f.order:02d}_{f.name}{os.path.splitext(p)[1]}"
                    file_map.append((p, arc))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p, arc in file_map:
            zi = zipfile.ZipInfo(arc)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.flag_bits |= 0x800
            with open(p, "rb") as fp:
                zf.writestr(zi, fp.read())
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="task_{task_id}.zip"'},
    )


@router.get("/{task_id}/longimage")
async def get_long_image(task_id: int, user: UserAccount = Depends(get_current_user)):
    """把所有当前楼层图垂直拼成一张长图返回。"""
    import os as _os
    from fastapi.responses import Response
    from services_v2.compose import compose_long_image

    with get_session() as s:
        t = _require_owned_task(s, task_id, user)
        floors = s.exec(select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)).all()
        from utils.path_safety import safe_output_path
        paths = []
        for f in floors:
            vs = s.exec(select(Variant).where(Variant.floor_id == f.id, Variant.is_current == True)).all()
            for v in vs:
                p = safe_output_path(v.image_url)
                if p:
                    paths.append(p)

    if not paths:
        raise HTTPException(404, "任务还没有生成图片")
    try:
        data = compose_long_image(paths)
    except Exception as e:
        raise HTTPException(500, f"长图拼接失败: {e}")
    return Response(content=data, media_type="image/jpeg")
