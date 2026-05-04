from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func, desc, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from jvlang.database import get_db
from jvlang.models import Product, User
from jvlang.routers.auth import get_current_user

MAX_BATCH_DELETE = 500


class BatchDeleteBody(BaseModel):
    ids: list[int] = Field(max_length=MAX_BATCH_DELETE)

router = APIRouter(dependencies=[Depends(get_current_user)])


class ProductOut(BaseModel):
    id: int
    title: str
    price: str
    url: str
    style: str
    color: str
    season: str
    material: str
    fabric: str
    safety_level: str
    height: str
    gender: str
    main_images: str
    sku_images: str
    source: str
    status: str
    crawled_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductListOut(BaseModel):
    total: int
    items: list[ProductOut]


@router.get("", response_model=ProductListOut)
async def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str = Query("", description="搜索标题"),
    source: str = Query("", description="来源筛选"),
    status: str = Query("", description="状态筛选"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(Product).where(Product.user_id == user.id)
    count_query = select(func.count(Product.id)).where(Product.user_id == user.id)

    if search:
        query = query.where(Product.title.contains(search))
        count_query = count_query.where(Product.title.contains(search))
    if source:
        query = query.where(Product.source == source)
        count_query = count_query.where(Product.source == source)
    if status:
        query = query.where(Product.status == status)
        count_query = count_query.where(Product.status == status)

    total = (await db.execute(count_query)).scalar() or 0
    items = (
        await db.execute(
            query.order_by(desc(Product.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return ProductListOut(total=total, items=items)


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(product_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    product = await db.get(Product, product_id)
    if not product or product.user_id != user.id:
        raise HTTPException(404, "商品不存在")
    return product


@router.delete("/{product_id}")
async def delete_product(product_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    product = await db.get(Product, product_id)
    if not product or product.user_id != user.id:
        raise HTTPException(404, "商品不存在")
    await db.delete(product)
    await db.commit()
    return {"message": "已删除"}


@router.delete("")
async def batch_delete_products(
    body: BatchDeleteBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not body.ids:
        return {"message": "已删除 0 条"}
    # 单次 SQL 删除自有商品；不再 N+1 查询
    result = await db.execute(
        sa_delete(Product).where(Product.id.in_(body.ids), Product.user_id == user.id)
    )
    await db.commit()
    return {"message": f"已删除 {result.rowcount or 0} 条"}
