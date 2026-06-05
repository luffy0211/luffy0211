import os
from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.db")
DATABASE_URL = f"sqlite+aiosqlite:///{DB_PATH}"
SQLITE_TIMEOUT_SECONDS = 30
SQLITE_BUSY_TIMEOUT_MS = SQLITE_TIMEOUT_SECONDS * 1000

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"timeout": SQLITE_TIMEOUT_SECONDS},
)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
    finally:
        cursor.close()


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


async def _ensure_default_tenants():
    """Create a default tenant membership for existing users.

    The current product is still primarily isolated by user_id. Tenant records
    are added as a compatibility layer for customization without changing old
    queries in the same release.
    """
    from sqlalchemy import select
    from jvlang.models import Tenant, TenantMember, User
    from jvlang.services.app_config_service import make_default_tenant_config_json

    async with async_session() as session:
        users = (await session.execute(select(User).order_by(User.id))).scalars().all()
        changed = False
        for user in users:
            existing = (
                await session.execute(
                    select(Tenant, TenantMember)
                    .join(TenantMember, TenantMember.tenant_id == Tenant.id)
                    .where(
                        TenantMember.user_id == user.id,
                        TenantMember.status == "active",
                        Tenant.status == "active",
                    )
                    .order_by(TenantMember.is_default.desc(), TenantMember.id)
                    .limit(1)
                )
            ).first()
            if existing:
                tenant, member = existing[0], existing[1]
                if tenant.slug == f"user-{user.id}" and member.is_default and member.role == "member":
                    member.role = "owner"
                    changed = True
                continue

            tenant = Tenant(
                name=f"{user.username} workspace",
                slug=f"user-{user.id}",
                status="active",
                plan="default",
                agent_channel="stable",
                app_config_json=make_default_tenant_config_json(),
            )
            session.add(tenant)
            await session.flush()
            session.add(
                TenantMember(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    role="owner",
                    status="active",
                    is_default=True,
                )
            )
            changed = True
        if changed:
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
        ("sales_snapshots", "shop_account_id", "INTEGER", ""),
        ("sales_snapshots", "product_listing_id", "INTEGER", ""),
        ("image_text_contents", "product_listing_id", "INTEGER", ""),
        ("image_text_contents", "platform_content_id", "VARCHAR(200)", "DEFAULT ''"),
        ("image_text_contents", "published_title", "VARCHAR(500)", "DEFAULT ''"),
        ("image_text_contents", "title_match_key", "VARCHAR(500)", "DEFAULT ''"),
        ("image_text_contents", "status", "VARCHAR(20)", "DEFAULT 'pending'"),
        ("image_text_contents", "scheduled_at", "DATETIME", ""),
        ("image_text_contents", "published_at", "DATETIME", ""),
        ("image_text_contents", "error_msg", "TEXT", "DEFAULT ''"),
        ("shop_accounts", "external_shop_id", "VARCHAR(200)", "DEFAULT ''"),
        ("shop_accounts", "external_shop_name", "VARCHAR(200)", "DEFAULT ''"),
        ("shop_accounts", "identity_fingerprint", "VARCHAR(200)", "DEFAULT ''"),
        ("shop_accounts", "status", "VARCHAR(20)", "DEFAULT 'active'"),
        ("shop_accounts", "updated_at", "DATETIME", ""),
        ("xhs_note_metrics", "ark_raw_json", "TEXT", "DEFAULT '{}'"),
        ("xhs_note_metrics", "creator_raw_json", "TEXT", "DEFAULT '{}'"),
        ("xhs_note_metrics", "user_id", "INTEGER", ""),
        ("xhs_note_metrics", "shop_account_id", "INTEGER", ""),
        ("xhs_note_metrics", "account_name", "VARCHAR(100)", "DEFAULT ''"),
        ("xhs_note_metrics", "title_match_key", "VARCHAR(500)", "DEFAULT ''"),
        ("xhs_note_metrics", "matched_content_id", "INTEGER", ""),
        ("xhs_note_metrics", "matched_product_id", "INTEGER", ""),
        ("xhs_note_metrics", "match_status", "VARCHAR(30)", "DEFAULT 'unmatched'"),
        ("xhs_note_metrics", "match_method", "VARCHAR(50)", "DEFAULT ''"),
        ("xhs_note_metrics", "match_reason", "VARCHAR(200)", "DEFAULT ''"),
        ("xhs_note_metrics", "matched_at", "DATETIME", ""),
        ("xhs_note_metrics", "updated_at", "DATETIME", ""),
    ]

    async with aiosqlite.connect(DB_PATH, timeout=SQLITE_TIMEOUT_SECONDS) as db:
        await db.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
        for table, column, sqltype, default in targets:
            cur = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name = ?", (table,))
            table_exists = await cur.fetchone()
            await cur.close()
            if not table_exists:
                continue
            cur = await db.execute(f"PRAGMA table_info({table})")
            existing = [row[1] for row in await cur.fetchall()]
            await cur.close()
            if column in existing:
                continue
            await db.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} {sqltype} {default}".strip()
            )
        await db.commit()


async def _ensure_sales_snapshot_contract():
    """Rebuild legacy sales_snapshots unique key to allow per-listing rows."""
    import aiosqlite

    async def backfill_bindings(db):
        await db.execute(
            """
            UPDATE sales_snapshots
            SET shop_account_id = (
                SELECT shop_account_id
                FROM product_listings
                WHERE product_listings.id = sales_snapshots.product_listing_id
            )
            WHERE product_listing_id IS NOT NULL
              AND (shop_account_id IS NULL OR shop_account_id = '')
            """
        )
        cur = await db.execute(
            """
            SELECT DISTINCT product_id, platform
            FROM sales_snapshots
            WHERE product_listing_id IS NULL
            """
        )
        pending = await cur.fetchall()
        await cur.close()
        for product_id, platform in pending:
            platform = (platform or "").strip().lower()
            codes = ("xhs", "xhs_note", "xiaohongshu") if platform in {"xhs", "xhs_note", "xiaohongshu"} else (platform,)
            placeholders = ",".join("?" for _ in codes)
            cur = await db.execute(
                f"""
                SELECT product_listings.id, product_listings.shop_account_id
                FROM product_listings
                JOIN shop_accounts ON product_listings.shop_account_id = shop_accounts.id
                WHERE product_listings.product_id = ?
                  AND shop_accounts.platform_code IN ({placeholders})
                ORDER BY product_listings.listed_at DESC, product_listings.id DESC
                """,
                (product_id, *codes),
            )
            matches = await cur.fetchall()
            await cur.close()
            if len(matches) != 1:
                continue
            listing_id, shop_account_id = matches[0]
            await db.execute(
                """
                UPDATE sales_snapshots
                SET product_listing_id = ?, shop_account_id = ?
                WHERE product_id = ?
                  AND platform = ?
                  AND product_listing_id IS NULL
                """,
                (listing_id, shop_account_id, product_id, platform),
            )

    async with aiosqlite.connect(DB_PATH, timeout=SQLITE_TIMEOUT_SECONDS) as db:
        await db.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
        cur = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name = 'sales_snapshots'")
        table_exists = await cur.fetchone()
        await cur.close()
        if not table_exists:
            return

        await backfill_bindings(db)
        await db.commit()

        cur = await db.execute("PRAGMA index_list(sales_snapshots)")
        indexes = await cur.fetchall()
        await cur.close()
        has_legacy_unique = False
        for idx in indexes:
            # row shape: seq, name, unique, origin, partial
            if not idx[2]:
                continue
            idx_name = idx[1]
            quoted_idx_name = '"' + str(idx_name).replace('"', '""') + '"'
            cur = await db.execute(f"PRAGMA index_info({quoted_idx_name})")
            columns = [row[2] for row in await cur.fetchall()]
            await cur.close()
            if columns == ["product_id", "platform", "snapshot_date"]:
                has_legacy_unique = True
                break
        cur = await db.execute("PRAGMA foreign_key_list(sales_snapshots)")
        fk_tables = {row[2] for row in await cur.fetchall()}
        await cur.close()
        missing_foreign_keys = not {"products", "shop_accounts", "product_listings"} <= fk_tables
        if not has_legacy_unique and not missing_foreign_keys:
            return

        cur = await db.execute("SELECT COUNT(*) FROM sales_snapshots")
        before_count = (await cur.fetchone())[0]
        await cur.close()
        try:
            await db.execute("PRAGMA foreign_keys=OFF")
            await db.execute("BEGIN")
            await db.execute("DROP TABLE IF EXISTS sales_snapshots_new")
            await db.execute(
                """
                CREATE TABLE sales_snapshots_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    shop_account_id INTEGER,
                    product_listing_id INTEGER,
                    platform VARCHAR(50) DEFAULT '',
                    snapshot_date VARCHAR(10) DEFAULT '',
                    sales_7d INTEGER DEFAULT 0,
                    sales_30d INTEGER DEFAULT 0,
                    stock INTEGER DEFAULT 0,
                    created_at DATETIME,
                    FOREIGN KEY(product_id) REFERENCES products(id),
                    FOREIGN KEY(shop_account_id) REFERENCES shop_accounts(id),
                    FOREIGN KEY(product_listing_id) REFERENCES product_listings(id),
                    CONSTRAINT uq_sales_listing_platform_date UNIQUE (product_listing_id, platform, snapshot_date)
                )
                """
            )
            await db.execute(
                """
                INSERT INTO sales_snapshots_new (
                    id, product_id, shop_account_id, product_listing_id, platform, snapshot_date,
                    sales_7d, sales_30d, stock, created_at
                )
                SELECT
                    id, product_id, shop_account_id, product_listing_id, platform, snapshot_date,
                    sales_7d, sales_30d, stock, created_at
                FROM sales_snapshots
                """
            )
            cur = await db.execute("SELECT COUNT(*) FROM sales_snapshots_new")
            after_count = (await cur.fetchone())[0]
            await cur.close()
            if after_count != before_count:
                raise RuntimeError("sales_snapshots migration count mismatch")
            await db.execute("DROP TABLE sales_snapshots")
            await db.execute("ALTER TABLE sales_snapshots_new RENAME TO sales_snapshots")
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.execute("PRAGMA foreign_keys=ON")

        await backfill_bindings(db)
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
    async with aiosqlite.connect(DB_PATH, timeout=SQLITE_TIMEOUT_SECONDS) as db:
        await db.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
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
        "CREATE INDEX IF NOT EXISTS ix_image_text_contents_listing ON image_text_contents(product_listing_id)",
        "CREATE INDEX IF NOT EXISTS ix_image_text_contents_title_match ON image_text_contents(shop_account_id, title_match_key)",
        "CREATE INDEX IF NOT EXISTS ix_sales_snapshots_product_id ON sales_snapshots(product_id)",
        "CREATE INDEX IF NOT EXISTS ix_sales_snapshots_listing ON sales_snapshots(product_listing_id)",
        "CREATE INDEX IF NOT EXISTS ix_sales_snapshots_shop ON sales_snapshots(shop_account_id)",
        "CREATE INDEX IF NOT EXISTS ix_monitor_ignores_user_platform ON product_listing_monitor_ignores(user_id, platform)",
        "CREATE INDEX IF NOT EXISTS ix_login_states_user_shop ON login_states(user_id, shop_account_id)",
        "CREATE INDEX IF NOT EXISTS ix_login_states_agent ON login_states(agent_id)",
        "CREATE INDEX IF NOT EXISTS ix_login_sessions_user_shop ON login_sessions(user_id, shop_account_id)",
        "CREATE INDEX IF NOT EXISTS ix_xhs_note_metrics_note_key ON xhs_note_metrics(note_key)",
        "CREATE INDEX IF NOT EXISTS ix_xhs_note_metrics_published_at ON xhs_note_metrics(published_at)",
        "CREATE INDEX IF NOT EXISTS ix_xhs_note_metrics_scraped_at ON xhs_note_metrics(scraped_at)",
        "CREATE INDEX IF NOT EXISTS ix_xhs_note_metrics_user_shop ON xhs_note_metrics(user_id, shop_account_id)",
        "CREATE INDEX IF NOT EXISTS ix_xhs_note_metrics_title_match ON xhs_note_metrics(shop_account_id, title_match_key)",
        "CREATE INDEX IF NOT EXISTS ix_xhs_note_metrics_match_status ON xhs_note_metrics(match_status)",
        "CREATE INDEX IF NOT EXISTS ix_task_failures_user_created ON task_failures(user_id, created_at)",
        "CREATE INDEX IF NOT EXISTS ix_task_failures_platform_category ON task_failures(platform, failure_category)",
        "CREATE INDEX IF NOT EXISTS ix_task_failures_task_status ON task_failures(task_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_tenant_members_user_default ON tenant_members(user_id, is_default)",
        "CREATE INDEX IF NOT EXISTS ix_tenant_members_tenant_status ON tenant_members(tenant_id, status)",
    ]
    async with engine.begin() as conn:
        for idx_sql in indexes:
            await conn.execute(text(idx_sql))


async def _normalize_xhs_note_shop_accounts():
    """Treat legacy xhs_note ShopAccount rows as XHS shops.

    xhs_note is now a shop capability/state surface, not a separate business
    shop. The migration is conservative: merge same-name duplicates and keep
    ProductListing/ImageTextContent references attached to a canonical xhs shop.
    """
    import aiosqlite

    async with aiosqlite.connect(DB_PATH, timeout=SQLITE_TIMEOUT_SECONDS) as db:
        await db.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
        cur = await db.execute(
            "SELECT id, user_id, account_name FROM shop_accounts WHERE platform_code = 'xhs_note'"
        )
        rows = await cur.fetchall()
        await cur.close()
        for old_id, user_id, account_name in rows:
            cur = await db.execute(
                "SELECT id FROM shop_accounts WHERE user_id = ? AND platform_code = 'xhs' AND account_name = ? LIMIT 1",
                (user_id, account_name),
            )
            existing = await cur.fetchone()
            await cur.close()
            if not existing:
                await db.execute(
                    "UPDATE shop_accounts SET platform_code = 'xhs', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (old_id,),
                )
                continue

            target_id = existing[0]
            cur = await db.execute(
                "SELECT id, product_id, sale_title, sale_price, platform_product_id FROM product_listings WHERE shop_account_id = ?",
                (old_id,),
            )
            listings = await cur.fetchall()
            await cur.close()
            for listing_id, product_id, sale_title, sale_price, platform_product_id in listings:
                cur = await db.execute(
                    "SELECT id, platform_product_id FROM product_listings WHERE shop_account_id = ? AND product_id = ? LIMIT 1",
                    (target_id, product_id),
                )
                duplicate = await cur.fetchone()
                await cur.close()
                if duplicate:
                    duplicate_id, duplicate_platform_product_id = duplicate
                    if platform_product_id and not duplicate_platform_product_id:
                        await db.execute(
                            "UPDATE product_listings SET platform_product_id = ?, sale_title = COALESCE(NULLIF(?, ''), sale_title), sale_price = COALESCE(NULLIF(?, ''), sale_price) WHERE id = ?",
                            (platform_product_id, sale_title or "", sale_price or "", duplicate_id),
                        )
                    await db.execute(
                        "UPDATE OR IGNORE sales_snapshots SET product_listing_id = ?, shop_account_id = ? WHERE product_listing_id = ?",
                        (duplicate_id, target_id, listing_id),
                    )
                    await db.execute("DELETE FROM sales_snapshots WHERE product_listing_id = ?", (listing_id,))
                    await db.execute("DELETE FROM product_listings WHERE id = ?", (listing_id,))
                else:
                    await db.execute(
                        "UPDATE product_listings SET shop_account_id = ? WHERE id = ?",
                        (target_id, listing_id),
                    )
                    await db.execute(
                        "UPDATE sales_snapshots SET shop_account_id = ? WHERE product_listing_id = ? OR shop_account_id = ?",
                        (target_id, listing_id, old_id),
                    )
            await db.execute(
                "UPDATE image_text_contents SET shop_account_id = ? WHERE shop_account_id = ?",
                (target_id, old_id),
            )
            await db.execute(
                "UPDATE sales_snapshots SET shop_account_id = ? WHERE shop_account_id = ?",
                (target_id, old_id),
            )
            await db.execute(
                "UPDATE xhs_note_metrics SET shop_account_id = ? WHERE shop_account_id = ?",
                (target_id, old_id),
            )
            await db.execute("DELETE FROM shop_accounts WHERE id = ?", (old_id,))
        await db.commit()


async def init_db():
    from jvlang.models import Product, Task, TaskItem, TaskFailure, Platform, DevicePair, User, Tenant, TenantMember, ShopAccount, LoginState, LoginSession, SelectionTask, BatchImageTask, SeedanceTask, PendingRegistration, SchemaVersion, ProductListingMonitorIgnore, XhsNoteMetric  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await _enable_wal()
    await _ensure_columns()
    await _normalize_xhs_note_shop_accounts()
    await _ensure_sales_snapshot_contract()
    await _track_schema_version()
    await _add_indexes()
    await _migrate_db()
    await _ensure_default_tenants()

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
