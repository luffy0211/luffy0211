"""Agent 对话路由(SSE 流式)。"""
from __future__ import annotations

import json
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from services_v2 import agent_orchestrator

logger = logging.getLogger("agent")

router = APIRouter(prefix="/api/agent", tags=["agent"])


class ChatReq(BaseModel):
    task_id: int
    message: str
    resume: bool = False  # client retry signal; reserved for future resume-from-offset


class PlanReq(BaseModel):
    task_id: int
    requirements: str = ""


class ConfirmReq(BaseModel):
    task_id: int
    plan_id: str


@router.post("/chat")
async def chat(req: ChatReq):
    async def stream():
        try:
            async for chunk in agent_orchestrator.chat_stream(req.task_id, req.message):
                data = json.dumps({"delta": chunk}, ensure_ascii=False)
                yield f"data: {data}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'error': str(e)[:300]})}\n\n"
        yield "event: done\ndata: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.post("/plan")
async def plan(req: PlanReq):
    logger.info("[agent:T%d] POST /plan req=%s", req.task_id, req.requirements[:60] if req.requirements else "")
    try:
        result = await agent_orchestrator.generate_plans(req.task_id, req.requirements)
        # 信息不够,不进方案生成 — 前端根据 ready=false 给出温和提示
        if result.get("ready") is False:
            return {"ok": True, "ready": False, "readiness": result.get("readiness", {}), "plans": []}
        return {"ok": True, "ready": True, "plans": result.get("plans", [])}
    except Exception as e:
        raise HTTPException(500, f"方案生成失败: {e}")


@router.post("/confirm")
async def confirm(req: ConfirmReq):
    logger.info("[agent:T%d] POST /confirm plan_id=%s", req.task_id, req.plan_id)
    try:
        t = agent_orchestrator.confirm_plan(req.task_id, req.plan_id)
        return {"ok": True, "task_id": t.id, "plan_selected": t.plan_selected, "status": t.status}
    except Exception as e:
        raise HTTPException(500, str(e))


class AdjustReq(BaseModel):
    task_id: int
    base_plan_id: str
    feedback: str


@router.post("/plan/adjust")
async def plan_adjust(req: AdjustReq):
    try:
        result = await agent_orchestrator.adjust_plans(req.task_id, req.base_plan_id, req.feedback)
        return {"ok": True, "plans": result.get("plans", [])}
    except Exception as e:
        raise HTTPException(500, f"方案微调失败: {e}")
