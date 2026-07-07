"""DB-dependent tests for delist_service, hot_product_service, sales_monitor."""
import pytest
from datetime import datetime, timedelta
from sqlalchemy import select, func
from jvlang.models import Product, ProductListing, ProductListingMonitorIgnore, SalesSnapshot, ShopAccount, User, ImageTextContent, ContentSnapshot


async def _add_listed_product(db_session, title="Test Product", created_days_ago=0, user_id=None):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    user = result.scalars().first()
    if user is None:
        from jvlang.routers.auth import _hash_password
        user = User(
            username="testuser",
            email="test@example.com",
            password_hash=_hash_password("testpass123"),
            email_verified=True,
            role="admin",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
    created_at = datetime.now() - timedelta(days=created_days_ago)
    product = Product(
        user_id=user_id or user.id,
        title=title,
        price="29.9",
        source="selection",
        status="listed",
        created_at=created_at,
    )
    db_session.add(product)
    await db_session.flush()

    account = ShopAccount(
        user_id=user_id or user.id,
        platform_code="doudian",
        account_name=f"test-shop-{product.id}",
    )
    db_session.add(account)
    await db_session.flush()

    db_session.add(ProductListing(
        product_id=product.id,
        shop_account_id=account.id,
        sale_title=title,
        sale_price=product.price,
        listed_at=created_at,
    ))
    await db_session.commit()
    await db_session.refresh(product)
    return product


async def _add_snapshot(db_session, product_id, platform, sales_7d, days_ago=0):
    snap_date = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    snap = SalesSnapshot(
        product_id=product_id,
        platform=platform,
        snapshot_date=snap_date,
        sales_7d=sales_7d,
    )
    db_session.add(snap)
    await db_session.commit()


class TestDelistService:
    @pytest.mark.asyncio
    async def test_delist_single_product(self, db_session):
        from jvlang.services.delist_service import delist_product
        p = await _add_listed_product(db_session, title="Delist Me")
        result = await delist_product(db_session, p.id, reason="7d_total=45")
        assert result["success"] is True
        assert result["status"] == "delisted"
        # verify in DB
        await db_session.refresh(p)
        assert p.status == "delisted"

    @pytest.mark.asyncio
    async def test_delist_nonexistent_product(self, db_session):
        from jvlang.services.delist_service import delist_product
        result = await delist_product(db_session, 99999, reason="test")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_batch_delist(self, db_session):
        from jvlang.services.delist_service import batch_delist
        p1 = await _add_listed_product(db_session, title="Batch A")
        p2 = await _add_listed_product(db_session, title="Batch B")
        stats_map = {
            p1.id: {"total_7d": 30, "platforms": {"doudian": 30}, "title": "Batch A"},
            p2.id: {"total_7d": 50, "platforms": {"xhs": 50}, "title": "Batch B"},
        }
        result = await batch_delist(db_session, [p1.id, p2.id], stats_map)
        assert result["success"] == 2

    @pytest.mark.asyncio
    async def test_archive_old_delisted(self, db_session):
        from jvlang.services.delist_service import archive_old_delisted
        p = await _add_listed_product(db_session, title="Archive Me", created_days_ago=35)
        p.status = "delisted"
        await db_session.commit()
        count = await archive_old_delisted(db_session, days=30)
        await db_session.refresh(p)
        assert p.status == "archived"
        assert count >= 1


class TestSalesMonitor:
    @pytest.mark.asyncio
    async def test_get_7day_total_empty(self, db_session):
        from jvlang.services.sales_monitor import get_7day_total
        p = await _add_listed_product(db_session, title="No Sales")
        stats = await get_7day_total(db_session, p.id)
        assert stats["product_id"] == p.id
        assert stats["total_7d"] == 0

    @pytest.mark.asyncio
    async def test_get_7day_total_with_data(self, db_session):
        from jvlang.services.sales_monitor import get_7day_total
        p = await _add_listed_product(db_session, title="Has Sales")
        await _add_snapshot(db_session, p.id, "doudian", 80, days_ago=0)
        await _add_snapshot(db_session, p.id, "xhs", 30, days_ago=1)
        stats = await get_7day_total(db_session, p.id)
        assert stats["total_7d"] == 110

    @pytest.mark.asyncio
    async def test_check_hot_products(self, db_session):
        from jvlang.services.sales_monitor import check_hot_products
        p_hot = await _add_listed_product(db_session, title="Hot Product")
        p_cold = await _add_listed_product(db_session, title="Cold Product")
        # hot: >= 100 sales
        await _add_snapshot(db_session, p_hot.id, "doudian", 120, days_ago=0)
        # cold: < 100
        await _add_snapshot(db_session, p_cold.id, "doudian", 20, days_ago=0)
        hot_list = await check_hot_products(db_session)
        hot_ids = [h["product_id"] for h in hot_list]
        assert p_hot.id in hot_ids
        assert p_cold.id not in hot_ids

    @pytest.mark.asyncio
    async def test_check_hot_products_user_scoped_and_keeps_hot_status(self, db_session):
        from jvlang.routers.auth import _hash_password
        from jvlang.services.hot_product_service import scan_and_trigger
        from jvlang.services.sales_monitor import check_hot_products

        own_hot = await _add_listed_product(db_session, title="Own Hot")
        result = await db_session.execute(select(User).where(User.username == "testuser"))
        user = result.scalar_one()
        other = User(
            username="other-hot-user",
            email="other-hot@example.com",
            password_hash=_hash_password("testpass123"),
            email_verified=True,
            role="user",
            is_active=True,
        )
        db_session.add(other)
        await db_session.commit()
        await db_session.refresh(other)

        other_hot = await _add_listed_product(db_session, title="Other Hot", user_id=other.id)
        await _add_snapshot(db_session, own_hot.id, "doudian", 150, days_ago=0)
        await _add_snapshot(db_session, other_hot.id, "doudian", 160, days_ago=0)

        hot_list = await check_hot_products(db_session, user_id=user.id)
        assert [h["product_id"] for h in hot_list] == [own_hot.id]

        own_hot.status = "hot"
        await db_session.commit()
        hot_list = await check_hot_products(db_session, user_id=user.id)
        assert own_hot.id in [h["product_id"] for h in hot_list]

        scan = await scan_and_trigger(db_session, dry_run=True, user_id=user.id)
        assert scan["triggered"] == 0

    @pytest.mark.asyncio
    async def test_check_delist_candidates(self, db_session):
        from jvlang.services.sales_monitor import check_delist_candidates
        p_old = await _add_listed_product(db_session, title="Old Product", created_days_ago=10)
        p_new = await _add_listed_product(db_session, title="New Product", created_days_ago=2)
        await _add_snapshot(db_session, p_old.id, "doudian", 30, days_ago=0)
        await _add_snapshot(db_session, p_new.id, "doudian", 10, days_ago=0)
        candidates = await check_delist_candidates(db_session)
        cand_ids = [c["product_id"] for c in candidates]
        # p_old is >7 days old and <100 sales → candidate
        assert p_old.id in cand_ids
        # p_new is <7 days old → not candidate
        assert p_new.id not in cand_ids

    @pytest.mark.asyncio
    async def test_get_monitored_products_groups_listing_platforms(self, db_session):
        from jvlang.services.sales_monitor import get_monitored_products

        product = await _add_listed_product(db_session, title="Multi Platform Product")
        result = await db_session.execute(select(User).where(User.username == "testuser"))
        user = result.scalar_one()
        qianniu = ShopAccount(user_id=user.id, platform_code="qianniu", account_name="qn-shop")
        db_session.add(qianniu)
        await db_session.flush()
        db_session.add(ProductListing(
            product_id=product.id,
            shop_account_id=qianniu.id,
            sale_title="Multi Platform Product QN",
            sale_price="39.9",
            platform_product_id="qn-1001",
            listed_at=datetime.now(),
        ))
        await db_session.commit()

        rows = await get_monitored_products(db_session, user_id=user.id)
        row = next(item for item in rows if item["product_id"] == product.id)

        assert row["listing_count"] == 2
        assert {item["platform"] for item in row["listing_platforms"]} == {"doudian", "qianniu"}
        assert {item["platform_label"] for item in row["listing_platforms"]} == {"抖店", "千牛"}

    @pytest.mark.asyncio
    async def test_take_snapshot_unknown_platform(self, db_session):
        from jvlang.services.sales_monitor import take_snapshot
        p = await _add_listed_product(db_session, title="Test")
        result = await take_snapshot(db_session, p.id, "nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_take_snapshot_for_xhs_uses_shop_alias(self, db_session, monkeypatch):
        from jvlang.routers.auth import _hash_password
        from jvlang.services import sales_monitor

        user = User(
            username="xhs-sales-user",
            email="xhs-sales@example.com",
            password_hash=_hash_password("testpass123"),
            email_verified=True,
            role="user",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        product = Product(
            user_id=user.id,
            title="XHS Matched Product",
            price="39.9",
            source="selection",
            status="listed",
        )
        account = ShopAccount(user_id=user.id, platform_code="xhs_note", account_name="xhsn")
        db_session.add_all([product, account])
        await db_session.flush()
        listing = ProductListing(
            product_id=product.id,
            shop_account_id=account.id,
            sale_title="XHS Matched Product",
            sale_price="39.9",
        )
        db_session.add(listing)
        await db_session.commit()

        calls = []

        async def fake_fetch(db, account, platform, browser_mode="foreground"):
            calls.append((account.platform_code, account.account_name, platform, browser_mode))
            return [{"title": "XHS Matched Product", "sales_30d": 12, "stock": 8}]

        monkeypatch.setattr(sales_monitor, "_fetch_products_via_agent", fake_fetch)

        snapshot = await sales_monitor.take_snapshot_for_platform(db_session, "xhs", user_id=user.id)

        assert calls == [("xhs_note", "xhsn", "xhs", "foreground")]
        assert snapshot["accounts_count"] == 1
        assert snapshot["listings_count"] == 1
        assert snapshot["products_count"] == 1
        assert snapshot["snapshots_count"] == 1
        assert snapshot["unmatched_listings_count"] == 0

        snap_result = await db_session.execute(
            select(SalesSnapshot).where(SalesSnapshot.product_id == product.id)
        )
        saved = snap_result.scalar_one()
        assert saved.platform == "xhs"
        assert saved.shop_account_id == account.id
        assert saved.product_listing_id == listing.id
        assert saved.sales_30d == 12
        assert saved.stock == 8

        db_session.add(
            ProductListingMonitorIgnore(
                user_id=user.id,
                product_id=product.id,
                product_listing_id=listing.id,
                shop_account_id=account.id,
                platform="xhs",
            )
        )
        await db_session.commit()

        ignored_snapshot = await sales_monitor.take_snapshot_for_platform(db_session, "xhs", user_id=user.id)
        assert ignored_snapshot["listings_count"] == 0
        assert ignored_snapshot["ignored_listings_count"] == 1
        assert ignored_snapshot["skipped_reason"] == "no_listings"


class TestHotProductService:
    @pytest.mark.asyncio
    async def test_trigger_nonexistent_product(self, db_session):
        from jvlang.services.hot_product_service import trigger_hot_product
        result = await trigger_hot_product(db_session, 99999, 150, {"doudian": 150})
        assert result["success"] is False
        assert "error" in result

    @pytest.mark.asyncio
    async def test_trigger_hot_product_updates_status(self, db_session):
        from jvlang.services.hot_product_service import trigger_hot_product
        p = await _add_listed_product(db_session, title="Going Hot")
        await _add_snapshot(db_session, p.id, "doudian", 150, days_ago=0)
        result = await trigger_hot_product(db_session, p.id, 150, {"doudian": 150})
        assert result["success"] is True
        assert result["status"] == "hot"
        await db_session.refresh(p)
        assert p.status == "hot"

    @pytest.mark.asyncio
    async def test_trigger_hot_product_dry_run_has_no_side_effects(self, db_session):
        from jvlang.services.hot_product_service import trigger_hot_product
        p = await _add_listed_product(db_session, title="Dry Run Hot")
        result = await trigger_hot_product(db_session, p.id, 150, {"doudian": 150}, dry_run=True)

        assert result["success"] is True
        assert result["dry_run"] is True
        assert result["would_status"] == "hot"
        assert result["content_plans"] > 0
        await db_session.refresh(p)
        assert p.status == "listed"


class TestContentMonitorService:
    @pytest.mark.asyncio
    async def test_save_snapshots_updates_same_day_record(self, db_session):
        from jvlang.services.content_monitor_service import _save_snapshots

        product = await _add_listed_product(db_session, title="Content Snapshot")
        content = ImageTextContent(
            product_id=product.id,
            platform="doudian",
            title="Snapshot content",
            status="published",
            platform_content_id="remote-1",
            published_at=datetime.now(),
        )
        db_session.add(content)
        await db_session.commit()
        await db_session.refresh(content)

        await _save_snapshots(db_session, [content], [{"platform_content_id": "remote-1", "views": "1,000", "likes": 10}], "doudian")
        await db_session.commit()
        await _save_snapshots(db_session, [content], [{"platform_content_id": "remote-1", "views": 2000, "likes": 30}], "doudian")
        await db_session.commit()

        count_result = await db_session.execute(select(func.count(ContentSnapshot.id)))
        assert count_result.scalar() == 1
        snap_result = await db_session.execute(select(ContentSnapshot).where(ContentSnapshot.content_id == content.id))
        snap = snap_result.scalar_one()
        assert snap.views == 2000
        assert snap.likes == 30

    @pytest.mark.asyncio
    async def test_save_snapshots_matches_by_title_without_remote_id(self, db_session):
        from jvlang.services.content_monitor_service import _save_snapshots

        product = await _add_listed_product(db_session, title="Title Match Product")
        content = ImageTextContent(
            product_id=product.id,
            platform="xhs",
            title="幼儿园日常穿这套很省心",
            status="published",
            platform_content_id="",
            published_at=datetime.now(),
        )
        db_session.add(content)
        await db_session.commit()
        await db_session.refresh(content)

        await _save_snapshots(
            db_session,
            [content],
            [{"title": "  幼儿园日常穿这套很省心  ", "views": "1,200", "likes": 20, "collects": 8}],
            "xhs",
        )
        await db_session.commit()

        snap_result = await db_session.execute(select(ContentSnapshot).where(ContentSnapshot.content_id == content.id))
        snap = snap_result.scalar_one()
        assert snap.views == 1200
        assert snap.likes == 20
        assert snap.collects == 8

    @pytest.mark.asyncio
    async def test_snapshot_treats_unimplemented_agent_rpc_as_unsupported(self, db_session, monkeypatch):
        from jvlang.agent_registry import AgentCallError
        import jvlang.agent_registry as registry_module
        from jvlang.services.content_monitor_service import take_all_content_snapshots

        product = await _add_listed_product(db_session, title="Unsupported Monitor")
        content = ImageTextContent(
            product_id=product.id,
            platform="doudian",
            title="Unsupported content",
            status="published",
            platform_content_id="remote-unsupported",
            published_at=datetime.now(),
        )
        db_session.add(content)
        await db_session.commit()

        class FakeConn:
            agent_id = "fake-agent"

        class FakeRegistry:
            def get_any_for_user(self, user_id):
                return FakeConn()

            async def call(self, agent_id, method, params, timeout=120.0):
                raise AgentCallError("unknown method: content_monitor")

        monkeypatch.setattr(registry_module, "agent_registry", FakeRegistry())
        result = await take_all_content_snapshots(db_session, user_id=1)

        assert result["total_snapshots"] == 0
        assert result["errors"] == []
        assert result["unsupported"][0]["platform"] == "doudian"

    @pytest.mark.asyncio
    async def test_platform_content_snapshot_passes_shop_account_to_agent(self, db_session, monkeypatch):
        from jvlang.agent_registry import agent_registry
        from jvlang.services.content_monitor_service import take_content_snapshot_for_platform

        product = await _add_listed_product(db_session, title="Doudian Heat Product")
        listing_result = await db_session.execute(select(ProductListing).where(ProductListing.product_id == product.id))
        account = await db_session.get(ShopAccount, listing_result.scalar_one().shop_account_id)
        content = ImageTextContent(
            product_id=product.id,
            shop_account_id=account.id,
            platform="doudian",
            title="Doudian heat title",
            status="published",
            published_at=datetime.now(),
        )
        db_session.add(content)
        await db_session.commit()

        class Conn:
            agent_id = "agent-a"

        captured = {}
        monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())

        async def fake_call(agent_id, method, params, timeout=300.0):
            captured.update(params)
            return {"ok": True, "contents": [{"title": "Doudian heat title", "views": 12, "likes": 2}]}

        monkeypatch.setattr(agent_registry, "call", fake_call)

        result = await take_content_snapshot_for_platform(db_session, "doudian", user_id=product.user_id)

        assert result["ok"] is True
        assert result["snapshots_count"] == 1
        assert captured["shop_account_id"] == account.id
        assert captured["account_name"] == account.account_name
        assert captured["capability"] == "content_monitor"


class TestDispatchFallback:
    @pytest.mark.asyncio
    async def test_trigger_fallback_returns_success(self, db_session):
        from jvlang.services.dispatch_fallback import trigger_dispatch_fallback
        result = await trigger_dispatch_fallback(db_session, "ORD-001", "Test Product")
        assert result["success"] is True
        assert result["method"] == "3e3e"

    @pytest.mark.asyncio
    async def test_run_daily_fallback_check_empty(self, db_session):
        from jvlang.services.dispatch_fallback import run_daily_fallback_check
        result = await run_daily_fallback_check(db_session)
        assert "products_checked" in result
        assert "fallback_count" in result


class TestTaskLoginStateGuard:
    @pytest.mark.asyncio
    async def test_missing_login_state_rejects_legacy_account(self, db_session):
        from jvlang.services.task_executor import _require_current_agent_login_state

        with pytest.raises(RuntimeError):
            await _require_current_agent_login_state(
                db_session,
                user_id=1,
                shop_account_id=999,
                platform_code="doudian",
                capability="after_sale",
                agent_id="agent-a",
            )

    @pytest.mark.asyncio
    async def test_login_state_rejects_other_agent(self, db_session):
        from jvlang.models import LoginState
        from jvlang.services.task_executor import _require_current_agent_login_state

        db_session.add(LoginState(
            user_id=1,
            shop_account_id=999,
            platform_code="doudian",
            capability="after_sale",
            scope="shop",
            agent_id="agent-a",
            state_key="doudian:shop",
            login_status="active",
        ))
        await db_session.commit()

        with pytest.raises(RuntimeError):
            await _require_current_agent_login_state(
                db_session,
                user_id=1,
                shop_account_id=999,
                platform_code="doudian",
                capability="after_sale",
                agent_id="agent-b",
            )

    @pytest.mark.asyncio
    async def test_login_state_accepts_matching_agent(self, db_session):
        from jvlang.models import LoginState, ShopAccount
        from jvlang.services.login_state_service import require_current_agent_login_state

        account = ShopAccount(user_id=1, platform_code="xhs", account_name="xhs-content")
        db_session.add(account)
        await db_session.flush()
        db_session.add(LoginState(
            user_id=1,
            shop_account_id=account.id,
            platform_code="xhs",
            capability="content",
            scope="shop",
            agent_id="agent-a",
            state_key="xhs_note:shop",
            login_status="active",
        ))
        await db_session.commit()

        state = await require_current_agent_login_state(
            db_session,
            user_id=1,
            shop_account_id=account.id,
            platform_code="xhs_note",
            capability="content",
            agent_id="agent-a",
        )

        assert state is not None
        assert state.capability == "content"

    @pytest.mark.asyncio
    async def test_login_state_rejects_inactive_state(self, db_session):
        from jvlang.models import LoginState, ShopAccount
        from jvlang.services.login_state_service import require_current_agent_login_state

        account = ShopAccount(user_id=1, platform_code="shipinhao", account_name="shipinhao-shop")
        db_session.add(account)
        await db_session.flush()
        db_session.add(LoginState(
            user_id=1,
            shop_account_id=account.id,
            platform_code="shipinhao",
            capability="listing",
            scope="shop",
            agent_id="agent-a",
            state_key="shipinhao:shop",
            login_status="logged_out",
        ))
        await db_session.commit()

        with pytest.raises(RuntimeError):
            await require_current_agent_login_state(
                db_session,
                user_id=1,
                shop_account_id=account.id,
                platform_code="shipinhao",
                capability="listing",
                agent_id="agent-a",
            )

    @pytest.mark.asyncio
    async def test_login_state_rejects_empty_agent_id(self, db_session):
        from jvlang.models import LoginState, ShopAccount
        from jvlang.services.login_state_service import require_current_agent_login_state

        account = ShopAccount(user_id=1, platform_code="doudian", account_name="empty-agent-shop")
        db_session.add(account)
        await db_session.flush()
        db_session.add(LoginState(
            user_id=1,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="after_sale",
            scope="shop",
            agent_id="",
            state_key="doudian:empty-agent-shop:after_sale",
            login_status="active",
        ))
        await db_session.commit()

        with pytest.raises(RuntimeError):
            await require_current_agent_login_state(
                db_session,
                user_id=1,
                shop_account_id=account.id,
                platform_code="doudian",
                capability="after_sale",
                agent_id="agent-a",
            )

    @pytest.mark.asyncio
    async def test_login_state_rejects_missing_current_agent_id(self, db_session):
        from jvlang.models import LoginState, ShopAccount
        from jvlang.services.login_state_service import require_current_agent_login_state

        account = ShopAccount(user_id=1, platform_code="doudian", account_name="missing-current-agent")
        db_session.add(account)
        await db_session.flush()
        db_session.add(LoginState(
            user_id=1,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="after_sale",
            scope="shop",
            agent_id="",
            state_key="doudian:missing-current-agent:after_sale",
            login_status="active",
        ))
        await db_session.commit()

        with pytest.raises(RuntimeError):
            await require_current_agent_login_state(
                db_session,
                user_id=1,
                shop_account_id=account.id,
                platform_code="doudian",
                capability="after_sale",
                agent_id="",
            )

    @pytest.mark.asyncio
    async def test_login_state_rejects_disabled_account(self, db_session):
        from jvlang.models import LoginState, ShopAccount
        from jvlang.services.login_state_service import require_current_agent_login_state

        account = ShopAccount(
            user_id=1,
            platform_code="doudian",
            account_name="disabled-shop",
            status="disabled",
        )
        db_session.add(account)
        await db_session.flush()
        db_session.add(LoginState(
            user_id=1,
            shop_account_id=account.id,
            platform_code="doudian",
            capability="after_sale",
            scope="shop",
            agent_id="agent-a",
            state_key="doudian:disabled-shop:after_sale",
            login_status="active",
        ))
        await db_session.commit()

        with pytest.raises(RuntimeError):
            await require_current_agent_login_state(
                db_session,
                user_id=1,
                shop_account_id=account.id,
                platform_code="doudian",
                capability="after_sale",
                agent_id="agent-a",
            )

    @pytest.mark.asyncio
    async def test_sales_monitor_rejects_other_agent_state(self, db_session, monkeypatch):
        from jvlang.agent_registry import agent_registry
        from jvlang.models import LoginState, ShopAccount, User
        from jvlang.services.sales_monitor import _fetch_products_via_agent

        user = User(username="salesuser", email="sales@example.com", password_hash="x")
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        account = ShopAccount(user_id=user.id, platform_code="xhs", account_name="xhs-shop")
        db_session.add(account)
        await db_session.commit()
        await db_session.refresh(account)
        db_session.add(LoginState(
            user_id=user.id,
            shop_account_id=account.id,
            platform_code="xhs",
            capability="listing",
            scope="shop",
            agent_id="agent-a",
            state_key="xhs:xhs-shop",
            login_status="active",
        ))
        await db_session.commit()

        class Conn:
            agent_id = "agent-b"

        called = {"rpc": False}
        monkeypatch.setattr(agent_registry, "get_any_for_user", lambda user_id: Conn())

        async def fake_call(*args, **kwargs):
            called["rpc"] = True
            return {"ok": True, "products": []}

        monkeypatch.setattr(agent_registry, "call", fake_call)

        products = await _fetch_products_via_agent(db_session, account, "xhs")

        assert products == []
        assert called["rpc"] is False
