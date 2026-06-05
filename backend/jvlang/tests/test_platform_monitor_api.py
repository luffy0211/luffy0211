from datetime import datetime, timedelta

import pytest

from jvlang.models import (
    ContentSnapshot,
    ImageTextContent,
    Product,
    ProductListing,
    ProductListingMonitorIgnore,
    SalesSnapshot,
    ShopAccount,
    User,
    XhsNoteMetric,
)


async def _current_user(db_session):
    from sqlalchemy import select

    result = await db_session.execute(select(User).where(User.username == "testuser"))
    return result.scalar_one()


@pytest.mark.asyncio
async def test_platform_monitor_overview_aggregates_existing_tables(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    product = Product(user_id=user.id, title="Striped Set", price="39.9", status="listed")
    account = ShopAccount(user_id=user.id, platform_code="xhs_note", account_name="xhs")
    db_session.add_all([product, account])
    await db_session.commit()
    await db_session.refresh(product)
    await db_session.refresh(account)

    today = datetime.now()
    yesterday = today - timedelta(days=1)
    content = ImageTextContent(
        product_id=product.id,
        shop_account_id=account.id,
        platform="xhs_note",
        title="Note",
        status="published",
        published_at=today,
    )
    failed_content = ImageTextContent(
        product_id=product.id,
        shop_account_id=account.id,
        platform="xhs_note",
        title="Failed Note",
        status="failed",
        published_at=None,
    )
    db_session.add_all([content, failed_content])
    await db_session.flush()
    db_session.add_all(
        [
            ProductListing(product_id=product.id, shop_account_id=account.id, sale_title="Striped Set"),
            SalesSnapshot(
                product_id=product.id,
                platform="xhs",
                snapshot_date=yesterday.strftime("%Y-%m-%d"),
                sales_7d=3,
                sales_30d=8,
                stock=20,
            ),
            SalesSnapshot(
                product_id=product.id,
                platform="xhs",
                snapshot_date=today.strftime("%Y-%m-%d"),
                sales_7d=5,
                sales_30d=12,
                stock=18,
            ),
            ContentSnapshot(
                content_id=content.id,
                product_id=product.id,
                platform="xhs_note",
                snapshot_date=today.strftime("%Y-%m-%d"),
                views=100,
                likes=10,
                comments=2,
                collects=3,
                shares=1,
                engagement_rate=0.16,
            ),
        ]
    )
    await db_session.commit()

    response = await async_client.get("/api/jvlang/platform-monitor/overview", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["totals"]["sales_7d"] == 5
    assert data["totals"]["sales_delta_7d"] == 2
    assert data["totals"]["views"] == 100
    assert data["totals"]["published_count"] == 1

    xhs = next(item for item in data["platforms"] if item["platform"] == "xhs")
    assert xhs["listing_count"] == 1
    assert xhs["interactions"] == 16
    assert [item["platform"] for item in data["platforms"]] == [
        "xhs",
        "doudian",
        "pinduoduo",
        "shipinhao",
        "qianniu",
    ]
    assert "taobao" not in [item["platform"] for item in data["platforms"]]
    assert "tmall" not in [item["platform"] for item in data["platforms"]]

    filtered = await async_client.get("/api/jvlang/platform-monitor/overview?platform=xhs", headers=auth_headers)
    assert filtered.status_code == 200
    filtered_data = filtered.json()
    assert filtered_data["totals"]["sales_7d"] == 5
    assert filtered_data["totals"]["published_count"] == 1

    debug = await async_client.get("/api/jvlang/platform-monitor/debug/xhs", headers=auth_headers)
    assert debug.status_code == 200
    debug_data = debug.json()
    assert debug_data["sales"]["snapshots"] == 2
    assert debug_data["notes"]["contents"] == 1
    assert debug_data["notes"]["contents_with_match_key"] == 1


@pytest.mark.asyncio
async def test_platform_monitor_platforms_returns_contract(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/platform-monitor/platforms", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["primary_platform"] == "xhs"
    codes = [item["code"] for item in data["items"]]
    assert codes == ["xhs", "doudian", "pinduoduo", "shipinhao", "qianniu"]
    assert "taobao" not in codes
    assert all(item["state"] != "placeholder" for item in data["items"])
    xhs = next(item for item in data["items"] if item["code"] == "xhs")
    assert xhs["state"] == "live"
    assert "sales_monitor" in xhs["capabilities"]
    assert "content_monitor" in xhs["capabilities"]
    doudian = next(item for item in data["items"] if item["code"] == "doudian")
    assert doudian["state"] == "live"
    assert "sales_monitor" in doudian["capabilities"]
    assert "content_monitor" in doudian["capabilities"]
    qianniu = next(item for item in data["items"] if item["code"] == "qianniu")
    assert qianniu["state"] == "partial"
    assert "sales_monitor" in qianniu["capabilities"]
    shipinhao = next(item for item in data["items"] if item["code"] == "shipinhao")
    assert shipinhao["state"] == "partial"
    assert "sales_monitor" in shipinhao["capabilities"]
    assert "content_monitor" not in qianniu["capabilities"]


@pytest.mark.asyncio
async def test_platform_monitor_triggers_generic_sales_snapshot(async_client, auth_headers, db_session, monkeypatch):
    from jvlang.services import sales_monitor

    user = await _current_user(db_session)
    calls = []

    async def fake_take_snapshot(db, platform, browser_mode="foreground", user_id=None):
        calls.append({"platform": platform, "browser_mode": browser_mode, "user_id": user_id})
        return {
            "products_count": 2,
            "snapshots_count": 1,
            "accounts_count": 1,
            "listings_count": 2,
            "unmatched_listings_count": 1,
        }

    monkeypatch.setattr(sales_monitor, "take_snapshot_for_platform", fake_take_snapshot)

    response = await async_client.post(
        "/api/jvlang/platform-monitor/debug/doudian/sales-snapshot",
        headers=auth_headers,
        json={"browser_mode": "hidden"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["platform"] == "doudian"
    assert data["result"]["products_count"] == 2
    assert calls == [{"platform": "doudian", "browser_mode": "hidden", "user_id": user.id}]

    legacy = await async_client.post(
        "/api/jvlang/platform-monitor/debug/xhs/sales-snapshot",
        headers=auth_headers,
        json={"browser_mode": "foreground"},
    )
    assert legacy.status_code == 200
    assert legacy.json()["platform"] == "xhs"
    assert calls[-1] == {"platform": "xhs", "browser_mode": "foreground", "user_id": user.id}

    qianniu = await async_client.post(
        "/api/jvlang/platform-monitor/debug/qianniu/sales-snapshot",
        headers=auth_headers,
        json={"browser_mode": "hidden"},
    )
    assert qianniu.status_code == 200
    assert qianniu.json()["platform"] == "qianniu"
    assert calls[-1] == {"platform": "qianniu", "browser_mode": "hidden", "user_id": user.id}

    shipinhao = await async_client.post(
        "/api/jvlang/platform-monitor/debug/shipinhao/sales-snapshot",
        headers=auth_headers,
        json={"browser_mode": "hidden"},
    )
    assert shipinhao.status_code == 200
    assert shipinhao.json()["platform"] == "shipinhao"
    assert calls[-1] == {"platform": "shipinhao", "browser_mode": "hidden", "user_id": user.id}

    invalid = await async_client.post(
        "/api/jvlang/platform-monitor/debug/unknown/sales-snapshot",
        headers=auth_headers,
        json={"browser_mode": "foreground"},
    )
    assert invalid.status_code == 400


@pytest.mark.asyncio
async def test_platform_monitor_triggers_doudian_content_snapshot(async_client, auth_headers, db_session, monkeypatch):
    from jvlang.services import content_monitor_service

    user = await _current_user(db_session)
    calls = []

    async def fake_take_content_snapshot(db, platform, user_id=None, browser_mode="foreground"):
        calls.append({"platform": platform, "browser_mode": browser_mode, "user_id": user_id})
        return {
            "ok": True,
            "platform": platform,
            "count": 2,
            "total_snapshots": 1,
            "snapshots_count": 1,
            "platforms": {platform: 1},
            "errors": [],
            "unsupported": [],
        }

    monkeypatch.setattr(content_monitor_service, "take_content_snapshot_for_platform", fake_take_content_snapshot)

    response = await async_client.post(
        "/api/jvlang/platform-monitor/debug/doudian/content-snapshot",
        headers=auth_headers,
        json={"browser_mode": "hidden"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["platform"] == "doudian"
    assert data["result"]["snapshots_count"] == 1
    assert calls == [{"platform": "doudian", "browser_mode": "hidden", "user_id": user.id}]


@pytest.mark.asyncio
async def test_xhs_reconcile_reports_listing_content_and_metric_gaps(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    account = ShopAccount(user_id=user.id, platform_code="xhs", account_name="xhs")
    product = Product(user_id=user.id, title="Recon Product", price="39.9", status="listed")
    orphan_product = Product(user_id=user.id, title="No Listing Product", price="29.9", status="listed")
    db_session.add_all([account, product, orphan_product])
    await db_session.commit()
    await db_session.refresh(account)
    await db_session.refresh(product)
    await db_session.refresh(orphan_product)

    today = datetime.now()
    listing = ProductListing(product_id=product.id, shop_account_id=account.id, sale_title="Recon Product")
    content = ImageTextContent(
        product_id=product.id,
        shop_account_id=account.id,
        platform="xhs",
        title="Recon Note",
        status="published",
        published_at=today,
    )
    orphan_content = ImageTextContent(
        product_id=orphan_product.id,
        platform="xhs",
        title="Orphan Note",
        status="published",
        published_at=today,
    )
    metric = XhsNoteMetric(
        note_key="recon-note",
        title="Recon Note",
        published_at=today.strftime("%Y-%m-%d %H:%M"),
        creator_views=12,
    )
    db_session.add_all([listing, content, orphan_content, metric])
    await db_session.commit()

    response = await async_client.get("/api/jvlang/platform-monitor/debug/xhs/reconcile", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["sales"]["active_listings"] == 1
    assert data["notes"]["published_contents"] == 2
    assert data["notes"]["contents_without_active_listing"] == 1
    assert data["notes"]["published_without_snapshot"] == 2
    assert data["notes"]["candidate_metrics"] == 1
    assert data["notes"]["matched_metrics"] == 1
    checks = {item["key"]: item for item in data["checks"]}
    assert checks["active_listings"]["status"] == "ok"
    assert checks["content_listing_link"]["status"] == "warn"
    assert checks["content_snapshot"]["status"] == "warn"


@pytest.mark.asyncio
async def test_platform_monitor_is_user_scoped(async_client, auth_headers, db_session):
    from jvlang.routers.auth import _hash_password

    user = await _current_user(db_session)
    other = User(
        username="monitor-other",
        email="monitor-other@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="operator",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()
    await db_session.refresh(other)

    own_product = Product(user_id=user.id, title="Own Product")
    other_product = Product(user_id=other.id, title="Other Product")
    db_session.add_all([own_product, other_product])
    await db_session.commit()
    await db_session.refresh(own_product)
    await db_session.refresh(other_product)

    today = datetime.now().strftime("%Y-%m-%d")
    db_session.add_all(
        [
            SalesSnapshot(product_id=own_product.id, platform="doudian", snapshot_date=today, sales_7d=4),
            SalesSnapshot(product_id=other_product.id, platform="doudian", snapshot_date=today, sales_7d=999),
        ]
    )
    await db_session.commit()

    response = await async_client.get("/api/jvlang/platform-monitor/products?platform=doudian", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["product_id"] == own_product.id
    assert data["items"][0]["sales_7d"] == 4


@pytest.mark.asyncio
async def test_platform_products_marks_listing_missing_from_latest_sales_snapshot(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    account = ShopAccount(user_id=user.id, platform_code="xhs", account_name="xhsn")
    matched = Product(user_id=user.id, title="Matched Product", price="39.9", status="listed")
    missing = Product(user_id=user.id, title="Delisted On XHS", price="29.9", status="listed")
    db_session.add_all([account, matched, missing])
    await db_session.commit()
    await db_session.refresh(account)
    await db_session.refresh(matched)
    await db_session.refresh(missing)

    today = datetime.now().strftime("%Y-%m-%d")
    db_session.add_all(
        [
            ProductListing(product_id=matched.id, shop_account_id=account.id, sale_title="Matched Product"),
            ProductListing(product_id=missing.id, shop_account_id=account.id, sale_title="Delisted On XHS"),
            SalesSnapshot(
                product_id=matched.id,
                platform="xhs",
                snapshot_date=today,
                sales_7d=1,
                sales_30d=3,
                stock=9,
            ),
        ]
    )
    await db_session.commit()

    response = await async_client.get("/api/jvlang/platform-monitor/products?platform=xhs", headers=auth_headers)
    assert response.status_code == 200
    rows = {item["product_id"]: item for item in response.json()["items"]}

    assert rows[matched.id]["sales_status"] == "synced"
    assert rows[matched.id]["sales_status_label"] == "已同步"
    assert rows[missing.id]["sales_status"] == "not_in_latest_snapshot"
    assert rows[missing.id]["sales_status_label"] == "当前采集未出现"


@pytest.mark.asyncio
async def test_platform_products_can_ignore_and_restore_missing_listing(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    account = ShopAccount(user_id=user.id, platform_code="xhs", account_name="xhsn")
    product = Product(user_id=user.id, title="Ignored Product", price="29.9", status="listed")
    db_session.add_all([account, product])
    await db_session.commit()
    await db_session.refresh(account)
    await db_session.refresh(product)
    db_session.add(ProductListing(product_id=product.id, shop_account_id=account.id, sale_title="Ignored Product"))
    await db_session.commit()

    ignore = await async_client.post(
        f"/api/jvlang/platform-monitor/products/{product.id}/sales-ignore",
        headers=auth_headers,
        json={"platform": "xhs"},
    )
    assert ignore.status_code == 200
    assert ignore.json()["ignored_count"] == 1

    hidden = await async_client.get("/api/jvlang/platform-monitor/products?platform=xhs", headers=auth_headers)
    assert hidden.status_code == 200
    assert hidden.json()["items"] == []

    overview_hidden = await async_client.get("/api/jvlang/platform-monitor/overview?platform=xhs", headers=auth_headers)
    assert overview_hidden.status_code == 200
    assert overview_hidden.json()["totals"]["listing_count"] == 0

    shown = await async_client.get(
        "/api/jvlang/platform-monitor/products?platform=xhs&include_ignored=true",
        headers=auth_headers,
    )
    assert shown.status_code == 200
    row = shown.json()["items"][0]
    assert row["product_id"] == product.id
    assert row["listing_count"] == 0
    assert row["ignored_listing_count"] == 1
    assert row["sales_status"] == "ignored"

    restored = await async_client.delete(
        f"/api/jvlang/platform-monitor/products/{product.id}/sales-ignore?platform=xhs",
        headers=auth_headers,
    )
    assert restored.status_code == 200
    assert restored.json()["restored_count"] == 1

    visible = await async_client.get("/api/jvlang/platform-monitor/products?platform=xhs", headers=auth_headers)
    assert visible.status_code == 200
    assert visible.json()["items"][0]["product_id"] == product.id

    overview_visible = await async_client.get("/api/jvlang/platform-monitor/overview?platform=xhs", headers=auth_headers)
    assert overview_visible.status_code == 200
    assert overview_visible.json()["totals"]["listing_count"] == 1


@pytest.mark.asyncio
async def test_platform_products_can_ignore_and_restore_qianniu_listing(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    account = ShopAccount(user_id=user.id, platform_code="qianniu", account_name="qianniu")
    product = Product(user_id=user.id, title="Qianniu Ignored Product", price="29.9", status="listed")
    db_session.add_all([account, product])
    await db_session.commit()
    await db_session.refresh(account)
    await db_session.refresh(product)
    db_session.add(ProductListing(product_id=product.id, shop_account_id=account.id, sale_title="Qianniu Ignored Product"))
    await db_session.commit()

    ignore = await async_client.post(
        f"/api/jvlang/platform-monitor/products/{product.id}/sales-ignore",
        headers=auth_headers,
        json={"platform": "qianniu"},
    )
    assert ignore.status_code == 200
    assert ignore.json()["platform"] == "qianniu"
    assert ignore.json()["ignored_count"] == 1

    hidden = await async_client.get("/api/jvlang/platform-monitor/products?platform=qianniu", headers=auth_headers)
    assert hidden.status_code == 200
    assert hidden.json()["items"] == []

    restored = await async_client.delete(
        f"/api/jvlang/platform-monitor/products/{product.id}/sales-ignore?platform=qianniu",
        headers=auth_headers,
    )
    assert restored.status_code == 200
    assert restored.json()["platform"] == "qianniu"
    assert restored.json()["restored_count"] == 1

    visible = await async_client.get("/api/jvlang/platform-monitor/products?platform=qianniu", headers=auth_headers)
    assert visible.status_code == 200
    assert visible.json()["items"][0]["product_id"] == product.id


@pytest.mark.asyncio
async def test_qianniu_reconcile_skips_content_monitor_checks(async_client, auth_headers, db_session):
    user = await _current_user(db_session)
    account = ShopAccount(user_id=user.id, platform_code="qianniu", account_name="qianniu")
    product = Product(user_id=user.id, title="Qianniu Sales Product", price="29.9", status="listed")
    db_session.add_all([account, product])
    await db_session.commit()
    await db_session.refresh(account)
    await db_session.refresh(product)
    db_session.add(ProductListing(product_id=product.id, shop_account_id=account.id, sale_title="Qianniu Sales Product"))
    await db_session.commit()

    debug = await async_client.get("/api/jvlang/platform-monitor/debug/qianniu", headers=auth_headers)
    assert debug.status_code == 200
    assert debug.json()["platform"] == "qianniu"
    assert debug.json()["sales"]["listings"] == 1

    response = await async_client.get("/api/jvlang/platform-monitor/debug/qianniu/reconcile", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["platform"] == "qianniu"
    assert data["sales"]["active_listings"] == 1
    check_keys = {item["key"] for item in data["checks"]}
    assert "sales_snapshot" in check_keys
    assert "published_contents" not in check_keys
    assert "content_snapshot" not in check_keys
