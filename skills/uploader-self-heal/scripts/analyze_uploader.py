#!/usr/bin/env python3
"""
analyze_uploader.py — AST analyzer for Jvlang uploader files

Scans `process_single_item(page, item, index)` style functions and reports each
"wrappable step" (i.e. `await some_func(page, ...)`) along with its inferred
business intent extracted from preceding numbered comments.

Output: JSON to stdout. The companion `inject_checkpoint.py` consumes this output.

Usage:
  python analyze_uploader.py                        # analyze all 6 known files
  python analyze_uploader.py --target=pinduoduo
  python analyze_uploader.py --target=all
  python analyze_uploader.py --file=path/to/foo.py  # custom file
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

TARGETS = {
    "doudian": "backend/jvlang/uploader/doudian_uploader.py",
    "qianniu": "backend/jvlang/uploader/qianniu_uploader.py",
    "xiaohongshu": "backend/jvlang/uploader/xiaohongshu_uploader.py",
    "shipinhao": "backend/jvlang/uploader/shipinhao_uploader.py",
    "pinduoduo": "backend/jvlang/uploader/pinduoduo_uploader.py",
    "txt33update": "backend/jvlang/agent_scripts/txt33update.py",
}

HELPER_BLACKLIST = {
    "is_page_closed",
    "check_and_relogin",
    "detect_and_solve_captcha",
    "dismiss_modal_popup",
    "dismiss_overlay",
    "random_pause",
    "random_delay",
    "human_type",
    "human_clear_and_type",
    "wait_and_click_enabled",
    "_navigate_via_seller_home",
    "_drag_slider_at",
}

INTENT_RE = re.compile(
    r"^\s*#\s*(?:步骤\s*)?(\d+(?:\.\d+)?[a-zA-Z]?)\s*[.:：]\s*(.+?)\s*$"
)

FALLBACK_INTENT = {
    "upload_main_images": "上传主图",
    "upload_images": "上传主图",
    "upload_spec_images": "上传规格图",
    "upload_sku_images": "上传 SKU 图",
    "upload_sku_images_pdd": "上传 SKU 图",
    "fill_title": "填写标题",
    "fill_title_manual": "手动填写标题",
    "generate_title_ai": "AI 生成标题",
    "click_confirm_next": "点击下一步",
    "click_next_button": "点击下一步",
    "click_next_step": "点击下一步",
    "click_ai_use_immediately": "点击立即使用",
    "set_presale_mode": "设置预售",
    "handle_size_template": "处理尺码模板",
    "select_size_spec": "选择尺码规格",
    "select_brand": "选择品牌",
    "fill_attribute_fields": "填写属性",
    "fill_product_attributes": "填写商品属性",
    "fill_attributes_fuzzy": "填写属性(模糊)",
    "fill_colors": "填写颜色",
    "fill_colors_pd": "填写颜色",
    "fill_colors_pdd": "填写颜色",
    "fill_colors_and_images": "填写颜色及图片",
    "fill_sizes": "填写尺码",
    "select_sizes": "选择尺码",
    "select_sizes_checkbox": "选择尺码",
    "select_size_mapping": "尺码映射",
    "fill_input_field": "填写字段",
    "select_dropdown": "下拉选择",
    "select_style": "选择风格",
    "select_age_multiple": "选择适用年龄",
    "batch_fill_price_stock": "批量填写价格库存",
    "fill_price_stock": "填写价格库存",
    "fill_price_stock_pdd": "填写价格库存",
    "patch_table_prices": "表格内改价",
    "wait_category_ready": "等待类目加载",
    "try_one_key_reuse": "一键复用",
}


def _is_call_with_page_first_arg(call: ast.Call) -> bool:
    """Detect `await some_func(page, ...)` shape."""
    if not call.args:
        return False
    first = call.args[0]
    if isinstance(first, ast.Name) and first.id == "page":
        return True
    return False


def _call_func_name(call: ast.Call) -> str | None:
    """Return bare function name if `await name(page, ...)`, None for page method calls."""
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        # `await page.something(...)` or `await obj.method(...)` → not a step
        return None
    return None


def _classify_await(node: ast.Await) -> dict:
    """Classify an Await node. Returns dict with at least 'kind' key."""
    if not isinstance(node.value, ast.Call):
        return {"kind": "other_await"}
    call = node.value
    func = call.func

    if isinstance(func, ast.Attribute):
        attr_name = func.attr
        # await page.evaluate(...)
        owner = func.value
        if isinstance(owner, ast.Name) and owner.id == "page":
            if attr_name == "evaluate":
                return {"kind": "evaluate", "line": node.lineno}
            return {"kind": "page_method", "line": node.lineno, "attr": attr_name}
        return {"kind": "method_chain", "line": node.lineno}

    name = _call_func_name(call)
    if name is None:
        return {"kind": "other_await", "line": node.lineno}

    if not _is_call_with_page_first_arg(call):
        return {"kind": "non_page_call", "line": node.lineno, "name": name}

    if name in HELPER_BLACKLIST:
        return {
            "kind": "helper_skipped",
            "line": node.lineno,
            "name": name,
            "reason": f"helper blacklist: {name}",
        }

    if name.startswith("_"):
        return {
            "kind": "helper_skipped",
            "line": node.lineno,
            "name": name,
            "reason": "private helper (leading underscore)",
        }

    return {
        "kind": "wrappable",
        "line": node.lineno,
        "end_line": getattr(node, "end_lineno", node.lineno),
        "call_lineno": call.lineno,
        "call_end_lineno": getattr(call, "end_lineno", call.lineno),
        "name": name,
    }


class _StepCollector(ast.NodeVisitor):
    """Walk into nested If/Try/For/While/With bodies but don't recurse into FunctionDef."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self._block_stack: list[str] = []

    def _record(self, info: dict) -> None:
        if self._block_stack:
            info["in_block"] = " > ".join(self._block_stack)
        else:
            info["in_block"] = "top"
        self.events.append(info)

    def visit_Await(self, node: ast.Await) -> None:
        info = _classify_await(node)
        self._record(info)
        # don't generic_visit into Await's value (already classified)

    def _enter(self, label: str, body: list[ast.stmt]) -> None:
        self._block_stack.append(label)
        for stmt in body:
            self.visit(stmt)
        self._block_stack.pop()

    def visit_If(self, node: ast.If) -> None:
        # Use the textual condition snippet as block label
        try:
            cond = ast.unparse(node.test)
        except Exception:
            cond = "?"
        if len(cond) > 40:
            cond = cond[:37] + "..."
        self._enter(f"if {cond}", node.body)
        if node.orelse:
            self._enter(f"else of: if {cond}", node.orelse)

    def visit_Try(self, node: ast.Try) -> None:
        self._enter("try", node.body)
        for handler in node.handlers:
            self._enter("except", handler.body)
        if node.orelse:
            self._enter("try-else", node.orelse)
        if node.finalbody:
            self._enter("finally", node.finalbody)

    def visit_For(self, node: ast.For) -> None:
        try:
            target = ast.unparse(node.target)
            it = ast.unparse(node.iter)
        except Exception:
            target, it = "?", "?"
        self._enter(f"for {target} in {it}", node.body)

    def visit_While(self, node: ast.While) -> None:
        self._enter("while", node.body)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        # Skip recursion into existing checkpoints to detect prior injection
        items_text = []
        for item in node.items:
            try:
                items_text.append(ast.unparse(item.context_expr))
            except Exception:
                items_text.append("?")
        label = f"async with {', '.join(items_text)}"
        if "checkpoint(" in label:
            self.events.append(
                {"kind": "already_wrapped", "line": node.lineno, "label": label}
            )
            return
        self._enter(label, node.body)

    def visit_With(self, node: ast.With) -> None:
        self._enter("with", node.body)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        # do not descend into nested functions
        return

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        return


def _build_comment_index(source_lines: list[str]) -> dict[int, str]:
    """Map line number → intent string for any line that is a numbered comment."""
    index: dict[int, str] = {}
    for i, raw in enumerate(source_lines, start=1):
        m = INTENT_RE.match(raw)
        if m:
            num, text = m.group(1), m.group(2)
            text = text.strip().rstrip("（(")
            index[i] = text
    return index


def _find_intent_for_step(
    step_line: int, comment_index: dict[int, str], lookback: int = 8
) -> str | None:
    """Walk upward up to `lookback` lines to find the nearest numbered comment."""
    for line in range(step_line - 1, max(step_line - lookback - 1, 0), -1):
        if line in comment_index:
            return comment_index[line]
    return None


def analyze_file(path: Path) -> dict:
    """Analyze a single uploader file. Returns a dict report."""
    source = path.read_text(encoding="utf-8")
    source_lines = source.splitlines()

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as e:
        return {
            "file": str(path.relative_to(REPO_ROOT)),
            "error": f"SyntaxError: {e}",
        }

    entry = None
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "process_single_item":
            entry = node
            break

    if entry is None:
        return {
            "file": str(path.relative_to(REPO_ROOT)),
            "error": "process_single_item not found",
        }

    collector = _StepCollector()
    for stmt in entry.body:
        collector.visit(stmt)

    comment_index = _build_comment_index(source_lines)

    wrappable_steps: list[dict] = []
    skipped: list[dict] = []
    already_wrapped = 0
    warnings: list[str] = []
    seen_intents: dict[str, list[int]] = {}

    for ev in collector.events:
        kind = ev.get("kind")
        if kind == "wrappable":
            line = ev["line"]
            name = ev["name"]
            intent = _find_intent_for_step(line, comment_index)
            if intent is None:
                intent = FALLBACK_INTENT.get(name, name)
                ev["intent_source"] = "fallback"
            else:
                ev["intent_source"] = "comment"
            ev["intent"] = intent
            seen_intents.setdefault(intent, []).append(line)
            wrappable_steps.append(ev)
        elif kind == "already_wrapped":
            already_wrapped += 1
        elif kind in {"helper_skipped", "page_method", "evaluate", "method_chain", "non_page_call", "other_await"}:
            skipped.append(ev)

    for intent, lines in seen_intents.items():
        if len(lines) > 1:
            warnings.append(
                f"duplicate intent '{intent}' at lines {lines} — auto-disambiguated by step index"
            )

    if already_wrapped > 0:
        warnings.append(
            f"{already_wrapped} step(s) already wrapped by `async with checkpoint(...)`; idempotent skip on inject"
        )

    return {
        "file": str(path.relative_to(REPO_ROOT)),
        "platform": _platform_from_path(path),
        "entry_function": {
            "name": entry.name,
            "line": entry.lineno,
            "end_line": getattr(entry, "end_lineno", entry.lineno),
        },
        "wrappable_steps": wrappable_steps,
        "skipped": skipped,
        "already_wrapped_count": already_wrapped,
        "warnings": warnings,
        "summary": {
            "wrappable": len(wrappable_steps),
            "skipped": len(skipped),
            "already_wrapped": already_wrapped,
        },
    }


def _platform_from_path(path: Path) -> str:
    name = path.name
    for key, rel in TARGETS.items():
        if Path(rel).name == name:
            return key
    return path.stem


def _resolve_targets(target: str, custom_file: str | None) -> list[Path]:
    if custom_file:
        p = Path(custom_file)
        if not p.is_absolute():
            p = REPO_ROOT / p
        return [p]
    if target == "all":
        return [REPO_ROOT / rel for rel in TARGETS.values()]
    if target in TARGETS:
        return [REPO_ROOT / TARGETS[target]]
    raise SystemExit(f"unknown --target={target}; valid: all, {', '.join(TARGETS.keys())}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        default="all",
        help=f"one of: all, {', '.join(TARGETS.keys())}",
    )
    parser.add_argument("--file", default=None, help="analyze a custom file path")
    parser.add_argument("--pretty", action="store_true", help="pretty-print JSON")
    args = parser.parse_args()

    targets = _resolve_targets(args.target, args.file)
    reports = []
    for path in targets:
        if not path.exists():
            reports.append({"file": str(path), "error": "file not found"})
            continue
        reports.append(analyze_file(path))

    output = {
        "tool": "uploader-self-heal/analyze_uploader",
        "repo_root": str(REPO_ROOT),
        "targets": [str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p) for p in targets],
        "reports": reports,
    }

    if args.pretty:
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
    else:
        json.dump(output, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
