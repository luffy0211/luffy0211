"""楼层规划 / 生成 / 重生成 / 编辑 路由。"""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from services_v2 import generate_service
from services_v2.auth_service import get_current_user
from services_v2.db import Floor, Task, UserAccount, Variant, get_session


def _preflight_summary(task: Task, floors: list[Floor], info: dict) -> dict:
    high_risk = []
    safe_mode = False
    max_risk = 0
    adjustments = []
    for floor in floors:
        risk = generate_service._risk_profile_for_floor(task, floor, info)
        prompt_mode = str(risk.get("prompt_mode") or "normal")
        risk_score = int(risk.get("risk_score") or 0)
        max_risk = max(max_risk, risk_score)
        if prompt_mode != "normal":
            safe_mode = True
            adjustments.append(f"{floor.name}:{prompt_mode}")
        if risk_score >= 60:
            high_risk.append({
                "floor_id": floor.id,
                "name": floor.name,
                "risk_score": risk_score,
                "prompt_mode": prompt_mode,
                "risk_reasons": risk.get("risk_reasons") or [],
            })
    return {
        "task_risk_score": max_risk,
        "high_risk_floors": high_risk,
        "adjustments_applied": adjustments,
        "safe_mode_enabled": safe_mode,
    }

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


def _require_task_owner(task: Optional[Task], user: UserAccount) -> Task:
    if not task or task.owner_user_id != user.id:
        raise HTTPException(404, "任务不存在")
    return task


def _info_with_model(task: Task) -> dict:
    info = json.loads(task.product_info or "{}")
    try:
        snapshot = json.loads(task.model_profile_snapshot or "{}")
    except Exception:
        snapshot = {}
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    if settings.get("platform"):
        info["platform"] = settings.get("platform")
    if settings.get("language"):
        info["language"] = settings.get("language")
    if settings.get("reference_analysis"):
        info["reference_analysis"] = settings.get("reference_analysis")
    for key in ("hero_selling_points", "hero_first_image_style", "hero_model_requirement", "hero_text_level", "hero_visual_taboo", "hero_flatlay_mode"):
        if settings.get(key):
            info[key] = settings.get(key)
    return info


def _reference_images(task: Task, floor: Floor) -> list[str]:
    """legacy: 返回 SKU + 模特 + style 合并列表（保留兼容）"""
    sku, model_imgs, style = _split_reference_images(task)
    return generate_service._reference_images_for_floor(floor, sku, model_imgs, style)


def _flatlay_tmpl_images(task: Task) -> list[str]:
    """查库取平铺模板参考图，供 regenerate/edit 单楼层场景使用。无模板返回 []。"""
    from utils.path_safety import safe_upload_path
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    flatlay_mode = settings.get("flatlay_mode", "auto")
    if flatlay_mode == "none":
        return []
    shoot_type = "hanger" if settings.get("hero_flatlay_plan") == "B" else "flatlay"
    try:
        product_info = json.loads(task.product_info or "{}")
    except Exception:
        product_info = {}
    sku_count = product_info.get("sku_count", 1)
    sku_type = "multi" if sku_count >= 2 else "single"
    override_id = settings.get("flatlay_template_id_override")
    try:
        from routers_v2.flatlay_templates import get_auto_template
        from services_v2.db import FlatlayTemplate as _FT
        with get_session() as s:
            ft = s.get(_FT, int(override_id)) if override_id else get_auto_template(task.owner_user_id, shoot_type, sku_type, s)
        if ft and ft.status == "active":
            ids = json.loads(ft.reference_image_ids or "[]")
            return [p for p in (safe_upload_path(uid) for uid in ids) if p]
    except Exception:
        pass
    return []


def _split_reference_images(task: Task):
    """返回 (sku_images, model_images, style_images) — 上层按 prompt_mode 决定怎么用。"""
    from utils.path_safety import safe_upload_path

    upload_ids = json.loads(task.upload_ids or "[]")
    sku_images = [p for p in (safe_upload_path(uid) for uid in upload_ids) if p]
    try:
        snapshot = json.loads(task.model_profile_snapshot or "{}")
    except Exception:
        snapshot = {}
    model_ids = snapshot.get("reference_image_ids") or []
    model_images = [p for p in (safe_upload_path(uid) for uid in model_ids) if p]
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    style_ids = settings.get("reference_ids") or []
    style_images = [p for p in (safe_upload_path(uid) for uid in style_ids) if p]
    return sku_images, model_images, style_images


@router.post("/plan-floors")
async def plan_floors(req: PlanFloorsReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        _require_task_owner(s.get(Task, req.task_id), user)
    floors = await generate_service.plan_floors(req.task_id, floors_count=req.floors_count)
    return {"ok": True, "floors": [{"id": f.id, "order": f.order, "name": f.name, "prompt": f.prompt} for f in floors]}


@router.post("/all")
async def generate_all(req: GenerateAllReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        _require_task_owner(s.get(Task, req.task_id), user)
    return await generate_service.generate_all_floors(req.task_id, model=req.model)


@router.post("/start")
async def start_generation(req: GenerateAllReq, user: UserAccount = Depends(get_current_user)):
    """Preflight (轻量) + 异步启动生成:
    1. 只做 /v1/models 探活(秒级),不做真实生成(生成单张要 200-250s)
    2. 通过 → 后台启动 generate_all_floors,立即返回
    3. 失败 → 502/504 + 明确错误,前端弹错误不进入 generating
    """
    import asyncio
    from services_v2 import image_service

    if not image_service.is_configured():
        raise HTTPException(503, "图像 API 未配置,请检查 OPENAI_API_KEY")

    try:
        await asyncio.wait_for(
            asyncio.to_thread(image_service.probe_models),
            timeout=30,
        )
    except asyncio.TimeoutError:
        raise HTTPException(504, "图像服务响应超时(>30s),请稍后重试")
    except RuntimeError as e:
        raise HTTPException(502, f"图像服务异常: {str(e)[:200]}")
    except Exception as e:
        raise HTTPException(502, f"图像服务连接失败: {type(e).__name__}: {str(e)[:200]}")

    with get_session() as s:
        task = _require_task_owner(s.get(Task, req.task_id), user)
        if task.status == "generating":
            return {"ok": True, "started": False, "message": "任务已在生成中", "preflight": {}}
        floors = s.exec(select(Floor).where(Floor.task_id == req.task_id).order_by(Floor.order)).all()
        if not floors:
            raise HTTPException(400, "请先生成楼层")
        info = _info_with_model(task)
        preflight = _preflight_summary(task, floors, info)

    async def _run_and_mark(task_id: int, model):
        try:
            await generate_service.generate_all_floors(task_id, model=model)
        except Exception as ex:
            print(f"[generate.start] task {task_id} 后台生成异常: {type(ex).__name__}: {ex}")
            try:
                from services_v2.db import Task, get_session
                with get_session() as s:
                    t = s.get(Task, task_id)
                    if t and t.status == "generating":
                        t.status = "failed"
                        s.add(t); s.commit()
            except Exception:
                pass

    asyncio.create_task(_run_and_mark(req.task_id, req.model))
    return {
        "ok": True,
        "started": True,
        "message": "图像服务就绪,已开始生成(预计 4-10 分钟)",
        "preflight": preflight,
    }


@router.post("/regenerate")
async def regenerate(req: RegenerateReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        f = s.get(Floor, req.floor_id)
        if not f:
            raise HTTPException(404, "楼层不存在")
        task = _require_task_owner(s.get(Task, f.task_id), user)
        info = _info_with_model(task)
        # 不把 extra_prompt 累积回 DB(否则多次重生 prompt 越滚越长)
        # 只在内存副本里拼,生成完即丢
        floor_copy = Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns})
        if req.extra_prompt:
            floor_copy.prompt = (floor_copy.prompt or "") + f" 追加要求:{req.extra_prompt}"

    sku_imgs, model_imgs, style_imgs = _split_reference_images(task)
    is_flatlay_floor = "平铺" in (floor_copy.name or "") or "挂拍" in (floor_copy.name or "")
    if is_flatlay_floor:
        ft_imgs = _flatlay_tmpl_images(task)
        # Template-first: 模板图在前（base），SKU 商品图在后（product reference）
        ref_imgs = (ft_imgs[:1] + sku_imgs[:3]) if ft_imgs else sku_imgs[:5]
        ft_tmpl = ft_imgs[0] if ft_imgs else None
        if ft_imgs:
            info["flatlay_has_template"] = True
    else:
        ref_imgs = generate_service._safe_refs_for_floor(floor_copy, sku_imgs, style_imgs)
        ft_tmpl = None
    risky_model_refs = generate_service._model_refs_for_floor(floor_copy, model_imgs)
    v = await generate_service._generate_one_floor(floor_copy, info, ref_images=ref_imgs, model_ref_images=risky_model_refs, model=req.model, flatlay_tmpl=ft_tmpl)
    return {"ok": True, "variant": {"id": v.id, "image_url": v.image_url, "quality_score": v.quality_score, "quality": json.loads(v.quality_json) if v.quality_json else None}}


@router.post("/edit")
async def edit_variant(req: EditReq, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        v = s.get(Variant, req.variant_id)
        if not v:
            raise HTTPException(404, "变体不存在")
        f = s.get(Floor, v.floor_id)
        task = _require_task_owner(s.get(Task, f.task_id) if f else None, user)
        info = _info_with_model(task)
        # 同上:修改要求只作用于本次,不累积到 DB
        floor_copy = Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns})
        floor_copy.prompt = (floor_copy.prompt or "") + f" 修改要求:{req.instruction}"

    sku_imgs, model_imgs, style_imgs = _split_reference_images(task)
    is_flatlay_floor = "平铺" in (floor_copy.name or "") or "挂拍" in (floor_copy.name or "")
    if is_flatlay_floor:
        ft_imgs = _flatlay_tmpl_images(task)
        # Template-first: 模板图在前（base），SKU 商品图在后（product reference）
        ref_imgs = (ft_imgs[:1] + sku_imgs[:3]) if ft_imgs else sku_imgs[:5]
        ft_tmpl = ft_imgs[0] if ft_imgs else None
        if ft_imgs:
            info["flatlay_has_template"] = True
    else:
        ref_imgs = generate_service._safe_refs_for_floor(floor_copy, sku_imgs, style_imgs)
        ft_tmpl = None
    risky_model_refs = generate_service._model_refs_for_floor(floor_copy, model_imgs)
    new_v = await generate_service._generate_one_floor(floor_copy, info, ref_images=ref_imgs, model_ref_images=risky_model_refs, flatlay_tmpl=ft_tmpl)
    return {"ok": True, "variant": {"id": new_v.id, "image_url": new_v.image_url, "quality_score": new_v.quality_score}}


@router.get("/floor/{floor_id}/variants")
async def list_variants(floor_id: int, user: UserAccount = Depends(get_current_user)):
    with get_session() as s:
        floor = s.get(Floor, floor_id)
        if not floor:
            raise HTTPException(404, "楼层不存在")
        _require_task_owner(s.get(Task, floor.task_id), user)
        vs = s.exec(select(Variant).where(Variant.floor_id == floor_id).order_by(Variant.id)).all()
        return [{"id": v.id, "image_url": v.image_url, "is_current": v.is_current,
                 "quality_score": v.quality_score,
                 "quality": json.loads(v.quality_json) if v.quality_json else None,
                 "created_at": v.created_at.isoformat()} for v in vs]
