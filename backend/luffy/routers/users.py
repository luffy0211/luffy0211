from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from datetime import datetime
from luffy.database import get_db
from luffy.models import User, Product, Task, DevicePair
from luffy.routers.auth import get_current_admin, UserOut

router = APIRouter()


@router.get("", response_model=list[UserOut])
async def list_users(user: User = Depends(get_current_admin), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(User).where(User.email_verified == True).order_by(User.created_at)  # noqa: E712
    )
    users = result.scalars().all()
    return [UserOut.model_validate(u) for u in users]


@router.delete("/{user_id}")
async def delete_user(user_id: int, user: User = Depends(get_current_admin), db: AsyncSession = Depends(get_db)):
    if user_id == user.id:
        raise HTTPException(400, "不能删除自己")
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(404, "用户不存在")
    await db.execute(delete(Product).where(Product.user_id == user_id))
    await db.execute(delete(Task).where(Task.user_id == user_id))
    await db.execute(delete(DevicePair).where(DevicePair.user_id == user_id))
    await db.delete(target)
    await db.commit()
    return {"message": "已删除"}
