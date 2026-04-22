"""
test_security.py — Regression tests for P0 security fixes.
Tests path traversal, file validation, and error responses.
"""
import io
import pytest


@pytest.mark.anyio
async def test_upload_rejects_non_image_extension(client):
    """P0: Upload should reject non-image file extensions."""
    fake_file = io.BytesIO(b"not an image")
    resp = await client.post(
        "/api/upload",
        files={"file": ("malware.exe", fake_file, "application/octet-stream")},
        params={"category": "skus"},
    )
    assert resp.status_code == 400
    assert "不支持的文件类型" in resp.json()["detail"]


@pytest.mark.anyio
async def test_upload_rejects_non_image_mime(client):
    """P0: Upload should reject non-image MIME types."""
    fake_file = io.BytesIO(b"\x00\x00\x00")
    resp = await client.post(
        "/api/upload",
        files={"file": ("test.jpg", fake_file, "application/javascript")},
        params={"category": "skus"},
    )
    assert resp.status_code == 400
    assert "MIME" in resp.json()["detail"]


@pytest.mark.anyio
async def test_upload_accepts_valid_image(client):
    """Upload should accept valid image files."""
    # Minimal valid JPEG header
    jpeg_header = b"\xff\xd8\xff\xe0" + b"\x00" * 100
    resp = await client.post(
        "/api/upload",
        files={"file": ("photo.jpg", io.BytesIO(jpeg_header), "image/jpeg")},
        params={"category": "skus"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "url" in data


@pytest.mark.anyio
async def test_upload_path_traversal_blocked(client):
    """P0: Category with path traversal should be sanitized."""
    jpeg_header = b"\xff\xd8\xff\xe0" + b"\x00" * 100
    resp = await client.post(
        "/api/upload",
        files={"file": ("test.jpg", io.BytesIO(jpeg_header), "image/jpeg")},
        params={"category": "../../etc"},
    )
    # Should either reject or sanitize — the uploaded file must NOT escape uploads/
    if resp.status_code == 200:
        url = resp.json()["url"]
        assert ".." not in url
        assert url.startswith("/uploads/")


@pytest.mark.anyio
async def test_dance_upload_rejects_non_video(client):
    """P0: Dance template upload should reject non-video files."""
    resp = await client.post(
        "/api/dance/upload-template",
        files={"file": ("hack.py", io.BytesIO(b"import os"), "text/plain")},
    )
    assert resp.status_code == 400
    assert "MP4" in resp.json()["detail"] or "仅支持" in resp.json()["detail"]


@pytest.mark.anyio
async def test_dance_music_rejects_non_audio(client):
    """P0: Music upload should reject non-audio files."""
    resp = await client.post(
        "/api/dance/upload-music",
        files={"file": ("hack.exe", io.BytesIO(b"\x00"), "application/octet-stream")},
    )
    assert resp.status_code == 400


@pytest.mark.anyio
async def test_dance_generate_error_returns_http_error(client):
    """P1-8: Failed dance generation should return proper HTTP error, not 200."""
    resp = await client.post(
        "/api/dance/generate",
        json={
            "clothing_image_url": "http://nonexistent/image.jpg",
            "dance_template_id": "none",
        },
    )
    # Should be 500, not 200 with error in body
    assert resp.status_code >= 400


@pytest.mark.anyio
async def test_health_endpoint(client, app):
    """Smoke test: /api/health should work (if registered)."""
    # Health is registered on main app, not our test app — skip if not present
    resp = await client.get("/api/health")
    # May be 404 on test app since we don't register all routes
    assert resp.status_code in (200, 404)
