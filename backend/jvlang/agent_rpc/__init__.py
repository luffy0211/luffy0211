"""Agent RPC handler registry."""

try:
    from .rpc_schemas import SCHEMA_MAP, validate_rpc  # noqa: F401
except ImportError:
    try:
        from agent_rpc.rpc_schemas import SCHEMA_MAP, validate_rpc  # noqa: F401
    except ImportError:
        # PyInstaller fallback when optional schema dependencies are unavailable.
        def validate_rpc(method: str, params: dict) -> dict:
            return params

        SCHEMA_MAP: dict = {}

try:
    from .rpc_3e3e_selection import rpc_3e3e_selection
    from .rpc_after_sale_query import rpc_after_sale_query
    from .rpc_batch_generate import rpc_batch_generate
    from .rpc_content_monitor import rpc_content_monitor
    from .rpc_crawl_url import rpc_crawl_url
    from .rpc_doudian_monitor import rpc_doudian_monitor
    from .rpc_generate_images import rpc_generate_images
    from .rpc_generate_note import rpc_generate_note
    from .rpc_get_login_status import rpc_get_login_status
    from .rpc_login import rpc_login
    from .rpc_logout import rpc_logout
    from .rpc_pinduoduo_monitor import rpc_pinduoduo_monitor
    from .rpc_publish_content import rpc_publish_content
    from .rpc_publish_note import rpc_publish_note
    from .rpc_qianniu_monitor import rpc_qianniu_monitor
    from .rpc_seedance_video import rpc_seedance_video
    from .rpc_shipinhao_monitor import rpc_shipinhao_monitor
    from .rpc_tracking_export import rpc_tracking_export
    from .rpc_tracking_export_unmarked import rpc_tracking_export_unmarked
    from .rpc_upload_batch import rpc_upload_batch
    from .rpc_xhs_monitor import rpc_xhs_monitor
except ImportError:
    from agent_rpc.rpc_3e3e_selection import rpc_3e3e_selection
    from agent_rpc.rpc_after_sale_query import rpc_after_sale_query
    from agent_rpc.rpc_batch_generate import rpc_batch_generate
    from agent_rpc.rpc_content_monitor import rpc_content_monitor
    from agent_rpc.rpc_crawl_url import rpc_crawl_url
    from agent_rpc.rpc_doudian_monitor import rpc_doudian_monitor
    from agent_rpc.rpc_generate_images import rpc_generate_images
    from agent_rpc.rpc_generate_note import rpc_generate_note
    from agent_rpc.rpc_get_login_status import rpc_get_login_status
    from agent_rpc.rpc_login import rpc_login
    from agent_rpc.rpc_logout import rpc_logout
    from agent_rpc.rpc_pinduoduo_monitor import rpc_pinduoduo_monitor
    from agent_rpc.rpc_publish_content import rpc_publish_content
    from agent_rpc.rpc_publish_note import rpc_publish_note
    from agent_rpc.rpc_qianniu_monitor import rpc_qianniu_monitor
    from agent_rpc.rpc_seedance_video import rpc_seedance_video
    from agent_rpc.rpc_shipinhao_monitor import rpc_shipinhao_monitor
    from agent_rpc.rpc_tracking_export import rpc_tracking_export
    from agent_rpc.rpc_tracking_export_unmarked import rpc_tracking_export_unmarked
    from agent_rpc.rpc_upload_batch import rpc_upload_batch
    from agent_rpc.rpc_xhs_monitor import rpc_xhs_monitor

RPC_METHODS = {
    "crawl_url": rpc_crawl_url,
    "3e3e_selection": rpc_3e3e_selection,
    "upload_batch": rpc_upload_batch,
    "login": rpc_login,
    "get_login_status": rpc_get_login_status,
    "tracking_export": rpc_tracking_export,
    "tracking_export_unmarked": rpc_tracking_export_unmarked,
    "after_sale_query": rpc_after_sale_query,
    "logout": rpc_logout,
    "publish_note": rpc_publish_note,
    "publish_content": rpc_publish_content,
    "doudian_monitor": rpc_doudian_monitor,
    "content_monitor": rpc_content_monitor,
    "xhs_monitor": rpc_xhs_monitor,
    "qianniu_monitor": rpc_qianniu_monitor,
    "shipinhao_monitor": rpc_shipinhao_monitor,
    "pinduoduo_monitor": rpc_pinduoduo_monitor,
    "generate_note": rpc_generate_note,
    "generate_images": rpc_generate_images,
    "batch_generate": rpc_batch_generate,
    "seedance_video": rpc_seedance_video,
    "content_monitor": rpc_content_monitor,
}
