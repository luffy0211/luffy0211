import sys
import types
import importlib

import pytest

publish_note_module = importlib.import_module("jvlang.agent_rpc.rpc_publish_note")


class _FakeResponse:
    status_code = 200
    headers = {"Content-Type": "image/png"}

    def iter_content(self, chunk_size=1024):
        yield b"fake-image-bytes"


@pytest.mark.asyncio
async def test_rpc_publish_note_downloads_remote_images(monkeypatch, tmp_path):
    captured = {}

    def fake_get(url, timeout, stream):
        captured["url"] = url
        captured["timeout"] = timeout
        captured["stream"] = stream
        return _FakeResponse()

    def fake_crop(src, dst):
        captured.setdefault("cropped_sources", []).append(src)
        return src

    async def fake_publish_note(**kwargs):
        captured["publish_kwargs"] = kwargs
        return {"success": True, "url": "https://example.test/note"}

    image_utils = types.ModuleType("jvlang.ai.image_utils")
    image_utils.crop_to_3x4 = fake_crop
    publisher = types.ModuleType("jvlang.uploader.xhs_note_publisher")
    publisher.publish_note = fake_publish_note
    real_publisher = importlib.import_module("jvlang.uploader.xhs_note_publisher")

    monkeypatch.setattr(publish_note_module, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(publish_note_module, "_load_publish_note", lambda: fake_publish_note)
    monkeypatch.setattr("requests.get", fake_get)
    monkeypatch.setattr(real_publisher, "publish_note", fake_publish_note)
    monkeypatch.setitem(sys.modules, "jvlang.ai.image_utils", image_utils)
    monkeypatch.setitem(sys.modules, "jvlang.uploader.xhs_note_publisher", publisher)
    monkeypatch.setitem(sys.modules, "uploader.xhs_note_publisher", publisher)

    result = await publish_note_module.rpc_publish_note(
        {
            "title": "Title",
            "content": "Content",
            "tags": ["tag"],
            "images": ["https://cdn.example.test/generated.png"],
            "dry_run": True,
        }
    )

    assert result["success"] is True
    assert captured["url"] == "https://cdn.example.test/generated.png"
    assert captured["stream"] is True
    assert captured["publish_kwargs"]["images"]
    assert captured["publish_kwargs"]["images"][0].startswith(str(tmp_path))


def test_filter_kwargs_keeps_publish_note_compatible_with_old_signature():
    async def old_publish_note(title, content, images):
        return {"success": True}

    filtered = publish_note_module._filter_kwargs(
        old_publish_note,
        {
            "title": "Title",
            "content": "Content",
            "images": ["a.jpg"],
            "browser_mode": "foreground",
        },
    )

    assert filtered == {
        "title": "Title",
        "content": "Content",
        "images": ["a.jpg"],
    }
