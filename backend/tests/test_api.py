"""
test_api.py — Integration tests for core API endpoints.
Tests upload, remove-bg, and split-scene functionality.
"""
import io
import os
import pytest
from PIL import Image


def _make_jpeg(width=100, height=100, color=(255, 0, 0)):
    """Create a minimal valid JPEG in memory."""
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf


def _make_png(width=100, height=100, color=(0, 0, 255, 255)):
    """Create a minimal valid PNG (with alpha) in memory."""
    img = Image.new("RGBA", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ── Upload endpoint ──

@pytest.mark.anyio
async def test_upload_returns_url_and_id(client):
    resp = await client.post(
        "/api/upload",
        files={"file": ("test.jpg", _make_jpeg(), "image/jpeg")},
        params={"category": "skus"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "id" in data
    assert data["url"].startswith("/uploads/skus/")
    assert data["url"].endswith(".jpg")


@pytest.mark.anyio
async def test_upload_png(client):
    resp = await client.post(
        "/api/upload",
        files={"file": ("test.png", _make_png(), "image/png")},
        params={"category": "models"},
    )
    assert resp.status_code == 200
    assert resp.json()["url"].startswith("/uploads/models/")


@pytest.mark.anyio
async def test_upload_webp(client):
    img = Image.new("RGB", (50, 50), (0, 255, 0))
    buf = io.BytesIO()
    img.save(buf, format="WEBP")
    buf.seek(0)
    resp = await client.post(
        "/api/upload",
        files={"file": ("photo.webp", buf, "image/webp")},
        params={"category": "backgrounds"},
    )
    assert resp.status_code == 200
    assert ".webp" in resp.json()["url"]


@pytest.mark.anyio
async def test_upload_invalid_category(client):
    resp = await client.post(
        "/api/upload",
        files={"file": ("test.jpg", _make_jpeg(), "image/jpeg")},
        params={"category": "hacked"},
    )
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_upload_file_too_large(client):
    large_data = b"\xff\xd8\xff\xe0" + b"\x00" * (11 * 1024 * 1024)
    resp = await client.post(
        "/api/upload",
        files={"file": ("big.jpg", io.BytesIO(large_data), "image/jpeg")},
        params={"category": "skus"},
    )
    assert resp.status_code == 413


@pytest.mark.anyio
async def test_upload_preserves_original_filename(client):
    resp = await client.post(
        "/api/upload",
        files={"file": ("my-photo-2024.jpg", _make_jpeg(), "image/jpeg")},
        params={"category": "skus"},
    )
    assert resp.status_code == 200
    assert resp.json()["filename"] == "my-photo-2024.jpg"


# ── Remove-bg endpoint ──

@pytest.mark.anyio
async def test_remove_bg_returns_png_url(client):
    resp = await client.post(
        "/api/remove-bg",
        files={"file": ("photo.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "id" in data
    assert data["url"].endswith("_nobg.png")


@pytest.mark.anyio
async def test_remove_bg_with_png_input(client):
    resp = await client.post(
        "/api/remove-bg",
        files={"file": ("photo.png", _make_png(), "image/png")},
    )
    assert resp.status_code == 200
    assert "_nobg.png" in resp.json()["url"]


# ── Upload file actually written to disk ──

@pytest.mark.anyio
async def test_upload_file_exists_on_disk(client, tmp_path):
    resp = await client.post(
        "/api/upload",
        files={"file": ("disk-test.jpg", _make_jpeg(), "image/jpeg")},
        params={"category": "skus"},
    )
    assert resp.status_code == 200
    url = resp.json()["url"]
    filename = os.path.basename(url)
    filepath = tmp_path / "uploads" / "skus" / filename
    assert filepath.exists()


@pytest.mark.anyio
async def test_remove_bg_file_exists_on_disk(client, tmp_path):
    resp = await client.post(
        "/api/remove-bg",
        files={"file": ("bg-test.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert resp.status_code == 200
    url = resp.json()["url"]
    filename = os.path.basename(url)
    filepath = tmp_path / "outputs" / filename
    assert filepath.exists()


# ── Multiple uploads produce unique IDs ──

@pytest.mark.anyio
async def test_upload_unique_ids(client):
    ids = set()
    for i in range(3):
        resp = await client.post(
            "/api/upload",
            files={"file": (f"img{i}.jpg", _make_jpeg(), "image/jpeg")},
            params={"category": "skus"},
        )
        assert resp.status_code == 200
        ids.add(resp.json()["id"])
    assert len(ids) == 3
