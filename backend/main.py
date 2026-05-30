import os
import time
import traceback
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

mimetypes.add_type('image/webp', '.webp')
mimetypes.add_type('video/mp4', '.mp4')

load_dotenv(Path(__file__).resolve().parent / ".env", encoding="utf-8")
load_dotenv(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from jvlang.limiter import limiter
from jvlang.utils.structured_logger import set_request_id, api_request, api_response

from jvlang.router import router as jvlang_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from jvlang.database import init_db as jvlang_init_db
        await jvlang_init_db()
        print("[startup] jvlang sqlite initialized")
    except Exception as e:
        print(f"[startup] jvlang db init failed: {e}")

    try:
        from jvlang.services.scheduler_service import scheduler
        if not scheduler.running:
            scheduler.start()
        from jvlang.services.risk_monitor import register_risk_jobs
        register_risk_jobs()

        from apscheduler.triggers.cron import CronTrigger

        async def daily_batch_wrapper():
            import logging
            _log = logging.getLogger("cron.daily_batch")
            try:
                from jvlang.database import async_session
                from jvlang.services.sales_monitor import take_all_snapshots, check_delist_candidates
                from jvlang.services.hot_product_service import scan_and_trigger
                from jvlang.services.delist_service import batch_delist, archive_old_delisted
                from jvlang.services.dispatch_fallback import run_daily_fallback_check

                async with async_session() as db:
                    await take_all_snapshots(db)
                    await scan_and_trigger(db)
                    candidates = await check_delist_candidates(db)
                    stats = {d["product_id"]: d for d in candidates}
                    await batch_delist(db, [d["product_id"] for d in candidates], stats)
                    await archive_old_delisted(db)
                    await run_daily_fallback_check(db)
            except Exception:
                _log.exception("daily_batch 执行失败")

        scheduler.add_job(daily_batch_wrapper, trigger=CronTrigger(hour=2, minute=0), id="daily_batch", replace_existing=True)

        async def content_snapshot_wrapper():
            import logging
            _log = logging.getLogger("cron.content_snapshot")
            try:
                from jvlang.database import async_session
                from jvlang.services.content_monitor_service import take_all_content_snapshots
                async with async_session() as db:
                    await take_all_content_snapshots(db)
            except Exception:
                _log.exception("content_snapshot 执行失败")

        scheduler.add_job(content_snapshot_wrapper, trigger=CronTrigger(hour=1, minute=45), id="content_snapshot", replace_existing=True)

        from jvlang.services.task_cleanup import cleanup_stuck_tasks
        from apscheduler.triggers.interval import IntervalTrigger
        scheduler.add_job(cleanup_stuck_tasks, trigger=IntervalTrigger(minutes=5), id="task_cleanup", replace_existing=True)

        print("[startup] jvlang scheduler + risk monitor + daily batch + task cleanup started")
    except Exception as e:
        print(f"[startup] jvlang scheduler failed: {e}")

    yield

    print("[shutdown] cleaning up")


START_TIME = time.time()

app = FastAPI(title="巨浪 Jvlang — 商品分发", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

_cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

# Structured JSON logging middleware
@app.middleware("http")
async def structured_log_middleware(request: Request, call_next):
    rid = set_request_id()
    api_request(request.method, request.url.path)
    t0 = time.time()
    response = await call_next(request)
    api_response(response.status_code, round((time.time() - t0) * 1000))
    response.headers["X-Request-ID"] = rid
    return response


def _scrub_secrets(s: str) -> str:
    import re
    if not s:
        return s
    s = re.sub(r"(?i)(authorization:\s*bearer\s+)\S+", r"\1***REDACTED***", s)
    s = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9\-_\.]{8,}", r"\1***", s)
    s = re.sub(r"sk-[A-Za-z0-9]{16,}", "sk-***REDACTED***", s)
    return s


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    traceback.print_exc()
    exc_type = type(exc).__name__
    msg = _scrub_secrets(str(exc))[:500]
    return JSONResponse(
        status_code=500,
        content={"detail": msg, "type": exc_type},
    )


@app.get("/api/health")
async def health():
    db_status = "ok"
    try:
        from jvlang.database import async_session
        from sqlalchemy import text
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    agent_count = 0
    agent_ids: list[str] = []
    try:
        from jvlang.agent_registry import agent_registry
        agent_ids = list(agent_registry._agents.keys())
        agent_count = len(agent_ids)
    except Exception:
        pass

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "uptime_seconds": round(time.time() - START_TIME),
        "service": "jvlang-distribution",
        "db": db_status,
        "agents": agent_count,
        "agent_ids": agent_ids,
    }


app.include_router(jvlang_router, prefix="/api", tags=["jvlang"])

# Static assets
DATA_MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "models")
os.makedirs(DATA_MODELS_DIR, exist_ok=True)
app.mount("/models", StaticFiles(directory=DATA_MODELS_DIR), name="models")

DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dist")
if os.path.isdir(DOWNLOADS_DIR):
    app.mount("/downloads", StaticFiles(directory=DOWNLOADS_DIR), name="downloads")
    print(f"[startup] Downloads served from: {DOWNLOADS_DIR}")


FRONTEND_DIR = os.path.realpath(os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "out"))
_FRONTEND_PREFIX = FRONTEND_DIR + os.sep


def _safe_resolve(*parts: str) -> str | None:
    """Join under FRONTEND_DIR and reject anything that escapes it."""
    candidate = os.path.realpath(os.path.join(FRONTEND_DIR, *parts))
    if candidate == FRONTEND_DIR or candidate.startswith(_FRONTEND_PREFIX):
        return candidate
    return None


if os.path.isdir(FRONTEND_DIR):
    app.mount("/_next", StaticFiles(directory=os.path.join(FRONTEND_DIR, "_next")), name="frontend_next")
    fonts_dir = os.path.join(FRONTEND_DIR, "fonts")
    if os.path.isdir(fonts_dir):
        app.mount("/fonts", StaticFiles(directory=fonts_dir), name="frontend_fonts")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def serve_frontend(full_path: str):
        if full_path.startswith(("api/", "_next/", "fonts/", "downloads/")):
            return JSONResponse(status_code=404, content={"detail": "Not found"})

        file_path = _safe_resolve(full_path)
        if file_path and os.path.isfile(file_path):
            return FileResponse(file_path)

        clean = full_path.strip("/")
        if clean:
            page_dir_index = _safe_resolve(clean, "index.html")
            if page_dir_index and os.path.isfile(page_dir_index):
                return FileResponse(page_dir_index, media_type="text/html")
            page_html = _safe_resolve(clean + ".html")
            if page_html and os.path.isfile(page_html):
                return FileResponse(page_html, media_type="text/html")

        index_path = _safe_resolve("index.html")
        if index_path and os.path.isfile(index_path):
            return FileResponse(index_path, media_type="text/html")

        return JSONResponse(status_code=404, content={"detail": "Not found"})

    print(f"[startup] Frontend static files served from: {FRONTEND_DIR}")
else:
    print(f"[startup] Frontend not found at {FRONTEND_DIR}, run 'cd frontend && npm run build' first")
