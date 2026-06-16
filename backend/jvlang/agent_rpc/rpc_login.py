"""Agent RPC: rpc_login"""
import inspect
import logging
import os

logger = logging.getLogger("agent.rpc_login")

try:
    from .xhs_auth_state import XHS_STATE_UNUSABLE_ERROR, has_xhs_auth_state, xhs_profile_dir
except ImportError:
    from agent_rpc.xhs_auth_state import XHS_STATE_UNUSABLE_ERROR, has_xhs_auth_state, xhs_profile_dir

async def rpc_login(params: dict) -> dict:
    """启动平台登录（需要用户手动扫码）"""
    platform_code = params.get("platform", "")
    account_name = params.get("account_name", "") or None
    capability = params.get("capability", "") or ""
    scope = params.get("scope", "") or ("shop" if account_name else "collector")
    try:
        timeout_seconds = int(params.get("timeout_seconds") or params.get("timeoutSeconds") or 300)
    except (TypeError, ValueError):
        timeout_seconds = 300
    timeout_minutes = max(1, int((timeout_seconds + 59) / 60))
    logger.info(f"[RPC] login: platform={platform_code} account={account_name}")

    login_map = {
        "taobao": "login.taobao_login",
        "weixin": "login.shipinhao_login",
        "shipinhao": "login.shipinhao_login",
        "doudian": "login.doudian_login",
        "qianniu": "login.qianniu_login",
        "3e3e": "login.e3e3_login",
        "xhs": "login.xiaohongshu_login",
        "xhs_note": "login.xhs_note_login",
        "pinduoduo": "login.pinduoduo_login",
    }

    module_path = login_map.get(platform_code)
    if not module_path:
        return {"ok": False, "error": f"不支持的平台: {platform_code}"}

    import importlib

    from config import get_state_file
    state_path = get_state_file(platform_code, account_name)
    state_key = f"{platform_code}:{account_name}" if account_name else f"{platform_code}:default"

    mod = importlib.import_module(module_path)
    login_kwargs = {"account_name": account_name}
    signature = inspect.signature(mod.login_and_save_state)
    if "timeout_seconds" in signature.parameters:
        login_kwargs["timeout_seconds"] = timeout_seconds
    elif "timeout_minutes" in signature.parameters:
        login_kwargs["timeout_minutes"] = timeout_minutes
    try:
        login_result = await mod.login_and_save_state(**login_kwargs)
    except Exception as exc:
        message = str(exc) or exc.__class__.__name__
        logger.exception("[RPC] login 失败: platform=%s account=%s", platform_code, account_name or "-")
        return {
            "ok": False,
            "error": message,
            "platform": platform_code,
            "account_name": account_name or "",
            "state_key": state_key,
            "state_path": state_path,
            "scope": scope,
            "capability": capability,
        }
    logger.info(f"[RPC] login 完成: {platform_code} account={account_name}")

    identity = {}
    if isinstance(login_result, dict):
        if login_result.get("ok") is False:
            return {
                "ok": False,
                "error": str(login_result.get("error") or f"{platform_code} login failed"),
                "platform": platform_code,
                "account_name": account_name or "",
                "state_key": state_key,
                "state_path": login_result.get("state_file") or login_result.get("state_path") or state_path,
                "scope": scope,
                "capability": capability,
                "identity": login_result.get("identity") or {},
            }
        identity = login_result.get("identity") or {}
        state_path = login_result.get("state_file") or state_path
    elif isinstance(login_result, str):
        state_path = login_result

    if platform_code == "xhs" and not has_xhs_auth_state(state_path):
        profile_dir = xhs_profile_dir(account_name)
        xhs_confirmed = bool(identity.get("xhs_login_confirmed"))
        if xhs_confirmed and os.path.isdir(profile_dir):
            logger.info(
                "[RPC] xhs storage_state has no reusable auth markers; accepting persistent profile: account=%s profile=%s",
                account_name or "-",
                profile_dir,
            )
        else:
            profile_dir = ""
        if not profile_dir:
            logger.warning(
                "[RPC] xhs login returned unusable state: account=%s state=%s",
                account_name or "-",
                state_path,
            )
            return {
                "ok": False,
                "error": XHS_STATE_UNUSABLE_ERROR,
                "platform": platform_code,
                "account_name": account_name or "",
                "state_key": state_key,
                "state_path": state_path,
                "scope": scope,
                "capability": capability,
            }
        identity = {**identity, "xhs_profile_dir": profile_dir}

    return {
        "ok": True,
        "platform": platform_code,
        "account_name": account_name or "",
        "state_key": state_key,
        "state_path": state_path,
        "scope": scope,
        "capability": capability,
        "identity": identity,
    }
