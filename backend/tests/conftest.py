"""
conftest.py — shared fixtures for backend tests.
Uses a lightweight mock for RembgService to avoid GPU dependency.
"""
import os
import sys
import pytest

# Ensure backend is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from unittest.mock import MagicMock, AsyncMock


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture()
def mock_rembg():
    """A lightweight mock of RembgService (no GPU needed)."""
    svc = MagicMock()
    svc.remove_background.return_value = b"\x89PNG_mock_transparent"
    svc.remove_background_bria.return_value = b"\x89PNG_mock_bria"
    svc.async_remove_background = AsyncMock(return_value=b"\x89PNG_mock_transparent")
    svc.async_remove_background_bria = AsyncMock(return_value=b"\x89PNG_mock_bria")
    return svc


@pytest.fixture()
def app(mock_rembg, tmp_path):
    """Create a FastAPI test app with mocked services."""
    # Patch env so lifespan doesn't load real models
    os.environ.setdefault("GEMINI_API_KEY", "test-key")

    # We need to patch the lifespan to skip model loading
    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles

    upload_dir = tmp_path / "uploads"
    output_dir = tmp_path / "outputs"
    upload_dir.mkdir()
    output_dir.mkdir()

    # Import routers
    from routers import upload, remove_bg, dance_video, text_template, compose

    test_app = FastAPI()

    # Mount static dirs
    test_app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")
    test_app.mount("/outputs", StaticFiles(directory=str(output_dir)), name="outputs")

    # Register routers
    test_app.include_router(upload.router, prefix="/api")
    test_app.include_router(remove_bg.router, prefix="/api")
    test_app.include_router(dance_video.router, prefix="/api")

    # Inject mock rembg
    test_app.state.rembg = mock_rembg

    # Override dirs used by upload and remove_bg routers
    upload.UPLOAD_DIR = str(upload_dir)
    upload.OUTPUT_DIR = str(output_dir)
    remove_bg.OUTPUT_DIR = str(output_dir)

    return test_app


@pytest.fixture()
def client(app):
    """httpx AsyncClient for the test app."""
    from httpx import AsyncClient, ASGITransport
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
