"""FFmpeg 视频合成 — 多分镜叠配音 + concat 成完整 mp4。

依赖：系统级 ffmpeg 二进制（`apt install ffmpeg` 或 Windows 手动加 PATH）。
不依赖 ffmpeg-python，直接用 subprocess.run 调用。
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
import tempfile

import httpx

logger = logging.getLogger(__name__)

# 单次 HTTP 下载超时（秒）
_DOWNLOAD_TIMEOUT = 120


def is_ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


async def compose_storyboard(
    scenes: list[dict],
    output_path: str,
    task_id: int,
) -> None:
    """合成分镜视频到 output_path。

    scenes 每项格式:
      {
        "idx": int,
        "video_url": str,    # Seedance 视频 URL（需下载）
        "audio_path": str,   # 本地 mp3 绝对路径（可选，没有则只拼视频）
      }
    """
    if not is_ffmpeg_available():
        raise RuntimeError(
            "ffmpeg 未找到，请在服务器上执行 `apt install ffmpeg`（Linux）"
            " 或将 ffmpeg.exe 加入 PATH（Windows）"
        )
    return await asyncio.to_thread(_do_compose, scenes, output_path, task_id)


def _do_compose(scenes: list[dict], output_path: str, task_id: int) -> None:
    """同步执行：下载 → overlay → concat。在线程池里运行。"""
    tmpdir = tempfile.mkdtemp(prefix=f"compose_{task_id}_")
    try:
        mixed_paths: list[str] = []
        for s in scenes:
            idx = s["idx"]
            video_url = s.get("video_url")
            audio_path = s.get("audio_path")  # 本地 mp3，可为空

            if not video_url:
                logger.warning("[compose] scene %d 无 video_url，跳过", idx)
                continue

            # 下载视频到本地
            video_local = os.path.join(tmpdir, f"scene_{idx}_video.mp4")
            _download(video_url, video_local)

            if audio_path and os.path.exists(audio_path):
                # 叠加配音
                mixed = os.path.join(tmpdir, f"scene_{idx}_mixed.mp4")
                _run_ffmpeg([
                    "ffmpeg", "-y",
                    "-i", video_local,
                    "-i", audio_path,
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-shortest",
                    mixed,
                ])
                mixed_paths.append(mixed)
            else:
                mixed_paths.append(video_local)

        if not mixed_paths:
            raise RuntimeError("没有可合成的分镜视频")

        # 写 concat list
        concat_list = os.path.join(tmpdir, "concat.txt")
        with open(concat_list, "w", encoding="utf-8") as f:
            for p in mixed_paths:
                # ffmpeg concat 需要绝对路径，单引号包裹
                f.write(f"file '{p}'\n")

        # concat 成最终 mp4
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_list,
            "-c", "copy",
            output_path,
        ])
        logger.info("[compose] task=%s 合成完成: %s", task_id, output_path)

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _download(url: str, dest: str) -> None:
    with httpx.Client(timeout=_DOWNLOAD_TIMEOUT, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
    with open(dest, "wb") as f:
        f.write(r.content)
    logger.debug("[compose] 下载完成: %s -> %s (%d bytes)", url, dest, len(r.content))


def _run_ffmpeg(args: list[str]) -> None:
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg 失败 (code={result.returncode}): {result.stderr[-500:]}"
        )
