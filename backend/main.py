import os
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# 加载 .env（优先 backend/.env，其次项目根 .env）
load_dotenv(Path(__file__).resolve().parent / ".env")
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from routers import remove_bg, try_on, compose, upload, jimeng


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: preload lightweight models
    from services.rembg_service import RembgService
    app.state.rembg = RembgService()
    print("[startup] rembg model loaded")

    # Check Kling API keys
    ak = os.environ.get("KLING_ACCESS_KEY", "")
    sk = os.environ.get("KLING_SECRET_KEY", "")
    if not ak or not sk or ak.startswith("your_"):
        print("[warning] KLING_ACCESS_KEY / KLING_SECRET_KEY 未配置，虚拟试穿功能不可用")
    else:
        print("[startup] Kling API 密钥已加载")

    # Check Volc/Jimeng API keys
    vak = os.environ.get("VOLC_ACCESS_KEY", "")
    vsk = os.environ.get("VOLC_SECRET_KEY", "")
    if not vak or not vsk:
        print("[warning] VOLC_ACCESS_KEY / VOLC_SECRET_KEY 未配置，即梦场景合成不可用")
    else:
        print("[startup] 即梦 API 密钥已加载")

    yield

    print("[shutdown] cleaning up")


app = FastAPI(title="E-Commerce Image Optimizer", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc), "type": type(exc).__name__},
    )


# Serve generated outputs and uploaded files
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")

app.include_router(upload.router, prefix="/api", tags=["upload"])
app.include_router(remove_bg.router, prefix="/api", tags=["background-removal"])
app.include_router(try_on.router, prefix="/api", tags=["virtual-try-on"])
app.include_router(compose.router, prefix="/api", tags=["image-composition"])
app.include_router(jimeng.router, prefix="/api", tags=["jimeng-compose"])


@app.get("/api/health")
async def health():
    return {"status": "ok"}
