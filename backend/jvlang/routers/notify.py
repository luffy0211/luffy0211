"""SSE 通知端点 — 前端订阅实时通知"""
import asyncio
import json
import logging
from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse
from jvlang.services.notify_service import subscribe, unsubscribe

logger = logging.getLogger("notify_router")
router = APIRouter()


async def event_generator(request: Request):
    sub_id, queue = subscribe()
    logger.info(f"SSE client connected: {sub_id}")
    try:
        while True:
            if await request.is_disconnected():
                break
            try:
                event = await asyncio.wait_for(queue.get(), timeout=30)
                data = json.dumps(event, ensure_ascii=False)
                yield f"event: {event.get('type', 'message')}\ndata: {data}\n\n"
            except asyncio.TimeoutError:
                yield ": ping\n\n"
    finally:
        unsubscribe(sub_id)
        logger.info(f"SSE client disconnected: {sub_id}")


@router.get("/stream")
async def notify_stream(request: Request):
    return StreamingResponse(
        event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
