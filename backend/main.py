import os
import time
import traceback
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Add MIME types for common image/video formats
mimetypes.add_type('image/webp', '.webp')
mimetypes.add_type('video/mp4', '.mp4')
mimetypes.add_type('audio/mpeg', '.mp3')
mimetypes.add_type('audio/wav', '.wav')

# 加载 .env（优先 backend/.env，其次项目根 .env）
load_dotenv(Path(__file__).resolve().parent / ".env", encoding="utf-8")
load_dotenv(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from routers import upload, metrics
from routers_v2 import probe as probe_v2
from luffy.router import router as luffy_router
from routers_v2 import tasks as tasks_v2
from routers_v2 import agent as agent_v2
from routers_v2 import generate as generate_v2
from routers_v2 import auth as auth_v2
from routers_v2 import model_profiles as model_profiles_v2
from routers_v2 import flatlay_templates as flatlay_templates_v2
from routers_v2 import video as video_v2
from routers_v2 import admin_users as admin_users_v2


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize SQLite DB
    from services_v2.db import init_db
    init_db()
    print("[startup] sqlite initialized")

    # Initialize Luffy DB (async)
    try:
        from luffy.database import init_db as luffy_init_db
        await luffy_init_db()
        print("[startup] luffy sqlite initialized")
    except Exception as e:
        print(f"[startup] luffy db init failed: {e}")

    try:
        from luffy.services.scheduler_service import scheduler
        if not scheduler.running:
            scheduler.start()
        print("[startup] luffy scheduler started")
    except Exception as e:
        print(f"[startup] luffy scheduler failed: {e}")

    # 僵尸任务恢复:上一次进程在 generating 阶段被杀死的任务,
    # 它们的后台协程已随进程死去,不会再推进。把它们回滚到 confirmed,
    # 用户可以重新点"开始生成"而不会永远卡住。
    try:
        from services_v2.db import Floor, Task, Variant, get_session
        from sqlmodel import select
        with get_session() as s:
            stuck = s.exec(select(Task).where(Task.status == "generating")).all()
            stuck_ids = [t.id for t in stuck]
            for t in stuck:
                # 视频任务没有"确认 → 开始生成"两步流程,回滚到 confirmed 会卡死;
                # 直接标 failed,前端会展示失败状态,用户可重新创建任务。
                if t.type == "video":
                    t.status = "failed"
                    try:
                        import json as _json
                        _s = _json.loads(t.settings or "{}")
                        _s["error"] = "服务重启，任务中断，请重新提交"
                        t.settings = _json.dumps(_s, ensure_ascii=False)
                    except Exception:
                        pass
                    print(f"[startup] 回滚僵尸视频任务 #{t.id} ({t.title}): generating -> failed")
                else:
                    t.status = "confirmed"
                    print(f"[startup] 回滚僵尸任务 #{t.id} ({t.title}): generating -> confirmed")
                s.add(t)
            # 只清理这些 stuck task 的楼层上的空 variants(fatal error 标记 + preview 临时图)
            # 绝不动别的任务的 fatal variants,那是用户可见的失败记录
            if stuck_ids:
                floor_ids = [f.id for f in s.exec(
                    select(Floor).where(Floor.task_id.in_(stuck_ids))
                ).all()]
                if floor_ids:
                    empties = s.exec(
                        select(Variant).where(
                            Variant.floor_id.in_(floor_ids),
                            Variant.image_url == ""
                        )
                    ).all()
                    for v in empties:
                        s.delete(v)
            if stuck:
                s.commit()
                print(f"[startup] 已回滚 {len(stuck)} 个僵尸任务")
    except Exception as e:
        print(f"[startup] 僵尸任务回滚失败: {e}")

    # Clean up old output files (older than 7 days)
    _cleanup_old_files(OUTPUT_DIR, max_age_days=7)
    _cleanup_old_files(UPLOAD_DIR, max_age_days=7)

    # Check API keys
    if not os.environ.get("OPENAI_API_KEY"):
        print("[warning] OPENAI_API_KEY 未配置,图像生成不可用")
    else:
        print("[startup] 图像生成密钥已加载 (gpt-image-2)")

    if not (os.environ.get("QWEN_API_KEY") or os.environ.get("DASHSCOPE_API_KEY")):
        print("[warning] QWEN_API_KEY/DASHSCOPE_API_KEY 未配置,Qwen 对话不可用")
    else:
        print("[startup] Qwen 密钥已加载")

    yield

    print("[shutdown] cleaning up")
    for _svc in ("seedance_service", "animate_anyone_service"):
        try:
            import importlib
            svc = importlib.import_module(f"services_v2.{_svc}")
            await svc.close()
        except Exception:
            pass


def _cleanup_old_files(directory: str, max_age_days: int = 7):
    """Recursively delete files older than max_age_days from a directory.
    os.walk 遍历所有子目录(skus/ models/ backgrounds/ outputs/task_xxx/ 等)。
    """
    if not os.path.isdir(directory):
        return
    cutoff = time.time() - max_age_days * 86400
    count = 0
    for root, _dirs, files in os.walk(directory):
        for filename in files:
            if filename == ".gitkeep":
                continue
            filepath = os.path.join(root, filename)
            try:
                if os.path.getmtime(filepath) < cutoff:
                    os.remove(filepath)
                    count += 1
            except OSError:
                pass
    if count > 0:
        print(f"[startup] cleaned up {count} old files from {directory}")


START_TIME = time.time()

app = FastAPI(title="E-Commerce Image Optimizer", lifespan=lifespan)

_cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]
# 带 credentials 时不能用 "*";同源部署(nginx 反代)默认不需要 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


def _scrub_secrets(s: str) -> str:
    """从异常消息里剥离 API key / bearer token / 长密钥,防止 500 response 回传到前端时泄漏。"""
    import re
    if not s:
        return s
    # Bearer / Authorization tokens
    s = re.sub(r"(?i)(authorization:\s*bearer\s+)\S+", r"\1***REDACTED***", s)
    s = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9\-_\.]{8,}", r"\1***", s)
    # sk-xxxx 样式密钥
    s = re.sub(r"sk-[A-Za-z0-9]{16,}", "sk-***REDACTED***", s)
    # Authorization 头原文 (curl_cffi/httpx 某些异常会带)
    s = re.sub(r"(?i)'authorization':\s*'[^']+'", "'authorization': '***'", s)
    return s


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    traceback.print_exc()
    exc_type = type(exc).__name__
    msg = _scrub_secrets(str(exc))[:500]
    # 飞书通知未捕获异常
    from services.notification_service import notify_task_failed
    try:
        await notify_task_failed("后端异常", f"{exc_type}: {msg[:200]}", f"路径: {request.url.path}")
    except Exception:
        pass
    return JSONResponse(
        status_code=500,
        content={"detail": msg, "type": exc_type},
    )


# Serve generated outputs and uploaded files
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")
if os.path.isdir(ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")

@app.get("/api/health")
async def health():
    from services_v2 import seedance_service
    return {
        "status": "ok",
        "uptime_seconds": round(time.time() - START_TIME),
        "image_configured": bool(os.environ.get("OPENAI_API_KEY")),
        "image_model": os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-2"),
        "qwen_configured": bool(os.environ.get("DASHSCOPE_API_KEY")),
        "feishu_configured": bool(os.environ.get("FEISHU_WEBHOOK_URL")),
        "seedance_configured": seedance_service.is_configured(),
    }


# ── Register API routers (BEFORE the catch-all frontend route) ──
app.include_router(upload.router, prefix="/api", tags=["upload"])
app.include_router(metrics.router, prefix="/api", tags=["metrics"])
app.include_router(auth_v2.router, tags=["auth"])
app.include_router(model_profiles_v2.router, tags=["model-profiles"])
app.include_router(flatlay_templates_v2.router, tags=["flatlay-templates"])
app.include_router(probe_v2.router, tags=["probe"])
app.include_router(tasks_v2.router, tags=["tasks"])
app.include_router(agent_v2.router, tags=["agent"])
app.include_router(generate_v2.router, tags=["generate"])
app.include_router(video_v2.router, tags=["video"])
app.include_router(admin_users_v2.router, tags=["admin"])
app.include_router(luffy_router, prefix="/api", tags=["luffy"])

try:
    from admin_panel import create_admin_panel
    create_admin_panel(app)
except ImportError:
    print("[startup] starlette-admin 未安装，跳过 /admin 面板（pip install starlette-admin）")


# ── Serve Next.js static export (frontend/out) ──
# IMPORTANT: This catch-all route MUST be registered LAST, after all API routers.
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "out")
if os.path.isdir(FRONTEND_DIR):
    # Serve static assets (_next/*, fonts/*, etc.)
    app.mount("/_next", StaticFiles(directory=os.path.join(FRONTEND_DIR, "_next")), name="frontend_next")
    # Serve other static files (favicon, fonts, etc.)
    fonts_dir = os.path.join(FRONTEND_DIR, "fonts")
    if os.path.isdir(fonts_dir):
        app.mount("/fonts", StaticFiles(directory=fonts_dir), name="frontend_fonts")

    # Catch-all: serve Next.js static export pages
    @app.api_route("/{full_path:path}", methods=["GET"], include_in_schema=False)
    async def serve_frontend(full_path: str):
        """Serve frontend static export - Next.js generates per-page HTML files."""
        # Skip API and existing mount paths
        if full_path.startswith(("api/", "uploads/", "outputs/", "assets/", "_next/", "fonts/", "admin", "statics/")):
            return JSONResponse(status_code=404, content={"detail": "Not found"})

        # Try exact file (e.g., favicon.ico, robots.txt)
        file_path = os.path.join(FRONTEND_DIR, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)

        # Next.js static export: /video → video/index.html, /ecom → ecom/index.html
        clean = full_path.strip("/")
        if clean:
            page_dir_index = os.path.join(FRONTEND_DIR, clean, "index.html")
            if os.path.isfile(page_dir_index):
                return FileResponse(page_dir_index, media_type="text/html")
            page_html = os.path.join(FRONTEND_DIR, clean + ".html")
            if os.path.isfile(page_html):
                return FileResponse(page_html, media_type="text/html")

        # Fallback to root index.html
        index_path = os.path.join(FRONTEND_DIR, "index.html")
        if os.path.isfile(index_path):
            return FileResponse(index_path, media_type="text/html")

        return JSONResponse(status_code=404, content={"detail": "Not found"})

    print(f"[startup] Frontend static files served from: {FRONTEND_DIR}")
else:
    print(f"[startup] Frontend not found at {FRONTEND_DIR}, run 'cd frontend && npm run build' first")
