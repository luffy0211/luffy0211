"""Jvlang 商品分发模块 — 统一路由入口，挂载到 /api/jvlang"""
from fastapi import APIRouter
from jvlang.routers import agent, ai, ai_images, app_config, auth, batch_image, content_monitor, dashboard, devices, kpi, monitor, notes, notify, platform_monitor, platforms, pricing, products, seedance, selection, shop_accounts, tasks, users, xhs_note_monitor

router = APIRouter(prefix="/jvlang")


@router.get("/health")
async def health():
    """Lightweight module health check for local verification and probes."""
    db_status = "ok"
    try:
        from sqlalchemy import text
        from jvlang.database import async_session

        async with async_session() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    agent_count = 0
    try:
        from jvlang.agent_registry import agent_registry

        agent_count = len(agent_registry._agents)
    except Exception:
        pass

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "service": "jvlang",
        "db": db_status,
        "agents": agent_count,
    }


router.include_router(auth.router, prefix="/auth", tags=["jvlang-auth"])
router.include_router(app_config.router, prefix="/app-config", tags=["jvlang-app-config"])
router.include_router(dashboard.router, prefix="/dashboard", tags=["jvlang-dashboard"])
router.include_router(products.router, prefix="/products", tags=["jvlang-products"])
router.include_router(products.image_router, prefix="/products", tags=["jvlang-products"])
router.include_router(platforms.router, prefix="/platforms", tags=["jvlang-platforms"])
router.include_router(tasks.router, prefix="/tasks", tags=["jvlang-tasks"])
router.include_router(agent.router, prefix="/agent", tags=["jvlang-agent"])
router.include_router(devices.router, prefix="/devices", tags=["jvlang-devices"])
router.include_router(users.router, prefix="/users", tags=["jvlang-users"])
router.include_router(notes.router, prefix="/notes", tags=["jvlang-notes"])
router.include_router(shop_accounts.router, prefix="/shop-accounts", tags=["jvlang-shop-accounts"])
router.include_router(pricing.router, prefix="/pricing", tags=["jvlang-pricing"])
router.include_router(ai.router, prefix="/ai", tags=["jvlang-ai"])
router.include_router(ai_images.router, prefix="/ai", tags=["jvlang-ai-images"])
router.include_router(selection.router, prefix="/selection", tags=["jvlang-selection"])
router.include_router(notify.router, prefix="/notify", tags=["jvlang-notify"])
router.include_router(kpi.router, prefix="/kpi", tags=["jvlang-kpi"])
router.include_router(monitor.router, prefix="/monitor", tags=["jvlang-monitor"])
router.include_router(batch_image.router, prefix="/batch-image", tags=["jvlang-batch-image"])
router.include_router(content_monitor.router, prefix="/content-monitor", tags=["jvlang-content-monitor"])
router.include_router(platform_monitor.router, prefix="/platform-monitor", tags=["jvlang-platform-monitor"])
router.include_router(xhs_note_monitor.router, prefix="/xhs-note-monitor", tags=["jvlang-xhs-note-monitor"])
router.include_router(seedance.router, prefix="/seedance", tags=["jvlang-seedance"])
