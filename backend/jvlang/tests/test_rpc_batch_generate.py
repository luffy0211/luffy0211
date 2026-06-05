from pathlib import Path

from jvlang.agent_rpc.rpc_batch_generate import (
    _build_jobs,
    _find_ref_images,
    _resolve_clothing_anchors,
)


def _touch(path: Path) -> None:
    path.write_bytes(b"image")


def test_resolve_clothing_anchors_prefers_named_top_and_pants(tmp_path):
    _touch(tmp_path / "suit.jpg")
    top = tmp_path / "上衣正面.jpg"
    pants = tmp_path / "裤子.jpg"
    _touch(top)
    _touch(pants)

    resolved_top, resolved_pants, images = _resolve_clothing_anchors(str(tmp_path))

    assert resolved_top == str(top)
    assert resolved_pants == str(pants)
    assert len(images) == 3


def test_find_ref_images_accepts_single_file(tmp_path):
    ref = tmp_path / "reference.jpg"
    _touch(ref)

    assert _find_ref_images(str(ref)) == [str(ref)]


def test_build_jobs_creates_one_job_per_reference():
    jobs = _build_jobs("top.jpg", "pants.jpg", ["a.jpg", "b.jpg"])

    assert [job["name"] for job in jobs] == ["01_a", "02_b"]
    assert all(job["top"] == "top.jpg" for job in jobs)
    assert all(job["pants"] == "pants.jpg" for job in jobs)
