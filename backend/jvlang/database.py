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
                    update(model).where(model.user_id.is_(None)).values(user_id=admin.id)
                )
            await session.commit()


async def _ensure_columns():
    """Add missing columns that exist in models but not in the DB.

    SQLAlchemy's create_all() only creates new tables, it never alters existing ones.
    This function reconciles each table by inspecting models and ALTERing as needed.
    """
    import aiosqlite

    # (table_name, column_name, sqlite_type, default_sql)
    # default_sql is the literal SQL DEFAULT clause; pass empty string for no default.
    targets = [
        ("products", "ai_images", "TEXT", "DEFAULT '[]'"),
        ("products", "ai_features_json", "TEXT", "DEFAULT '{}'"),
        ("products", "bg_image_url", "TEXT", "DEFAULT ''"),
        ("product_listings", "platform_product_id", "VARCHAR(200)", "DEFAULT ''"),
        ("image_text_contents", "platform_content_id", "VARCHAR(200)", "DEFAULT ''"),
        ("image_text_contents", "status", "VARCHAR(20)", "DEFAULT 'pending'"),
        ("image_text_contents", "scheduled_at", "DATETIME", ""),
        ("image_text_contents", "published_at", "DATETIME", ""),
        ("image_text_contents", "error_msg", "TEXT", "DEFAULT ''"),
    ]

    async with aiosqlite.connect(DB_PATH) as db:
        for table, column, sqltype, default in targets:
            cur = await db.execute(f"PRAGMA table_info({table})")
            existing = [row[1] for row in await cur.fetchall()]
            await cur.close()
            if column in existing:
                continue
            await db.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} {sqltype} {default}".strip()
            )
        await db.commit()


async def _track_schema_version():
    """记录当前 schema 版本号（初始版本 1：索引补全 + WAL 启用）"""
    from sqlalchemy import select
    from jvlang.models import SchemaVersion
    async with async_session() as session:
        existing = await session.execute(select(SchemaVersion).where(SchemaVersion.version == 1))
        if not existing.scalars().first():
            session.add(SchemaVersion(version=1, description="Initial indexes + WAL mode"))
            await session.commit()


async def _enable_wal():
    """Enable WAL mode for better concurrent read/write performance."""
    import aiosqlite
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")


async def _add_indexes():
    """Add missing indexes that aren't auto-created by SQLAlchemy."""
    from sqlalchemy import text
    indexes = [
        "CREATE INDEX IF NOT EXISTS ix_task_items_task_id ON task_items(task_id)",
        "CREATE INDEX IF NOT EXISTS ix_task_items_product_id ON task_items(product_id)",
        "CREATE INDEX IF NOT EXISTS ix_products_status ON products(status)",
        "CREATE INDEX IF NOT EXISTS ix_tasks_status ON tasks(status)",
        "CREATE INDEX IF NOT EXISTS ix_tasks_type ON tasks(type)",
        "CREATE INDEX IF NOT EXISTS ix_image_text_contents_platform ON image_text_contents(platform)",
        "CREATE INDEX IF NOT EXISTS ix_image_text_contents_status ON image_text_contents(status)",
        "CREATE INDEX IF NOT EXISTS ix_image_text_contents_published_at ON image_text_contents(published_at)",
    ]
    async with engine.begin() as conn:
        for idx_sql in indexes:
            await conn.execute(text(idx_sql))


async def init_db():
    from jvlang.models import Product, Task, TaskItem, Platform, DevicePair, User, ShopAccount, SelectionTask, BatchImageTask, SeedanceTask, PendingRegistration, SchemaVersion  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await _enable_wal()
    await _ensure_columns()
    await _track_schema_version()
    await _add_indexes()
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
