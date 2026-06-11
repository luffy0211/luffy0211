"""Package hot-reload modules → upload OSS → update ECS module_version

Usage:
    python build_modules.py                      # deploy to stable channel
    python build_modules.py --channel beta       # deploy to beta channel
    python build_modules.py --version 1.1.64     # override version
    python build_modules.py --dry-run            # build zip only, no upload
    python build_modules.py --check-only         # validate imports only
"""
import os
import sys
import json
import hashlib
import shutil
import tempfile
import zipfile
import subprocess
import ast
import argparse
import zlib
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCE_DIR = os.path.join(SCRIPT_DIR, "backend", "jvlang")
ENCRYPTED_MODULE_SUFFIX = ".pye"
ENCRYPTED_MODULE_MAGIC = b"JVLMOD1\n"
ENCRYPTED_MODULE_KEY = (
    os.getenv("JVLANG_MODULE_KEY", "").encode("utf-8")
    or b"jvlang-agent-module-key-2026-06"
)

HOT_RELOAD_FILES = [
    "config.py", "database.py", "models.py",
    "agent_rpc/__init__.py", "agent_rpc/rpc_schemas.py", "agent_rpc/rpc_crawl_url.py",
    "agent_rpc/rpc_3e3e_selection.py", "agent_rpc/rpc_content_monitor.py", "agent_rpc/rpc_upload_batch.py",
    "agent_rpc/rpc_login.py", "agent_rpc/rpc_get_login_status.py", "agent_rpc/task_browser.py",
    "agent_rpc/rpc_tracking_export.py", "agent_rpc/rpc_tracking_export_unmarked.py",
    "agent_rpc/rpc_after_sale_query.py",
    "agent_rpc/rpc_logout.py", "agent_rpc/rpc_publish_note.py",
    "agent_rpc/rpc_publish_content.py",
    "agent_rpc/xhs_auth_state.py",
    "agent_rpc/rpc_doudian_monitor.py", "agent_rpc/rpc_generate_note.py",
    "agent_rpc/rpc_generate_images.py", "agent_rpc/rpc_batch_generate.py", "agent_rpc/rpc_seedance_video.py", "agent_rpc/rpc_xhs_monitor.py",
    "agent_rpc/rpc_qianniu_monitor.py",
    "agent_rpc/rpc_pinduoduo_monitor.py", "agent_rpc/rpc_shipinhao_monitor.py",
    "uploader/__init__.py",
    "uploader/shipinhao_uploader.py", "uploader/xiaohongshu_uploader.py",
    "uploader/doudian_uploader.py", "uploader/doudian_image_text_publisher_v2.py", "uploader/qianniu_uploader.py",
    "uploader/qianniu_image_text_publisher.py",
    "uploader/pinduoduo_uploader.py", "uploader/xhs_note_publisher.py",
    "crawler/__init__.py", "crawler/tmall_crawler.py", "crawler/3e3e.py",
    "crawler/doudian_product_crawler.py",
    "login/__init__.py", "login/taobao_login.py",
    "login/shipinhao_login.py", "login/doudian_login.py",
    "login/qianniu_login.py", "login/e3e3_login.py",
    "login/xiaohongshu_login.py", "login/xhs_note_login.py",
    "login/pinduoduo_login.py",
    "services/crawler_service.py", "services/uploader_service.py",
    "services/note_copy_quality.py",
    "services/xhs_note_metrics_store.py",
    "services/pricing.py",
    "ai/image_utils.py", "ai/note_prompts.py", "ai/video_preprocess.py", "ai/seedance_video.py",
    "utils/__init__.py", "utils/browser.py", "utils/excel.py", "utils/image.py",
    "utils/logger.py", "utils/material_claims.py",
    "agent_scripts/txt33.py", "agent_scripts/txt33update.py",
    "agent_scripts/doudian_image_text_monitor.py",
    "agent_scripts/xhs_note_monitor.py", "crawler/scrape_xhs_creator_notes.py",
]

BASE_MODULES = {
    "utils", "utils.browser", "utils.logger", "utils.excel", "utils.image",
    "jvlang.utils", "jvlang.utils.browser", "jvlang.utils.logger",
    "jvlang.utils.excel", "jvlang.utils.image",
    "playwright", "playwright.async_api", "playwright.sync_api",
    "aiohttp", "websockets", "openpyxl", "bs4", "lxml", "requests", "httpx",
    "asyncio", "json", "os", "sys", "time", "logging", "re", "pathlib",
    "importlib", "traceback", "hashlib", "subprocess", "secrets", "string",
    "platform", "datetime", "collections", "typing", "io", "shutil",
    "PIL",
    "config", "jvlang.config",
    "runtime_paths", "jvlang.runtime_paths",
    "sqlalchemy", "sqlalchemy.ext.asyncio", "sqlalchemy.orm", "aiosqlite",
    "cloakbrowser", "camoufox", "camoufox.async_api",
    "cv2", "oss2",  # seedance video generation
    "pydantic",  # RPC parameter validation
}


def load_env():
    env = {}
    env_file = os.path.join(SCRIPT_DIR, ".env")
    try:
        for line in open(env_file, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return env


def parse_imports(filepath):
    imports = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
    except SyntaxError as e:
        print(f"  [WARN] Syntax error {filepath}: {e}")
        return imports
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
    return imports


def validate_imports(build_dir):
    all_files = set()
    for root, dirs, files in os.walk(build_dir):
        for f in files:
            if f.endswith(".py"):
                all_files.add(os.path.relpath(os.path.join(root, f), build_dir).replace("\\", "/"))

    hot_modules = set()
    for relpath in all_files:
        parts = relpath.replace("/", ".").replace(".py", "").split(".")
        for i in range(1, len(parts) + 1):
            hot_modules.add(".".join(parts[:i]))

    errors = []
    for root, dirs, files in os.walk(build_dir):
        for f in files:
            if not f.endswith(".py"):
                continue
            filepath = os.path.join(root, f)
            for imp in parse_imports(filepath):
                local_module = os.path.join(os.path.dirname(filepath), *imp.split(".")) + ".py"
                local_package = os.path.join(os.path.dirname(filepath), *imp.split("."), "__init__.py")
                if os.path.exists(local_module) or os.path.exists(local_package):
                    continue
                if imp in BASE_MODULES:
                    continue
                if imp in hot_modules:
                    continue
                if imp.split(".")[0] in sys.stdlib_module_names:
                    continue
                if imp.startswith("jvlang."):
                    continue  # provided by base agent EXE
                errors.append(f"{os.path.relpath(filepath, build_dir)}: cannot resolve import '{imp}'")
    return errors


def setup_build_dir(build_dir):
    """Copy HOT_RELOAD_FILES into build_dir with jvlang/ namespace mirrors."""
    for relpath in HOT_RELOAD_FILES:
        src = os.path.join(SOURCE_DIR, relpath)
        dst = os.path.join(build_dir, relpath)
        if not os.path.exists(src):
            print(f"  [WARN] file not found, skipped: {relpath}")
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)

    # Root modules → jvlang/<module>.py (for `from jvlang.<module> import ...`)
    jvlang_dir = os.path.join(build_dir, "jvlang")
    os.makedirs(jvlang_dir, exist_ok=True)
    for filename in ("config.py", "database.py", "models.py"):
        src = os.path.join(build_dir, filename)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(jvlang_dir, filename))

    # Copy hot-reloaded package mirrors into jvlang/ for `from jvlang.* import ...`.
    for subdir in ["services", "ai", "utils", "uploader", "login", "crawler", "agent_rpc"]:
        src_sub = os.path.join(build_dir, subdir)
        dst_sub = os.path.join(jvlang_dir, subdir)
        if os.path.isdir(src_sub):
            os.makedirs(dst_sub, exist_ok=True)
            shutil.copytree(src_sub, dst_sub, dirs_exist_ok=True)

    # agent_scripts → jvlang/agent_scripts
    scripts_src = os.path.join(build_dir, "agent_scripts")
    scripts_dst = os.path.join(jvlang_dir, "agent_scripts")
    if os.path.isdir(scripts_src):
        os.makedirs(scripts_dst, exist_ok=True)
        for item in os.listdir(scripts_src):
            s = os.path.join(scripts_src, item)
            d = os.path.join(scripts_dst, item)
            if os.path.isfile(s):
                shutil.copy2(s, d)

    # The protected Agent no longer carries built-in business modules, so the
    # hot-reload bundle owns the jvlang package namespace.
    Path(os.path.join(jvlang_dir, "__init__.py")).touch()

    # Ensure __init__.py in jvlang subdirs.
    # agent_scripts 保持命名空间包（无 __init__.py）。
    for subdir in ["services", "ai", "utils", "uploader", "login", "crawler", "agent_rpc"]:
        init = os.path.join(jvlang_dir, subdir, "__init__.py")
        os.makedirs(os.path.dirname(init), exist_ok=True)
        if not os.path.exists(init):
            Path(init).touch()


def _xor_crypt(data: bytes, key: bytes = ENCRYPTED_MODULE_KEY) -> bytes:
    if not key:
        raise RuntimeError("missing module encryption key")
    key_len = len(key)
    return bytes(byte ^ key[idx % key_len] for idx, byte in enumerate(data))


def _encrypt_source(source: bytes) -> bytes:
    return ENCRYPTED_MODULE_MAGIC + _xor_crypt(zlib.compress(source, level=9))


def encrypt_python_sources(build_dir):
    converted = 0
    for root, _dirs, files in os.walk(build_dir):
        for filename in files:
            if not filename.endswith(".py"):
                continue
            source_path = os.path.join(root, filename)
            encrypted_path = source_path[:-3] + ENCRYPTED_MODULE_SUFFIX
            with open(source_path, "rb") as f:
                encrypted = _encrypt_source(f.read())
            with open(encrypted_path, "wb") as f:
                f.write(encrypted)
            os.remove(source_path)
            converted += 1
    print(f"  [OK] Encrypted Python sources: {converted} files")


def build_module_zip(version, *, plain_source=False):
    build_dir = tempfile.mkdtemp(prefix="module-build-")
    try:
        setup_build_dir(build_dir)

        # Validate imports
        errors = validate_imports(build_dir)
        if errors:
            print("  [ERROR] Import validation failed:")
            for err in errors:
                print(f"    - {err}")
            sys.exit(1)
        print("  [OK] Import validation passed")

        if not plain_source:
            encrypt_python_sources(build_dir)
        else:
            print("  [WARN] Plain source module package requested")

        # Package zip
        dist_dir = os.path.join(SCRIPT_DIR, "dist")
        os.makedirs(dist_dir, exist_ok=True)
        zip_path = os.path.join(dist_dir, f"module-{version}.zip")
        shutil.make_archive(zip_path[:-4], "zip", build_dir)

        # SHA256
        with open(zip_path, "rb") as f:
            sha256 = hashlib.sha256(f.read()).hexdigest()

        size_kb = os.path.getsize(zip_path) / 1024
        print(f"  Module zip: {zip_path} ({size_kb:.0f}KB, SHA256={sha256[:16]}...)")
        return zip_path, sha256
    finally:
        shutil.rmtree(build_dir)


def upload_to_oss(zip_path, version):
    import oss2
    env = load_env()
    auth = oss2.Auth(env["OSS_ACCESS_KEY_ID"], env["OSS_ACCESS_KEY_SECRET"])
    endpoint = "https://oss-cn-hangzhou.aliyuncs.com"
    bucket = oss2.Bucket(auth, endpoint, "jvlangai-downloads", enable_crc=False)
    target = f"modules/module-{version}.zip"
    bucket.put_object_from_file(target, zip_path)
    url = f"https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/{target}"
    print(f"  OSS: {url}")
    return url


def update_ecs_release(channel, version, url, sha256, min_exe=""):
    release = {
        "module_version": version,
        "module_url": url,
        "module_sha256": sha256,
        "min_exe_version": min_exe,
    }
    filename = "MODULE_RELEASE.json" if channel == "stable" else f"MODULE_RELEASE_{channel.upper()}.json"
    local_path = os.path.join(SCRIPT_DIR, filename)
    with open(local_path, "w", encoding="utf-8") as f:
        json.dump(release, f, ensure_ascii=False, indent=2)
    print(f"  Local: {local_path}")

    ssh_alias = os.getenv("ECS_SSH_ALIAS", "jvlangai-ecs")
    remote_path = f"/opt/ecom-image-optimizer/{filename}"
    result = subprocess.run(
        ["scp", local_path, f"{ssh_alias}:{remote_path}"],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        print(f"  ECS: {remote_path}")
    else:
        print(f"  [WARN] SCP failed: {result.stderr.strip()}")
        print(f"  Please manually copy {local_path} to ECS {remote_path}")


def main():
    parser = argparse.ArgumentParser(description="Build and deploy hot-reload modules")
    parser.add_argument("--version", help="Module version (default: read from VERSION file)")
    parser.add_argument("--channel", default="stable", choices=["stable", "beta"])
    parser.add_argument("--dry-run", action="store_true", help="Build zip only, no upload/deploy")
    parser.add_argument("--check-only", action="store_true", help="Validate imports only")
    parser.add_argument("--min-exe", default="", help="Minimum EXE version required")
    parser.add_argument(
        "--plain-source",
        action="store_true",
        help="Package .py sources instead of encrypted .pye modules (debug only)",
    )
    args = parser.parse_args()

    # Determine version
    if args.version:
        version = args.version
    else:
        version_file = os.path.join(SCRIPT_DIR, "VERSION")
        with open(version_file, "r", encoding="utf-8") as f:
            version = f.read().strip()
    print(f"Module version: {version} (channel={args.channel})")

    if args.check_only:
        build_dir = tempfile.mkdtemp(prefix="module-check-")
        try:
            setup_build_dir(build_dir)
            errors = validate_imports(build_dir)
            if errors:
                for e in errors:
                    print(f"  ERR: {e}")
                sys.exit(1)
            print("  OK: all imports resolvable")
        finally:
            shutil.rmtree(build_dir)
        return

    # Build
    zip_path, sha256 = build_module_zip(version, plain_source=args.plain_source)

    if args.dry_run:
        print("  [DRY-RUN] Skipping upload and deploy")
        return

    # Upload to OSS
    url = upload_to_oss(zip_path, version)

    # Update ECS release metadata
    update_ecs_release(args.channel, version, url, sha256, args.min_exe)

    print(f"\nDone! Module v{version} ({args.channel}) ready.")
    print(f"  Clients will auto-load on next startup.")


if __name__ == "__main__":
    main()
