"""Agent RPC: rpc_login"""
import os
import logging

logger = logging.getLogger("agent.rpc_login")

async def rpc_login(params: dict) -> dict:
    """启动平台登录（需要用户手动扫码）"""
    platform_code = params.get("platform", "")
    account_name = params.get("account_name", "") or None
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

    mod = importlib.import_module(module_path)
    await mod.login_and_save_state(account_name=account_name)
    logger.info(f"[RPC] login 完成: {platform_code} account={account_name}")

    if account_name:
        from config import get_state_file
        import shutil
        src = get_state_file(platform_code, account_name)
        dst = get_state_file(platform_code)
        if os.path.exists(src):
            shutil.copy2(src, dst)
            logger.info(f"[RPC] login 已同步平台级 state: {dst}")

    return {"ok": True}
