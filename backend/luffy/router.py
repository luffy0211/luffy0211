"""Luffy 商品分发模块 — 统一路由入口，挂载到 /api/luffy"""
from fastapi import APIRouter
from luffy.routers import agent, auth, dashboard, devices, notes, products, platforms, shop_accounts, tasks, users

router = APIRouter(prefix="/luffy")

router.include_router(auth.router, prefix="/auth", tags=["luffy-auth"])
router.include_router(dashboard.router, prefix="/dashboard", tags=["luffy-dashboard"])
router.include_router(products.router, prefix="/products", tags=["luffy-products"])
router.include_router(platforms.router, prefix="/platforms", tags=["luffy-platforms"])
router.include_router(tasks.router, prefix="/tasks", tags=["luffy-tasks"])
router.include_router(agent.router, prefix="/agent", tags=["luffy-agent"])
router.include_router(devices.router, prefix="/devices", tags=["luffy-devices"])
router.include_router(users.router, prefix="/users", tags=["luffy-users"])
router.include_router(notes.router, prefix="/notes", tags=["luffy-notes"])
router.include_router(shop_accounts.router, prefix="/shop-accounts", tags=["luffy-shop-accounts"])
