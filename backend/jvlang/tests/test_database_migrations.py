import aiosqlite
import pytest


async def _fetchall(db_path, sql):
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute(sql)
        rows = await cur.fetchall()
        await cur.close()
        return rows


@pytest.mark.asyncio
async def test_sales_snapshot_contract_backfills_unique_listing(tmp_path, monkeypatch):
    from jvlang import database

    db_path = str(tmp_path / "legacy-sales.db")
    monkeypatch.setattr(database, "DB_PATH", db_path)

    async with aiosqlite.connect(db_path) as db:
        await db.executescript(
            """
            CREATE TABLE products (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                title TEXT
            );
            CREATE TABLE shop_accounts (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                platform_code VARCHAR(50),
                account_name VARCHAR(100)
            );
            CREATE TABLE product_listings (
                id INTEGER PRIMARY KEY,
                product_id INTEGER,
                shop_account_id INTEGER,
                sale_title TEXT,
                sale_price TEXT,
                listed_at DATETIME
            );
            CREATE TABLE sales_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                platform VARCHAR(50) DEFAULT '',
                snapshot_date VARCHAR(10) DEFAULT '',
                sales_7d INTEGER DEFAULT 0,
                sales_30d INTEGER DEFAULT 0,
                stock INTEGER DEFAULT 0,
                created_at DATETIME,
                UNIQUE(product_id, platform, snapshot_date)
            );
            INSERT INTO products (id, user_id, title) VALUES (1, 7, 'Product A');
            INSERT INTO shop_accounts (id, user_id, platform_code, account_name) VALUES (10, 7, 'xhs_note', 'shop-a');
            INSERT INTO product_listings (id, product_id, shop_account_id, sale_title, sale_price, listed_at)
                VALUES (100, 1, 10, 'Product A', '39.9', '2026-06-01 10:00:00');
            INSERT INTO sales_snapshots (id, product_id, platform, snapshot_date, sales_7d, sales_30d, stock, created_at)
                VALUES (1000, 1, 'xhs', '2026-06-01', 3, 9, 20, '2026-06-01 12:00:00');
            """
        )
        await db.commit()

    await database._ensure_columns()
    await database._ensure_sales_snapshot_contract()

    rows = await _fetchall(
        db_path,
        "SELECT id, product_id, shop_account_id, product_listing_id, platform, snapshot_date FROM sales_snapshots",
    )
    assert rows == [(1000, 1, 10, 100, "xhs", "2026-06-01")]

    indexes = await _fetchall(db_path, "PRAGMA index_list(sales_snapshots)")
    unique_columns = []
    async with aiosqlite.connect(db_path) as db:
        for index in indexes:
            if not index[2]:
                continue
            idx_name = '"' + str(index[1]).replace('"', '""') + '"'
            cur = await db.execute(f"PRAGMA index_info({idx_name})")
            unique_columns.append([row[2] for row in await cur.fetchall()])
            await cur.close()
    assert ["product_id", "platform", "snapshot_date"] not in unique_columns
    assert ["product_listing_id", "platform", "snapshot_date"] in unique_columns

    foreign_tables = {row[2] for row in await _fetchall(db_path, "PRAGMA foreign_key_list(sales_snapshots)")}
    assert {"products", "shop_accounts", "product_listings"} <= foreign_tables


@pytest.mark.asyncio
async def test_sales_snapshot_contract_leaves_ambiguous_legacy_rows_unbound(tmp_path, monkeypatch):
    from jvlang import database

    db_path = str(tmp_path / "ambiguous-sales.db")
    monkeypatch.setattr(database, "DB_PATH", db_path)

    async with aiosqlite.connect(db_path) as db:
        await db.executescript(
            """
            CREATE TABLE products (id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT);
            CREATE TABLE shop_accounts (id INTEGER PRIMARY KEY, user_id INTEGER, platform_code VARCHAR(50), account_name VARCHAR(100));
            CREATE TABLE product_listings (
                id INTEGER PRIMARY KEY,
                product_id INTEGER,
                shop_account_id INTEGER,
                sale_title TEXT,
                sale_price TEXT,
                listed_at DATETIME
            );
            CREATE TABLE sales_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                platform VARCHAR(50) DEFAULT '',
                snapshot_date VARCHAR(10) DEFAULT '',
                sales_7d INTEGER DEFAULT 0,
                sales_30d INTEGER DEFAULT 0,
                stock INTEGER DEFAULT 0,
                created_at DATETIME,
                UNIQUE(product_id, platform, snapshot_date)
            );
            INSERT INTO products (id, user_id, title) VALUES (2, 7, 'Product B');
            INSERT INTO shop_accounts (id, user_id, platform_code, account_name) VALUES
                (20, 7, 'xhs', 'shop-b1'),
                (21, 7, 'xhs_note', 'shop-b2');
            INSERT INTO product_listings (id, product_id, shop_account_id, sale_title, sale_price, listed_at) VALUES
                (200, 2, 20, 'Product B', '39.9', '2026-06-01 10:00:00'),
                (201, 2, 21, 'Product B', '39.9', '2026-06-01 11:00:00');
            INSERT INTO sales_snapshots (id, product_id, platform, snapshot_date, sales_7d)
                VALUES (2000, 2, 'xhs', '2026-06-01', 5);
            """
        )
        await db.commit()

    await database._ensure_columns()
    await database._ensure_sales_snapshot_contract()

    rows = await _fetchall(
        db_path,
        "SELECT product_id, shop_account_id, product_listing_id, platform FROM sales_snapshots",
    )
    assert rows == [(2, None, None, "xhs")]
