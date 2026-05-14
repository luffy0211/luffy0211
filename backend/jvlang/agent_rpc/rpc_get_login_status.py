"""Agent RPC: rpc_get_login_status"""
import os

async def rpc_get_login_status(params: dict) -> dict:
    """检查各平台登录状态（state/*.json 是否存在）。
    支持 params.account_names = {platform_code: [account_name, ...]} 查询多账号状态。
    """
    from config import (
        TAOBAO_STATE_FILE,
        WEIXIN_STATE_FILE,
        SHIPINHAO_STATE_FILE,
        XHS_STATE_FILE,
        XHS_NOTE_STATE_FILE,
        DOUDIAN_STATE_FILE,
        QIANNIU_STATE_FILE,
        E3E3_STATE_FILE,
        PINDUODUO_STATE_FILE,
        STATE_DIR,
        get_state_file,
    )

    state_map = {
        "taobao": TAOBAO_STATE_FILE,
        "weixin": WEIXIN_STATE_FILE,
        "shipinhao": SHIPINHAO_STATE_FILE,
        "xhs": XHS_STATE_FILE,
        "xhs_note": XHS_NOTE_STATE_FILE,
        "doudian": DOUDIAN_STATE_FILE,
        "qianniu": QIANNIU_STATE_FILE,
        "3e3e": E3E3_STATE_FILE,
        "pinduoduo": PINDUODUO_STATE_FILE,
    }
    result = {code: os.path.exists(path) for code, path in state_map.items()}

    # 聚合账号级 state 到平台级：只要存在 {platform}_*_state.json，平台即视为已登录
    import glob as _glob
    for code in state_map:
        if not result.get(code, False):
            pattern = os.path.join(STATE_DIR, f"{code}_*_state.json")
            if _glob.glob(pattern):
                result[code] = True

    # 多账号状态查询
    account_names = params.get("account_names", {})
    if isinstance(account_names, dict):
        for platform_code, names in account_names.items():
            for name in names:
                path = get_state_file(platform_code, name)
                result[f"{platform_code}_{name}"] = os.path.exists(path)

    return result
