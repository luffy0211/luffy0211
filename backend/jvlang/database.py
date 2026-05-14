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
    """Add missing columns to existing tables and backfill orphaned rows."""
    from sqlalchemy import text, select, update
    from jvlang.models import Product, Task, DevicePair, User

    async with engine.begin() as conn:
        # user_id columns
        for table in ["products", "tasks", "device_pairs"]:
            result = await conn.execute(text(f"PRAGMA table_info({table})"))
            columns = [row[1] for row in result.fetchall()]
            if "user_id" not in columns:
                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER REFERENCES jvlang_users(id)"))

        # products: new columns
        result = await conn.execute(text("PRAGMA table_info(products)"))
        product_cols = [row[1] for row in result.fetchall()]
        for col_name, col_type in [
            ("oss_image_urls", "TEXT DEFAULT ''"),
            ("sale_price", "VARCHAR(50) DEFAULT ''"),
            ("sale_title", "VARCHAR(500) DEFAULT ''"),
        ]:
            if col_name not in product_cols:
                await conn.execute(text(f"ALTER TABLE products ADD COLUMN {col_name} {col_type}"))

        # User table new columns for email + lockout
        result = await conn.execute(text("PRAGMA table_info(jvlang_users)"))
        user_cols = [row[1] for row in result.fetchall()]
        user_new_cols = [
            ("email", "TEXT"),
            ("email_verified", "INTEGER DEFAULT 0"),
            ("verification_code", "TEXT"),
            ("verification_code_expires", "TIMESTAMP"),
            ("failed_login_attempts", "INTEGER DEFAULT 0"),
            ("locked_until", "TIMESTAMP"),
            ("last_failed_attempt", "TIMESTAMP"),
            ("verification_failed", "INTEGER DEFAULT 0"),
        ]
        for col_name, col_type in user_new_cols:
            if col_name not in user_cols:
                await conn.execute(text(f"ALTER TABLE jvlang_users ADD COLUMN {col_name} {col_type}"))

        # device_pairs 新增列：code 过期 / token 一次性消费 / claim 失败计数
        result = await conn.execute(text("PRAGMA table_info(device_pairs)"))
        dp_cols = [row[1] for row in result.fetchall()]
        dp_new_cols = [
            ("code_expires_at", "TIMESTAMP"),
            ("token_consumed", "INTEGER DEFAULT 0"),
            ("claim_attempts", "INTEGER DEFAULT 0"),
        ]
        for col_name, col_type in dp_new_cols:
            if col_name not in dp_cols:
                await conn.execute(text(f"ALTER TABLE device_pairs ADD COLUMN {col_name} {col_type}"))

        # selection_tasks: rebuild if old schema (missing result_json, has legacy columns)
        result = await conn.execute(text("PRAGMA table_info(selection_tasks)"))
        st_cols = [row[1] for row in result.fetchall()]
        if st_cols and "result_json" not in st_cols:
            await conn.execute(text("ALTER TABLE selection_tasks RENAME TO selection_tasks_old"))
            await conn.execute(text("""
                CREATE TABLE selection_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER REFERENCES jvlang_users(id),
                    status VARCHAR(20) DEFAULT 'pending',
                    error_msg TEXT DEFAULT '',
                    progress_pct INTEGER DEFAULT 0,
                    result_json TEXT DEFAULT '{}',
                    started_at TIMESTAMP,
                    finished_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_selection_tasks_user_id ON selection_tasks(user_id)"))
            old_st_cols = [c[1] for c in (await conn.execute(text("PRAGMA table_info(selection_tasks_old)"))).fetchall()]
            common = [c for c in ["id","user_id","status","error_msg","progress_pct","started_at","finished_at","created_at"] if c in old_st_cols]
            if common:
                await conn.execute(text(f"INSERT INTO selection_tasks ({','.join(common)}) SELECT {','.join(common)} FROM selection_tasks_old"))
            await conn.execute(text("DROP TABLE selection_tasks_old"))
            print("[migrate] selection_tasks 已重建为当前 schema")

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
    from jvlang.models import Product, Task, TaskItem, Platform, DevicePair, User, ShopAccount, SelectionTask, PendingRegistration  # noqa: F401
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
