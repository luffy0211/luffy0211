#!/usr/bin/env python3
"""
inject_checkpoint.py — Source-level patcher that wraps each wrappable step in
`process_single_item` with `async with checkpoint(...)`.

Pipeline:
  analyze_uploader.py  →  JSON report  →  inject_checkpoint.py  →  patched .py

Usage:
  # dry-run (does not touch files):
  python inject_checkpoint.py --target=pinduoduo
  python inject_checkpoint.py --target=all

  # write changes:
  python inject_checkpoint.py --target=pinduoduo --apply

  # consume an existing analyze report instead of re-running:
  python inject_checkpoint.py --report=analyze.json --apply

Design notes:
  - We do NOT use ast.unparse because it loses comments and reformats code.
    Instead we splice raw source lines: indent the call statement(s) by 4
    spaces and prepend `async with checkpoint(...)` on the line above.
  - Steps within a single file are processed in reverse line order so earlier
    line numbers stay stable.
  - Idempotent: if a step is already preceded by `async with checkpoint(`,
    skip it.
  - Skips any step whose surface line is not a plain `await ...` or
    `<lhs> = await ...` statement (e.g. `if await foo(page):`).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[3]

ANALYZE_SCRIPT = Path(__file__).with_name("analyze_uploader.py")

# Lines we are willing to wrap. Anything else (e.g. `if await foo(page):`,
# `[await foo(page) for ...]`) is skipped with a warning.
LINE_PATTERN_AWAIT = re.compile(r"^\s*await\s+\w")
LINE_PATTERN_ASSIGN_AWAIT = re.compile(r"^\s*[\w\.\[\],\s]+\s*=\s*await\s+\w")

IMPORT_LINE = "from jvlang.utils.checkpoint import checkpoint"


@dataclass
class StepEdit:
    line: int  # 1-based, first source line of the await statement
    end_line: int  # inclusive
    indent: str
    intent: str
    platform: str
    step_index: int  # 1-based index within file (matches order in report)
    name: str

    def render_with_block(self) -> str:
        intent_lit = json.dumps(self.intent, ensure_ascii=False)
        return (
            f"{self.indent}async with checkpoint("
            f"platform={json.dumps(self.platform)}, "
            f"step={self.step_index}, "
            f"intent={intent_lit}, "
            f"item=item):\n"
        )


@dataclass
class FilePlan:
    path: Path
    relative: str
    platform: str
    edits: list[StepEdit]
    skipped: list[str]
    needs_import: bool


def _run_analyzer(target: str) -> dict:
    cmd = [
        sys.executable,
        str(ANALYZE_SCRIPT),
        f"--target={target}",
    ]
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


def _classify_line(line_text: str) -> str:
    """Return one of: 'await', 'assign_await', 'unsupported'."""
    if LINE_PATTERN_AWAIT.match(line_text):
        return "await"
    if LINE_PATTERN_ASSIGN_AWAIT.match(line_text):
        return "assign_await"
    return "unsupported"


def _leading_whitespace(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def _already_wrapped(lines: list[str], step_line_idx_1based: int) -> bool:
    """Check whether the line above is `async with checkpoint(...)`."""
    if step_line_idx_1based <= 1:
        return False
    above = lines[step_line_idx_1based - 2]
    return "async with checkpoint(" in above


def _build_plan(report: dict) -> FilePlan:
    rel = report["file"]
    abs_path = REPO_ROOT / rel
    platform = report.get("platform") or abs_path.stem

    source = abs_path.read_text(encoding="utf-8").splitlines(keepends=True)
    edits: list[StepEdit] = []
    skipped: list[str] = []

    needs_import = not any(IMPORT_LINE in line for line in source)

    for idx, step in enumerate(report.get("wrappable_steps") or [], start=1):
        line = step["line"]
        end_line = step.get("end_line", line)
        intent = step.get("intent") or step.get("name") or f"step_{idx}"
        name = step.get("name") or "unknown"

        if line < 1 or line > len(source):
            skipped.append(f"step #{idx} {name}@L{line}: line out of range")
            continue

        text = source[line - 1].rstrip("\n").rstrip("\r")
        kind = _classify_line(text)
        if kind == "unsupported":
            skipped.append(
                f"step #{idx} {name}@L{line}: not a plain await/assign-await line "
                f"({text.strip()[:60]})"
            )
            continue

        if _already_wrapped(source, line):
            skipped.append(f"step #{idx} {name}@L{line}: already wrapped (idempotent skip)")
            continue

        edits.append(
            StepEdit(
                line=line,
                end_line=end_line,
                indent=_leading_whitespace(source[line - 1]),
                intent=intent,
                platform=platform,
                step_index=idx,
                name=name,
            )
        )

    return FilePlan(
        path=abs_path,
        relative=rel,
        platform=platform,
        edits=edits,
        skipped=skipped,
        needs_import=needs_import,
    )


def _apply_plan(plan: FilePlan) -> str:
    """Return new source text after applying all edits in reverse order."""
    source = plan.path.read_text(encoding="utf-8").splitlines(keepends=True)

    for edit in sorted(plan.edits, key=lambda e: e.line, reverse=True):
        # 1) indent the awaited statement(s) by 4 extra spaces
        for i in range(edit.line - 1, edit.end_line):
            source[i] = "    " + source[i]
        # 2) prepend the with-block opener line above
        opener = edit.render_with_block()
        source.insert(edit.line - 1, opener)

    if plan.needs_import:
        source = _inject_import(source)

    return "".join(source)


def _inject_import(lines: list[str]) -> list[str]:
    """Insert `from jvlang.utils.checkpoint import checkpoint` after the last
    module-level import statement. Uses AST to correctly handle multi-line
    `from foo import (\n    a,\n    b,\n)` blocks (end_lineno is the closing
    paren).

    Falls back to inserting after the module docstring (or at file top if
    neither imports nor docstring exist).
    """
    import ast as _ast

    new_line = IMPORT_LINE + "\n"
    source = "".join(lines)
    try:
        tree = _ast.parse(source)
    except SyntaxError:
        # Source is not parseable yet (we may be called mid-edit). Best-effort
        # fallback: insert at top.
        return [new_line] + list(lines)

    last_import_end_line = 0  # 1-based, inclusive
    docstring_end_line = 0

    for stmt in tree.body:
        if isinstance(stmt, (_ast.Import, _ast.ImportFrom)):
            end_line = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
            if end_line > last_import_end_line:
                last_import_end_line = end_line
        elif isinstance(stmt, _ast.Expr) and isinstance(stmt.value, _ast.Constant) and isinstance(stmt.value.value, str):
            # Module docstring
            if docstring_end_line == 0:
                docstring_end_line = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno

    if last_import_end_line > 0:
        insert_at = last_import_end_line  # 0-based index = end_lineno (since lines are 1-based)
    elif docstring_end_line > 0:
        insert_at = docstring_end_line
    else:
        insert_at = 0

    out = list(lines)
    out.insert(insert_at, new_line)
    return out


def _print_dry_run(plan: FilePlan) -> None:
    print(f"  📄 {plan.relative}  (platform={plan.platform})")
    if plan.needs_import:
        print(f"     + import: {IMPORT_LINE}")
    for e in plan.edits:
        print(
            f"     + L{e.line:4d} step #{e.step_index} {e.name:30s} → "
            f"async with checkpoint(intent={e.intent!r})"
        )
    for s in plan.skipped:
        print(f"     - skip: {s}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="all")
    parser.add_argument("--report", default=None, help="path to existing analyze JSON")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="actually write files (default is dry-run)",
    )
    args = parser.parse_args()

    if args.report:
        with open(args.report, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = _run_analyzer(args.target)

    plans: list[FilePlan] = []
    fatal = False
    for report in data.get("reports") or []:
        if "error" in report:
            sys.stderr.write(
                f"  ⚠️  {report.get('file', '?')}: {report['error']}\n"
            )
            fatal = True
            continue
        plans.append(_build_plan(report))

    print(f"\n=== uploader-self-heal {'APPLY' if args.apply else 'DRY RUN'} ===\n")
    for plan in plans:
        _print_dry_run(plan)
        print()

    total_edits = sum(len(p.edits) for p in plans)
    total_skipped = sum(len(p.skipped) for p in plans)
    print(f"summary: {total_edits} edits across {len(plans)} files, {total_skipped} skipped")

    if not args.apply:
        print("\n(dry-run — no files written. Add --apply to write.)")
        return 0 if not fatal else 1

    if total_edits == 0:
        print("\nnothing to apply.")
        return 0

    for plan in plans:
        if not plan.edits and not plan.needs_import:
            continue
        new_text = _apply_plan(plan)
        plan.path.write_text(new_text, encoding="utf-8")
        print(f"  ✓ wrote {plan.relative}")

    print("\n✅ apply done. Next steps:")
    print("   1. python -m py_compile <each modified file>")
    print("   2. git diff backend/jvlang/uploader/ backend/jvlang/agent_scripts/")
    print("   3. run a real upload task to verify")
    print("   4. git add + commit when satisfied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
