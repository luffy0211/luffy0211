import os
from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import FileResponse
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

# 图片路由不使用 router 级 auth（img 标签通过 ?token= 鉴权）
image_router = APIRouter()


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
    oss_image_urls: str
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


@image_router.get("/images/{product_id}")
async def product_first_image(
    product_id: int,
    token: str = Query(""),
    db: AsyncSession = Depends(get_db),
):
    """返回商品的第一张主图（文件流）。通过 ?token=xxx 鉴权（img 标签无法传 Header）。"""
    if not token:
        raise HTTPException(401, "未登录")

    from jvlang.routers.auth import _verify_token as vt
    payload = vt(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(401, "登录已过期")

    user = await db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "账号不可用")

    product = await db.get(Product, product_id)
    if not product or product.user_id != user.id:
        raise HTTPException(404, "商品不存在")

    paths = (product.main_images or "").split(";")
    first_path = paths[0].strip() if paths else ""
    if not first_path or not os.path.isfile(first_path):
        raise HTTPException(404, "图片文件不存在")

    return FileResponse(first_path, media_type="image/jpeg")
