import os
from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query, Header, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select, func, desc, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from jvlang.database import get_db
from jvlang.models import Product, ProductListing, ShopAccount, User, TaskItem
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
    sale_price: str
    sale_title: str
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
    bg_image_url: str
    source: str
    status: str
    crawled_at: Optional[datetime]
    created_at: datetime
    listed_note_platforms: list[str] = Field(default_factory=list)
    listed_note_shop_account_ids: dict[str, list[int]] = Field(default_factory=dict)

    model_config = {"from_attributes": True}


class ProductListOut(BaseModel):
    total: int
    items: list[ProductOut]


NOTE_XHS_SHOP_PLATFORM_CODES = ("xhs", "xhs_note", "xiaohongshu")
NOTE_CONTENT_PLATFORM_CODES = ("doudian", "qianniu")
NOTE_LISTABLE_PLATFORM_CODES = (*NOTE_XHS_SHOP_PLATFORM_CODES, *NOTE_CONTENT_PLATFORM_CODES)
NOTE_PLATFORM_ORDER = ("xhs", "doudian", "qianniu")


def _note_platform_from_shop_code(platform_code: str) -> str:
    code = (platform_code or "").strip().lower()
    if code in NOTE_XHS_SHOP_PLATFORM_CODES:
        return "xhs"
    if code in NOTE_CONTENT_PLATFORM_CODES:
        return code
    return ""


async def _listed_note_platforms_by_product(
    db: AsyncSession,
    user_id: int,
    product_ids: list[int],
) -> tuple[dict[int, list[str]], dict[int, dict[str, list[int]]]]:
    if not product_ids:
        return {}, {}
    rows = (
        await db.execute(
            select(ProductListing.product_id, ShopAccount.platform_code, ShopAccount.id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .where(
                ProductListing.product_id.in_(product_ids),
                ShopAccount.user_id == user_id,
                ShopAccount.platform_code.in_(NOTE_LISTABLE_PLATFORM_CODES),
                func.trim(ProductListing.platform_product_id) != "",
            )
        )
    ).all()
    by_product: dict[int, set[str]] = {}
    account_ids_by_product: dict[int, dict[str, list[int]]] = {}
    for product_id, platform_code, shop_account_id in rows:
        note_platform = _note_platform_from_shop_code(platform_code)
        if note_platform:
            by_product.setdefault(product_id, set()).add(note_platform)
            ids = account_ids_by_product.setdefault(product_id, {}).setdefault(note_platform, [])
            if shop_account_id not in ids:
                ids.append(shop_account_id)
    platforms_by_product = {
        product_id: [code for code in NOTE_PLATFORM_ORDER if code in platforms]
        for product_id, platforms in by_product.items()
    }
    return platforms_by_product, account_ids_by_product


@router.get("", response_model=ProductListOut)
async def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str = Query("", description="搜索标题"),
    source: str = Query("", description="来源筛选"),
    status: str = Query("", description="状态筛选"),
    listed_only: bool = Query(False, description="仅返回已从系统上架的商品"),
    has_platform_id: bool = Query(False, description="仅返回已有平台商品ID的商品"),
    note_listable_only: bool = Query(False, description="仅返回已上架到图文可发布平台的商品"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(Product)
    count_query = select(func.count(func.distinct(Product.id))).select_from(Product)
    filters = [Product.user_id == user.id]

    if note_listable_only:
        query = (
            query.join(ProductListing, Product.id == ProductListing.product_id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
            .distinct()
        )
        count_query = (
            count_query.join(ProductListing, Product.id == ProductListing.product_id)
            .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
        )
        filters.extend(
            [
                ShopAccount.user_id == user.id,
                ShopAccount.platform_code.in_(NOTE_LISTABLE_PLATFORM_CODES),
                func.trim(ProductListing.platform_product_id) != "",
            ]
        )
    elif listed_only or has_platform_id:
        query = query.join(ProductListing, Product.id == ProductListing.product_id).distinct()
        count_query = count_query.join(ProductListing, Product.id == ProductListing.product_id)
        if has_platform_id:
            filters.append(func.trim(ProductListing.platform_product_id) != "")

    if search:
        filters.append(Product.title.contains(search))
    if source:
        filters.append(Product.source == source)
    if status:
        filters.append(Product.status == status)

    query = query.where(*filters)
    count_query = count_query.where(*filters)

    total = (await db.execute(count_query)).scalar() or 0
    items = (
        await db.execute(
            query.order_by(desc(Product.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    note_platforms, note_shop_account_ids = await _listed_note_platforms_by_product(
        db,
        user.id,
        [item.id for item in items],
    )
    for item in items:
        item.listed_note_platforms = note_platforms.get(item.id, [])
        item.listed_note_shop_account_ids = note_shop_account_ids.get(item.id, {})

    return ProductListOut(total=total, items=items)


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(product_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    product = await db.get(Product, product_id)
    if not product or product.user_id != user.id:
        raise HTTPException(404, "商品不存在")
    note_platforms, note_shop_account_ids = await _listed_note_platforms_by_product(db, user.id, [product.id])
    product.listed_note_platforms = note_platforms.get(product.id, [])
    product.listed_note_shop_account_ids = note_shop_account_ids.get(product.id, {})
    return product


def _cleanup_oss_images(oss_urls_str: str):
    """删除 OSS 上的商品图片。"""
    if not oss_urls_str:
        return
    try:
        import oss2
        auth = oss2.Auth(os.getenv("OSS_ACCESS_KEY_ID", ""), os.getenv("OSS_ACCESS_KEY_SECRET", ""))
        if not auth.access_key_id:
            return
        bucket = oss2.Bucket(auth, os.getenv("OSS_ENDPOINT", "https://oss-cn-hangzhou.aliyuncs.com"), os.getenv("OSS_BUCKET", "jvlangai-images"))
        for url in oss_urls_str.split(";"):
            url = url.strip()
            if not url:
                continue
            # 从 URL 提取 OSS key: https://bucket.endpoint/key
            try:
                key = url.split(".com/", 1)[-1]
                if key:
                    bucket.delete_object(key)
            except Exception:
                continue
    except Exception:
        pass


async def _delete_products(db, product_ids: list[int], user_id: int) -> int:
    """删除产品并清理 OSS 图片 + 关联 TaskItem。返回删除数量。"""
    from sqlalchemy import select as sa_select

    # 先查 oss_image_urls 用于清理
    result = await db.execute(
        sa_select(Product.id, Product.oss_image_urls).where(
            Product.id.in_(product_ids), Product.user_id == user_id
        )
    )
    rows = result.fetchall()
    for pid, oss_urls in rows:
        _cleanup_oss_images(oss_urls)

    # 清理关联的 TaskItem
    await db.execute(
        sa_delete(TaskItem).where(TaskItem.product_id.in_(product_ids))
    )

    # 删除产品
    result = await db.execute(
        sa_delete(Product).where(Product.id.in_(product_ids), Product.user_id == user_id)
    )
    await db.commit()
    return result.rowcount or 0


@router.delete("/{product_id}")
async def delete_product(product_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    product = await db.get(Product, product_id)
    if not product or product.user_id != user.id:
        raise HTTPException(404, "商品不存在")
    _cleanup_oss_images(product.oss_image_urls)
    await db.execute(sa_delete(TaskItem).where(TaskItem.product_id == product_id))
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
    count = await _delete_products(db, body.ids, user.id)
    return {"message": f"已删除 {count} 条"}


@image_router.get("/images/{product_id}")
async def product_first_image(
    product_id: int,
    token: str = Query(""),
    authorization: str = Header("", alias="Authorization"),
    db: AsyncSession = Depends(get_db),
):
    """返回商品的第一张主图（文件流）。

    兼容旧的 ?token=xxx，并支持新前端通过 Authorization header 拉 blob，
    避免把 access token 暴露在图片 URL 里。
    """
    if not token and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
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


@image_router.post("/images/{product_id}/upload-oss")
async def upload_product_image_oss(product_id: int, token: str = Query(...), db: AsyncSession = Depends(get_db)):
    """上传商品首图到 OSS，返回公网 URL。需要 token 鉴权。"""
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

    if product.oss_image_urls:
        return {"success": True, "oss_url": product.oss_image_urls.split(";")[0].strip()}

    # Try local file path first
    paths = (product.main_images or "").split(";")
    first_path = paths[0].strip() if paths else ""

    from jvlang.utils.oss_upload import upload_first_image
    oss_url = upload_first_image(first_path, product_id)

    if oss_url:
        product.oss_image_urls = oss_url
        await db.commit()
        return {"success": True, "oss_url": oss_url}

    return {"success": False, "error": "本地文件不存在（ECS 无法访问本地文件，请在本地启动后端后上传）"}
