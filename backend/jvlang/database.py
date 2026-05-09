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

    # Selection module indexes
    async with engine.begin() as conn:
        for ddl in [
            "CREATE INDEX IF NOT EXISTS idx_sel_tasks_user_status ON selection_tasks(user_id, status)",
            "CREATE INDEX IF NOT EXISTS idx_sel_tasks_created_desc ON selection_tasks(created_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_sel_cand_task ON selection_candidates(task_id)",
            "CREATE INDEX IF NOT EXISTS idx_sel_cand_phash ON selection_candidates(image_phash)",
            "CREATE INDEX IF NOT EXISTS idx_sel_cand_source_item ON selection_candidates(source, source_item_id)",
            "CREATE INDEX IF NOT EXISTS idx_sel_score_task_rank ON selection_scores(task_id, rank)",
            "CREATE INDEX IF NOT EXISTS idx_sel_score_candidate ON selection_scores(candidate_id)",
            "CREATE INDEX IF NOT EXISTS idx_sel_score_total_score_desc ON selection_scores(total_score DESC)",
            "CREATE INDEX IF NOT EXISTS idx_sel_trend_lookup ON selection_trends(source, source_item_id, snapshot_date DESC)",
            "CREATE INDEX IF NOT EXISTS idx_sel_picks_user_status ON selection_picks(user_id, status, picked_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_sel_picks_task ON selection_picks(task_id)",
            "CREATE INDEX IF NOT EXISTS idx_taxonomy_lookup ON childwear_taxonomy(category, age_range, season)",
        ]:
            await conn.execute(text(ddl))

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


async def _seed_childwear_taxonomy():
    """首次启动时填充童装类目主数据（35 行种子数据）。已有数据则跳过。"""
    from jvlang.models import ChildwearTaxonomy
    async with async_session() as s:
        from sqlalchemy import select, func
        result = await s.execute(select(func.count(ChildwearTaxonomy.id)))
        if result.scalar() > 0:
            return

        rows = [
            ("套装", "夏",   "0-3", 18, 36, 4, 0.18, "A", 12, 35, 49, 89),
            ("套装", "夏",   "4-8", 18, 36, 4, 0.13, "B", 18, 50, 59, 119),
            ("套装", "夏",   "9-14",18, 36, 4, 0.10, "B", 25, 70, 79, 149),
            ("套装", "冬",   "0-3", 44,  8, 4, 0.16, "A", 38, 90, 129,229),
            ("套装", "冬",   "4-8", 44,  8, 4, 0.12, "B", 50, 130, 159, 299),
            ("套装", "冬",   "9-14",44,  8, 4, 0.10, "B", 70, 180, 199, 399),
            ("套装", "春",   "0-3",  6, 18, 3, 0.18, "A", 18, 45, 59, 99),
            ("套装", "春",   "4-8",  6, 18, 3, 0.13, "B", 25, 60, 79, 139),
            ("套装", "春",   "9-14", 6, 18, 3, 0.10, "B", 35, 80, 99, 179),
            ("套装", "秋",   "0-3", 36, 44, 3, 0.18, "A", 22, 50, 69, 109),
            ("套装", "秋",   "4-8", 36, 44, 3, 0.13, "B", 30, 65, 89, 149),
            ("套装", "秋",   "9-14",36, 44, 3, 0.10, "B", 40, 90, 109, 199),
            ("连衣裙","夏",  "0-3", 16, 36, 4, 0.20, "A", 18, 40, 49, 99),
            ("连衣裙","夏",  "4-8", 16, 36, 4, 0.15, "B", 25, 60, 69, 139),
            ("连衣裙","夏",  "9-14",16, 36, 4, 0.12, "B", 35, 90, 99, 199),
            ("外套",  "冬",  "0-3", 42,  8, 4, 0.15, "A", 60, 150, 199, 399),
            ("外套",  "冬",  "4-8", 42,  8, 4, 0.10, "B", 80, 200, 249, 499),
            ("外套",  "冬",  "9-14",42,  8, 4, 0.08, "B",120, 280, 299, 699),
            ("外套",  "秋",  "0-3", 38, 46, 3, 0.15, "A", 30, 80, 99, 199),
            ("外套",  "秋",  "4-8", 38, 46, 3, 0.10, "B", 40, 100, 119, 249),
            ("外套",  "秋",  "9-14",38, 46, 3, 0.08, "B", 55, 130, 149, 299),
            ("T恤",   "夏",  "0-3", 18, 38, 4, 0.16, "A",  6, 18, 19, 49),
            ("T恤",   "夏",  "4-8", 18, 38, 4, 0.12, "B",  8, 25, 29, 69),
            ("T恤",   "夏",  "9-14",18, 38, 4, 0.10, "B", 12, 35, 39, 89),
            ("裤装",  "夏",  "0-3", 18, 36, 4, 0.16, "A", 10, 25, 29, 59),
            ("裤装",  "夏",  "4-8", 18, 36, 4, 0.12, "B", 12, 30, 39, 79),
            ("裤装",  "夏",  "9-14",18, 36, 4, 0.10, "B", 18, 45, 49, 109),
            ("裤装",  "冬",  "0-3", 44,  8, 4, 0.14, "A", 25, 60, 79, 149),
            ("裤装",  "冬",  "4-8", 44,  8, 4, 0.10, "B", 30, 70, 89, 169),
            ("裤装",  "冬",  "9-14",44,  8, 4, 0.08, "B", 40, 90, 109, 199),
            ("哈衣",  "四季","0-3",  1, 52, 0, 0.20, "A", 15, 35, 39, 89),
            ("鞋袜",  "夏",  "0-3", 16, 38, 4, 0.25, "A", 15, 40, 49, 99),
            ("鞋袜",  "夏",  "4-8", 16, 38, 4, 0.20, "B", 20, 60, 69, 139),
            ("鞋袜",  "冬",  "0-3", 42,  8, 4, 0.22, "A", 30, 80, 99, 189),
            ("鞋袜",  "冬",  "4-8", 42,  8, 4, 0.18, "B", 40, 100, 119, 229),
            ("配饰",  "四季","all", 1, 52, 0, 0.10, "C",  3, 15,  9, 49),
        ]
        for r in rows:
            cat, season, age, ps, pe, ew, rr, sc, cl, ch, sl, sh = r
            s.add(ChildwearTaxonomy(
                category=cat, season=season, age_range=age,
                peak_start_week=ps, peak_end_week=pe, end_window_weeks=ew,
                base_return_rate=rr, required_safety_class=sc,
                typical_cost_low=cl, typical_cost_high=ch,
                typical_sale_low=sl, typical_sale_high=sh,
            ))
        await s.commit()


async def init_db():
    from jvlang.models import (
        Product, Task, TaskItem, Platform, DevicePair, User, ShopAccount, PricingRule,
        SelectionTask, SelectionCandidate, SelectionScore,
        SelectionTrend, SelectionPick, ChildwearTaxonomy,
    )  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await _migrate_db()

    await _migrate_luffy_users()

    await _seed_childwear_taxonomy()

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
