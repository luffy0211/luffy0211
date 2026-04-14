"""
Nano Banana Pro (Gemini 3 Pro Image) 图生图服务
通过 OpenAI 兼容的 /v1/chat/completions 端点调用
"""
import asyncio
import base64
import io
import json
import logging
import ssl
import urllib.request
import urllib.error
import http.client
import time

from utils.logging_utils import log_performance, performance_monitor

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "[官逆C]Nano banana pro(大香蕉)"


class GeminiImageService:
    def __init__(self, api_key: str, base_url: str, model: str = DEFAULT_MODEL):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        # SSL context for self-signed certs on some proxy services
        self.ssl_ctx = ssl.create_default_context()
        self.ssl_ctx.check_hostname = False
        self.ssl_ctx.verify_mode = ssl.CERT_NONE

    def _build_image_part(self, image_b64: str) -> dict:
        """Build an image_url part from base64 data."""
        # Detect format from first bytes
        raw = base64.b64decode(image_b64[:32] + "==")
        if raw[:3] == b"\xff\xd8\xff":
            mime = "image/jpeg"
        elif raw[:4] == b"\x89PNG":
            mime = "image/png"
        elif raw[:4] == b"RIFF":
            mime = "image/webp"
        else:
            mime = "image/jpeg"

        return {
            "type": "image_url",
            "image_url": {
                "url": f"data:{mime};base64,{image_b64}"
            }
        }

    def _sync_request(self, messages: list, max_tokens: int = 4096) -> dict:
        """Send a synchronous request to the API with connection retry."""
        url = f"{self.base_url}/v1/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        # Retry SSL/connection errors at the HTTP level
        last_err = None
        for http_attempt in range(3):
            try:
                req = urllib.request.Request(url, data=data, method="POST")
                req.add_header("Authorization", f"Bearer {self.api_key}")
                req.add_header("Content-Type", "application/json; charset=utf-8")

                resp = urllib.request.urlopen(req, context=self.ssl_ctx, timeout=180)
                return json.loads(resp.read().decode("utf-8"))
            except (ssl.SSLError, urllib.error.URLError, http.client.RemoteDisconnected, ConnectionResetError, OSError) as e:
                last_err = e
                logger.warning(f"HTTP connection attempt {http_attempt+1} failed: {e}")
                if http_attempt < 2:
                    time.sleep(3 + http_attempt * 2)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504):
                    last_err = e
                    logger.warning(f"HTTP {e.code} on attempt {http_attempt+1}, retrying...")
                    time.sleep(5 + http_attempt * 3)
                else:
                    raise

        raise RuntimeError(f"API 连接失败 (重试3次): {last_err}")

    @log_performance("Gemini API request")
    async def generate_image(
        self,
        prompt: str,
        ref_images_b64: list[str] | None = None,
        max_retries: int = 2,
    ) -> str:
        """
        Generate an image using Nano Banana Pro.

        Args:
            prompt: Text prompt describing what to generate
            ref_images_b64: Optional list of reference images as base64 strings
            max_retries: Number of retries on failure

        Returns:
            Base64 encoded image data of the generated result
        """
        start_time = time.time()
        
        # Build message content
        content = []

        # Add reference images first
        if ref_images_b64:
            for img_b64 in ref_images_b64:
                content.append(self._build_image_part(img_b64))

        # Add text prompt
        content.append({"type": "text", "text": prompt})

        messages = [{"role": "user", "content": content}]

        for attempt in range(max_retries + 1):
            try:
                # Run sync request in thread pool to not block event loop
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(
                    None, self._sync_request, messages
                )

                # Extract image from response
                choices = result.get("choices", [])
                if not choices:
                    raise RuntimeError("Nano Banana Pro returned no choices")

                message = choices[0].get("message", {})
                resp_content = message.get("content", "")

                # Try to extract base64 image from markdown format
                # Response format: ![image](data:image/png;base64,xxxx)
                # or just text with base64 embedded
                import re
                b64_match = re.search(
                    r"data:image/(?:png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=]+)",
                    resp_content,
                )
                if b64_match:
                    duration = time.time() - start_time
                    performance_monitor.record("gemini_generate_image", duration, True)
                    return b64_match.group(1)

                # If no inline image found, check if the whole content is base64
                # Some APIs return image directly in content
                if resp_content and len(resp_content) > 1000:
                    try:
                        base64.b64decode(resp_content[:100])
                        duration = time.time() - start_time
                        performance_monitor.record("gemini_generate_image", duration, True)
                        return resp_content
                    except Exception:
                        pass

                raise RuntimeError(
                    f"Nano Banana Pro 未返回图片。响应内容: {resp_content[:200]}"
                )

            except Exception as e:
                if attempt < max_retries:
                    logger.warning(
                        f"Nano Banana Pro attempt {attempt+1} failed: {e}, retrying..."
                    )
                    await asyncio.sleep(5 + attempt * 3)
                else:
                    duration = time.time() - start_time
                    performance_monitor.record("gemini_generate_image", duration, False)
                    raise RuntimeError(f"Nano Banana Pro 生成失败: {e}") from e

    async def close(self):
        """Cleanup (no persistent connections to close with urllib)."""
        pass
