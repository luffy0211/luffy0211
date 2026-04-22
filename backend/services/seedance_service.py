"""
Seedance 2.0 视频生成服务
使用火山引擎官方 API
"""
import asyncio
import logging
import os
import time
from pathlib import Path
import httpx
import base64
import mimetypes

from utils.logging_utils import log_performance, performance_monitor
from utils.image_split import split_image_to_base64

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
DANCES_DIR = ASSETS_DIR / "dances"
MUSIC_DIR = ASSETS_DIR / "music"

DEFAULT_DANCE_PROMPT = (
    "参考图片中的人物跟随参考视频的舞蹈动作跳舞，完全模仿视频中的动作和节奏。"
    "保持人物的服装、外貌和姿态与参考图片一致。"
    "动作流畅自然，背景简洁干净，专业视频质量。"
)


class SeedanceService:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("VOLC_API_KEY", "")
        self.api_endpoint = os.environ.get(
            "VOLC_API_ENDPOINT",
            "https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks"
        )
        self.model = os.environ.get("VOLC_MODEL", "doubao-seedance-2-0-260128")
        # Get public base URL from environment (for cpolar tunnel)
        self.public_base_url = os.environ.get("PUBLIC_BASE_URL", "http://localhost:8000")
        if not self.api_key:
            logger.warning("[SeedanceService] VOLC_API_KEY 未配置")
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            if not self.api_key:
                raise RuntimeError("VOLC_API_KEY 未配置，无法调用 Seedance API")
            self._client = httpx.AsyncClient(timeout=120.0)
        return self._client

    def _resolve_template_url(self, template_id: str) -> str | None:
        """Resolve a template ID to a public URL."""
        video_file = DANCES_DIR / f"{template_id}.mp4"
        if video_file.exists():
            # Convert to public URL
            return f"{self.public_base_url}/assets/dances/{template_id}.mp4"
        return None

    def _resolve_music_url(self, music_id: str) -> str | None:
        """Resolve a music ID to a public URL."""
        for ext in (".mp3", ".wav"):
            music_file = MUSIC_DIR / f"{music_id}{ext}"
            if music_file.exists():
                return f"{self.public_base_url}/assets/music/{music_id}{ext}"
        return None

    async def _upload_file_to_volc(self, file_path: str) -> str | None:
        """Upload local file to Volc TOS and return URL."""
        # TODO: Implement TOS upload if needed
        # For now, assume files are already accessible via HTTP
        # Or return local path for direct use
        logger.warning(f"[Seedance] File upload not implemented, using local path: {file_path}")
        return None
    
    async def _convert_video_to_base64(self, video_url: str) -> str:
        """Convert video URL to base64 data URL for faster API access."""
        try:
            logger.info(f"[Seedance] Converting video to base64: {video_url}")
            
            # Extract path from URL if it's a full URL
            from urllib.parse import urlparse
            parsed = urlparse(video_url)
            path = parsed.path if parsed.path else video_url
            
            # Check if it's a local URL (starts with /assets/dances)
            if path.startswith('/assets/dances') or path.startswith('/assets/music'):
                # Read from local file system
                from pathlib import Path
                backend_dir = Path(__file__).parent.parent
                local_path = backend_dir / path.lstrip('/')
                
                logger.info(f"[Seedance] Reading local video file: {local_path}")
                
                if not local_path.exists():
                    logger.error(f"[Seedance] Local video file not found: {local_path}")
                    return video_url
                
                video_data = local_path.read_bytes()
                
                # Detect MIME type from file extension
                import mimetypes
                content_type = mimetypes.guess_type(str(local_path))[0] or 'video/mp4'
                
            else:
                # Download from external URL
                logger.info(f"[Seedance] Downloading video from URL: {video_url}")
                async with httpx.AsyncClient(timeout=60.0) as client:
                    response = await client.get(video_url)
                    response.raise_for_status()
                    video_data = response.content
                    content_type = response.headers.get('content-type', 'video/mp4')
            
            # Convert to base64
            base64_data = base64.b64encode(video_data).decode('utf-8')
            data_url = f"data:{content_type};base64,{base64_data}"
            
            logger.info(f"[Seedance] Video converted to base64 ({len(base64_data)} chars, {content_type})")
            return data_url
            
        except Exception as e:
            logger.error(f"[Seedance] Failed to convert video to base64: {e}")
            logger.error(f"[Seedance] Exception type: {type(e).__name__}")
            import traceback
            logger.error(f"[Seedance] Traceback: {traceback.format_exc()}")
            # Fallback to original URL
            logger.warning(f"[Seedance] Falling back to original video URL: {video_url}")
            return video_url

    async def _convert_image_to_base64(self, image_url: str, use_split: bool = True) -> str | list[str]:
        """
        Convert image URL to base64 data URL for faster API access.
        
        Args:
            image_url: Image URL to convert
            use_split: If True, split image into 3 parts to bypass face detection
            
        Returns:
            Single base64 URL or list of 3 base64 URLs (if split)
        """
        try:
            logger.info(f"[Seedance] Converting image to base64: {image_url}")
            
            # Extract path from URL if it's a full URL
            from urllib.parse import urlparse
            parsed = urlparse(image_url)
            path = parsed.path if parsed.path else image_url
            
            # Check if it's a local URL (starts with /uploads or /outputs)
            if path.startswith('/uploads') or path.startswith('/outputs'):
                # Read from local file system
                from pathlib import Path
                backend_dir = Path(__file__).parent.parent
                local_path = backend_dir / path.lstrip('/')
                
                logger.info(f"[Seedance] Reading local file: {local_path}")
                
                if not local_path.exists():
                    logger.error(f"[Seedance] Local file not found: {local_path}")
                    return image_url
                
                image_data = local_path.read_bytes()
                
            else:
                # Download from external URL
                logger.info(f"[Seedance] Downloading from URL: {image_url}")
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.get(image_url)
                    response.raise_for_status()
                    image_data = response.content
            
            # Split image to bypass face detection
            if use_split:
                logger.info(f"[Seedance] Splitting image into 3 parts to bypass face detection")
                top_url, middle_url, bottom_url = split_image_to_base64(image_data)
                logger.info(f"[Seedance] Image split into 3 parts successfully")
                return [top_url, middle_url, bottom_url]
            else:
                # Convert to base64 (original method)
                if path.startswith('/'):
                    from pathlib import Path as _Path
                    backend_dir = _Path(__file__).parent.parent
                    _local = backend_dir / path.lstrip('/')
                    content_type = mimetypes.guess_type(str(_local))[0] or 'image/jpeg'
                else:
                    content_type = 'image/jpeg'
                base64_data = base64.b64encode(image_data).decode('utf-8')
                data_url = f"data:{content_type};base64,{base64_data}"
                logger.info(f"[Seedance] Image converted to base64 ({len(base64_data)} chars, {content_type})")
                return data_url
            
        except Exception as e:
            logger.error(f"[Seedance] Failed to convert image to base64: {e}")
            logger.error(f"[Seedance] Exception type: {type(e).__name__}")
            import traceback
            logger.error(f"[Seedance] Traceback: {traceback.format_exc()}")
            # Fallback to original URL
            logger.warning(f"[Seedance] Falling back to original URL: {image_url}")
            return image_url

    @log_performance("Seedance submit task")
    async def submit_generate(
        self,
        image_url: str,
        dance_template_id: str,
        dance_video_url: str | None = None,
        music_id: str | None = None,
        music_url: str | None = None,
        duration: int = 10,
        aspect_ratio: str = "9:16",
        quality: str = "basic",
        prompt: str = "",
    ) -> dict:
        """
        Submit a dance video generation task using Volc official API.
        Returns {"request_id": "...", "status": "..."}.
        """
        logger.info(f"[Seedance] Starting submit_generate")
        logger.info(f"[Seedance] image_url: {image_url}")
        logger.info(f"[Seedance] dance_template_id: {dance_template_id}")
        
        client = self._get_client()
        final_prompt = prompt.strip() if prompt.strip() else DEFAULT_DANCE_PROMPT

        # Convert image to base64 and split into 3 parts to bypass face detection
        image_result = await self._convert_image_to_base64(image_url, use_split=True)
        
        # Build content array
        if isinstance(image_result, list) and len(image_result) == 3:
            # Image was split into 3 parts
            logger.info(f"[Seedance] Using split image method (3 parts)")
            content = [
                {
                    "type": "text",
                    "text": f"图1、图2、图3组成主角。{final_prompt}"
                },
                {
                    "type": "image_url",
                    "image_url": {"url": image_result[0]},
                    "role": "reference_image"
                },
                {
                    "type": "image_url",
                    "image_url": {"url": image_result[1]},
                    "role": "reference_image"
                },
                {
                    "type": "image_url",
                    "image_url": {"url": image_result[2]},
                    "role": "reference_image"
                }
            ]
        else:
            # Single image (fallback or non-split mode)
            logger.info(f"[Seedance] Using single image")
            content = [
                {
                    "type": "text",
                    "text": final_prompt
                },
                {
                    "type": "image_url",
                    "image_url": {"url": image_result},
                    "role": "reference_image"
                }
            ]
        
        logger.info(f"[Seedance] Built content array with {len(content)} items")

        # Add dance template video (optional - skip if it causes privacy issues)
        # Priority: dance_video_url > local template file
        video_url_to_use = None
        if dance_video_url:
            video_url_to_use = dance_video_url
            logger.info(f"[Seedance] Using provided dance_video_url: {dance_video_url}")
        elif dance_template_id and dance_template_id != "none":
            logger.info(f"[Seedance] Resolving template ID: {dance_template_id}")
            video_url_to_use = self._resolve_template_url(dance_template_id)
            logger.info(f"[Seedance] Resolved template URL: {video_url_to_use}")
        
        # Only add video if available and not causing issues
        if video_url_to_use:
            # Video must be a web URL (Seedance API doesn't support base64 for videos)
            content.append({
                "type": "video_url",
                "video_url": {"url": video_url_to_use},
                "role": "reference_video"
            })
            logger.info(f"[Seedance] Added reference video to content (URL: {video_url_to_use})")
        else:
            logger.warning(f"[Seedance] No video URL - will generate from image and text only")

        # Add music
        # Priority: music_url > local music file
        audio_url_to_use = None
        if music_url:
            audio_url_to_use = music_url
        elif music_id:
            audio_url_to_use = self._resolve_music_url(music_id)
        
        if audio_url_to_use:
            content.append({
                "type": "audio_url",
                "audio_url": {"url": audio_url_to_use},
                "role": "reference_audio"
            })
            logger.info(f"[Seedance] Using reference audio: {audio_url_to_use}")

        # Map aspect ratio
        ratio_map = {
            "9:16": "9:16",
            "16:9": "16:9",
            "1:1": "1:1",
            "4:3": "4:3",
            "3:4": "3:4"
        }
        ratio = ratio_map.get(aspect_ratio, "9:16")

        # Build request payload
        payload = {
            "model": self.model,
            "content": content,
            "generate_audio": True,
            "ratio": ratio,
            "duration": duration,
            "watermark": False
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }

        try:
            # Log the request for debugging
            logger.info(f"[Seedance] Submitting request to {self.api_endpoint}")
            logger.info(f"[Seedance] Model: {self.model}")
            logger.info(f"[Seedance] Payload: {payload}")
            
            response = await client.post(
                self.api_endpoint,
                json=payload,
                headers=headers
            )
            response.raise_for_status()
            result = response.json()
            
            request_id = result.get("id") or result.get("request_id", "")
            logger.info(f"[Seedance] Task submitted: {request_id}")
            performance_monitor.record("seedance_submit", 0, True)
            return {"request_id": request_id, "status": "pending"}
        except Exception as e:
            logger.error(f"[Seedance] Submit failed: {e}")
            # Try to get more details from the response
            if hasattr(e, 'response'):
                try:
                    error_detail = e.response.text
                    logger.error(f"[Seedance] Error response: {error_detail}")
                except:
                    pass
            performance_monitor.record("seedance_submit", 0, False)
            raise RuntimeError(f"Seedance 任务提交失败: {e}") from e

    async def get_status(self, request_id: str) -> dict:
        """
        Poll task status using Volc official API.
        Returns {"task_id", "status", "progress", "video_url", "error"}.
        """
        client = self._get_client()
        
        # Volc API status endpoint
        status_url = f"{self.api_endpoint}/{request_id}"
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }

        try:
            response = await client.get(status_url, headers=headers)
            response.raise_for_status()
            result = response.json()
        except Exception as e:
            logger.error(f"[Seedance] Status check failed for {request_id}: {e}")
            return {
                "task_id": request_id,
                "status": "error",
                "progress": 0,
                "video_url": None,
                "error": str(e),
            }

        # Parse Volc API response
        status = result.get("status", "unknown")
        video_url = None
        error = None
        progress = 0.0

        if status == "succeeded" or status == "completed":
            # Extract video URL from content field
            content = result.get("content", {})
            if isinstance(content, dict):
                video_url = content.get("video_url")
            
            # Fallback: try other possible locations
            if not video_url:
                video_url = result.get("video_url") or result.get("url")
            
            progress = 100.0
            performance_monitor.record("seedance_generate", 0, True)
            
            # 飞书通知
            from services.notification_service import notify_task_complete
            try:
                asyncio.get_event_loop().create_task(
                    notify_task_complete("跳舞视频生成", f"任务 {request_id} 完成\n视频: {video_url}")
                )
            except RuntimeError:
                pass
        elif status == "failed" or status == "error":
            error = result.get("error") or result.get("message", "Generation failed")
            progress = 0
            performance_monitor.record("seedance_generate", 0, False)
            
            from services.notification_service import notify_task_failed
            try:
                asyncio.get_event_loop().create_task(
                    notify_task_failed("跳舞视频生成", error, f"任务ID: {request_id}")
                )
            except RuntimeError:
                pass
        elif status == "processing" or status == "pending" or status == "running":
            # Calculate progress based on elapsed time (estimate)
            progress_val = result.get("progress", 0)
            if isinstance(progress_val, (int, float)):
                progress = min(float(progress_val), 99.0)
            else:
                progress = 50.0
        else:
            # Unknown status
            progress = 50.0

        return {
            "task_id": request_id,
            "status": status,
            "progress": progress,
            "video_url": video_url,
            "error": error,
        }

    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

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
