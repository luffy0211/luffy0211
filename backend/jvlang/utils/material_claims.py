"""Helpers for keeping fabric/material claims factual in generated copy."""
from __future__ import annotations

import re
from typing import Any


GENERIC_MATERIAL_MARKERS = (
    "其他材质",
    "其它材质",
    "其他",
    "其它",
    "未知",
    "未填",
    "无",
)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _normalize(value: str) -> str:
    return (
        _text(value)
        .replace(" ", "")
        .replace("（", "(")
        .replace("）", ")")
        .upper()
    )


def is_generic_material(material: Any) -> bool:
    raw = _text(material)
    if not raw:
        return True
    compact = raw.replace(" ", "")
    return any(marker in compact for marker in GENERIC_MATERIAL_MARKERS)


def confirms_cotton_material(material: Any) -> bool:
    """Return True only when the composition field itself confirms pure cotton."""
    raw = _text(material)
    if not raw or is_generic_material(raw):
        return False
    normalized = _normalize(raw)
    return bool(
        "纯棉" in raw
        or "全棉" in raw
        or re.search(r"(?:100%棉|100%纯棉|棉100%|棉\(100%\)|COTTON100%)", normalized)
    )


def safe_material_label(material: Any, fabric: Any = "", default: str = "常规童装面料") -> str:
    """Public material wording.

    `其他材质(100%) + 面料=棉` means composition is not confirmed. It may be
    described as a cotton-type fabric, but not as pure cotton or 100% cotton.
    """
    material_text = _text(material)
    fabric_text = _text(fabric)
    if material_text and not is_generic_material(material_text):
        return material_text
    if fabric_text and not is_generic_material(fabric_text):
        if "棉" in fabric_text:
            return "棉类面料"
        return fabric_text
    return default


def safe_material_tag_label(material: Any, fabric: Any = "") -> str:
    label = safe_material_label(material, fabric, default="")
    if not label:
        return ""
    if label == "棉类面料":
        return "棉类面料"
    if confirms_cotton_material(material):
        return "棉质面料"
    if "棉" in label:
        return "棉感面料"
    if re.search(r"[%()（）\d]", label) or len(label) > 8:
        return ""
    return label


_PERCENT_COTTON_RE = re.compile(
    r"(?:100\s*%\s*(?:纯?棉|棉感?)|棉\s*\(\s*100\s*%\s*\)|棉\s*100\s*%|百分百纯?棉)",
    re.I,
)
_PURE_COTTON_RE = re.compile(r"(?:纯棉|全棉)")


def sanitize_cotton_claims(
    value: Any,
    *,
    material: Any,
    fabric: Any = "",
    unconfirmed_replacement: str = "棉类面料",
    confirmed_percent_replacement: str | None = None,
) -> tuple[str, list[str]]:
    """Remove cotton composition claims that are not confirmed by material data."""
    result = _text(value)
    if not result:
        return result, []

    reasons: list[str] = []
    confirmed = confirms_cotton_material(material)

    if confirmed and confirmed_percent_replacement:
        result, count = _PERCENT_COTTON_RE.subn(confirmed_percent_replacement, result)
        if count:
            reasons.append("删除面料百分比表达")
    elif not confirmed:
        result, count = _PERCENT_COTTON_RE.subn(unconfirmed_replacement, result)
        if count:
            reasons.append("100%棉未在商品材质字段确认")

    if not confirmed:
        result, count = _PURE_COTTON_RE.subn(unconfirmed_replacement, result)
        if count:
            reasons.append("纯棉未在商品材质字段确认")

    result = re.sub(rf"(?:{re.escape(unconfirmed_replacement)})+", unconfirmed_replacement, result)
    return result.strip(), reasons
