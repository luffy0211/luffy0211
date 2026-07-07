"""
Pinduoduo login helper: captcha/password login + save storage state.
Added: slider-captcha detection and drag-solving (when auto-solve enabled).
"""
import asyncio
import json
import os
import random
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playwright.async_api import async_playwright
from utils.logger import setup_logger
import config as jvlang_config

BROWSER_CHANNEL = jvlang_config.BROWSER_CHANNEL
STATE_DIR = jvlang_config.STATE_DIR
get_state_file = jvlang_config.get_state_file
PINDUODUO_LOGIN_URL = jvlang_config.PINDUODUO_LOGIN_URL

logger = setup_logger("pinduoduo_login")

PDD_CAPTCHA_AUTO_SOLVE = os.getenv("PDD_CAPTCHA_AUTO_SOLVE", "1").lower() in {"1", "true", "yes", "on"}
PDD_CAPTCHA_SOLVE_ATTEMPTS = int(os.getenv("PDD_CAPTCHA_SOLVE_ATTEMPTS", "3"))
PDD_CAPTCHA_SLIDER_HALF_EXTRA_PX = float(os.getenv("PDD_CAPTCHA_SLIDER_HALF_EXTRA_PX", "0"))
PDD_CAPTCHA_SLIDE_OFFSET_PX = float(os.getenv("PDD_CAPTCHA_SLIDE_OFFSET_PX", "0"))
PDD_CAPTCHA_SLIDE_TIMEOUT_MS = int(os.getenv("PDD_CAPTCHA_SLIDE_TIMEOUT_MS", "12000"))
PDD_CAPTCHA_DETECTOR_SCRIPT = os.getenv(
    "PDD_CAPTCHA_DETECTOR_SCRIPT",
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "jvlang",
        "captcha",
        "slider_gap_x.py",
    ),
)
PDD_CAPTCHA_DETECTOR_PYTHON = os.getenv(
    "PDD_CAPTCHA_DETECTOR_PYTHON",
    sys.executable,
)

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except Exception:
    cv2 = None
    np = None


async def is_page_closed(page) -> bool:
    try:
        return page.is_closed()
    except Exception:
        return True


def _to_abs(path: str) -> str:
    if not path:
        return ""
    return os.path.abspath(os.path.expanduser(os.path.expandvars(path)))


async def _first_visible_locator(page, selectors: list[str], timeout_ms: int = 800):
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            if not await locator.count():
                continue
            if not await locator.is_visible():
                continue
            box = await locator.bounding_box()
            if not box or box.get("width", 0) <= 0 or box.get("height", 0) <= 0:
                continue
            return locator
        except Exception:
            continue
    return None


async def detect_pdd_captcha(page) -> dict:
    """Detect whether Pinduoduo slider captcha is shown."""
    try:
        if await is_page_closed(page):
            return {"found": False}
        return await page.evaluate(
            """() => {
                const visible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && Number(style.opacity || 1) !== 0
                        && rect.width > 0
                        && rect.height > 0;
                };
                const selectors = [
                    '#slide-captcha-dialog',
                    '.captcha-wrapper__slider',
                    '.captcha-source.slider-img',
                    '#slide-button',
                    '.slide-bg',
                ];
                for (const selector of selectors) {
                    const el = document.querySelector(selector);
                    if (visible(el)) {
                        const root = el.closest('[data-testid=\"beast-core-modal-body\"], .captcha-wrapper, body') || el;
                        const text = String(root.innerText || root.textContent || '').replace(/\\s+/g, ' ').trim();
                        return {found: true, type: 'slider', selector, text: text.slice(0, 160)};
                    }
                }
                const bodyText = String(document.body?.innerText || '').replace(/\\s+/g, ' ').trim();
                const words = ['请向右滑块完成拼图', '滑块完成拼图', '安全验证', '验证码'];
                const word = words.find((item) => bodyText.includes(item));
                if (word) return {found: true, type: 'slider', selector: 'text', text: word};
                return {found: false};
            }"""
        )
    except Exception:
        return {"found": False}


def _read_image_size(path: str):
    if cv2 is None:
        return None
    data = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if data is None or len(data.shape) < 2:
        return None
    h, w = data.shape[:2]
    return int(w), int(h)


def _solve_slider_gap_with_script(background_path: str, slider_path: str):
    detector = _to_abs(PDD_CAPTCHA_DETECTOR_SCRIPT)
    python_exec = _to_abs(PDD_CAPTCHA_DETECTOR_PYTHON)
    if not detector or not os.path.exists(detector) or not python_exec or not os.path.exists(python_exec):
        return None
    try:
        proc = subprocess.run(
            [
                python_exec,
                detector,
                "--background",
                background_path,
                "--slider",
                slider_path,
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )
    except Exception:
        return None
    if proc.returncode != 0 or not proc.stdout:
        return None
    try:
        data = json.loads(proc.stdout.strip())
        x = data.get("x")
        if x is None:
            return None
        return {"x": float(x), "score": data.get("score")}
    except Exception:
        return None


def _detect_slider_gap_local(background_path: str, slider_path: str):
    if cv2 is None or np is None:
        return None
    try:
        bg = cv2.imdecode(np.fromfile(background_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        slider = cv2.imdecode(np.fromfile(slider_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if bg is None or slider is None:
            return None
        if len(slider.shape) == 3 and slider.shape[2] == 4:
            alpha = slider[:, :, 3]
            ys, xs = np.where(alpha < 255)
            if len(xs) > 0 and len(ys) > 0:
                l, r = int(xs.min()), int(xs.max()) + 1
                t, b = int(ys.min()), int(ys.max()) + 1
                slider = slider[t:b, l:r]
        if len(slider.shape) == 3 and slider.shape[2] == 4:
            slider = cv2.cvtColor(slider, cv2.COLOR_BGRA2BGR)
        if len(bg.shape) == 3 and bg.shape[2] == 4:
            bg = cv2.cvtColor(bg, cv2.COLOR_BGRA2BGR)

        bg_gray = cv2.cvtColor(bg, cv2.COLOR_BGR2GRAY)
        slider_gray = cv2.cvtColor(slider, cv2.COLOR_BGR2GRAY)
        bg_canny = cv2.Canny(bg_gray, 100, 200)
        slider_canny = cv2.Canny(slider_gray, 100, 200)
        result = cv2.matchTemplate(
            cv2.cvtColor(bg_canny, cv2.COLOR_GRAY2BGR),
            cv2.cvtColor(slider_canny, cv2.COLOR_GRAY2BGR),
            cv2.TM_CCOEFF_NORMED,
        )
        _, score, _, max_loc = cv2.minMaxLoc(result)
        return {"x": float(max_loc[0]), "score": float(score)}
    except Exception:
        return None


def _solve_slider_gap(background_path: str, slider_path: str):
    return (
        _solve_slider_gap_with_script(background_path, slider_path)
        or _detect_slider_gap_local(background_path, slider_path)
    )


async def _drag_slider_track(page, handle_x: float, handle_y: float, distance: float):
    distance = max(0.0, float(distance))
    if distance <= 0.5:
        await page.mouse.move(handle_x, handle_y, steps=1)
        await page.mouse.down()
        await page.mouse.up()
        return
    await page.mouse.move(handle_x, handle_y, steps=random.randint(10, 20))
    await page.mouse.down()
    await page.wait_for_timeout(random.randint(30, 80))
    steps = max(12, int(distance / 4))
    for i in range(1, steps + 1):
        target = distance * i / steps
        await page.mouse.move(
            handle_x + target,
            handle_y + random.uniform(-2, 2),
            steps=1,
        )
        await page.wait_for_timeout(random.randint(6, 22))
    await page.mouse.up()


def _calc_slider_distance(gap_x: float, background_box: dict, handle_box: dict, background_size: tuple[int, int] | None):
    bg_css_width = float(background_box.get("width") or 0)
    bg_image_width = float(background_size[0] if background_size else bg_css_width)
    scale = 1.0
    if bg_css_width > 1 and bg_image_width > 1:
        scale = bg_css_width / bg_image_width
    handle_width = float(handle_box.get("width") or 0)
    max_distance = max(0.0, bg_css_width - handle_width)
    if max_distance <= 0:
        return 0.0
    distance = (
        gap_x * scale
        + (handle_width / 2.0)
        + PDD_CAPTCHA_SLIDER_HALF_EXTRA_PX
        + PDD_CAPTCHA_SLIDE_OFFSET_PX
    )
    return max(0.0, min(distance, max_distance))


def _is_pdd_non_login_url(url: str) -> bool:
    if not url or "mms.pinduoduo.com" not in url:
        return False
    return "login" not in url and "passport" not in url


async def _page_left_login_flow(page) -> bool:
    try:
        if await is_page_closed(page):
            return False
        if _is_pdd_non_login_url(page.url):
            return True
        return bool(await _is_login_completed(page))
    except Exception:
        return False


async def solve_pdd_slider_captcha(page, captcha_info: dict | None = None) -> bool:
    if not PDD_CAPTCHA_AUTO_SOLVE:
        return False
    background_selectors = [".slider-img-bg", ".captcha-source.slider-img", ".slide-bg", "[class*=\"slider-bg\"]"]
    slider_selectors = [".slider-item", ".captcha-source.slider-img", "[class*=\"slider-item\"]", ".slider-source"]
    handle_selectors = [
        "#slide-button",
        "[class*=\"slide-button\"]",
        "[class*=\"slider-btn\"]",
        "[class*=\"drag-btn\"]",
    ]
    info = captcha_info
    for attempt in range(1, PDD_CAPTCHA_SOLVE_ATTEMPTS + 1):
        if not info:
            info = await detect_pdd_captcha(page)
        if not info.get("found"):
            return True

        background = await _first_visible_locator(page, background_selectors)
        slider = await _first_visible_locator(page, slider_selectors)
        handle = await _first_visible_locator(page, handle_selectors)
        if not background or not slider or not handle:
            logger.warning(f"pdd login: missing slider elements on attempt {attempt}")
            return False

        with tempfile.TemporaryDirectory() as tmpdir:
            bg_path = os.path.join(tmpdir, f"bg_{attempt}.png")
            slider_path = os.path.join(tmpdir, f"slider_{attempt}.png")
            try:
                await background.screenshot(path=bg_path)
                await slider.screenshot(path=slider_path)
            except Exception as exc:
                if await _page_left_login_flow(page):
                    logger.info("pdd login: page left login flow while capturing slider; treating as logged in")
                    return True
                logger.warning(f"pdd login: slider screenshot failed on attempt {attempt}: {exc}")
                return False
            detection = _solve_slider_gap(bg_path, slider_path)
            bg_size = _read_image_size(bg_path)

        if not detection:
            logger.warning(f"pdd login: gap detect failed on attempt {attempt}")
            await page.wait_for_timeout(random.randint(500, 900))
            info = None
            continue

        bg_box = await background.bounding_box()
        handle_box = await handle.bounding_box()
        if not bg_box or not handle_box:
            return False

        distance = _calc_slider_distance(
            gap_x=float(detection.get("x", 0)),
            background_box=bg_box,
            handle_box=handle_box,
            background_size=bg_size,
        )
        start_x = handle_box["x"] + handle_box["width"] / 2
        start_y = handle_box["y"] + handle_box["height"] / 2
        await _drag_slider_track(page, start_x, start_y, distance)
        await page.wait_for_timeout(int(PDD_CAPTCHA_SLIDE_TIMEOUT_MS / 2))
        info = await detect_pdd_captcha(page)
        if not info.get("found"):
            logger.info(f"pdd login slider solved attempt={attempt}, distance={distance:.2f}, score={detection.get('score')}")
            return True
        await page.wait_for_timeout(random.randint(700, 1300))
    return False


async def handle_pdd_captcha(page) -> bool:
    if await is_page_closed(page):
        return False
    info = await detect_pdd_captcha(page)
    if not info.get("found"):
        return True
    if not PDD_CAPTCHA_AUTO_SOLVE:
        logger.warning("检测到登录页出现拼多多滑块验证码（手动模式）")
        return True
    try:
        solved = await solve_pdd_slider_captcha(page, info)
    except Exception as exc:
        if await _page_left_login_flow(page):
            logger.info("pdd login: page left login flow during captcha handling; treating as logged in")
            return True
        logger.warning(f"登录页滑块验证码处理异常，请手动处理: {exc}")
        return True
    if solved:
        return True
    logger.warning("登录页滑块验证码自动识别失败，请手动拖动")
    return True


async def _is_login_completed(page) -> bool:
    return await page.evaluate(
        """() => {
            const url = window.location.href || '';
            if (!url.includes('mms.pinduoduo.com')) return false;
            if (url.includes('login') || url.includes('passport')) return false;
            const loginAreaSelectors = '.qrcode, #qrcode, [class*=\"qrcode\"], .login-form, .login-box, [class*=\"login-wrapper\"], canvas';
            if (document.querySelector(loginAreaSelectors)) return false;
            return document.querySelector('.sidebar, .menu, [class*=\"goods\"], [class*=\"header\"], [class*=\"nav\"], [class*=\"tab\"], [class*=\"container\"]') !== null;
        }"""
    )


async def _wait_for_login_result(page, timeout_minutes: int = 10):
    deadline = time.time() + timeout_minutes * 60
    interval_ms = 1200

    # Perform an immediate captcha check as soon as the login page is reached.
    if not await handle_pdd_captcha(page):
        return False

    while time.time() < deadline:
        if await is_page_closed(page):
            return False
        if await _is_login_completed(page):
            return True
        await handle_pdd_captcha(page)
        await page.wait_for_timeout(interval_ms)
    return False


async def login_and_save_state(account_name=None, timeout_minutes: int = 10):
    """Login interactively and save Pinduoduo storage state."""
    state_file = get_state_file("pinduoduo", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=BROWSER_CHANNEL,
            args=["--start-maximized"],
        )
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("打开拼多多商家后台登录...")
        await page.goto(PINDUODUO_LOGIN_URL, timeout=60000)
        logger.info("=" * 60)
        logger.info(f"请在浏览器中完成验证码/手机或账号密码登录，超时时间 {timeout_minutes} 分钟")
        logger.info("=" * 60)

        login_ok = await _wait_for_login_result(page, timeout_minutes=timeout_minutes)
        if not login_ok and page.url != PINDUODUO_LOGIN_URL:
            login_ok = True
            logger.info("页面跳转离开登录页，认为已登录成功")

        if login_ok:
            try:
                await context.storage_state(path=state_file)
                logger.info(f"登录成功并保存状态: {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，未保存状态")

        await browser.close()


async def login_interactive(page, context, state_file: str, timeout_minutes: int = 10):
    """Used by uploader when reusing an existing page/context."""
    logger.info("=" * 60)
    logger.info("登录状态检测中，请在浏览器内完成登录（支持验证码滑块）...")
    logger.info("=" * 60)

    try:
        await page.goto(PINDUODUO_LOGIN_URL, timeout=30000)
    except Exception:
        pass

    if not await _wait_for_login_result(page, timeout_minutes=timeout_minutes):
        logger.error("登录超时未完成")
        return False
    try:
        await context.storage_state(path=state_file)
        logger.info(f"登录状态已更新: {state_file}")
        return True
    except Exception as e:
        logger.error(f"登录状态保存失败: {e}")
        return False


if __name__ == "__main__":
    print("\nPinduoduo 登录脚本（含滑块验证码处理）")
    print("=" * 60)
    asyncio.run(login_and_save_state())
