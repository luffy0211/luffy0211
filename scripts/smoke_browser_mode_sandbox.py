import asyncio
import ctypes
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import websockets


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_BACKEND = REPO_ROOT / "backend"
SANDBOX_ROOT = Path(os.environ.get("TEMP", ".")) / "ecom-browser-mode-sandbox"
SANDBOX_BACKEND = SANDBOX_ROOT / "backend"
PROFILE_DIR = SANDBOX_ROOT / "edge-profile"
UVICORN_LOG = SANDBOX_ROOT / "uvicorn.log"

AGENT_ID = "sandbox-agent-browser-mode"
AGENT_TOKEN = "sandbox-agent-token-browser-mode"
SECRET = "sandbox-secret-browser-mode-32-bytes-minimum"
USERNAME = "sandbox_admin"
PASSWORD = "Sandbox123456"


def _under_temp(path: Path) -> bool:
    temp = Path(os.environ.get("TEMP", ".")).resolve()
    try:
        path.resolve().relative_to(temp)
        return True
    except ValueError:
        return False


def prepare_sandbox() -> None:
    if SANDBOX_ROOT.exists():
        if not _under_temp(SANDBOX_ROOT):
            raise RuntimeError(f"refusing to remove non-temp path: {SANDBOX_ROOT}")
        shutil.rmtree(SANDBOX_ROOT)
    SANDBOX_ROOT.mkdir(parents=True, exist_ok=True)

    def ignore(_dir: str, names: list[str]) -> set[str]:
        blocked = {
            ".env",
            ".secret_key",
            ".jvlang_token.json",
            ".venv",
            "__pycache__",
            "state",
            "logs",
            "log",
        }
        ignored = set()
        for name in names:
            lower = name.lower()
            if name in blocked or lower.endswith((".db", ".db-shm", ".db-wal", ".log")):
                ignored.add(name)
        return ignored

    shutil.copytree(SOURCE_BACKEND, SANDBOX_BACKEND, ignore=ignore)


def cleanup_sandbox() -> None:
    if not SANDBOX_ROOT.exists():
        return
    if not _under_temp(SANDBOX_ROOT):
        raise RuntimeError(f"refusing to remove non-temp path: {SANDBOX_ROOT}")
    os.chdir(REPO_ROOT)
    if sys.platform == "win32":
        for pid in profile_pids(PROFILE_DIR):
            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid)],
                capture_output=True,
                timeout=5,
            )
    logging.shutdown()
    shutil.rmtree(SANDBOX_ROOT, ignore_errors=True)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def seed_db() -> str:
    from jvlang.database import async_session, init_db
    from jvlang.models import DevicePair, User
    from jvlang.routers.auth import _hash_password, _make_tokens
    from sqlalchemy import select

    await init_db()
    async with async_session() as db:
        user = (
            await db.execute(select(User).where(User.username == USERNAME))
        ).scalars().first()
        if not user:
            user = User(
                username=USERNAME,
                password_hash=_hash_password(PASSWORD),
                email="sandbox@example.invalid",
                role="admin",
                is_active=True,
                email_verified=True,
            )
            db.add(user)
            await db.flush()

        pair = (
            await db.execute(select(DevicePair).where(DevicePair.agent_id == AGENT_ID))
        ).scalars().first()
        if not pair:
            pair = DevicePair(
                code="999999",
                agent_id=AGENT_ID,
                agent_token=AGENT_TOKEN,
                machine_name="sandbox",
                user_id=user.id,
                bound=True,
                bound_at=datetime.utcnow(),
                code_expires_at=datetime.utcnow() + timedelta(minutes=10),
                token_consumed=True,
            )
            db.add(pair)
        else:
            pair.agent_token = AGENT_TOKEN
            pair.user_id = user.id
            pair.bound = True
            pair.token_consumed = True
        await db.commit()

        access, _ = _make_tokens(user.id)
        return access


def profile_pids(profile: Path) -> set[int]:
    needle = str(profile).lower()
    cmd = (
        "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{needle}*' }} | "
        "ForEach-Object { Write-Output $_.ProcessId }"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=8,
        )
    except Exception:
        return set()
    return {int(line.strip()) for line in out.stdout.splitlines() if line.strip().isdigit()}


def edge_rects_for_profile() -> list[dict]:
    if sys.platform != "win32":
        return []

    pids = profile_pids(PROFILE_DIR)
    rects: list[dict] = []
    user32 = ctypes.windll.user32

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    def callback(hwnd, _lparam):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, buf, 128)
        if buf.value == "Chrome_WidgetWin_1":
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if int(pid.value) in pids:
                rect = RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                rects.append(
                    {
                        "pid": int(pid.value),
                        "visible": bool(user32.IsWindowVisible(hwnd)),
                        "rect": [
                            int(rect.left),
                            int(rect.top),
                            int(rect.right),
                            int(rect.bottom),
                        ],
                    }
                )
        return True

    enum_cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(callback)
    user32.EnumWindows(enum_cb, 0)
    return rects


def classify(rects: list[dict]) -> str:
    if not rects:
        return "no-window"
    pool = [item for item in rects if item.get("visible")] or rects
    for item in pool:
        left, top, right, bottom = item["rect"]
        if right > 0 and bottom > 0 and left > -1000 and top > -1000:
            return "onscreen"
    for item in pool:
        left, top, right, bottom = item["rect"]
        if right < -1000 or bottom < -1000 or left < -1000 or top < -1000:
            return "offscreen"
    return "unknown"


async def wait_health(port: int) -> None:
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        for _ in range(80):
            try:
                resp = await client.get(f"http://127.0.0.1:{port}/api/health")
                if resp.status_code == 200 and resp.json().get("db") == "ok":
                    return
            except Exception:
                pass
            await asyncio.sleep(0.5)
    raise RuntimeError("temp backend did not become healthy")


async def fake_agent(port: int, observed: list[dict], stop_event: asyncio.Event) -> None:
    ws_url = f"ws://127.0.0.1:{port}/api/jvlang/agent/ws?token={AGENT_TOKEN}"
    async with websockets.connect(
        ws_url,
        ping_interval=15,
        ping_timeout=30,
        max_size=10 * 1024 * 1024,
    ) as ws:
        while not stop_event.is_set():
            raw = await asyncio.wait_for(ws.recv(), timeout=60)
            payload = json.loads(raw)
            req_id = payload.get("req_id")
            method = payload.get("method")
            params = payload.get("params") or {}
            if not req_id:
                continue
            if method != "crawl_url":
                await ws.send(
                    json.dumps({"req_id": req_id, "error": f"unexpected method {method}"})
                )
                continue

            mode = "foreground" if params.get("browser_mode") == "foreground" else "hidden"
            from jvlang.utils.browser import create_context, launch_browser

            browser = await launch_browser(foreground=(mode == "foreground"))
            context = await create_context(browser, no_viewport=True)
            page = await context.new_page()
            await page.goto(
                "data:text/html,<title>sandbox</title><h1>browser-mode</h1>",
                wait_until="domcontentloaded",
            )
            await asyncio.sleep(1.5)
            rects = edge_rects_for_profile()
            observed.append({"mode": mode, "state": classify(rects), "rects": rects})

            result = {
                "title": f"Sandbox {mode}",
                "price": "1",
                "style": "test",
                "color": "test",
                "season": "test",
                "material": "test",
                "fabric": "test",
                "safety_level": "test",
                "height": "test",
                "gender": "test",
                "main_images": "",
                "sku_images": "",
                "oss_image_b64": "",
                "oss_bg_image_b64": "",
            }
            await ws.send(json.dumps({"req_id": req_id, "result": result}, ensure_ascii=False))


async def create_and_wait_task(port: int, token: str, mode: str) -> dict:
    headers = {"Authorization": f"Bearer {token}"}
    body = {
        "urls": ["https://example.invalid/sandbox-product"],
        "source": "tmall",
        "browser_mode": mode,
        "schedule_type": "immediate",
    }
    async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
        resp = await client.post(
            f"http://127.0.0.1:{port}/api/jvlang/tasks/crawl",
            json=body,
            headers=headers,
        )
        resp.raise_for_status()
        task_id = resp.json()["id"]
        for _ in range(120):
            status_resp = await client.get(
                f"http://127.0.0.1:{port}/api/jvlang/tasks/{task_id}",
                headers=headers,
            )
            status_resp.raise_for_status()
            task = status_resp.json()
            if task["status"] in {"done", "failed", "cancelled"}:
                return {
                    "task_id": task_id,
                    "status": task["status"],
                    "items": [
                        {"status": item["status"], "error_msg": item.get("error_msg", "")}
                        for item in task.get("items", [])
                    ],
                }
            await asyncio.sleep(0.5)
    raise RuntimeError(f"task {task_id} did not finish")


async def run() -> dict:
    prepare_sandbox()
    os.environ["JVLANG_SECRET_KEY"] = SECRET
    os.environ["JVLANG_EDGE_PROFILE_DIR"] = str(PROFILE_DIR)
    os.environ["JVLANG_BROWSER_CHANNEL"] = "msedge"
    os.environ["CORS_ORIGINS"] = "*"
    os.environ.pop("JVLANG_SHOW_BROWSER", None)

    sys.path.insert(0, str(SANDBOX_BACKEND))
    os.chdir(SANDBOX_BACKEND)

    token = await seed_db()
    port = free_port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SANDBOX_BACKEND)

    with UVICORN_LOG.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=str(SANDBOX_BACKEND),
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )

    observed: list[dict] = []
    stop_event = asyncio.Event()
    agent_task: asyncio.Task | None = None
    try:
        await wait_health(port)
        agent_task = asyncio.create_task(fake_agent(port, observed, stop_event))
        await asyncio.sleep(1.0)
        hidden = await create_and_wait_task(port, token, "hidden")
        foreground = await create_and_wait_task(port, token, "foreground")
        await asyncio.sleep(0.5)
        return {
            "port": port,
            "db": str(SANDBOX_BACKEND / "data.db"),
            "profile": str(PROFILE_DIR),
            "tasks": {"hidden": hidden, "foreground": foreground},
            "observed": observed,
        }
    finally:
        stop_event.set()
        if agent_task:
            agent_task.cancel()
            try:
                await agent_task
            except BaseException:
                pass
        try:
            from jvlang.utils.browser import BrowserSession

            await BrowserSession.close_if_started()
        except Exception:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> int:
    try:
        result = asyncio.run(run())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc), "log": str(UVICORN_LOG)}))
        return 1

    if os.environ.get("JVLANG_KEEP_BROWSER_MODE_SANDBOX") != "1":
        cleanup_sandbox()
        result["sandbox_cleaned"] = True
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
