import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.db")
DATABASE_URL = f"sqlite+aiosqlite:///{DB_PATH}"

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def _migrate_db():
    """Backfill orphaned user_id rows to the first admin account."""
    from sqlalchemy import select, update
    from jvlang.models import Product, Task, DevicePair, User

    async with async_session() as session:
        r = await session.execute(select(User).where(User.role == "admin").order_by(User.id).limit(1))
        admin = r.scalars().first()
        if admin:
            for model in [Product, Task, DevicePair]:
                await session.execute(
                    update(model).where(model.user_id == None).values(user_id=admin.id)
                )
            await session.commit()


async def init_db():
    from jvlang.models import Product, Task, TaskItem, Platform, DevicePair, User, ShopAccount, SelectionTask, BatchImageTask, SeedanceTask, PendingRegistration  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await _migrate_db()

    async with async_session() as session:
        from sqlalchemy import select
        result = await session.execute(select(Platform))
        if not result.scalars().first():
            defaults = [
                Platform(name="淘宝/天猫", code="taobao", login_active=False),
                Platform(name="微信小商店", code="weixin", login_active=False),
                Platform(name="视频号小店", code="shipinhao", login_active=False),
                Platform(name="小红书", code="xhs", login_active=False),
                Platform(name="抖店", code="doudian", login_active=False),
                Platform(name="千牛", code="qianniu", login_active=False),
                Platform(name="3e3e", code="3e3e", login_active=False),
                Platform(name="拼多多", code="pinduoduo", login_active=False),
            ]
            session.add_all(defaults)
            await session.commit()
        else:
            existing = await session.execute(select(Platform).where(Platform.code == "3e3e"))
            if not existing.scalars().first():
                session.add(Platform(name="3e3e", code="3e3e", login_active=False))
                await session.commit()
            existing = await session.execute(select(Platform).where(Platform.code == "xhs_note"))
            if not existing.scalars().first():
                session.add(Platform(name="小红书笔记", code="xhs_note", login_active=False))
                await session.commit()
            existing = await session.execute(select(Platform).where(Platform.code == "pinduoduo"))
            if not existing.scalars().first():
                session.add(Platform(name="拼多多", code="pinduoduo", login_active=False))
                await session.commit()


async def get_db():
    async with async_session() as session:
        yield session
