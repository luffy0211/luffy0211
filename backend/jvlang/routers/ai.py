"""AI 功能路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from jvlang.database import get_db
from jvlang.models import Product, User
from jvlang.routers.auth import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])


class OptimizeTitleRequest(BaseModel):
    product_id: int
    platform_code: str = Field(default="xiaohongshu", max_length=50)


class OptimizeTitleResponse(BaseModel):
    product_id: int
    original_title: str
    optimized_title: str


@router.post("/optimize-title", response_model=OptimizeTitleResponse)
async def optimize_title_endpoint(
    body: OptimizeTitleRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Product).where(Product.id == body.product_id, Product.user_id == user.id)
    )
    product = result.scalars().first()
    if not product:
        raise HTTPException(404, "商品不存在")

    from jvlang.ai.title_optimizer import optimize_title

    try:
        new_title = await optimize_title(product, body.platform_code)
    except Exception as e:
        raise HTTPException(500, f"AI 标题优化失败: {str(e)}")

    return OptimizeTitleResponse(
        product_id=product.id,
        original_title=product.title or "",
        optimized_title=new_title,
    )


class ApplyTitleRequest(BaseModel):
    product_id: int
    optimized_title: str = Field(min_length=1, max_length=500)


@router.post("/apply-title")
async def apply_title(
    body: ApplyTitleRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Product).where(Product.id == body.product_id, Product.user_id == user.id)
    )
    product = result.scalars().first()
    if not product:
        raise HTTPException(404, "商品不存在")

    product.sale_title = body.optimized_title
    await db.commit()
    return {"message": "已应用", "product_id": product.id}
