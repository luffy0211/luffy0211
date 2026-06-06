"""
巨浪 Jvlang Agent — 本地代理主程序

运行后：
  1. 设备配对（显示 6 位码，等待用户在前端认领）
  2. WebSocket 长连接到云端服务器
  3. 接收 RPC 调用（采集 / 上架 / 登录 / 状态查询）
  4. 本地执行 Playwright，结果通过 WS 返回

打包:  pyinstaller --onefile --name jvlang-agent agent_main.py
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import secrets
import string
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

# ── Hot-reload modules ──
from hot_reload import (
    HotReloadFinder,
    ensure_modules_loaded,
    get_manifest_path,
    get_modules_dir,
    read_manifest,
    record_startup,
    confirm_alive,
    check_crash_loop,
    get_fallback_version,
)
# UPDATE_CHANNEL 必须在 _load_dotenv() 之后定义，见下方

# ---------- Windows 事件循环策略 ----------
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

def _read_version_at_startup() -> str:
    """读取 EXE 版本号。

    EXE（frozen）：从 _MEIPASS 读 PyInstaller 打包时嵌入的 EXE_VERSION（fallback VERSION）。
    dev 模式：优先读 EXE_VERSION，不存在时回退到 VERSION。
    """
    candidates = []
    if getattr(sys, "frozen", False):
        mei = getattr(sys, "_MEIPASS", None)
        if mei:
            candidates.append(os.path.join(mei, "EXE_VERSION"))
            candidates.append(os.path.join(mei, "VERSION"))
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        root = os.path.dirname(os.path.dirname(here))
        candidates.append(os.path.join(root, "EXE_VERSION"))
        candidates.append(os.path.join(root, "VERSION"))
    for p in candidates:
        try:
            if os.path.isfile(p):
                with open(p, "r", encoding="utf-8") as f:
                    v = f.read().strip()
                if v:
                    return v
        except Exception:
            continue
    return "0.0.0"


VERSION = _read_version_at_startup()
BUILD_TIME = "dev"
_version_to_confirm: str = ""
_manifest_path: str = ""
_module_health_status: str = "fallback_builtin"
_module_health_errors: list = []

# ---------- 加载 .env 文件 ----------
def _load_dotenv():
    """简单 .env 加载器：从 EXE/脚本所在目录向上查找 .env，加载到 os.environ"""
    search_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    for _ in range(5):
        env_path = os.path.join(search_dir, ".env")
        if os.path.isfile(env_path):
            with open(env_path, "r", encoding="utf-8-sig") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    if k not in os.environ:
                        os.environ[k] = v.strip().strip('"').strip("'")
            break
        parent = os.path.dirname(search_dir)
        if parent == search_dir:
            break
        search_dir = parent

_load_dotenv()

# UPDATE_CHANNEL 必须在 _load_dotenv() 之后读取，否则 .env 中的 JVLANG_UPDATE_CHANNEL 不会被加载
UPDATE_CHANNEL = os.getenv("JVLANG_UPDATE_CHANNEL", "stable")
SHOW_BROWSER = "--show-browser" in sys.argv
if SHOW_BROWSER:
    os.environ["JVLANG_SHOW_BROWSER"] = "1"

# ---------- 路径修复（PyInstaller 解压目录） ----------
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
    # PyInstaller 临时解压目录 — 包含 --add-data 的所有文件
    sys.path.insert(0, sys._MEIPASS)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

os.environ.setdefault("JVLANG_AGENT_BASE_DIR", BASE_DIR)
sys.path.insert(0, BASE_DIR)
# 同时加入上级目录，使 login/uploader 模块的 `from jvlang.xxx` 导入也能在 agent 内正常工作
_parent = os.path.dirname(BASE_DIR)
if _parent not in sys.path:
    sys.path.insert(0, _parent)

# ---------- 日志 ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("jvlang-agent")

# 文件日志：滚动写入，5MB × 3 备份
def _setup_file_logging():
    try:
        from logging.handlers import RotatingFileHandler
        log_dir = os.path.join(BASE_DIR, "logs")
        os.makedirs(log_dir, exist_ok=True)
        fh = RotatingFileHandler(
            os.path.join(log_dir, "agent.log"),
            maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8",
        )
        fh.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        logging.getLogger().addHandler(fh)
    except Exception:
        pass  # 日志文件不是关键路径，失败不阻塞启动

_setup_file_logging()

# 控制台标题更新（Windows）
def _set_console_title(status: str):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(f"Jvlang v{VERSION} | {status}")
    except Exception:
        pass

# ---------- 配置 ----------
SERVER_BASE_URL = os.getenv("JVLANG_SERVER_URL", "https://jvlangai.com")
UPDATE_SERVER_BASE_URL = os.getenv("JVLANG_UPDATE_SERVER_URL", SERVER_BASE_URL)
API_PREFIX = "/api/jvlang"
WS_SCHEME = "wss" if SERVER_BASE_URL.startswith("https") else "ws"
WS_HOST = SERVER_BASE_URL.replace("https://", "").replace("http://", "")

TOKEN_FILE = os.path.join(BASE_DIR, ".jvlang_token.json")
MAX_RECONNECT_DELAY = 60  # 最大重连间隔

# ---------- 持久化 token ----------


def load_token() -> dict | None:
    """从本地文件读取 token 和 agent_id"""
    if os.path.exists(TOKEN_FILE):
        try:
            with open(TOKEN_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("agent_token") and data.get("agent_id"):
                return data
        except Exception:
            pass
    return None


def save_token(agent_id: str, agent_token: str, code: str = ""):
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"agent_id": agent_id, "agent_token": agent_token, "code": code},
            f,
            ensure_ascii=False,
        )


# ---------- HTTP 工具 ----------


async def http_request(
    method: str,
    path: str,
    body: dict | None = None,
    base_url: str | None = None,
) -> dict:
    """简易 HTTP 请求（用 asyncio 原生 socket 太重，改用 aiohttp）"""
    import aiohttp

    url = f"{(base_url or SERVER_BASE_URL).rstrip('/')}{API_PREFIX}{path}"
    try:
        async with aiohttp.ClientSession() as session:
            if method.upper() == "GET":
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    return await resp.json()
            else:
                async with session.post(
                    url, json=body, timeout=aiohttp.ClientTimeout(total=10)
                ) as resp:
                    return await resp.json()
    except Exception as e:
        logger.warning("[http] aiohttp request failed: %s, using urllib fallback", e)
        return await asyncio.to_thread(_urllib_json_request, method, url, body, 10)


def _urllib_json_request(method: str, url: str, body: dict | None, timeout: int) -> dict:
    data = None
    headers = {"User-Agent": "jvlang-agent"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8"))


def _urllib_download_to_file(url: str, dest: str, timeout: int = 300) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "jvlang-agent"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        with open(dest, "wb") as f:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)


# ---------- 设备配对 ----------


def generate_code(length: int = 6) -> str:
    # 用 secrets 而非 random，防止可预测的配对码
    return "".join(secrets.choice(string.digits) for _ in range(length))


def generate_agent_id() -> str:
    hostname = platform.node() or "unknown"
    short = secrets.token_hex(4)
    return f"{hostname}-{short}"


async def device_pair() -> tuple[str, str]:
    """设备配对流程，返回 (agent_id, agent_token)"""

    # 先检查本地是否已有有效 token
    saved = load_token()
    if saved:
        logger.info(f"已有本地 token，agent_id={saved['agent_id']}")
        return saved["agent_id"], saved["agent_token"]

    agent_id = generate_agent_id()
    code = generate_code()
    machine_name = platform.node()

    logger.info("=" * 50)
    logger.info(f"  设备配对码: {code}")
    logger.info("  请在前端页面输入此配对码完成绑定")
    logger.info("=" * 50)

    # 注册配对码
    await http_request(
        "POST",
        "/devices/register",
        {"code": code, "agent_id": agent_id, "machine_name": machine_name},
    )
    logger.info("配对码已注册到服务器，等待用户认领...")

    # 轮询等待认领
    while True:
        await asyncio.sleep(3)
        try:
            resp = await http_request("GET", f"/devices/pair-status?code={code}")
            if resp.get("bound") and resp.get("agent_token"):
                agent_token = resp["agent_token"]
                save_token(agent_id, agent_token, code)
                logger.info("设备已认领！连接中...")
                return agent_id, agent_token
        except Exception as e:
            logger.warning(f"轮询配对状态失败: {e}")


# ---------- RPC 方法实现 ----------
# 所有 handler 已拆分到 agent_rpc/ 目录



# ---------- WebSocket 主循环 ----------


class TokenInvalidError(Exception):
    """服务器拒绝 token，需要重新配对"""
    pass


async def ws_loop(agent_token: str):
    """WebSocket 长连接 + RPC 处理 + 心跳

    Raises:
        TokenInvalidError: 当服务器因 token 无效拒绝连接时抛出，
                           由 main() 捕获后清除本地 token 并重新配对。
    """
    import websockets

    try:
        from websockets.exceptions import InvalidStatus as _WSInvalidStatus
        _WS_NEW_API = True
    except ImportError:
        from websockets.exceptions import InvalidStatusCode as _WSInvalidStatus
        _WS_NEW_API = False

    ws_url = f"{WS_SCHEME}://{WS_HOST}{API_PREFIX}/agent/ws?token={agent_token}"
    reconnect_delay = 1
    token_reject_count = 0  # 连续 token 被拒次数

    while True:
        try:
            logger.info(f"正在连接 WebSocket: {WS_HOST}...")
            async with websockets.connect(
                ws_url,
                ping_interval=15,   # 协议级 ping/pong，比自定义文本心跳更可靠
                ping_timeout=30,
                max_size=10 * 1024 * 1024,  # 10MB
                close_timeout=5,
            ) as ws:
                logger.info("WebSocket 已连接！等待任务指令...")
                _set_console_title("已连接，等待任务")
                # 模块存活确认（30 秒后）
                if _version_to_confirm:
                    async def _confirm_alive_delayed():
                        await asyncio.sleep(30)
                        try:
                            confirm_alive(_manifest_path, _version_to_confirm)
                            logger.info(f"[main] 模块存活确认: {_version_to_confirm}")
                        except Exception as e:
                            logger.error(f"[main] 模块存活确认失败: {e}", exc_info=True)
                    asyncio.create_task(_confirm_alive_delayed())

                # 存储 WS 引用供健康上报
                _ws_for_health.clear()
                _ws_for_health.append(ws)

                async def _send_health_delayed():
                    await asyncio.sleep(5)
                    await send_health_event(_module_health_status, _version_to_confirm or "builtin", _module_health_errors)
                asyncio.create_task(_send_health_delayed())

                reconnect_delay = 1  # 重置重连间隔
                token_reject_count = 0  # 连接成功，重置计数

                try:
                    # 发送队列：所有 ws.send 通过单一 sender task 串行化，
                    # 避免 concurrent send/recv 竞态导致响应丢失
                    send_queue: asyncio.Queue = asyncio.Queue()
                    _send_queue_for_health.clear()
                    _send_queue_for_health.append(send_queue)

                    # 跟踪 inflight RPC 任务，断开时取消
                    _running_rpc_tasks: set[asyncio.Task] = set()

                    async def _sender():
                        while True:
                            data = await send_queue.get()
                            if data is None:
                                break
                            try:
                                await ws.send(data)
                            except Exception:
                                logger.exception("[ws-sender] send failed")
                            finally:
                                send_queue.task_done()

                    async def _page_cleanup_loop():
                        """每 30 分钟清理多余 page，防止 RPC handler 崩溃导致内存泄漏"""
                        while True:
                            await asyncio.sleep(1800)
                            try:
                                from utils.browser import BrowserSession
                                sess = BrowserSession._instance
                                if sess and sess.context and len(sess.context.pages) > 5:
                                    for pg in list(sess.context.pages)[:-1]:
                                        try:
                                            await pg.close()
                                        except Exception:
                                            pass
                            except Exception:
                                logger.warning("[page-cleanup] cleanup cycle failed", exc_info=True)

                    sender_task = asyncio.create_task(_sender())
                    cleanup_task = asyncio.create_task(_page_cleanup_loop())

                    async for raw_msg in ws:
                        payload = json.loads(raw_msg)

                        # pong 回复（由服务器发来的 pong）
                        if payload.get("kind") == "pong":
                            continue

                        req_id = payload.get("req_id")
                        method = payload.get("method")
                        params = payload.get("params", {})

                        if not req_id or not method:
                            logger.warning(f"收到无效消息: {payload}")
                            continue

                        logger.info(f"收到 RPC 请求: method={method}, req_id={req_id}")
                        _set_console_title(f"执行: {method}")

                        # 异步执行 RPC，不阻塞接收循环
                        t = asyncio.create_task(
                            _handle_rpc(send_queue, req_id, method, params)
                        )
                        _running_rpc_tasks.add(t)
                        t.add_done_callback(lambda _t: _running_rpc_tasks.discard(_t))
                finally:
                    # 取消 inflight RPC 任务（优雅超时 10 秒）
                    if _running_rpc_tasks:
                        logger.info(f"[ws] 正在取消 {len(_running_rpc_tasks)} 个进行中的 RPC 任务...")
                        for t in _running_rpc_tasks:
                            t.cancel()
                        try:
                            await asyncio.wait_for(
                                asyncio.gather(*_running_rpc_tasks, return_exceptions=True),
                                timeout=10,
                            )
                        except asyncio.TimeoutError:
                            logger.warning("[ws] RPC 任务取消超时（10s），继续清理")

                    # 停止 page cleanup
                    cleanup_task.cancel()
                    try:
                        await cleanup_task
                    except asyncio.CancelledError:
                        pass

                    # 停止 sender task
                    await send_queue.put(None)
                    sender_task.cancel()
                    try:
                        await sender_task
                    except asyncio.CancelledError:
                        pass

        except _WSInvalidStatus as e:
            sc = e.response.status_code if _WS_NEW_API else e.status_code
            if sc in (403, 401):
                token_reject_count += 1
                logger.error(
                    f"WebSocket 被服务器拒绝 (HTTP {sc})，"
                    f"token 可能已失效 (连续第 {token_reject_count} 次)"
                )
                if token_reject_count >= 1:
                    raise TokenInvalidError(
                        "Token 已被服务器拒绝（设备可能在前端被删除），需要重新配对"
                    )
            else:
                logger.warning(f"WebSocket 连接失败 (HTTP {sc}): {e}")

        except Exception as e:
            msg = str(e)
            if "403" in msg or "401" in msg:
                raise TokenInvalidError(
                    "Token 已被服务器拒绝（设备可能在前端被删除），需要重新配对"
                )
            logger.warning(f"WebSocket 断开: {e}")
            _set_console_title(f"重连中 ({reconnect_delay}s)...")

        # 指数退避重连
        logger.info(f"{reconnect_delay} 秒后重连...")
        await asyncio.sleep(reconnect_delay)
        reconnect_delay = min(reconnect_delay * 2, MAX_RECONNECT_DELAY)


_ws_for_health: list = []  # stores current WS connection reference for health reporting
_send_queue_for_health: list = []  # stores current send queue for serialized ws.send
_current_rpc_info: dict = {}  # tracks current running RPC task for reconnection reporting


async def send_health_event(status: str, module_version: str, errors: list = None):
    """Send module health + running task status to ECS via WebSocket."""
    if not _send_queue_for_health:
        return
    q = _send_queue_for_health[0]
    try:
        data = {
            "exe_version": VERSION,
            "module_version": module_version,
            "status": status,
            "errors": errors or [],
        }
        if _current_rpc_info:
            data["running_task"] = _current_rpc_info
        await q.put(json.dumps({
            "kind": "event",
            "event": "module_health",
            "data": data,
        }, ensure_ascii=False))
    except Exception:
        logger.warning("[health] 发送健康事件失败", exc_info=True)


_BROWSER_DEAD_MARKERS = (
    "Target page, context or browser has been closed",
    "Browser closed",
    "Target closed",
    "Connection closed",
)


async def _handle_rpc(send_queue: asyncio.Queue, req_id: int, method: str, params: dict):
    """执行单个 RPC 调用并回传结果（通过 send_queue 串行化发送）"""
    handler = RPC_METHODS.get(method)
    if not handler:
        await send_queue.put(
            json.dumps({"req_id": req_id, "error": f"未知方法: {method}"})
        )
        return

    try:
        from agent_rpc.rpc_schemas import validate_rpc
        params = validate_rpc(method, params)
    except Exception as e:
        logger.warning(f"RPC 参数验证失败: method={method}, error={e}")
        await send_queue.put(
            json.dumps({"req_id": req_id, "error": f"参数错误: {e}"})
        )
        return

    try:
        global _current_rpc_info
        _current_rpc_info = {"method": method, "req_id": req_id, "started_at": int(time.time())}
        result = await handler(params)
        await send_queue.put(
            json.dumps({"req_id": req_id, "result": result}, ensure_ascii=False)
        )
        logger.info(f"RPC 完成: method={method}, req_id={req_id}")
        _set_console_title("已连接，等待任务")
    except Exception as e:
        msg = str(e)
        if method != "login" and any(m in msg for m in _BROWSER_DEAD_MARKERS):
            logger.error(f"[rpc] 检测到浏览器已死，触发 BrowserSession 重建: {msg}")
            try:
                from utils.browser import BrowserSession
                sess = await BrowserSession.get()
                await sess._hard_restart()
                logger.info("[rpc] 浏览器已重建，下一次 RPC 将使用新 context")
            except Exception:
                logger.exception("[rpc] 浏览器重建失败")
        logger.error(f"RPC 执行失败: method={method}, error={e}")
        logger.error(traceback.format_exc())
        await send_queue.put(
            json.dumps({"req_id": req_id, "error": str(e)[:500]})
        )
    finally:
        if _current_rpc_info:
            _current_rpc_info = {}


# ---------- 发送事件（供 RPC handler 内部调用） ----------


async def send_event(event: str, data: dict):
    """向服务器推送事件（如进度更新，通过 send_queue 串行化）"""
    if not _send_queue_for_health:
        return
    q = _send_queue_for_health[0]
    try:
        await q.put(
            json.dumps(
                {"kind": "event", "event": event, "data": data},
                ensure_ascii=False,
            )
        )
    except Exception:
        logger.warning("[health] 发送健康事件失败", exc_info=True)


# ---------- 自动更新 ----------


def _parse_version(v: str) -> tuple[int, ...]:
    """将 semver 字符串解析为可比较的整数元组。"""
    try:
        return tuple(int(x) for x in str(v).strip().split("."))
    except Exception:
        return (0,)


def _version_newer(server: str, local: str) -> bool:
    """server > local 返回 True。"""
    return _parse_version(server) > _parse_version(local)


def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


UPDATER_BATCH_TEMPLATE = r"""@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
set "OLD=%~1"
set "NEW=%~2"
set "PID=%~3"

:: 仅强杀当前代理进程，不影响本机其他 jvlang-agent 实例
if not "%PID%"=="" taskkill /f /PID %PID% 2>nul
timeout /t 3 /nobreak >nul

set RETRIES=0
:retry_del
if not exist "%NEW%" exit /b 0
del /f /q "%OLD%" 2>nul
if exist "%OLD%" (
    set /a RETRIES+=1
    if !RETRIES! gtr 30 exit /b 1
    timeout /t 1 /nobreak >nul
    goto retry_del
)

set RETRIES=0
:retry_move
move /Y "%NEW%" "%OLD%" 2>nul
if not exist "%OLD%" (
    if not exist "%NEW%" exit /b 0
    set /a RETRIES+=1
    if !RETRIES! gtr 10 exit /b 1
    timeout /t 1 /nobreak >nul
    goto retry_move
)

:: 收集额外参数（%4 及之后）
set "ARGS=--skip-update"
shift
shift
shift
:arg_loop
if not "%~1"=="" (
    set "ARGS=!ARGS! "%~1""
    shift
    goto arg_loop
)

start "" /MIN "%OLD%" !ARGS!
del "%~f0" & exit
"""


async def check_for_update(force: bool = False):
    """检查服务器是否有新版本，有则自动下载替换。"""
    if not getattr(sys, "frozen", False):
        logger.info("开发模式，跳过版本检查")
        return
    if _env_flag("JVLANG_DISABLE_SELF_UPDATE") or _env_flag("JVLANG_AGENT_DISABLE_SELF_UPDATE"):
        logger.info("Agent self-update disabled by env")
        return

    try:
        channel_param = f"?channel={UPDATE_CHANNEL}" if UPDATE_CHANNEL != "stable" else ""
        resp = await http_request(
            "GET",
            f"/agent/version{channel_param}",
            base_url=UPDATE_SERVER_BASE_URL,
        )
        server_version = str(resp.get("version", "0.0.0"))
        download_url = resp.get("download_url", "")

        if not download_url:
            logger.warning("服务器未返回下载地址")
            return

        if force:
            logger.info(f"强制更新: v{VERSION} → v{server_version}")
        elif not _version_newer(server_version, str(VERSION)):
            logger.info(f"Agent 已是最新版本 (本地 v{VERSION}, 服务器 v{server_version})")
            return
        else:
            logger.info(f"发现新版本: v{VERSION} → v{server_version}")

        # 防死循环：记录尝试过的更新版本，下载后EXE版本不变则不再重试
        update_state_file = os.path.join(os.path.dirname(sys.executable), ".update_attempted")
        attempted = ""
        try:
            if os.path.exists(update_state_file):
                with open(update_state_file) as f:
                    attempted = f.read().strip()
        except Exception:
            pass
        if attempted == server_version:
            logger.warning(f"上一轮已尝试更新到 v{server_version} 但 EXE 版本未变，跳过（OSS EXE 可能未重建）")
            return

        print()
        print("=" * 50)
        print(f"  新版本可用! v{VERSION} → v{server_version}")
        print("  正在下载更新...")
        print("=" * 50)
        with open(update_state_file, "w") as f:
            f.write(server_version)
        await perform_self_update(download_url)

    except Exception as e:
        logger.warning(f"版本检查失败: {e}，继续使用当前版本")


async def perform_self_update(download_url: str):
    """下载新版本 exe，写 updater.bat，启动替换脚本后退出。"""
    import aiohttp

    exe_path = sys.executable
    new_path = exe_path + ".new"
    old_target = exe_path
    new_target = new_path

    # 下载（最多重试 3 次）
    last_error = None
    for attempt in range(3):
        try:
            timeout = aiohttp.ClientTimeout(total=300, connect=15, sock_connect=15)
            try:
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(download_url) as resp:
                        if resp.status != 200:
                            raise RuntimeError(f"HTTP {resp.status}")
                        total = int(resp.headers.get("content-length", 0))
                        downloaded = 0
                        with open(new_path, "wb") as f:
                            async for chunk in resp.content.iter_chunked(1024 * 1024):
                                f.write(chunk)
                                downloaded += len(chunk)
                                if total:
                                    pct = downloaded * 100 // total
                                    print(f"\r  download progress: {pct}%", end="", flush=True)
                        print()
            except Exception as e:
                logger.warning("[update] aiohttp download failed: %s, using urllib fallback", e)
                await asyncio.to_thread(_urllib_download_to_file, download_url, new_path, 300)
            break
        except Exception as e:
            last_error = e
            if attempt < 2:
                logger.warning(f"下载失败(第{attempt+1}次): {e}，2秒后重试...")
                await asyncio.sleep(2)
            else:
                raise RuntimeError(f"下载失败(已重试3次): {last_error}")

    logger.info(f"[update] exe_path={exe_path}")
    logger.info(f"[update] old_target={old_target}  new_target={new_target}")
    updater_path = os.path.join(os.path.dirname(exe_path), "updater.bat")
    with open(updater_path, "w", encoding="utf-8") as f:
        f.write(UPDATER_BATCH_TEMPLATE)

    args_extra = [a for a in sys.argv[1:] if a != "--force-update"]

    subprocess.Popen(
        ["cmd", "/c", updater_path, old_target, new_target, str(os.getpid())] + args_extra,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
    )
    os._exit(0)


_browser_warmup_task: asyncio.Task | None = None


async def _warmup_browser_background():
    """Warm BrowserSession without blocking WebSocket startup."""
    t_browser = time.time()
    timeout = float(os.getenv("JVLANG_BROWSER_WARMUP_TIMEOUT", "35"))
    try:
        from utils.browser import BrowserSession

        logger.info("[main] browser warmup started in background")
        await asyncio.wait_for(BrowserSession.get(), timeout=timeout)
        elapsed = time.time() - t_browser
        logger.info("[main] browser warmup complete (%.0fs)", elapsed)
    except asyncio.TimeoutError:
        logger.warning(
            "[main] browser warmup timed out after %.0fs; first browser RPC will retry",
            timeout,
        )
    except Exception as e:
        logger.warning(
            "[main] browser warmup failed; first browser RPC will retry: %s",
            e,
        )


def _start_browser_warmup_background():
    global _browser_warmup_task
    if _browser_warmup_task is not None and not _browser_warmup_task.done():
        return
    _browser_warmup_task = asyncio.create_task(_warmup_browser_background())


# ---------- 入口 ----------


async def main():
    skip_update = "--skip-update" in sys.argv
    force_update = "--force-update" in sys.argv

    t_start = time.time()
    _set_console_title("启动中...")

    print()
    print("=" * 50)
    print(f"  巨浪 Jvlang Agent v{VERSION}")
    print(f"  服务器: {SERVER_BASE_URL}")
    print(f"  工作目录: {BASE_DIR}")
    print("=" * 50)
    print()

    # [1/4] 检查更新
    if not skip_update:
        print("[1/4] 检查更新...")
        _set_console_title("检查更新...")
        await check_for_update(force=force_update)

    print("[2/4] Browser warmup will run in background after modules load")

    _first_loop = True
    while True:
        # 第一步：设备配对（或使用已保存的 token）
        agent_id, agent_token = await device_pair()
        logger.info(f"Agent ID: {agent_id}")

        try:
            global _version_to_confirm, _manifest_path

            # 第二步：加载热更新模块
            if _first_loop:
                print("[3/4] 加载业务模块...", end="", flush=True)
            module_dir = None
            t_mod = time.time()
            try:
                module_dir = await ensure_modules_loaded(UPDATE_CHANNEL)
            except Exception as e:
                logger.warning(f"[main] 模块加载失败，使用 EXE 内置版本: {e}")
            if _first_loop:
                print(f" 完成 ({time.time() - t_mod:.0f}s)")

            # 检查崩溃循环
            _manifest_path = str(get_manifest_path())
            active_version = read_manifest(_manifest_path).get("active_version", "")
            fallback_version = None

            # 记录本次启动（仅记录启动时间，crash_count 由 record_crash 在异常时递增）
            if active_version:
                record_startup(_manifest_path, active_version)

            if active_version and check_crash_loop(_manifest_path, active_version):
                logger.error(f"[main] 检测到崩溃循环! version={active_version}")
                fallback_version = get_fallback_version(_manifest_path, active_version)
                if fallback_version:
                    logger.warning(f"[main] 自动回退到 {fallback_version}")
                    mod_base = get_modules_dir() / fallback_version
                    if mod_base.is_dir():
                        module_dir = str(mod_base)
                    else:
                        module_dir = None
                else:
                    logger.warning("[main] 无可用旧版本，使用 EXE 内置模块")
                    module_dir = None

            # 注册 HotReloadFinder
            if module_dir:
                sys.meta_path.insert(0, HotReloadFinder(module_dir))
                logger.info(f"[main] HotReloadFinder 已注册: {module_dir}")
            else:
                logger.info("[main] 使用 EXE 内置模块（无热加载）")

            # Set health status for reporting
            global _module_health_status, _module_health_errors
            if module_dir:
                _module_health_status = "auto_rollback" if fallback_version else "ok"
                _module_health_errors = [f"rolled back from {active_version}"] if fallback_version else []
            elif active_version:
                _module_health_status = "fallback_builtin"
                _module_health_errors = [f"failed to load version {active_version}"]
            else:
                _module_health_status = "builtin"
                _module_health_errors = []

            # 确认存活的版本：如果用回退版本则确认回退版本，否则确认原始版本
            _version_to_confirm = fallback_version if fallback_version else active_version

            # 第三步：加载业务模块（HotReloadFinder 已就位）
            # 必须声明 global，因为 _handle_rpc() 在模块级别引用 RPC_METHODS
            global RPC_METHODS
            try:
                from agent_rpc import RPC_METHODS  # noqa: E402
            except Exception as e:
                logger.error(f"[main] 业务模块 import 失败: {e}，回退 EXE 内置版本")
                for i, finder in enumerate(sys.meta_path):
                    if isinstance(finder, HotReloadFinder):
                        sys.meta_path.pop(i)
                        break
                from agent_rpc import RPC_METHODS  # noqa: E402

            if _first_loop:
                _start_browser_warmup_background()

            # 第四步：WebSocket 长连接
            if _first_loop:
                print(f"[4/4] 连接服务器...")
                _first_loop = False
            await ws_loop(agent_token)
        except TokenInvalidError:
            # Token 失效，清除本地缓存并重新配对
            logger.error("Token 已失效，清除本地缓存，准备重新配对...")
            if os.path.exists(TOKEN_FILE):
                backup = TOKEN_FILE + ".bak"
                try:
                    os.replace(TOKEN_FILE, backup)
                    logger.info(f"旧 token 已备份到 {backup}")
                except Exception:
                    os.remove(TOKEN_FILE)
            logger.info("3 秒后开始重新配对...")
            await asyncio.sleep(3)
            # 循环回到 device_pair()
        except Exception:
            if active_version and _manifest_path:
                try:
                    from hot_reload import record_crash
                    record_crash(_manifest_path, active_version)
                    logger.error(f"[main] 已记录崩溃: version={active_version}")
                except Exception as rc_err:
                    logger.error(f"[main] record_crash 自身失败: {rc_err}", exc_info=True)
            raise


if __name__ == "__main__":
    if "--reset" in sys.argv:
        exe = sys.executable
        cleaned = []
        for f in [TOKEN_FILE, exe + ".new", os.path.join(os.path.dirname(exe), "updater.bat")]:
            if os.path.exists(f):
                os.remove(f)
                cleaned.append(f)
        if cleaned:
            for f in cleaned:
                print(f"已清除: {f}")
        else:
            print("本地无 token 或缓存文件，无需重置")
        sys.exit(0)

    if "--check" in sys.argv:
        print(f"jvlang-agent v{VERSION}")
        print("check: imports...", end=" ")
        try:
            from utils.browser import BrowserSession
            import cloakbrowser  # noqa: F401
            from camoufox.async_api import AsyncCamoufox  # noqa: F401
            from PIL import Image as PILImage  # noqa: F401
            print("OK")
        except Exception as e:
            print(f"FAIL: {e}")
            sys.exit(1)
        print("check: PASS")
        sys.exit(0)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Agent 已停止")
        print("\nAgent 已停止")
    except Exception as e:
        logger.error(f"Agent 异常退出: {e}", exc_info=True)
        traceback.print_exc()

        # 防死循环：5 分钟内崩溃超过 5 次则停止自动重启
        crash_log = os.path.join(BASE_DIR, ".crash_count")
        crash_limit = 5
        crash_window = 300  # 5 分钟
        try:
            now = time.time()
            records = []
            if os.path.exists(crash_log):
                with open(crash_log) as f:
                    for line in f:
                        try:
                            records.append(float(line.strip()))
                        except ValueError:
                            pass
            records = [t for t in records if now - t < crash_window]
            records.append(now)
            with open(crash_log, "w") as f:
                f.write("\n".join(str(t) for t in records))
            if len(records) >= crash_limit:
                print(f"\n5 分钟内崩溃 {len(records)} 次，停止自动重启。请检查日志:")
                print(f"  {os.path.join(BASE_DIR, 'logs', 'agent.log')}")
                sys.exit(1)
        except Exception:
            pass  # 崩溃计数失败不影响重启逻辑

        delay = 5
        print(f"\nAgent 异常退出，{delay} 秒后自动重启...")
        print(f"日志文件: {os.path.join(BASE_DIR, 'logs', 'agent.log')}")
        time.sleep(delay)
        try:
            subprocess.Popen(
                [sys.executable] + sys.argv,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                close_fds=True,
            )
        except Exception:
            pass
        sys.exit(1)
    finally:
        # 优雅关闭 BrowserSession，避免 Edge 进程残留导致下次启动 SingletonLock
        try:
            from utils.browser import BrowserSession
            asyncio.run(BrowserSession.close_if_started())
        except Exception:
            pass
