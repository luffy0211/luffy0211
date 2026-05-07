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

        # products: oss_image_urls, sale_price, sale_title
        result = await conn.execute(text("PRAGMA table_info(products)"))
        product_cols = [row[1] for row in result.fetchall()]
        if "oss_image_urls" not in product_cols:
            await conn.execute(text("ALTER TABLE products ADD COLUMN oss_image_urls TEXT DEFAULT ''"))
        if "sale_price" not in product_cols:
            await conn.execute(text("ALTER TABLE products ADD COLUMN sale_price VARCHAR(50) DEFAULT ''"))
        if "sale_title" not in product_cols:
            await conn.execute(text("ALTER TABLE products ADD COLUMN sale_title VARCHAR(500) DEFAULT ''"))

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

        # pricing_rules: drop old schema if exists (no data to preserve)
        result = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table' AND name='pricing_rules'"))
        if result.fetchone():
            result = await conn.execute(text("PRAGMA table_info(pricing_rules)"))
            old_cols = [row[1] for row in result.fetchall()]
            if "target_margin" in old_cols:
                await conn.execute(text("DROP TABLE pricing_rules"))

    async with async_session() as session:
        r = await session.execute(select(User).where(User.role == "admin").order_by(User.id).limit(1))
        admin = r.scalars().first()
        if admin:
            for model in [Product, Task, DevicePair]:
                await session.execute(
                    update(model).where(model.user_id == None).values(user_id=admin.id)
                )
            await session.commit()


async def _migrate_luffy_users():
    """从旧 luffy_users 迁移数据到 jvlang_users（v1→v2 重命名）"""
    from sqlalchemy import text
    async with engine.begin() as conn:
        result = await conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='luffy_users'"
        ))
        if not result.fetchone():
            return  # 旧表不存在，无需迁移

        # 检查 jvlang_users 是否已有数据
        result = await conn.execute(text("SELECT COUNT(*) FROM jvlang_users"))
        if result.fetchone()[0] > 0:
            return  # 已有数据，跳过

        await conn.execute(text("""
            INSERT INTO jvlang_users (id, username, password_hash, email, email_verified,
                failed_login_attempts, verification_failed, role, is_active, created_at,
                locked_until, last_failed_attempt)
            SELECT id, username, password_hash, email,
                COALESCE(email_verified, 0),
                COALESCE(failed_login_attempts, 0),
                COALESCE(verification_failed, 0),
                role, is_active, created_at,
                locked_until, last_failed_attempt
            FROM luffy_users
        """))
        print("[migrate] luffy_users → jvlang_users 完成")


async def init_db():
    from jvlang.models import Product, Task, TaskItem, Platform, DevicePair, User, ShopAccount, PricingRule  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await _migrate_db()

    # 从旧 luffy_users 迁移数据到 jvlang_users（项目重命名）
    await _migrate_luffy_users()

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


async def get_db():
    async with async_session() as session:
        yield session
