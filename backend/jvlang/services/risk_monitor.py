"""
Risk monitor — 风控自检定时任务

频率（SOP 第十一节）：
  - 每 30 分钟：检测所有平台登录态
  - 每 1 小时：检查操作频率限额
  - 每 6 小时：扫描风控/验证码触发

红线：
  - 一机一号 / 登录态过期告警 / 操作间隔 >= 30s
  - 小红书 <= 5 次/小时 / 发布间隔 >= 15min
  - 抖店 API <= 100/min / 拼多多 <= 20款/天/店 <= 3店/设备
"""
import os
import time
from datetime import datetime

from jvlang.utils.logger import setup_logger

logger = setup_logger("risk_monitor")

PLATFORM_LIMITS = {
    "xhs": {"max_ops_per_hour": 5, "min_post_interval_seconds": 900},
    "doudian": {"max_api_calls_per_minute": 100},
    "pinduoduo": {"max_upload_per_day": 20, "max_stores_per_device": 3, "min_post_interval_seconds": 30},
}

STATE_FILES = {
    "xhs": "xiaohongshu_state.json",
    "doudian": "doudian_state.json",
    "pinduoduo": "pinduoduo_state.json",
    "qianniu": "qianniu_state.json",
    "weixin": "weixin_state.json",
}

_op_counters: dict[str, list[float]] = {}


def record_operation(platform: str) -> None:
    now = time.time()
    if platform not in _op_counters:
        _op_counters[platform] = []
    _op_counters[platform].append(now)
    cutoff = now - 3600
    _op_counters[platform] = [t for t in _op_counters[platform] if t > cutoff]


def check_rate_limit(platform: str) -> dict:
    limits = PLATFORM_LIMITS.get(platform, {})
    max_ops = limits.get("max_ops_per_hour")
    if not max_ops:
        return {"ok": True, "limit": None, "current": 0}

    now = time.time()
    cutoff = now - 3600
    recent = [t for t in _op_counters.get(platform, []) if t > cutoff]
    return {
        "ok": len(recent) <= max_ops,
        "current": len(recent),
        "limit": max_ops,
        "remaining": max(0, max_ops - len(recent)),
    }


async def check_all_login_states() -> dict:
    from jvlang.config import STATE_DIR
    from jvlang.agent_registry import agent_registry, AgentNotConnected

    results = {}
    now = datetime.now()
    max_age_hours = 24

    # 第一步：文件检查（快速）
    for platform, filename in STATE_FILES.items():
        filepath = os.path.join(STATE_DIR, filename)
        status = {"exists": False, "age_hours": None, "healthy": False, "verified": False}

        if os.path.exists(filepath):
            status["exists"] = True
            mtime = datetime.fromtimestamp(os.path.getmtime(filepath))
            age = (now - mtime).total_seconds() / 3600
            status["age_hours"] = round(age, 1)
            status["healthy"] = age < max_age_hours

        results[platform] = status

    # 第二步：浏览器验证（通过 Agent RPC）
    try:
        conn = agent_registry.get_any()
        verified = await conn.call(
            "get_login_status",
            {"verify": True, "platforms": list(STATE_FILES.keys())},
            timeout=120.0,
        )
        for platform in results:
            results[platform]["verified"] = bool(verified.get(platform, False))
            if results[platform]["exists"] and not verified.get(platform, False):
                logger.warning(f"[{platform}] 文件存在但浏览器验证失败，登录态可能已过期")
    except AgentNotConnected:
        logger.warning("Agent 未连接，跳过浏览器登录验证")
    except Exception as e:
        logger.warning(f"浏览器登录验证失败: {e}")

    return results


async def check_operation_frequency() -> dict:
    from jvlang.services.notify_service import notify_error

    results = {}
    for platform, limits in PLATFORM_LIMITS.items():
        rate = check_rate_limit(platform)
        if not rate["ok"] and rate["limit"]:
            logger.warning(f"[{platform}] 频率超限: {rate['current']}/{rate['limit']}")
            await notify_error("risk_monitor", f"{platform} 操作频率超限: {rate['current']}/{rate['limit']}次/小时", {"platform": platform, **rate})
        results[platform] = rate
    return results


async def scan_for_captcha() -> dict:
    from jvlang.services.notify_service import notify_error

    alerts = []
    for platform, timestamps in _op_counters.items():
        now = time.time()
        recent = [t for t in timestamps if t > now - 3600]
        if len(recent) > 5:
            pass  # 可扩展: 查 TaskItem 失败率

    if alerts:
        await notify_error("risk_monitor", f"风控检测: {len(alerts)} 平台可能触发验证码", {"alerts": alerts})

    return {"alerts": len(alerts), "details": alerts}


async def check_store_limit() -> dict:
    import glob
    from jvlang.config import STATE_DIR
    from jvlang.services.notify_service import notify_error

    pdd_files = glob.glob(os.path.join(STATE_DIR, "pinduoduo*_state.json"))
    store_count = len(pdd_files)
    limit = PLATFORM_LIMITS["pinduoduo"]["max_stores_per_device"]

    if store_count > limit:
        await notify_error("risk_monitor", f"拼多多同设备店铺数超限: {store_count} > {limit}", {"store_count": store_count, "limit": limit})

    return {"store_count": store_count, "limit": limit, "ok": store_count <= limit}


async def run_login_state_check():
    logger.info("执行登录态检查...")
    return await check_all_login_states()


async def run_frequency_check():
    logger.info("执行操作频率检查...")
    return await check_operation_frequency()


async def run_captcha_scan():
    logger.info("执行风控扫描...")
    return await scan_for_captcha()


async def run_full_risk_audit() -> dict:
    login = await check_all_login_states()
    freq = await check_operation_frequency()
    captcha = await scan_for_captcha()
    store = await check_store_limit()

    return {
        "timestamp": datetime.now().isoformat(),
        "login_states": login,
        "operation_frequency": freq,
        "captcha_alerts": captcha,
        "store_limit": store,
    }


def register_risk_jobs():
    from apscheduler.triggers.interval import IntervalTrigger
    from jvlang.services.scheduler_service import scheduler

    scheduler.add_job(run_login_state_check, trigger=IntervalTrigger(minutes=30), id="risk_login_state", replace_existing=True)
    scheduler.add_job(run_frequency_check, trigger=IntervalTrigger(hours=1), id="risk_frequency", replace_existing=True)
    scheduler.add_job(run_captcha_scan, trigger=IntervalTrigger(hours=6), id="risk_captcha", replace_existing=True)
    logger.info("风控自检任务已注册 (30min/1h/6h)")
