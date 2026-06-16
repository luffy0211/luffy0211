"""
浏览器启动 + 上下文管理。

v1.1.0 核心重构：
- 主路径：launch_persistent_context(user_data_dir=%LOCALAPPDATA%\\Jvlang\\edge-profile, channel=msedge)
- 进程级单例 BrowserSession，所有 RPC 复用同一 Edge + context
- 与用户自己的 Edge 完全隔离（独立 user-data-dir），不再抢 / 关用户浏览器
- persistent 启动失败时自动降级 CDP（仍用独立 user-data-dir）
- 兼容 shim：旧 launch_browser / create_context 签名保留，19 个调用方零改动
- stealth 路径（CloakBrowser / Camoufox）保持独立，不走单例
"""

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright

try:
    from jvlang.utils.logger import setup_logger
except ImportError:
    from utils.logger import setup_logger

try:
    from jvlang.config import AGENT_EDGE_PROFILE_DIR, AGENT_BROWSER_MODE
except ImportError:
    try:
        from config import AGENT_EDGE_PROFILE_DIR, AGENT_BROWSER_MODE
    except ImportError:
        try:
            from jvlang.runtime_paths import get_agent_edge_profile_dir
        except ImportError:
            try:
                from runtime_paths import get_agent_edge_profile_dir
            except ImportError:
                get_agent_edge_profile_dir = None
        if get_agent_edge_profile_dir is not None:
            AGENT_EDGE_PROFILE_DIR = str(get_agent_edge_profile_dir())
        else:
            _LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
            AGENT_EDGE_PROFILE_DIR = os.path.join(_LOCAL, "Jvlang", "edge-profile")
        AGENT_BROWSER_MODE = "auto"

logger = setup_logger("browser")


POPUP_JS = """
() => {
    const findAndClick = (root) => {
        const btns = root.querySelectorAll('button, .weui-desktop-btn, .weui-btn');
        for (const btn of btns) {
            const text = btn.innerText || '';
            if (text.includes('我知道了') || text.includes('确定') || text.includes('知道了')) {
                btn.click();
                return true;
            }
        }
        return false;
    };
    let found = findAndClick(document);
    const microApp = document.querySelector('micro-app[name="goods"]');
    if (microApp && microApp.shadowRoot) {
        if (findAndClick(microApp.shadowRoot)) found = true;
    }
    const microAppGeneric = document.querySelector('micro-app');
    if (microAppGeneric && microAppGeneric.shadowRoot && microAppGeneric !== microApp) {
        if (findAndClick(microAppGeneric.shadowRoot)) found = true;
    }
    return found;
}
"""


BROWSER_ARGS_SAFE = [
    "--start-maximized",
    "--disable-blink-features=AutomationControlled",
    "--disable-backgrounding-occluded-windows",
    "--disable-features=CalculateNativeWinOcclusion,TranslateUI,OptimizationGuideModelDownloading,Translate,DestroyProfileOnBrowserClose",
    "--disable-dev-shm-usage",
    "--disable-infobars",
    "--no-first-run",
    "--no-default-browser-check",
]

DEFAULT_BROWSER_ARGS = BROWSER_ARGS_SAFE  # 兼容旧导出

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

CDP_CONNECT_TIMEOUT_SECONDS = float(os.getenv("JVLANG_CDP_CONNECT_TIMEOUT", "12"))
CDP_CONNECT_POLL_SECONDS = 0.5


# ═══════════════════════════════════════════════════════════════
# Section 1 — Edge 工具函数（进程查找 / 端口 / 前台激活）
# ═══════════════════════════════════════════════════════════════

def _find_edge_exe() -> Optional[str]:
    for p in (
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    ):
        if os.path.exists(p):
            return p
    return None


def _find_edge_debug_ports_for_profile(user_data_dir: str | Path) -> list[int]:
    """Return remote-debugging ports for already-open Edge processes using a profile."""
    if sys.platform != "win32":
        return []
    profile_path = str(Path(user_data_dir)).lower()
    marker = "\\jvlang\\login-profiles\\"
    profile_query = profile_path
    if marker in profile_path:
        profile_query = marker + profile_path.split(marker, 1)[1]
    if not profile_query:
        return []
    script = r"""
$targetProfile = $env:JVLANG_EDGE_PROFILE_QUERY.ToLowerInvariant()
Get-CimInstance Win32_Process -Filter "Name = 'msedge.exe'" |
  Where-Object { $_.CommandLine -and $_.CommandLine.ToLowerInvariant().Contains($targetProfile) } |
  ForEach-Object {
    if ($_.CommandLine -match '--remote-debugging-port=([0-9]+)') {
      $Matches[1]
    }
  } | Sort-Object -Unique
"""
    try:
        env = os.environ.copy()
        env["JVLANG_EDGE_PROFILE_QUERY"] = profile_query
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=5,
        )
    except Exception:
        return []
    ports: list[int] = []
    for line in result.stdout.splitlines():
        value = line.strip()
        if value.isdigit():
            ports.append(int(value))
    return ports


def _pick_free_port(default: int = 9222) -> int:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", default))
            return default
        except OSError:
            pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _kill_port_owner(port: int):
    """杀占用指定端口的进程（通常是上轮残留的 CDP Edge）。"""
    if sys.platform != "win32":
        return
    try:
        result = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True, timeout=5,
        )
        for line in result.stdout.splitlines():
            if f":{port}" not in line or "LISTENING" not in line:
                continue
            parts = line.strip().split()
            pid = parts[-1] if parts else ""
            if pid.isdigit():
                subprocess.run(
                    ["taskkill", "/F", "/PID", pid],
                    capture_output=True, timeout=3,
                )
                logger.info(f"[browser] 已终止端口 {port} 上的残留进程 PID={pid}")
    except Exception:
        pass  # port cleanup is best-effort


def _bring_browser_to_foreground(user_data_dir: Optional[Path] = None):
    """激活 Edge/Chrome 窗口到前台 — AttachThreadInput 绕过前台锁定。"""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    SW_RESTORE = 9
    SW_SHOWMAXIMIZED = 3
    SW_SHOW = 5

    # 收集 Edge 窗口，激活最后一个（最新）
    profile_pids: set[int] = set()
    if user_data_dir is not None:
        profile_path = str(user_data_dir).lower()
        try:
            result = subprocess.run(
                ["wmic", "process", "where", "name='msedge.exe'",
                 "get", "ProcessId,CommandLine", "/format:csv"],
                capture_output=True, text=True, timeout=5,
            )
            for line in result.stdout.splitlines():
                if profile_path in line.lower():
                    fields = line.rsplit(",", 1)
                    if len(fields) == 2 and fields[1].strip().isdigit():
                        profile_pids.add(int(fields[1].strip()))
        except Exception:
            profile_pids = set()
        if not profile_pids:
            try:
                cmd = (
                    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
                    f"Where-Object {{ $_.CommandLine -like '*{profile_path}*' }} | "
                    "ForEach-Object { Write-Output $_.ProcessId }"
                )
                out = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", cmd],
                    capture_output=True, text=True, timeout=5,
                )
                profile_pids = {
                    int(x.strip()) for x in out.stdout.splitlines()
                    if x.strip().isdigit()
                }
            except Exception:
                profile_pids = set()

    edges: list[int] = []
    def _enum_callback(hwnd, _lparam):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, buf, 128)
        if buf.value == "Chrome_WidgetWin_1":
            if profile_pids:
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if int(pid.value) in profile_pids:
                    edges.append(hwnd)
            else:
                edges.append(hwnd)
        return True
    try:
        cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(_enum_callback)
        user32.EnumWindows(cb, 0)
    except Exception:
        pass

    hwnd = edges[-1] if edges else user32.FindWindowW("Chrome_WidgetWin_1", None)
    if not hwnd:
        return

    # 显示窗口 — 先移到可见坐标再最大化（修复 off-screen 问题）
    user32.SetWindowPos(hwnd, 0, 0, 0, 1920, 1040, 0x0040)  # SWP_SHOWWINDOW
    if not user32.IsWindowVisible(hwnd):
        user32.ShowWindow(hwnd, SW_SHOW)
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.ShowWindow(hwnd, SW_SHOWMAXIMIZED)

    # AttachThreadInput: 挂到前台窗口的线程上，绕过 SetForegroundWindow 限制
    fg = user32.GetForegroundWindow()
    if fg:
        fg_tid = user32.GetWindowThreadProcessId(fg, None)
        our_tid = kernel32.GetCurrentThreadId()
        if fg_tid != our_tid and fg_tid != 0:
            user32.AttachThreadInput(our_tid, fg_tid, True)

    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    # 额外 Alt 模拟保底
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)

    if fg and fg_tid != our_tid and fg_tid != 0:
        user32.AttachThreadInput(our_tid, fg_tid, False)


# ═══════════════════════════════════════════════════════════════════
# Section 2 — BrowserSession 进程级单例（核心）
# ═══════════════════════════════════════════════════════════════════

class BrowserSession:
    """进程级单例：持有 Playwright driver + 一个 persistent BrowserContext。"""

    _instance: "Optional[BrowserSession]" = None
    _cls_lock = asyncio.Lock()

    def __init__(self):
        self._pw: Optional[Playwright] = None
        self._ctx: Optional[BrowserContext] = None
        self._browser: Optional[Browser] = None  # persistent context 的底层 Browser 引用
        self._browser_for_cdp: Optional[Browser] = None
        self._user_data_dir = Path(AGENT_EDGE_PROFILE_DIR)
        self._channel = os.getenv("JVLANG_BROWSER_CHANNEL", "msedge")
        self._migrated_states: dict[str, float] = {}  # path → mtime，文件变更后重新注入
        self._mode: str = "uninitialized"
        self._inst_lock = asyncio.Lock()
        self._foreground_requested: bool = False
        self._ctx_dead: bool = False  # 事件回调设置；ensure_alive 用此标记判活

    @classmethod
    async def get(cls) -> "BrowserSession":
        async with cls._cls_lock:
            if cls._instance is None:
                cls._instance = BrowserSession()
            inst = cls._instance
        await inst._ensure_started()
        return inst

    @classmethod
    async def close_if_started(cls):
        inst = cls._instance
        if inst is None:
            return
        try:
            await inst._teardown()
        except Exception:
            pass
        cls._instance = None

    @property
    def context(self) -> Optional[BrowserContext]:
        return self._ctx

    @property
    def mode(self) -> str:
        return self._mode

    async def show(self):
        """将浏览器窗口移到可见区域，用于需要用户交互的操作（登录等）。"""
        if not self._ctx:
            return
        pages = self._ctx.pages
        temp_page = None
        if not pages:
            try:
                temp_page = await self._ctx.new_page()
                pages = [temp_page]
            except Exception:
                pass
        for page in pages:
            await self._show_page(page)
        if temp_page:
            try:
                await temp_page.close()
            except Exception:
                pass
        _bring_browser_to_foreground(self._user_data_dir)

    async def _show_page(self, page: Page):
        """Move a page and the owning Edge window back on screen for foreground tasks."""
        await self._set_page_window_bounds(page, left=0, top=0, width=1920, height=1040)
        try:
            await page.evaluate("() => { window.moveTo(0, 0); window.resizeTo(1920, 1040); }")
        except Exception:
            pass
        try:
            await page.bring_to_front()
        except Exception:
            pass
        _bring_browser_to_foreground(self._user_data_dir)

    async def hide(self):
        """将浏览器窗口移到屏幕外，降低对用户的干扰。"""
        if not self._ctx:
            return
        try:
            for page in self._ctx.pages:
                await self._set_page_window_bounds(page, left=-32000, top=-32000, width=1920, height=1040)
                await page.evaluate("() => window.moveTo(-32000, -32000)")
        except Exception:
            pass

    async def _set_page_window_bounds(self, page: Page, left: int, top: int, width: int, height: int):
        """Move the exact native window that owns this Playwright page when CDP is available."""
        client = None
        try:
            client = await page.context.new_cdp_session(page)
            info = await client.send("Browser.getWindowForTarget")
            window_id = info.get("windowId")
            if window_id is None:
                return
            await client.send(
                "Browser.setWindowBounds",
                {
                    "windowId": window_id,
                    "bounds": {
                        "windowState": "normal",
                        "left": left,
                        "top": top,
                        "width": width,
                        "height": height,
                    },
                },
            )
        except Exception:
            pass
        finally:
            if client is not None:
                try:
                    await client.detach()
                except Exception:
                    pass

    async def ensure_alive(self):
        if self._ctx is None or self._ctx_dead:
            await self._hard_restart()
            return
        if self._mode == "cdp" and self._browser_for_cdp is not None:
            if not self._browser_for_cdp.is_connected():
                logger.warning("[browser] CDP browser 已断开，触发重建")
                await self._hard_restart()

    async def _ensure_started(self):
        async with self._inst_lock:
            if self._ctx is not None:
                return
            await self._start()

    async def _start(self):
        self._user_data_dir.mkdir(parents=True, exist_ok=True)
        # 预初始化：抑制 Edge 首次运行向导（空 profile 会导致 persistent launch 超时）
        first_run = self._user_data_dir / "First Run"
        if not first_run.exists():
            first_run.touch()
        local_state = self._user_data_dir / "Local State"
        if not local_state.exists():
            local_state.write_text('{"browser":{"enabled_labs_experiments":[]}}', encoding="utf-8")
        t0 = time.monotonic()
        logger.info(f"[browser] t0 prepare user_data_dir={self._user_data_dir}")
        if self._pw is None:
            self._pw = await async_playwright().start()
        t1 = time.monotonic()
        logger.info(f"[browser] t1 driver 就绪 (+{t1 - t0:.1f}s)")

        show_browser = bool(os.getenv("JVLANG_SHOW_BROWSER"))
        force_persistent = AGENT_BROWSER_MODE == "persistent"

        # 生产模式默认 CDP（隐藏窗口，不弹到前台），调试/强制 persistent 时优先持久化
        try_persistent_first = show_browser or force_persistent

        if try_persistent_first:
            try:
                browser_args = list(BROWSER_ARGS_SAFE)
                self._ctx = await self._pw.chromium.launch_persistent_context(
                    user_data_dir=str(self._user_data_dir),
                    channel=self._channel,
                    headless=False,
                    args=browser_args,
                    ignore_default_args=["--enable-automation"],
                    no_viewport=True,
                    accept_downloads=True,
                    locale="zh-CN",
                    timezone_id="Asia/Shanghai",
                    user_agent=DEFAULT_USER_AGENT,
                )
                self._browser = self._ctx.browser
                if self._browser is None:
                    self._browser = await self._pw.chromium.launch(
                        channel=self._channel, headless=False, args=BROWSER_ARGS_SAFE
                    )
                self._mode = "persistent"
                self._ctx_dead = False
                self._attach_death_watch(self._ctx)
                # 生产模式：启动后移出屏幕（JS 可控，不会被 Edge 锁定）
                if not show_browser:
                    for page in self._ctx.pages:
                        try:
                            await page.evaluate("() => window.moveTo(-32000, -32000)")
                        except Exception:
                            pass
                t2 = time.monotonic()
                logger.info(
                    f"[browser] t2 Edge + persistent context 就绪 "
                    f"(+{t2 - t1:.1f}s, total {t2 - t0:.1f}s)"
                )
                return
            except Exception as e:
                logger.info(f"[browser] persistent 启动失败，降级 CDP: {e!r}")
                try:
                    await self._diagnose_failure(e)
                except Exception:
                    logger.debug("[browser] diagnose_failure also failed", exc_info=True)

            # persistent 失败 → CDP 兜底
            try:
                await self._fallback_cdp()
            except Exception as cdp_err:
                await self._diagnose_failure(cdp_err)
                raise RuntimeError(
                    f"persistent 失败({e!r}) + CDP 失败({cdp_err!r})"
                )
        else:
            # 生产模式：CDP 优先（隐藏窗口，不闪屏）
            try:
                await self._fallback_cdp()
            except Exception as cdp_err:
                logger.warning(f"[browser] CDP 启动失败，尝试 persistent: {cdp_err!r}")
                try:
                    await self._diagnose_failure(cdp_err)
                except Exception:
                    pass
                owners = self._check_profile_owners()
                if owners:
                    logger.warning(
                        f"[browser] profile 被旧 Agent Edge 占用，清理后重试: {owners}"
                    )
                    await self._force_kill_profile_owners()
                    await _kill_port_owner(9222)
                    try:
                        await self._fallback_cdp()
                        return
                    except Exception as retry_err:
                        logger.warning(f"[browser] CDP 清理后重试失败: {retry_err!r}")
                # CDP 失败 → persistent 兜底
                try:
                    self._ctx = await self._pw.chromium.launch_persistent_context(
                        user_data_dir=str(self._user_data_dir),
                        channel=self._channel,
                        headless=False,
                        args=BROWSER_ARGS_SAFE,
                        ignore_default_args=["--enable-automation"],
                        no_viewport=True,
                        accept_downloads=True,
                        locale="zh-CN",
                        timezone_id="Asia/Shanghai",
                        user_agent=DEFAULT_USER_AGENT,
                    )
                    self._mode = "persistent"
                    self._ctx_dead = False
                    self._attach_death_watch(self._ctx)
                    if not show_browser:
                        for page in self._ctx.pages:
                            try:
                                await page.evaluate("() => window.moveTo(-32000, -32000)")
                            except Exception:
                                pass
                    return
                except Exception as persist_err:
                    raise RuntimeError(
                        f"CDP 失败({cdp_err!r}) + persistent 失败({persist_err!r})"
                    )

    async def _fallback_cdp(self):
        edge_exe = _find_edge_exe()
        if not edge_exe:
            raise RuntimeError("未找到 msedge.exe，请安装 Microsoft Edge")
        owners = self._check_profile_owners()
        if owners:
            logger.warning(
                f"[browser] profile occupied before CDP launch, cleaning stale Edge: {owners}"
            )
            await self._force_kill_profile_owners()
            await _kill_port_owner(9222)
        port = _pick_free_port(default=9222)
        cdp_args = [
            edge_exe,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={self._user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            *BROWSER_ARGS_SAFE,
        ]
        show_browser = bool(os.getenv("JVLANG_SHOW_BROWSER"))
        if not show_browser:
            cdp_args.append("--window-position=-32000,-32000")
        logger.info(
            f"[browser] CDP fallback 启动 Edge "
            f"(port={port}, profile={self._user_data_dir})"
        )
        cdp_kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if not show_browser:
            info = subprocess.STARTUPINFO()
            info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            info.wShowWindow = subprocess.SW_HIDE
            cdp_kwargs["startupinfo"] = info
        subprocess.Popen(cdp_args, **cdp_kwargs)

        last_err: Optional[Exception] = None
        deadline = time.monotonic() + CDP_CONNECT_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            await asyncio.sleep(CDP_CONNECT_POLL_SECONDS)
            try:
                browser = await self._pw.chromium.connect_over_cdp(
                    f"http://127.0.0.1:{port}"
                )
                self._browser_for_cdp = browser
                if browser.contexts:
                    self._ctx = browser.contexts[0]
                else:
                    self._ctx = await browser.new_context(
                        locale="zh-CN",
                        timezone_id="Asia/Shanghai",
                        user_agent=DEFAULT_USER_AGENT,
                    )
                self._mode = "cdp"
                self._ctx_dead = False
                self._attach_death_watch(self._ctx)
                if not show_browser:
                    for page in self._ctx.pages:
                        try:
                            await page.evaluate("() => window.moveTo(-32000, -32000)")
                        except Exception:
                            pass
                logger.info("[browser] CDP fallback 连接成功")
                return
            except Exception as e:
                last_err = e
                continue
        raise RuntimeError(
            f"CDP fallback 连接超时({CDP_CONNECT_TIMEOUT_SECONDS:.0f}s): {last_err!r}"
        )

    _restarting = False
    _restart_done: Optional[asyncio.Event] = None

    async def _hard_restart(self):
        if self._restarting:
            logger.info("[browser] _hard_restart 已在执行中，等待完成...")
            if self._restart_done:
                await self._restart_done.wait()
            return
        self._restarting = True
        self._restart_done = asyncio.Event()
        try:
            logger.warning("[browser] _hard_restart: 重建 Edge + context")
            async with self._inst_lock:
                await self._teardown()
                self._migrated_states.clear()
                await self._start()
        finally:
            self._restarting = False
            if self._restart_done:
                self._restart_done.set()

    async def _teardown(self):
        try:
            if self._ctx is not None:
                await self._ctx.close()
        except Exception:
            pass
        try:
            if self._browser is not None:
                await self._browser.close()
        except Exception:
            pass
        try:
            if self._browser_for_cdp is not None:
                await self._browser_for_cdp.close()
        except Exception:
            pass
        try:
            if self._pw is not None:
                await self._pw.stop()
        except Exception:
            pass
        self._ctx = None
        self._browser = None
        self._browser_for_cdp = None
        self._pw = None
        self._mode = "uninitialized"
        self._ctx_dead = False
        # 保底：_teardown 后 Edge 可能还没彻底退，强杀一次避免阻塞下次 _start
        try:
            await self._force_kill_profile_owners()
        except Exception:
            pass

    def _cleanup_stale_singleton_locks(self):
        for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            p = self._user_data_dir / name
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass

    def _check_profile_owners(self) -> list[str]:
        """返回当前占用本 user_data_dir 的 msedge.exe PID 列表。"""
        profile_path = str(self._user_data_dir).lower()
        pids: list[str] = []
        try:
            result = subprocess.run(
                ["wmic", "process", "where", "name='msedge.exe'",
                 "get", "ProcessId,CommandLine", "/format:csv"],
                capture_output=True, text=True, timeout=10,
            )
            for line in result.stdout.splitlines():
                if profile_path in line.lower():
                    fields = line.rsplit(",", 1)
                    if len(fields) == 2 and fields[1].strip().isdigit():
                        pids.append(fields[1].strip())
        except FileNotFoundError:
            try:
                cmd = (
                    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
                    f"Where-Object {{ $_.CommandLine -like '*{profile_path}*' }} | "
                    "ForEach-Object { Write-Output $_.ProcessId }"
                )
                out = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", cmd],
                    capture_output=True, text=True, timeout=10,
                )
                pids = [x.strip() for x in out.stdout.splitlines() if x.strip().isdigit()]
            except Exception:
                logger.warning("[browser] both wmic and PowerShell failed to detect Edge processes", exc_info=True)
        except Exception:
            logger.warning("[browser] wmic failed to detect Edge processes", exc_info=True)
        return pids

    async def _force_kill_profile_owners(self):
        """强杀占用本 user_data_dir 的 msedge.exe 进程，并等待确认进程已退出。

        Edge 使用 Windows ProcessSingleton — 如果旧进程还占着 profile，
        新 Edge 会静默退出，导致 Playwright 等 60s 超时。
        """
        if sys.platform != "win32":
            return
        profile_path = str(self._user_data_dir).lower()
        killed: list = []
        # 优先 wmic（Win11 24H2 前）
        try:
            result = subprocess.run(
                ["wmic", "process", "where", "name='msedge.exe'",
                 "get", "ProcessId,CommandLine", "/format:csv"],
                capture_output=True, text=True, timeout=10,
            )
            for line in result.stdout.splitlines():
                if profile_path in line.lower():
                    fields = line.rsplit(",", 1)
                    if len(fields) == 2 and fields[1].strip().isdigit():
                        pid = fields[1].strip()
                        subprocess.run(
                            ["taskkill", "/F", "/PID", pid],
                            capture_output=True, timeout=3,
                        )
                        killed.append(pid)
        except FileNotFoundError:
            try:
                cmd = (
                    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
                    f"Where-Object {{ $_.CommandLine -like '*{profile_path}*' }} | "
                    "ForEach-Object { Write-Output $_.ProcessId; Stop-Process -Id $_.ProcessId -Force }"
                )
                out = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", cmd],
                    capture_output=True, text=True, timeout=10,
                )
                killed = [x.strip() for x in out.stdout.splitlines() if x.strip().isdigit()]
            except Exception as e:
                logger.warning(f"[browser] PowerShell kill 失败: {e}")
        except Exception as e:
            logger.warning(f"[browser] wmic kill 异常: {e}")

        if killed:
            logger.info(f"[browser] 已发送终止信号给 Edge 进程: {killed}")

        # 轮询等待进程真正退出（taskkill /F 是异步的，Edge 多进程退出需要时间）
        for i in range(30):
            try:
                remaining = self._check_profile_owners()
            except Exception:
                remaining = []  # 检测失败时保守假定已清理
            if not remaining:
                logger.info(f"[browser] Edge 进程已全部退出 (确认耗时 {i * 0.2:.1f}s)")
                break
            await asyncio.sleep(0.2)
        else:
            remaining = self._check_profile_owners()
            if remaining:
                logger.warning(f"[browser] Edge 进程未完全退出，残留 PID: {remaining}，继续尝试启动")

        self._cleanup_stale_singleton_locks()

    def _attach_death_watch(self, ctx: BrowserContext):
        """ctx 被任何人 close 时立刻标记死亡，下一次 ensure_alive 重建。"""
        def _mark_dead():
            self._ctx_dead = True
            logger.warning("[browser] context close 事件触发，已标记死亡")
        try:
            ctx.on("close", lambda *_: _mark_dead())
        except Exception:
            logger.warning("[browser] failed to attach death watch to context", exc_info=True)
        if self._mode == "cdp" and self._browser_for_cdp is not None:
            try:
                self._browser_for_cdp.on("disconnected", lambda *_: _mark_dead())
            except Exception:
                logger.warning("[browser] failed to attach death watch to cdp browser", exc_info=True)

    async def _diagnose_failure(self, err: Exception):
        lines = [f"[browser:diag] 启动失败 mode={self._mode}: {err!r}"]
        try:
            out = subprocess.run(
                ["netstat", "-ano"], capture_output=True, text=True, timeout=5
            )
            port_lines = [l for l in out.stdout.splitlines() if ":9222" in l][:5]
            if port_lines:
                lines.append("[diag:netstat :9222]")
                lines.extend(port_lines)
        except Exception:
            pass
        try:
            out = subprocess.run(
                ["tasklist", "/fi", "imagename eq msedge.exe", "/fo", "csv"],
                capture_output=True, text=True, timeout=5,
            )
            tl = out.stdout.splitlines()[:6]
            if tl:
                lines.append("[diag:tasklist msedge.exe]")
                lines.extend(tl)
        except Exception:
            pass
        for name in ("SingletonLock", "SingletonSocket"):
            p = self._user_data_dir / name
            if p.exists():
                lines.append(f"[diag:lock] {p}")
        logger.error("\n".join(lines))

    async def migrate_legacy_state(self, state_file: Optional[str], force: bool = False):
        """把老 storage_state.json 的 cookies + localStorage 注入 persistent context。

        幂等检查：同一个文件路径且 mtime 未变时跳过；force=True 强制重新注入。
        """
        if not state_file or not os.path.isfile(state_file):
            return
        try:
            cur_mtime = os.path.getmtime(state_file)
        except OSError:
            cur_mtime = 0
        prev_mtime = self._migrated_states.get(state_file)
        if not force and prev_mtime is not None and cur_mtime <= prev_mtime:
            return
        if self._ctx is None:
            return
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                state = json.load(f)
            cookies = state.get("cookies", [])
            if cookies:
                try:
                    await self._ctx.add_cookies(cookies)
                except Exception as e:
                    logger.warning(f"[browser] add_cookies 失败: {e}")
            origins = state.get("origins", [])
            for entry in origins:
                origin = entry.get("origin")
                ls = entry.get("localStorage", [])
                if not origin or not ls:
                    continue
                try:
                    pg = await self._ctx.new_page()
                    try:
                        await pg.goto(origin, wait_until="domcontentloaded", timeout=15000)
                        await pg.evaluate(
                            "items => items.forEach(it => localStorage.setItem(it.name, it.value))",
                            ls,
                        )
                    finally:
                        try:
                            await pg.close()
                        except Exception:
                            pass
                except Exception as e:
                    logger.warning(f"[browser] 注入 localStorage 失败 origin={origin}: {e}")
            self._migrated_states[state_file] = cur_mtime
            logger.info(
                f"[browser] 已迁移 legacy state: {os.path.basename(state_file)} "
                f"(cookies={len(cookies)}, origins={len(origins)})"
            )
        except Exception:
            logger.exception(f"[browser] 迁移 state 失败: {state_file}")


# ═══════════════════════════════════════════════════════════════════
# Section 3 — 兼容 shim（保留旧 launch_browser / create_context 签名）
# ═══════════════════════════════════════════════════════════════════


class _CompatBrowser:
    """包装 BrowserSession 的 shim，兼容旧调用方 `await browser.close()` 等调用。"""

    def __init__(self, session: "BrowserSession"):
        self._session = session

    async def close(self):
        """no-op：真实 Edge 由 BrowserSession 统一管理，单次 RPC 不关。"""
        return

    async def new_context(self, **kwargs) -> "_CompatContext":
        await self._session.ensure_alive()
        return _CompatContext(self._session)

    async def new_isolated_context(self, storage_state=None, **kwargs):
        """创建独立 BrowserContext（非单例），用于多店铺隔离。

        每个店铺的 login state 通过 storage_state 注入独立 context，
        互不污染。调用方负责 finally 中 await context.close()。
        """
        await self._session.ensure_alive()
        kwargs.setdefault("locale", "zh-CN")
        kwargs.setdefault("timezone_id", "Asia/Shanghai")
        kwargs.setdefault("user_agent", DEFAULT_USER_AGENT)

        if getattr(self._session, "_foreground_requested", False) is True:
            if self._session._pw is None:
                raise RuntimeError("Playwright driver unavailable for foreground isolated context")
            browser_args = [
                "--window-position=0,0",
                "--window-size=1920,1040",
                "--start-maximized",
                "--disable-features=CalculateNativeWinOcclusion",
                *BROWSER_ARGS_SAFE,
            ]
            tmp_browser = await self._session._pw.chromium.launch(
                channel=self._session._channel,
                headless=False,
                args=browser_args,
            )
            iso_ctx = await tmp_browser.new_context(
                storage_state=storage_state, **kwargs
            )
            return _IsolatedContext(iso_ctx, self._session, owned_browser=tmp_browser)
        ctx = self._session.context
        if ctx is None:
            raise RuntimeError("BrowserSession context 不可用")
        browser = ctx.browser or self._session._browser
        if browser is None:
            if self._session._mode == "cdp" and self._session._browser_for_cdp is not None:
                browser = self._session._browser_for_cdp
            elif self._session._pw is not None:
                kwargs.setdefault("locale", "zh-CN")
                kwargs.setdefault("timezone_id", "Asia/Shanghai")
                kwargs.setdefault("user_agent", DEFAULT_USER_AGENT)
                tmp_browser = await self._session._pw.chromium.launch(
                    channel=self._session._channel,
                    headless=False,
                    args=BROWSER_ARGS_SAFE,
                )
                iso_ctx = await tmp_browser.new_context(
                    storage_state=storage_state, **kwargs
                )
                return _IsolatedContext(iso_ctx, self._session, owned_browser=tmp_browser)
            else:
                raise RuntimeError("无法获取底层 browser 用于创建隔离 context")
        kwargs.setdefault("locale", "zh-CN")
        kwargs.setdefault("timezone_id", "Asia/Shanghai")
        kwargs.setdefault("user_agent", DEFAULT_USER_AGENT)
        ctx = await browser.new_context(
            storage_state=storage_state, **kwargs
        )
        return _IsolatedContext(ctx, self._session)

    @property
    def contexts(self):
        ctx = self._session.context
        return [_CompatContext(self._session)] if ctx is not None else []

    @property
    def is_connected(self):
        return self._session.context is not None


class _CompatContext:
    """BrowserContext 代理：所有调用动态转发到 BrowserSession.context 的最新值，
    close() 是 no-op。底层 ctx 被 swap 也能无感自愈。"""

    __slots__ = ("_session",)

    def __init__(self, session: "BrowserSession"):
        self._session = session

    async def _live(self) -> BrowserContext:
        await self._session.ensure_alive()
        ctx = self._session.context
        if ctx is None:
            raise RuntimeError("BrowserSession context 不可用")
        return ctx

    async def close(self):
        """no-op：绝不关真实单例 context。"""
        return

    async def new_page(self):
        ctx = await self._live()
        page = await ctx.new_page()
        if getattr(self._session, "_foreground_requested", False) is True:
            await self._session._show_page(page)
        return page

    async def add_cookies(self, cookies):
        ctx = await self._live()
        return await ctx.add_cookies(cookies)

    async def storage_state(self, *args, **kwargs):
        ctx = await self._live()
        return await ctx.storage_state(*args, **kwargs)

    async def cookies(self, *args, **kwargs):
        ctx = await self._live()
        return await ctx.cookies(*args, **kwargs)

    async def clear_cookies(self, *args, **kwargs):
        ctx = await self._live()
        return await ctx.clear_cookies(*args, **kwargs)

    async def grant_permissions(self, *args, **kwargs):
        ctx = await self._live()
        return await ctx.grant_permissions(*args, **kwargs)

    async def route(self, *args, **kwargs):
        ctx = await self._live()
        return await ctx.route(*args, **kwargs)

    async def set_extra_http_headers(self, *args, **kwargs):
        ctx = await self._live()
        return await ctx.set_extra_http_headers(*args, **kwargs)

    async def expect_page(self, *args, **kwargs):
        ctx = await self._live()
        return ctx.expect_page(*args, **kwargs)

    async def wait_for_event(self, *args, **kwargs):
        ctx = await self._live()
        return await ctx.wait_for_event(*args, **kwargs)

    @property
    def pages(self):
        ctx = self._session.context
        return ctx.pages if ctx is not None else []

    @property
    def browser(self):
        ctx = self._session.context
        return ctx.browser if ctx is not None else None

    def on(self, event, handler):
        ctx = self._session.context
        if ctx is not None:
            return ctx.on(event, handler)

    def remove_listener(self, event, handler):
        ctx = self._session.context
        if ctx is not None:
            return ctx.remove_listener(event, handler)

    def __getattr__(self, name):
        """其余不常用属性/方法兜底透传到当前 ctx。"""
        ctx = self._session.context
        if ctx is None:
            raise AttributeError(name)
        return getattr(ctx, name)


class _IsolatedContext:
    """BrowserContext wrapper that keeps isolated task pages in the requested screen mode."""

    __slots__ = ("_context", "_session", "_owned_browser")

    def __init__(self, context: BrowserContext, session: "BrowserSession", owned_browser=None):
        self._context = context
        self._session = session
        self._owned_browser = owned_browser

    async def new_page(self):
        page = await self._context.new_page()
        if getattr(self._session, "_foreground_requested", False) is True:
            await force_page_foreground(page, "isolated context")
        else:
            await self._session._set_page_window_bounds(page, left=-32000, top=-32000, width=1920, height=1040)
            try:
                await page.evaluate("() => window.moveTo(-32000, -32000)")
            except Exception:
                pass
        return page

    async def close(self):
        context_error = None
        try:
            await self._context.close()
        except Exception as e:
            context_error = e
        if self._owned_browser is not None:
            try:
                await self._owned_browser.close()
            except Exception:
                pass
        if context_error is not None:
            raise context_error

    def __getattr__(self, name):
        return getattr(self._context, name)


class _ManagedStealthBrowser:
    def __init__(self, browser, manager=None):
        self._browser = browser
        self._manager = manager
        self._closed = False

    def __getattr__(self, name):
        return getattr(self._browser, name)

    async def close(self):
        if self._closed:
            return
        self._closed = True
        if self._manager is not None:
            await self._manager.__aexit__(None, None, None)
        else:
            await self._browser.close()


async def force_page_foreground(page: Page, reason: str = ""):
    """Move the exact task page to the visible screen area."""
    client = None
    try:
        client = await page.context.new_cdp_session(page)
        info = await client.send("Browser.getWindowForTarget")
        window_id = info.get("windowId")
        if window_id is not None:
            await client.send(
                "Browser.setWindowBounds",
                {
                    "windowId": window_id,
                    "bounds": {
                        "windowState": "normal",
                        "left": 0,
                        "top": 0,
                        "width": 1920,
                        "height": 1040,
                    },
                },
            )
    except Exception as e:
        logger.debug("[browser] foreground CDP window move skipped (%s): %s", reason, e)
    finally:
        if client is not None:
            try:
                await client.detach()
            except Exception:
                pass
    try:
        await page.evaluate(
            """() => {
                window.moveTo(0, 0);
                window.resizeTo(window.screen?.availWidth || 1920, window.screen?.availHeight || 1040);
                window.focus();
            }"""
        )
    except Exception as e:
        logger.debug("[browser] foreground evaluate skipped (%s): %s", reason, e)
    try:
        await page.bring_to_front()
    except Exception as e:
        logger.debug("[browser] foreground bring_to_front skipped (%s): %s", reason, e)
    try:
        await page.wait_for_timeout(200)
    except Exception:
        pass
    logger.info("[browser] foreground page requested: %s", reason or "page")


async def open_isolated_task_context(
    playwright,
    channel: str = "msedge",
    state_file: Optional[str] = None,
    foreground: bool = True,
    no_viewport: bool = True,
    **context_kwargs,
):
    """Open an isolated context for task RPCs without mixing foreground pages.

    Foreground tasks use a dedicated visible Edge process. This avoids the shared
    BrowserSession/CDP window being pulled forward while the actual task page is
    created in another context.
    """
    if foreground:
        if playwright is None:
            raise RuntimeError("foreground task browser requires a Playwright handle")
        browser_args = list(dict.fromkeys([
            "--window-position=0,0",
            "--window-size=1920,1040",
            *BROWSER_ARGS_SAFE,
        ]))
        browser = await playwright.chromium.launch(
            channel=channel,
            headless=False,
            args=browser_args,
        )
        kwargs = {
            "no_viewport": no_viewport,
            "locale": "zh-CN",
            "timezone_id": "Asia/Shanghai",
            "user_agent": DEFAULT_USER_AGENT,
            **context_kwargs,
        }
        if state_file:
            kwargs["storage_state"] = state_file
        context = await browser.new_context(**kwargs)
        logger.info("[browser] foreground isolated task browser launched (channel=%s)", channel)
        return browser, context

    browser = await launch_browser(playwright, channel=channel, foreground=False)
    context = await browser.new_isolated_context(
        storage_state=state_file,
        no_viewport=no_viewport,
        **context_kwargs,
    )
    logger.info("[browser] background isolated task context created (channel=%s)", channel)
    return browser, context


async def _legacy_stealth_launch(
    playwright,
    headless: bool,
    args,
    channel: str,
    timezone: str = None,
    locale: str = None,
    human_preset: str = "default",
    proxy: str = None,
):
    """独立路径：CloakBrowser / Camoufox，不走单例（反检测需要独立浏览器进程）。

    CloakBrowser 参数：
      timezone: IANA 时区 (如 'Asia/Shanghai')
      locale: BCP 47 语言 (如 'zh-CN')
      human_preset: 'default' 或 'careful'
      proxy: 代理 URL
    """
    try:
        import cloakbrowser  # type: ignore
        cb_kwargs = dict(
            headless=headless,
            args=args,
            stealth_args=True,
            humanize=True,
            human_preset=human_preset,
        )
        if timezone:
            cb_kwargs["timezone"] = timezone
        if locale:
            cb_kwargs["locale"] = locale
        if proxy:
            cb_kwargs["proxy"] = proxy
        browser = await cloakbrowser.launch_async(**cb_kwargs)
        logger.info(
            f"浏览器已启动 (CloakBrowser 反检测, humanize={human_preset}"
            + (f", tz={timezone}" if timezone else "")
            + (f", locale={locale}" if locale else "")
            + ")"
        )
        return _ManagedStealthBrowser(browser)
    except ImportError:
        pass
    except Exception as e:
        logger.warning(f"CloakBrowser 启动失败，尝试降级: {e!r}")
    try:
        from camoufox.async_api import AsyncCamoufox  # type: ignore
        manager = AsyncCamoufox(
            headless=headless,
            humanize=True,
            locale=locale,
            args=args,
        )
        browser = await manager.start()
        logger.info("浏览器已启动 (Camoufox 反检测)")
        return _ManagedStealthBrowser(browser, manager=manager)
    except ImportError:
        pass
    except Exception as e:
        logger.warning(f"Camoufox 启动失败，尝试降级: {e!r}")
    logger.warning("无反检测方案，回退裸 Playwright")
    if playwright is None:
        raise RuntimeError("stealth 回退需要 playwright 句柄")
    return await playwright.chromium.launch(
        headless=headless, channel=channel, args=args
    )


# ═══════════════════════════════════════════════════════════════════
# Section 4 — 公开 API（19 个调用方通过 compat shim 使用）
# ═══════════════════════════════════════════════════════════════════

async def launch_browser(
    playwright=None,
    channel: str = "msedge",
    args: Optional[list] = None,
    headless: bool = False,
    foreground: bool = False,
    use_cloakbrowser: bool = False,
    use_stealth: bool = False,
    stealth_timezone: str = None,
    stealth_locale: str = None,
    stealth_human_preset: str = "default",
    stealth_proxy: str = None,
):
    """
    兼容入口：默认走 BrowserSession 单例；use_stealth=True 走独立反检测浏览器。
    返回值旧调用方用 `browser.close()` / `browser.new_context()` 都能工作。

    CloakBrowser 参数（仅 use_stealth=True 时生效）：
      stealth_timezone: IANA 时区，如 'Asia/Shanghai'
      stealth_locale: BCP 47 语言，如 'zh-CN'
      stealth_human_preset: 'default' 或 'careful'
      stealth_proxy: 代理 URL
    """
    if args is None:
        args = BROWSER_ARGS_SAFE

    if use_cloakbrowser or use_stealth:
        return await _legacy_stealth_launch(
            playwright,
            headless,
            args,
            channel,
            timezone=stealth_timezone,
            locale=stealth_locale,
            human_preset=stealth_human_preset,
            proxy=stealth_proxy,
        )

    sess = await BrowserSession.get()
    await sess.ensure_alive()
    always_foreground = os.getenv("JVLANG_BROWSER_ALWAYS_FOREGROUND", "1") != "0"
    should_foreground = bool(foreground or (always_foreground and not headless))
    sess._foreground_requested = should_foreground
    logger.info(f"浏览器已启动 (channel={channel}, mode={sess.mode})")
    if should_foreground:
        await asyncio.sleep(0.8)
        await sess.show()
    else:
        await sess.hide()
    return _CompatBrowser(sess)


async def create_context(
    browser,
    state_file: Optional[str] = None,
    no_viewport: bool = False,
    user_agent: Optional[str] = None,
    browser_type: str = "edge",
) -> BrowserContext:
    """
    兼容入口：
    - 对 BrowserSession 走单例 context（复用登录态，不关默认页）
    - 对 stealth 返回的 Browser 对象走 new_context（原逻辑）
    """
    if isinstance(browser, _CompatBrowser):
        sess = browser._session
        await sess.ensure_alive()
        if state_file:
            # 切换 state 文件时强制重新注入（否则 mtime 缓存导致旧 cookie 残留）
            force = getattr(sess, '_last_state_file', None) != state_file
            sess._last_state_file = state_file
            await sess.migrate_legacy_state(state_file, force=force)
        logger.info("浏览器上下文已创建 (persistent, shared)")
        return _CompatContext(sess)  # type: ignore[return-value]

    # stealth 路径：Browser 对象，走原生 new_context
    kwargs = {}
    if state_file and os.path.exists(state_file):
        kwargs["storage_state"] = state_file
    if no_viewport:
        kwargs["no_viewport"] = True
    else:
        kwargs["viewport"] = {"width": 1920, "height": 1080}
        kwargs["locale"] = "zh-CN"
        kwargs["timezone_id"] = "Asia/Shanghai"
        kwargs["extra_http_headers"] = {"Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
    if user_agent:
        kwargs["user_agent"] = user_agent
    elif not isinstance(browser, _ManagedStealthBrowser):
        kwargs["user_agent"] = DEFAULT_USER_AGENT
    context = await browser.new_context(**kwargs)
    logger.info("浏览器上下文已创建 (stealth)")
    return context


async def handle_popups(page: Page, max_attempts: int = 3):
    logger.info("正在扫描并清理弹窗...")
    for i in range(max_attempts):
        try:
            if await page.evaluate(POPUP_JS):
                logger.info(f"成功关闭弹窗 (第{i+1}次)")
                await asyncio.sleep(1)
            else:
                break
        except Exception as e:
            logger.warning(f"弹窗处理异常: {e}")
            break


async def check_login_state(
    page: Page, check_url: str, success_indicator: str, timeout: int = 10000
) -> bool:
    try:
        await page.goto(check_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_selector(success_indicator, timeout=timeout)
        logger.info("登录状态有效")
        return True
    except Exception:
        logger.warning("登录状态已过期或无效")
        return False
