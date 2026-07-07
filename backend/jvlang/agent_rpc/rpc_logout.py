"""Agent RPC: rpc_logout"""
import os
import logging

logger = logging.getLogger("agent.rpc_logout")

async def rpc_logout(params: dict) -> dict:
    """删除指定平台的状态文件，实现退出登录。支持 account_name 删除特定账号文件。"""
    platform_code = params.get("platform", "")
    account_name = params.get("account_name", "") or None
    from config import STATE_DIR, get_state_file

    path = get_state_file(platform_code, account_name)

    try:
        if os.path.exists(path):
            os.remove(path)
            logger.info(f"[RPC] logout 已删除 state 文件: {path}")

            if account_name:
                import glob as _glob
                remaining = _glob.glob(os.path.join(STATE_DIR, f"{platform_code}_*_state.json"))
                if not remaining:
                    plat_path = get_state_file(platform_code)
                    if os.path.exists(plat_path):
                        os.remove(plat_path)
                        logger.info(f"[RPC] logout 已清理平台级 state: {plat_path}")

            return {"ok": True}
        else:
            return {"ok": True, "message": "状态文件不存在，无需删除"}
    except Exception as e:
        logger.error(f"[RPC] logout 删除失败: {path} — {e}")
        return {"ok": False, "error": str(e)}
