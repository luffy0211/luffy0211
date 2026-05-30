#!/usr/bin/env python3
"""
verify_changes.py — Post-injection sanity checks.

Runs after `inject_checkpoint.py --apply` to confirm:
  1. py_compile passes on every modified file
  2. ast.parse re-confirms (catches things py_compile may not)
  3. number of `async with checkpoint(` blocks matches the analyze report
  4. import smoke test for each modified module
  5. prints `git diff --stat` and a next-steps banner

Usage:
  python verify_changes.py
  python verify_changes.py --target=pinduoduo
  python verify_changes.py --report=analyze.json
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import py_compile
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
ANALYZE_SCRIPT = Path(__file__).with_name("analyze_uploader.py")
BACKEND_DIR = REPO_ROOT / "backend"

CHECKPOINT_RE = re.compile(r"async with checkpoint\(")
IMPORT_LINE = "from jvlang.utils.checkpoint import checkpoint"

REQUIRED_TEMPLATES = [
    REPO_ROOT / "backend" / "jvlang" / "utils" / "checkpoint.py",
    REPO_ROOT / "backend" / "jvlang" / "services" / "ai_selector_repair.py",
]


def _run_analyzer(target: str) -> dict:
    cmd = [sys.executable, str(ANALYZE_SCRIPT), f"--target={target}"]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(f"analyze_uploader.py failed (exit {proc.returncode})")
    return json.loads(proc.stdout)


def _check_py_compile(path: Path) -> tuple[bool, str]:
    try:
        py_compile.compile(str(path), doraise=True)
        return True, ""
    except py_compile.PyCompileError as e:
        return False, str(e)


def _check_ast_parse(path: Path) -> tuple[bool, str]:
    try:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        return True, ""
    except SyntaxError as e:
        return False, str(e)


def _count_checkpoints(path: Path) -> int:
    return len(CHECKPOINT_RE.findall(path.read_text(encoding="utf-8")))


def _has_import(path: Path) -> bool:
    return IMPORT_LINE in path.read_text(encoding="utf-8")


def _import_smoke(module_dotted: str) -> tuple[bool, str]:
    """Try to import without actually executing top-level side effects on the
    real backend. We use importlib's spec_from_file_location so the test does
    not pollute sys.modules of any running Python service."""
    parts = module_dotted.split(".")
    rel = Path(*parts).with_suffix(".py")
    abs_path = BACKEND_DIR / rel
    if not abs_path.exists():
        return False, f"file not found: {abs_path}"
    spec = importlib.util.spec_from_file_location(module_dotted, abs_path)
    if spec is None or spec.loader is None:
        return False, "spec_from_file_location returned None"
    module = importlib.util.module_from_spec(spec)
    try:
        # Make sure relative imports resolve: prepend backend/ to sys.path
        if str(BACKEND_DIR) not in sys.path:
            sys.path.insert(0, str(BACKEND_DIR))
        spec.loader.exec_module(module)
        return True, ""
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="all")
    parser.add_argument("--report", default=None)
    parser.add_argument(
        "--skip-import",
        action="store_true",
        help="skip the import smoke test (e.g. when running on a CI sandbox without deps)",
    )
    args = parser.parse_args()

    if args.report:
        with open(args.report, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = _run_analyzer(args.target)

    print("\n=== uploader-self-heal verify ===\n")

    # Stage 0: required template files exist
    print("[0] checking required template installations")
    missing_templates: list[Path] = []
    for tpl in REQUIRED_TEMPLATES:
        if tpl.exists():
            print(f"    ✓ {tpl.relative_to(REPO_ROOT)}")
        else:
            print(f"    ✗ MISSING: {tpl.relative_to(REPO_ROOT)}")
            missing_templates.append(tpl)
    if missing_templates:
        print(
            "\n    ⚠️  Templates not installed. Run:\n"
            "       cp skills/uploader-self-heal/templates/checkpoint_lib.py "
            "backend/jvlang/utils/checkpoint.py\n"
            "       cp skills/uploader-self-heal/templates/ai_repair_lib.py "
            "backend/jvlang/services/ai_selector_repair.py"
        )

    findings: list[tuple[str, str, str]] = []  # (file, level, message)
    overall_ok = True

    if missing_templates:
        for tpl in missing_templates:
            findings.append(
                (str(tpl.relative_to(REPO_ROOT)), "WARN", "template not installed")
            )

    # Stage 1-4: per-file checks
    for report in data.get("reports") or []:
        if "error" in report:
            findings.append((report.get("file", "?"), "ERROR", report["error"]))
            overall_ok = False
            continue

        rel = report["file"]
        path = REPO_ROOT / rel
        # After injection, analyzer reports wrappable=0 (steps already wrapped).
        # Compare against the union of wrappable + already_wrapped instead.
        expected_steps = (
            report["summary"]["wrappable"] + report["summary"].get("already_wrapped", 0)
        )

        print(f"\n[1] {rel}")

        ok, err = _check_py_compile(path)
        if ok:
            print("    ✓ py_compile")
        else:
            print(f"    ✗ py_compile: {err}")
            findings.append((rel, "ERROR", f"py_compile: {err}"))
            overall_ok = False
            continue

        ok, err = _check_ast_parse(path)
        if ok:
            print("    ✓ ast.parse")
        else:
            print(f"    ✗ ast.parse: {err}")
            findings.append((rel, "ERROR", f"ast.parse: {err}"))
            overall_ok = False
            continue

        actual = _count_checkpoints(path)
        if actual == expected_steps:
            print(f"    ✓ {actual} checkpoint blocks (matches analyzer)")
        elif actual == 0:
            print(f"    ⚠️  0 checkpoint blocks — was --apply skipped?")
            findings.append((rel, "WARN", "no checkpoint blocks; injection not yet applied?"))
        else:
            print(
                f"    ⚠️  {actual} checkpoint blocks vs {expected_steps} expected"
            )
            findings.append(
                (rel, "WARN", f"checkpoint count mismatch: {actual} vs {expected_steps}")
            )

        if _has_import(path):
            print(f"    ✓ '{IMPORT_LINE}' present")
        else:
            print(f"    ⚠️  missing import: {IMPORT_LINE}")
            findings.append((rel, "WARN", "checkpoint import missing"))

        if not args.skip_import and not missing_templates:
            # derive dotted module path (drop "backend/" prefix and ".py")
            parts = list(Path(rel).parts)
            if parts and parts[0] == "backend":
                parts = parts[1:]
            dotted = ".".join(parts).removesuffix(".py")
            ok, err = _import_smoke(dotted)
            if ok:
                print(f"    ✓ import smoke: {dotted}")
            else:
                print(f"    ✗ import smoke: {err}")
                findings.append((rel, "ERROR", f"import smoke: {err}"))
                overall_ok = False

    # Stage 5: git diff stat
    print("\n[5] git diff --stat")
    try:
        diff = subprocess.run(
            [
                "git",
                "diff",
                "--stat",
                "--",
                "backend/jvlang/uploader/",
                "backend/jvlang/agent_scripts/txt33update.py",
                "backend/jvlang/utils/checkpoint.py",
                "backend/jvlang/services/ai_selector_repair.py",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if diff.stdout.strip():
            for line in diff.stdout.splitlines():
                print(f"    {line}")
        else:
            print("    (no tracked changes — files may be unmodified or new untracked)")
    except FileNotFoundError:
        print("    (git not available)")

    # Stage 6: summary banner
    print("\n=== summary ===")
    if overall_ok and not findings:
        print("✅ all checks passed.")
    elif overall_ok:
        print(f"✅ no errors. {len(findings)} warning(s):")
        for f, lvl, msg in findings:
            print(f"   [{lvl}] {f}: {msg}")
    else:
        print(f"❌ {sum(1 for _, lvl, _ in findings if lvl == 'ERROR')} error(s),"
              f" {sum(1 for _, lvl, _ in findings if lvl == 'WARN')} warning(s):")
        for f, lvl, msg in findings:
            print(f"   [{lvl}] {f}: {msg}")

    print("\nNext steps for the user:")
    print("  1. git diff backend/jvlang/uploader/  # human review")
    print("  2. run a real upload task on pinduoduo (smallest, easiest)")
    print("  3. tail backend/jvlang/state/uploader_metrics.jsonl for live data")
    print("  4. when satisfied: git add + git commit")
    print("  rollback: git checkout HEAD -- backend/jvlang/uploader/ "
          "backend/jvlang/agent_scripts/txt33update.py && "
          "rm backend/jvlang/utils/checkpoint.py "
          "backend/jvlang/services/ai_selector_repair.py")

    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
