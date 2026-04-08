import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# 加载项目根目录 .env（backend/../.env）
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routers import remove_bg, try_on, generate_bg, compose, upload


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: preload lightweight models
    from services.rembg_service import RembgService
    app.state.rembg = RembgService()
    print("[startup] rembg model loaded")

    # Flux loaded lazily on first request (heavy model)
    app.state.flux = None

    yield

    # Shutdown
    print("[shutdown] cleaning up")


app = FastAPI(title="E-Commerce Image Optimizer", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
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
app.include_router(generate_bg.router, prefix="/api", tags=["background-generation"])
app.include_router(compose.router, prefix="/api", tags=["image-composition"])


@app.get("/api/health")
async def health():
    return {"status": "ok"}
