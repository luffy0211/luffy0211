import hmac
import hashlib
import base64
import json
import time
import asyncio
import httpx


KLING_BASE = "https://api-beijing.klingai.com"
MODEL_NAME = "kolors-virtual-try-on-v1-5"


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _generate_jwt(access_key: str, secret_key: str) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"iss": access_key, "exp": now + 1800, "nbf": now - 300, "iat": now - 300}

    segments = [
        _base64url(json.dumps(header, separators=(",", ":")).encode()),
        _base64url(json.dumps(payload, separators=(",", ":")).encode()),
    ]
    signing_input = ".".join(segments)
    signature = hmac.new(
        secret_key.encode(), signing_input.encode(), hashlib.sha256
    ).digest()
    segments.append(_base64url(signature))
    return ".".join(segments)


class KlingService:
    def __init__(self, access_key: str, secret_key: str):
        self.access_key = access_key
        self.secret_key = secret_key
        self.client = httpx.AsyncClient(timeout=120.0)

    def _auth_headers(self) -> dict:
        token = _generate_jwt(self.access_key, self.secret_key)
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }

    async def create_task(
        self, garment_base64: str, model_base64: str
    ) -> str:
        """Submit a virtual try-on task. Returns task_id."""
        resp = await self.client.post(
            f"{KLING_BASE}/v1/images/kolors-virtual-try-on",
            headers=self._auth_headers(),
            json={
                "model_name": MODEL_NAME,
                "cloth_image": garment_base64,
                "human_image": model_base64,
            },
        )
        data = resp.json()
        if resp.status_code != 200:
            raise RuntimeError(
                f"Kling API HTTP {resp.status_code}: code={data.get('code')} message={data.get('message')}"
            )
        if data.get("code") != 0:
            raise RuntimeError(f"Kling API 错误: {data.get('message')} (code={data.get('code')})")
        return data["data"]["task_id"]

    async def query_task(self, task_id: str) -> dict:
        """Poll task status."""
        resp = await self.client.get(
            f"{KLING_BASE}/v1/images/kolors-virtual-try-on/{task_id}",
            headers=self._auth_headers(),
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(f"Kling API 查询错误: {data.get('message')}")
        return data["data"]

    async def try_on_and_wait(
        self,
        garment_base64: str,
        model_base64: str,
        timeout_s: int = 120,
        interval_s: int = 5,
    ) -> str:
        """Submit task, poll until done. Returns result image URL."""
        task_id = await self.create_task(garment_base64, model_base64)
        deadline = time.time() + timeout_s

        while time.time() < deadline:
            await asyncio.sleep(interval_s)
            task = await self.query_task(task_id)

            if task["task_status"] == "succeed":
                images = task.get("task_result", {}).get("images", [])
                if not images:
                    raise RuntimeError("任务成功但无图片结果")
                return images[0]["url"]

            if task["task_status"] == "failed":
                raise RuntimeError(f"虚拟试穿失败: {task.get('task_status_msg', '未知错误')}")

        raise TimeoutError(f"虚拟试穿超时（{timeout_s}s）")

    async def close(self):
        await self.client.aclose()
