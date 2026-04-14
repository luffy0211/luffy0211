"""
Seedance 2.0 视频生成服务
封装 seedance-2-api 库，提供跳舞视频生成能力
"""
import asyncio
import logging
import os
import time
from pathlib import Path

from seedance_api import SeedanceAPI

from utils.logging_utils import log_performance, performance_monitor

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
DANCES_DIR = ASSETS_DIR / "dances"
MUSIC_DIR = ASSETS_DIR / "music"

DEFAULT_DANCE_PROMPT = (
    "A cute child dancing happily and energetically, wearing the exact outfit "
    "shown in @image1. The child performs the exact dance moves from the reference "
    "video with fluid, natural motion. Bright, cheerful studio lighting, clean "
    "background, professional children's fashion video quality, smooth camera tracking."
)


class SeedanceService:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("MUAPI_API_KEY", "")
        if not self.api_key:
            logger.warning("[SeedanceService] MUAPI_API_KEY 未配置")
        self._api: SeedanceAPI | None = None

    def _get_client(self) -> SeedanceAPI:
        if self._api is None:
            if not self.api_key:
                raise RuntimeError("MUAPI_API_KEY 未配置，无法调用 Seedance API")
            self._api = SeedanceAPI(api_key=self.api_key)
        return self._api

    def _resolve_template_url(self, template_id: str) -> str | None:
        """Resolve a template ID to a local file path or URL."""
        video_file = DANCES_DIR / f"{template_id}.mp4"
        if video_file.exists():
            return str(video_file)
        return None

    def _resolve_music_url(self, music_id: str) -> str | None:
        """Resolve a music ID to a local file path or URL."""
        for ext in (".mp3", ".wav"):
            music_file = MUSIC_DIR / f"{music_id}{ext}"
            if music_file.exists():
                return str(music_file)
        return None

    @log_performance("Seedance submit task")
    async def submit_generate(
        self,
        image_url: str,
        dance_template_id: str,
        music_id: str | None = None,
        duration: int = 10,
        aspect_ratio: str = "9:16",
        quality: str = "basic",
        prompt: str = "",
    ) -> dict:
        """
        Submit a dance video generation task.
        Returns {"request_id": "...", "status": "..."}.
        """
        api = self._get_client()
        final_prompt = prompt.strip() if prompt.strip() else DEFAULT_DANCE_PROMPT

        images_list = [image_url]
        video_files = []
        audio_files = []

        # Resolve dance template
        template_path = self._resolve_template_url(dance_template_id)
        if template_path:
            uploaded = await asyncio.get_event_loop().run_in_executor(
                None, api.upload_file, template_path
            )
            video_url = uploaded.get("url") or uploaded.get("file_url")
            if video_url:
                video_files.append(video_url)
        else:
            logger.warning(f"Dance template '{dance_template_id}' not found locally, skipping video reference")

        # Resolve music
        if music_id:
            music_path = self._resolve_music_url(music_id)
            if music_path:
                uploaded = await asyncio.get_event_loop().run_in_executor(
                    None, api.upload_file, music_path
                )
                audio_url = uploaded.get("url") or uploaded.get("file_url")
                if audio_url:
                    audio_files.append(audio_url)
            else:
                logger.warning(f"Music '{music_id}' not found locally, skipping audio reference")

        # Choose endpoint based on available references
        if video_files or audio_files:
            result = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: api.omni_reference(
                    prompt=final_prompt,
                    images_list=images_list,
                    video_files=video_files or None,
                    audio_files=audio_files or None,
                    aspect_ratio=aspect_ratio,
                    duration=duration,
                    quality=quality,
                ),
            )
        else:
            result = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: api.image_to_video(
                    prompt=final_prompt,
                    images_list=images_list,
                    aspect_ratio=aspect_ratio,
                    duration=duration,
                    quality=quality,
                ),
            )

        request_id = result.get("request_id") or result.get("id", "")
        logger.info(f"[Seedance] Task submitted: {request_id}")
        performance_monitor.record("seedance_submit", 0, True)
        return {"request_id": request_id, "status": "pending"}

    async def get_status(self, request_id: str) -> dict:
        """
        Poll task status.
        Returns {"task_id", "status", "progress", "video_url", "error"}.
        """
        api = self._get_client()
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None, api.get_result, request_id
            )
        except Exception as e:
            logger.error(f"[Seedance] Status check failed for {request_id}: {e}")
            return {
                "task_id": request_id,
                "status": "error",
                "progress": 0,
                "video_url": None,
                "error": str(e),
            }

        status = result.get("status", "unknown")
        video_url = None
        error = None

        if status == "completed":
            outputs = result.get("outputs", [])
            video_url = outputs[0] if outputs else result.get("url")
            progress = 100.0
            performance_monitor.record("seedance_generate", 0, True)
        elif status == "failed":
            error = result.get("error", "Generation failed")
            progress = 0
            performance_monitor.record("seedance_generate", 0, False)
        else:
            progress_val = result.get("progress", 0)
            if isinstance(progress_val, (int, float)):
                progress = min(float(progress_val), 99.0)
            else:
                progress = 50.0

        return {
            "task_id": request_id,
            "status": status,
            "progress": progress,
            "video_url": video_url,
            "error": error,
        }

    def list_templates(self) -> list[dict]:
        """List available dance templates from assets/dances/."""
        templates = []
        if not DANCES_DIR.exists():
            return templates

        for f in sorted(DANCES_DIR.iterdir()):
            if f.suffix.lower() == ".mp4":
                tid = f.stem
                # Look for a thumbnail
                thumb = DANCES_DIR / f"{tid}.jpg"
                preview = f"/assets/dances/{tid}.jpg" if thumb.exists() else f"/assets/dances/{tid}.mp4"
                templates.append({
                    "id": tid,
                    "name": tid.replace("_", " ").replace("-", " ").title(),
                    "preview_url": preview,
                    "video_url": f"/assets/dances/{tid}.mp4",
                    "duration": 10.0,
                    "description": "",
                })
        return templates

    def list_music(self) -> list[dict]:
        """List available music from assets/music/."""
        items = []
        if not MUSIC_DIR.exists():
            return items

        for f in sorted(MUSIC_DIR.iterdir()):
            if f.suffix.lower() in (".mp3", ".wav"):
                mid = f.stem
                items.append({
                    "id": mid,
                    "name": mid.replace("_", " ").replace("-", " ").title(),
                    "url": f"/assets/music/{f.name}",
                    "duration": 15.0,
                    "description": "",
                })
        return items
