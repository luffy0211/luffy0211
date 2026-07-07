from __future__ import annotations

import copy
import json
from typing import Any

from jvlang.models import Tenant, User


APP_CONFIG_VERSION = 1

ALLOWED_PLATFORM_CAPABILITIES: frozenset[str] = frozenset({
    "after_sale",
    "collect",
    "content_monitor",
    "content_publish",
    "listing",
    "login",
    "sales_monitor",
})


DEFAULT_FEATURES: dict[str, bool] = {
    "dashboard": True,
    "products": True,
    "tasks": True,
    "workflow": True,
    "manual_workflow": True,
    "notes": True,
    "selection": True,
    "platform_monitor": True,
    "risk_monitor": True,
    "content_monitor": True,
    "kpi": True,
    "after_sales": True,
    "batch_image": True,
    "seedance": True,
    "platform_login": True,
    "shop_accounts": True,
    "user_management": True,
    "tasks.crawl": True,
    "tasks.upload": True,
    "tasks.tracking_export": True,
    "tasks.after_sale_query": True,
}


DEFAULT_LIMITS: dict[str, Any] = {
    "tasks.crawl.max_urls": 200,
    "tasks.upload.max_products": 200,
    "tasks.upload.max_platforms": 10,
    "batch_image.max_concurrent": 3,
    "batch_image.worker_concurrency": 5,
    "seedance.max_concurrent": 2,
    "selection.max_concurrent": 3,
}


DEFAULT_PLATFORMS: list[dict[str, Any]] = [
    {
        "code": "doudian",
        "label": "抖店",
        "category": "listing",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "listing", "sales_monitor", "content_monitor", "content_publish", "after_sale"],
    },
    {
        "code": "xhs",
        "label": "小红书",
        "category": "content",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "listing", "sales_monitor", "content_monitor", "content_publish"],
    },
    {
        "code": "xhs_note",
        "label": "小红书笔记",
        "category": "content",
        "enabled": True,
        "visible": False,
        "capabilities": ["content_monitor", "content_publish"],
    },
    {
        "code": "qianniu",
        "label": "千牛",
        "category": "listing",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "listing", "sales_monitor", "content_monitor", "content_publish"],
    },
    {
        "code": "shipinhao",
        "label": "视频号小店",
        "category": "listing",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "listing", "sales_monitor", "content_monitor"],
    },
    {
        "code": "pinduoduo",
        "label": "拼多多",
        "category": "listing",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "listing", "sales_monitor", "content_monitor"],
    },
    {
        "code": "weixin",
        "label": "微信小商店",
        "category": "listing",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "listing"],
    },
    {
        "code": "3e3e",
        "label": "3e3e",
        "category": "collect",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "collect"],
    },
    {
        "code": "tmall",
        "label": "天猫",
        "category": "collect",
        "enabled": True,
        "visible": False,
        "capabilities": ["collect"],
    },
    {
        "code": "taobao",
        "label": "淘宝 / 天猫",
        "category": "collect",
        "enabled": True,
        "visible": True,
        "capabilities": ["login", "collect"],
    },
]


DEFAULT_NAV_GROUPS: list[dict[str, Any]] = [
    {
        "key": "products",
        "label": "商品运营",
        "default_path": "/jvlang/workflow",
        "paths": [
            "/jvlang/dashboard",
            "/jvlang/products",
            "/jvlang/tasks",
            "/jvlang/selection",
            "/jvlang/workflow",
            "/jvlang/manual-workflow",
            "/jvlang/notes",
        ],
        "items": [
            {"href": "/jvlang/workflow", "label": "爆品自动化工作流", "icon": "GitBranch", "feature": "workflow"},
            {"href": "/jvlang/dashboard", "label": "经营仪表盘", "icon": "LayoutDashboard", "feature": "dashboard"},
            {"href": "/jvlang/manual-workflow", "label": "手动上品工作流", "icon": "ListChecks", "feature": "manual_workflow"},
            {"href": "/jvlang/notes", "label": "笔记发布", "icon": "StickyNote", "feature": "notes"},
        ],
    },
    {
        "key": "monitor",
        "label": "运营监控",
        "default_path": "/jvlang/platform-monitor",
        "paths": ["/jvlang/platform-monitor", "/jvlang/kpi", "/jvlang/monitor", "/jvlang/content-monitor", "/jvlang/after-sales"],
        "items": [
            {"href": "/jvlang/platform-monitor", "label": "平台经营监控", "icon": "Activity", "feature": "platform_monitor"},
            {"href": "/jvlang/kpi", "label": "KPI 看板", "icon": "BarChart3", "feature": "kpi"},
            {"href": "/jvlang/monitor", "label": "风控面板", "icon": "Shield", "feature": "risk_monitor"},
            {"href": "/jvlang/content-monitor", "label": "内容监控", "icon": "Eye", "feature": "content_monitor"},
            {"href": "/jvlang/after-sales", "label": "售后工作台", "icon": "ShoppingBag", "feature": "after_sales"},
            {"href": "", "label": "活动自动报名", "icon": "Trophy", "soon": True},
            {"href": "", "label": "自动投流", "icon": "Rocket", "soon": True},
            {"href": "", "label": "店铺优化", "icon": "Sparkles", "soon": True},
        ],
    },
    {
        "key": "ai",
        "label": "AI 工具",
        "default_path": "/jvlang/batch-image",
        "paths": ["/jvlang/batch-image", "/jvlang/seedance"],
        "items": [
            {"href": "/jvlang/batch-image", "label": "批量生图", "icon": "ImageIcon", "feature": "batch_image"},
            {"href": "/jvlang/seedance", "label": "视频生成", "icon": "Video", "feature": "seedance"},
        ],
    },
    {
        "key": "settings",
        "label": "系统设置",
        "default_path": "/jvlang/platforms",
        "paths": ["/jvlang/platforms", "/jvlang/accounts", "/jvlang/users"],
        "items": [
            {"href": "/jvlang/platforms", "label": "设备管理", "icon": "Smartphone", "feature": "platform_login"},
            {"href": "/jvlang/accounts", "label": "账号管理", "icon": "KeyRound", "feature": "shop_accounts"},
            {"href": "/jvlang/users", "label": "用户管理", "icon": "UsersIcon", "feature": "user_management", "admin_only": True},
        ],
    },
]


DEFAULT_BRAND: dict[str, Any] = {
    "name": "Jvlang",
    "logo_text": "J",
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def default_tenant_config() -> dict[str, Any]:
    return {
        "version": APP_CONFIG_VERSION,
        "features": copy.deepcopy(DEFAULT_FEATURES),
        "limits": copy.deepcopy(DEFAULT_LIMITS),
        "platforms": copy.deepcopy(DEFAULT_PLATFORMS),
        "nav_groups": copy.deepcopy(DEFAULT_NAV_GROUPS),
        "brand": copy.deepcopy(DEFAULT_BRAND),
    }


def make_default_tenant_config_json() -> str:
    return json.dumps(default_tenant_config(), ensure_ascii=False, separators=(",", ":"))


def normalize_platform_capabilities(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            continue
        capability = item.strip()
        if capability in ALLOWED_PLATFORM_CAPABILITIES and capability not in seen:
            result.append(capability)
            seen.add(capability)
    return result


def normalize_config_platforms(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return copy.deepcopy(DEFAULT_PLATFORMS)
    platforms: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        platform = copy.deepcopy(item)
        platform["capabilities"] = normalize_platform_capabilities(platform.get("capabilities", []))
        platforms.append(platform)
    return platforms


def apply_required_platform_defaults(platforms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Backfill defaults that changed after tenants had already saved config JSON."""
    result = copy.deepcopy(platforms)
    by_code = {
        item.get("code"): item
        for item in result
        if isinstance(item, dict) and isinstance(item.get("code"), str)
    }
    defaults_by_code = {item["code"]: item for item in DEFAULT_PLATFORMS}

    taobao = by_code.get("taobao")
    if taobao is None:
        result.append(copy.deepcopy(defaults_by_code["taobao"]))
    elif taobao.get("enabled", True):
        taobao["label"] = defaults_by_code["taobao"]["label"]
        taobao["category"] = defaults_by_code["taobao"]["category"]
        taobao["visible"] = True
        capabilities = normalize_platform_capabilities(taobao.get("capabilities", []))
        for capability in ("login", "collect"):
            if capability not in capabilities:
                capabilities.append(capability)
        taobao["capabilities"] = capabilities

    if "tmall" not in by_code:
        result.append(copy.deepcopy(defaults_by_code["tmall"]))

    return result


def load_tenant_config(tenant: Tenant) -> dict[str, Any]:
    config = default_tenant_config()
    raw = (tenant.app_config_json or "").strip()
    if not raw:
        return config
    try:
        loaded = json.loads(raw)
    except json.JSONDecodeError:
        return config
    if not isinstance(loaded, dict):
        return config
    config = _deep_merge(config, loaded)
    config["platforms"] = normalize_config_platforms(config.get("platforms"))
    config["platforms"] = apply_required_platform_defaults(config["platforms"])
    return config


def build_app_config(user: User, tenant: Tenant, member_role: str = "owner") -> dict[str, Any]:
    config = load_tenant_config(tenant)
    features = config["features"]

    nav_groups = []
    for group in config["nav_groups"]:
        if not isinstance(group, dict):
            continue
        visible_items = []
        for item in group.get("items", []):
            if not isinstance(item, dict):
                continue
            feature = item.get("feature")
            if feature and not features.get(feature, False):
                continue
            if item.get("admin_only") and user.role != "admin":
                continue
            visible_items.append(item)
        item_paths = [
            item["href"]
            for item in visible_items
            if item.get("href")
        ]
        paths = item_paths if group.get("items") else group.get("paths", [])
        if not paths:
            continue
        next_group = copy.deepcopy(group)
        next_group["items"] = visible_items
        next_group["paths"] = paths
        if next_group.get("default_path") not in paths:
            next_group["default_path"] = paths[0]
        nav_groups.append(next_group)

    return {
        "version": config.get("version", APP_CONFIG_VERSION),
        "tenant": {
            "id": tenant.id,
            "name": tenant.name,
            "slug": tenant.slug,
            "status": tenant.status,
            "plan": tenant.plan,
            "agent_channel": tenant.agent_channel,
        },
        "member": {
            "role": member_role,
        },
        "brand": config["brand"],
        "features": features,
        "limits": config["limits"],
        "platforms": config["platforms"],
        "nav_groups": nav_groups,
    }


def enabled_platform_map(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in config.get("platforms", []):
        if not isinstance(item, dict) or not item.get("enabled", True):
            continue
        code = item.get("code")
        if isinstance(code, str) and code.strip():
            result[code.strip()] = item
    return result
