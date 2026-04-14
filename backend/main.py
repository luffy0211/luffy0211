import os
import time
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# 加载 .env（优先 backend/.env，其次项目根 .env）
load_dotenv(Path(__file__).resolve().parent / ".env", encoding="utf-8")
load_dotenv(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from routers import remove_bg, try_on, compose, upload, jimeng, text_template, metrics, dance_video


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: preload lightweight models
    from services.rembg_service import RembgService
    app.state.rembg = RembgService()
    print("[startup] rembg model loaded")

    # Clean up old output files (older than 7 days)
    _cleanup_old_files(OUTPUT_DIR, max_age_days=7)
    _cleanup_old_files(UPLOAD_DIR, max_age_days=7)

    # Check Gemini API key
    gak = os.environ.get("GEMINI_API_KEY", "")
    if not gak:
        print("[warning] GEMINI_API_KEY 未配置，Nano Banana Pro 不可用")
    else:
        print("[startup] Gemini API 密钥已加载")

    # Check Seedance (MuAPI) key
    mak = os.environ.get("MUAPI_API_KEY", "")
    if not mak or mak == "your_muapi_key_here":
        print("[warning] MUAPI_API_KEY 未配置，跳舞视频生成不可用")
    else:
        print("[startup] Seedance (MuAPI) 密钥已加载")

    yield

    print("[shutdown] cleaning up")


def _cleanup_old_files(directory: str, max_age_days: int = 7):
    """Delete files older than max_age_days from a directory."""
    if not os.path.isdir(directory):
        return
    cutoff = time.time() - max_age_days * 86400
    count = 0
    for filename in os.listdir(directory):
        filepath = os.path.join(directory, filename)
        if os.path.isfile(filepath) and filename != ".gitkeep":
            try:
                if os.path.getmtime(filepath) < cutoff:
                    os.remove(filepath)
                    count += 1
            except OSError:
                pass
    if count > 0:
        print(f"[startup] cleaned up {count} old files from {directory}")


app = FastAPI(title="E-Commerce Image Optimizer", lifespan=lifespan)

_cors_origins = os.environ.get("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    traceback.print_exc()
    # Only expose error details in debug mode
    is_debug = os.environ.get("DEBUG", "").lower() in ("1", "true", "yes")
    if is_debug:
        return JSONResponse(
            status_code=500,
            content={"detail": str(exc), "type": type(exc).__name__},
        )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# Serve generated outputs and uploaded files
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")

# Dance video assets (templates & music)
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")
DANCES_DIR = os.path.join(ASSETS_DIR, "dances")
MUSIC_DIR = os.path.join(ASSETS_DIR, "music")
os.makedirs(DANCES_DIR, exist_ok=True)
os.makedirs(MUSIC_DIR, exist_ok=True)
app.mount("/assets/dances", StaticFiles(directory=DANCES_DIR), name="dance_templates")
app.mount("/assets/music", StaticFiles(directory=MUSIC_DIR), name="dance_music")

@app.get("/api/health")
async def health():
    return {"status": "ok"}


# ── Register API routers (BEFORE the catch-all frontend route) ──
app.include_router(upload.router, prefix="/api", tags=["upload"])
app.include_router(remove_bg.router, prefix="/api", tags=["background-removal"])
app.include_router(try_on.router, prefix="/api", tags=["virtual-try-on"])
app.include_router(compose.router, prefix="/api", tags=["image-composition"])
app.include_router(jimeng.router, prefix="/api", tags=["jimeng-compose"])
app.include_router(text_template.router, prefix="/api", tags=["text-template"])
app.include_router(metrics.router, prefix="/api", tags=["metrics"])
app.include_router(dance_video.router, prefix="/api", tags=["dance-video"])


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

    # Catch-all: serve SPA index.html for non-API, non-static paths
    @app.api_route("/{full_path:path}", methods=["GET"], include_in_schema=False)
    async def serve_frontend(full_path: str):
        """Serve frontend SPA - try exact file first, then fallback to index.html."""
        # Skip API and existing mount paths
        if full_path.startswith(("api/", "uploads/", "outputs/", "assets/", "_next/", "fonts/")):
            return JSONResponse(status_code=404, content={"detail": "Not found"})

        # Try exact file (e.g., favicon.ico, file.svg)
        file_path = os.path.join(FRONTEND_DIR, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)

        # Fallback to index.html (SPA)
        index_path = os.path.join(FRONTEND_DIR, "index.html")
        if os.path.isfile(index_path):
            return FileResponse(index_path, media_type="text/html")

        return JSONResponse(status_code=404, content={"detail": "Not found"})

    print(f"[startup] Frontend static files served from: {FRONTEND_DIR}")
else:
    print(f"[startup] Frontend not found at {FRONTEND_DIR}, run 'cd frontend && npm run build' first")
