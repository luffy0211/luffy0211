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
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from luffy.limiter import limiter

from luffy.router import router as luffy_router


@asynccontextmanager
async def lifespan(app: FastAPI):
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

    yield

    print("[shutdown] cleaning up")


START_TIME = time.time()

app = FastAPI(title="E-Commerce Luffy — 商品分发", lifespan=lifespan)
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
    return {
        "status": "ok",
        "uptime_seconds": round(time.time() - START_TIME),
        "service": "luffy-distribution",
    }


app.include_router(luffy_router, prefix="/api", tags=["luffy"])

# Downloads（luffy-agent.exe 等）
DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dist")
if os.path.isdir(DOWNLOADS_DIR):
    app.mount("/downloads", StaticFiles(directory=DOWNLOADS_DIR), name="downloads")
    print(f"[startup] Downloads served from: {DOWNLOADS_DIR}")


FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "out")
if os.path.isdir(FRONTEND_DIR):
    app.mount("/_next", StaticFiles(directory=os.path.join(FRONTEND_DIR, "_next")), name="frontend_next")
    fonts_dir = os.path.join(FRONTEND_DIR, "fonts")
    if os.path.isdir(fonts_dir):
        app.mount("/fonts", StaticFiles(directory=fonts_dir), name="frontend_fonts")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def serve_frontend(full_path: str):
        if full_path.startswith(("api/", "_next/", "fonts/", "downloads/")):
            return JSONResponse(status_code=404, content={"detail": "Not found"})

        file_path = os.path.join(FRONTEND_DIR, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)

        clean = full_path.strip("/")
        if clean:
            page_dir_index = os.path.join(FRONTEND_DIR, clean, "index.html")
            if os.path.isfile(page_dir_index):
                return FileResponse(page_dir_index, media_type="text/html")
            page_html = os.path.join(FRONTEND_DIR, clean + ".html")
            if os.path.isfile(page_html):
                return FileResponse(page_html, media_type="text/html")

        index_path = os.path.join(FRONTEND_DIR, "index.html")
        if os.path.isfile(index_path):
            return FileResponse(index_path, media_type="text/html")

        return JSONResponse(status_code=404, content={"detail": "Not found"})

    print(f"[startup] Frontend static files served from: {FRONTEND_DIR}")
else:
    print(f"[startup] Frontend not found at {FRONTEND_DIR}, run 'cd frontend && npm run build' first")
