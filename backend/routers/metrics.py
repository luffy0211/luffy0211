import logging
from fastapi import APIRouter
from utils.logging_utils import performance_monitor

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/metrics")
async def get_metrics():
    """Get performance metrics for all operations."""
    return {
        "metrics": performance_monitor.get_all_stats()
    }


@router.post("/metrics/reset")
async def reset_metrics():
    """Reset all performance metrics."""
    performance_monitor.reset()
    return {"status": "ok", "message": "Metrics reset successfully"}
