import argparse
import getpass
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse


PAGES = [
    ("dashboard", "/jvlang/dashboard"),
    ("products", "/jvlang/products"),
    ("platforms", "/jvlang/platforms"),
    ("tasks", "/jvlang/tasks"),
    ("accounts", "/jvlang/accounts"),
    ("content monitor", "/jvlang/content-monitor"),
]

TOKEN_KEYS = ("jvlang_auth_token", "jvlang_refresh_token")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Browser smoke test for Jvlang production UI.")
    parser.add_argument("--base-url", default="https://jvlangai.com")
    parser.add_argument("--username", default=os.environ.get("ECOM_SMOKE_USER", ""))
    parser.add_argument("--browser-path", default=os.environ.get("ECOM_BROWSER_PATH", ""))
    parser.add_argument("--timeout-ms", type=int, default=30000)
    parser.add_argument("--slow-mo-ms", type=int, default=0)
    parser.add_argument("--headed", action="store_true")
    return parser.parse_args()


def find_browser(explicit_path: str) -> str:
    if explicit_path and Path(explicit_path).exists():
        return explicit_path

    candidates = [
        os.environ.get("ECOM_BROWSER_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return ""


def is_localhost(hostname: str) -> bool:
    return hostname in {"localhost", "127.0.0.1", "::1"}


def same_origin(url: str, base: str) -> bool:
    parsed = urlparse(url)
    base_parsed = urlparse(base)
    return (
        parsed.scheme == base_parsed.scheme
        and parsed.hostname == base_parsed.hostname
        and (parsed.port or default_port(parsed.scheme)) == (base_parsed.port or default_port(base_parsed.scheme))
    )


def default_port(scheme: str) -> int:
    return 443 if scheme == "https" else 80


def clean_text(value: str, limit: int = 300) -> str:
    value = re.sub(r"\s+", " ", value or "").strip()
    return value[:limit]


def wait_for_quiet_page(page, timeout_ms: int) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 10000))
    except Exception:
        page.wait_for_timeout(1200)


def wait_for_path(page, expected_path: str, timeout_ms: int) -> None:
    page.wait_for_function(
        "(path) => window.location.pathname === path",
        arg=expected_path,
        timeout=timeout_ms,
    )


def snapshot(page, artifacts_dir: Path, name: str) -> str:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    path = artifacts_dir / f"{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return str(path)


def main() -> int:
    args = parse_args()
    base_url = args.base_url.rstrip("/")
    username = args.username.strip()
    password = os.environ.get("ECOM_SMOKE_PASSWORD", "")

    if not username:
        username = input("Username: ").strip()
    if not password:
        password = getpass.getpass("Password: ")

    if not username or not password:
        print("[fail] username and password are required")
        return 1

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[fail] Python package 'playwright' is not installed")
        print("[hint] Install it in the active Python environment, then rerun this script.")
        return 1

    browser_path = find_browser(args.browser_path)
    parsed_base = urlparse(base_url)
    public_target = not is_localhost(parsed_base.hostname or "")
    artifacts_dir = Path("data") / "debug_screenshots" / "smoke-browser"

    print(f"[info] browser smoke target: {base_url}")
    print(f"[info] user: {username}")
    print(f"[info] mode: {'headed' if args.headed else 'headless'}")
    if browser_path:
        print(f"[info] browser: {browser_path}")
    else:
        print("[info] browser: Playwright default chromium")

    console_errors = []
    page_errors = []
    bad_responses = []
    failed_requests = []
    unexpected_proxy_images = []

    def record_response(response):
        url = response.url
        if not same_origin(url, base_url):
            return
        path = urlparse(url).path
        if path == "/favicon.ico":
            return
        status = response.status
        if status >= 400:
            bad_responses.append(f"HTTP {status} {url}")

    def record_request(request):
        url = request.url
        if not same_origin(url, base_url):
            return
        path = urlparse(url).path
        if public_target and "/products/images/" in path:
            unexpected_proxy_images.append(url)

    def record_failed_request(request):
        url = request.url
        if same_origin(url, base_url):
            failure = request.failure or ""
            if "ERR_ABORTED" in failure:
                return
            failed_requests.append(f"{failure} {url}")

    page = None

    try:
        with sync_playwright() as p:
            launch_kwargs = {
                "headless": not args.headed,
                "slow_mo": args.slow_mo_ms,
            }
            if browser_path:
                launch_kwargs["executable_path"] = browser_path

            browser = p.chromium.launch(**launch_kwargs)
            context = browser.new_context(
                viewport={"width": 1440, "height": 1000},
                ignore_https_errors=False,
            )
            page = context.new_page()
            page.set_default_timeout(args.timeout_ms)

            page.on("console", lambda msg: console_errors.append(clean_text(msg.text)) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(clean_text(str(err))))
            page.on("response", record_response)
            page.on("request", record_request)
            page.on("requestfailed", record_failed_request)

            login_url = urljoin(base_url + "/", "jvlang/login")
            page.goto(login_url, wait_until="domcontentloaded")
            wait_for_quiet_page(page, args.timeout_ms)
            page.locator("#username").wait_for(state="visible")
            page.locator("#password").wait_for(state="visible")
            page.locator("form button[type='submit']").wait_for(state="visible")
            page.locator("#username").fill(username)
            page.locator("#password").fill(password)
            page.locator("form button[type='submit']").click()
            wait_for_path(page, "/jvlang/dashboard", args.timeout_ms)
            wait_for_quiet_page(page, args.timeout_ms)

            tokens = page.evaluate(
                """(keys) => keys.map((key) => [key, Boolean(window.localStorage.getItem(key))])""",
                list(TOKEN_KEYS),
            )
            if not any(found for _, found in tokens):
                raise RuntimeError("login completed but no auth token was stored")
            print("[ok] login reached dashboard")

            for name, path in PAGES:
                target = urljoin(base_url + "/", path.lstrip("/"))
                page.goto(target, wait_until="domcontentloaded")
                wait_for_quiet_page(page, args.timeout_ms)
                current_path = urlparse(page.url).path
                if current_path == "/jvlang/login":
                    raise RuntimeError(f"{name} redirected to login")
                if not current_path.startswith(path):
                    raise RuntimeError(f"{name} landed on unexpected URL: {page.url}")
                body_len = page.evaluate("document.body ? document.body.innerText.trim().length : 0")
                if body_len < 10:
                    raise RuntimeError(f"{name} rendered almost empty body")
                print(f"[ok] {name} {path}")

            context.close()
            browser.close()

    except (PlaywrightTimeoutError, PlaywrightError, RuntimeError) as exc:
        if page is not None:
            try:
                image = snapshot(page, artifacts_dir, f"failed-{int(time.time())}")
                print(f"[info] failure screenshot: {image}")
            except Exception:
                pass
        try:
            current_url = page.url if page is not None else ""
            if current_url:
                print(f"[info] current url: {current_url}")
        except Exception:
            pass
        try:
            body = clean_text(page.inner_text("body"), 500) if page is not None else ""
            if body:
                print(f"[info] page text: {body}")
        except Exception:
            pass
        try:
            if page is not None:
                browser.close()
        except Exception:
            pass
        print(f"[fail] browser smoke stopped: {exc}")
        return 1

    findings = []
    findings.extend(f"console error: {item}" for item in console_errors)
    findings.extend(f"page error: {item}" for item in page_errors)
    findings.extend(f"bad response: {item}" for item in bad_responses)
    findings.extend(f"failed request: {item}" for item in failed_requests)
    findings.extend(f"unexpected public product image proxy request: {item}" for item in unexpected_proxy_images)

    if findings:
        print("[fail] browser smoke found frontend issues")
        for item in findings[:40]:
            print(f"  - {item}")
        if len(findings) > 40:
            print(f"  - ... {len(findings) - 40} more")
        return 1

    print("[ok] browser smoke passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
