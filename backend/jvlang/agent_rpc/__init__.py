"""Agent RPC handlers — 每个 handler 一个文件，agent_main.py 从此导入调度"""
try:
    from agent_rpc.rpc_schemas import validate_rpc, SCHEMA_MAP  # noqa: F401
except ImportError:
    # EXE 未打包 pydantic 时回退到透传模式（参数不做验证）
    def validate_rpc(method: str, params: dict) -> dict:
        return params
    SCHEMA_MAP: dict = {}
from agent_rpc.rpc_crawl_url import rpc_crawl_url
from agent_rpc.rpc_3e3e_selection import rpc_3e3e_selection
from agent_rpc.rpc_upload_batch import rpc_upload_batch
from agent_rpc.rpc_login import rpc_login
from agent_rpc.rpc_get_login_status import rpc_get_login_status
from agent_rpc.rpc_tracking_export import rpc_tracking_export
from agent_rpc.rpc_after_sale_query import rpc_after_sale_query
from agent_rpc.rpc_logout import rpc_logout
from agent_rpc.rpc_publish_note import rpc_publish_note
from agent_rpc.rpc_doudian_monitor import rpc_doudian_monitor
from agent_rpc.rpc_xhs_monitor import rpc_xhs_monitor
from agent_rpc.rpc_qianniu_monitor import rpc_qianniu_monitor
from agent_rpc.rpc_shipinhao_monitor import rpc_shipinhao_monitor
from agent_rpc.rpc_pinduoduo_monitor import rpc_pinduoduo_monitor
from agent_rpc.rpc_generate_note import rpc_generate_note
from agent_rpc.rpc_generate_images import rpc_generate_images
from agent_rpc.rpc_batch_generate import rpc_batch_generate
from agent_rpc.rpc_seedance_video import rpc_seedance_video

RPC_METHODS = {
    "crawl_url": rpc_crawl_url,
    "3e3e_selection": rpc_3e3e_selection,
    "upload_batch": rpc_upload_batch,
    "login": rpc_login,
    "get_login_status": rpc_get_login_status,
    "tracking_export": rpc_tracking_export,
    "after_sale_query": rpc_after_sale_query,
    "logout": rpc_logout,
    "publish_note": rpc_publish_note,
    "doudian_monitor": rpc_doudian_monitor,
    "xhs_monitor": rpc_xhs_monitor,
    "qianniu_monitor": rpc_qianniu_monitor,
    "shipinhao_monitor": rpc_shipinhao_monitor,
    "pinduoduo_monitor": rpc_pinduoduo_monitor,
    "generate_note": rpc_generate_note,
    "generate_images": rpc_generate_images,
    "batch_generate": rpc_batch_generate,
    "seedance_video": rpc_seedance_video,
}
