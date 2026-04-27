"""Luffy 商品分发模块 — 统一路由入口，挂载到 /api/luffy"""
from fastapi import APIRouter
from luffy.routers import dashboard, products, platforms, tasks

router = APIRouter(prefix="/luffy")

router.include_router(dashboard.router, prefix="/dashboard", tags=["luffy-dashboard"])
router.include_router(products.router, prefix="/products", tags=["luffy-products"])
router.include_router(platforms.router, prefix="/platforms", tags=["luffy-platforms"])
router.include_router(tasks.router, prefix="/tasks", tags=["luffy-tasks"])
