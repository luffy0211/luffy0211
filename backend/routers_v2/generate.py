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


@router.post("/start")
async def start_generation(req: GenerateAllReq):
    """Preflight (轻量) + 异步启动生成:
    1. 只做 /v1/models 探活(秒级),不做真实生成(生成单张要 200-250s)
    2. 通过 → 后台启动 generate_all_floors,立即返回
    3. 失败 → 502/504 + 明确错误,前端弹错误不进入 generating
    """
    import asyncio
    from services_v2 import image_service

    if not image_service.is_configured():
        raise HTTPException(503, "图像 API 未配置,请检查 OPENAI_API_KEY")

    # 轻量 preflight:只验证网络+密钥,不做真实生成(真实生成单张 200-250s,preflight 等不起)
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

    # 探活通过 → 后台启动真正的生成。加 done-callback 处理未捕获异常,
    # 确保就算 generate_all_floors 抛错,task 状态也被正确标记为 failed。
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
    return {"ok": True, "started": True, "message": "图像服务就绪,已开始生成(预计 4-10 分钟)"}


@router.post("/regenerate")
async def regenerate(req: RegenerateReq):
    with get_session() as s:
        f = s.get(Floor, req.floor_id)
        if not f:
            raise HTTPException(404, "楼层不存在")
        task = s.get(Task, f.task_id)
        info = json.loads(task.product_info or "{}") if task else {}
        upload_ids = json.loads(task.upload_ids or "[]") if task else []
        # 不把 extra_prompt 累积回 DB(否则多次重生 prompt 越滚越长)
        # 只在内存副本里拼,生成完即丢
        floor_copy = Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns})
        if req.extra_prompt:
            floor_copy.prompt = (floor_copy.prompt or "") + f" 追加要求:{req.extra_prompt}"

    from utils.path_safety import safe_upload_path
    ref_images = [p for p in (safe_upload_path(uid) for uid in upload_ids) if p]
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
        # 同上:修改要求只作用于本次,不累积到 DB
        floor_copy = Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns})
        floor_copy.prompt = (floor_copy.prompt or "") + f" 修改要求:{req.instruction}"

    from utils.path_safety import safe_upload_path
    ref_images = [p for p in (safe_upload_path(uid) for uid in upload_ids) if p]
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
