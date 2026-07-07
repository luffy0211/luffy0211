from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jvlang.models import ContentSnapshot, ImageTextContent, Product, User


async def _current_user(db_session):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    return result.scalar_one()


async def _add_product(db_session, user_id: int, title: str = "Content Product") -> Product:
    product = Product(
        user_id=user_id,
        title=title,
        price="39.9",
        source="selection",
        status="listed",
    )
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)
    return product


def _patch_async_session(monkeypatch, db_session):
    import jvlang.database as database

    session_factory = async_sessionmaker(
        db_session.bind,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    monkeypatch.setattr(database, "async_session", session_factory)


@pytest.mark.asyncio
async def test_note_record_dry_run_is_not_published(db_session, auth_headers, monkeypatch):
    from jvlang.services.note_pipeline import _save_content_record, _status_for_publish_result

    _patch_async_session(monkeypatch, db_session)
    user = await _current_user(db_session)
    product = await _add_product(db_session, user.id)

    await _save_content_record(
        user_id=user.id,
        product=product,
        title="Dry run note",
        body="Body",
        tags=["tag"],
        images=["image.jpg"],
        url="https://www.xiaohongshu.com/explore/abcdef1234567890",
        published_at=datetime.now(),
        status=_status_for_publish_result(dry_run=True, review_seconds=0),
    )

    result = await db_session.execute(select(ImageTextContent))
    content = result.scalar_one()
    assert content.status == "dry_run"
    assert content.published_at is None
    assert content.platform_content_id == ""


@pytest.mark.asyncio
async def test_note_record_failure_stores_error(db_session, auth_headers, monkeypatch):
    from jvlang.services.note_pipeline import _save_content_record

    _patch_async_session(monkeypatch, db_session)
    user = await _current_user(db_session)
    product = await _add_product(db_session, user.id)

    await _save_content_record(
        user_id=user.id,
        product=product,
        title="Failed note",
        body="Body",
        tags=[],
        images=["image.jpg"],
        status="failed",
        error_msg="agent not connected",
    )

    result = await db_session.execute(select(ImageTextContent))
    content = result.scalar_one()
    assert content.status == "failed"
    assert content.error_msg == "agent not connected"
    assert content.published_at is None


@pytest.mark.asyncio
async def test_scheduler_publish_result_updates_content(db_session, auth_headers, monkeypatch):
    from jvlang.services.content_scheduler import _record_content_publish_result

    _patch_async_session(monkeypatch, db_session)
    user = await _current_user(db_session)
    product = await _add_product(db_session, user.id)
    content = ImageTextContent(
        product_id=product.id,
        platform="doudian",
        title="Scheduled content",
        status="scheduled",
    )
    db_session.add(content)
    await db_session.commit()
    await db_session.refresh(content)

    await _record_content_publish_result(
        content.id,
        {"success": True, "platform_content_id": "remote-123"},
    )
    await db_session.refresh(content)
    assert content.status == "published"
    assert content.platform_content_id == "remote-123"
    assert content.published_at is not None

    await _record_content_publish_result(content.id, {"success": False, "error": "publish failed"})
    await db_session.refresh(content)
    assert content.status == "failed"
    assert content.error_msg == "publish failed"


@pytest.mark.asyncio
async def test_content_monitor_contents_are_user_scoped(async_client, auth_headers, db_session):
    from jvlang.routers.auth import _hash_password

    user = await _current_user(db_session)
    other = User(
        username="otheruser",
        email="other@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="operator",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()
    await db_session.refresh(other)

    own_product = await _add_product(db_session, user.id, title="Own Product")
    other_product = await _add_product(db_session, other.id, title="Other Product")

    own_content = ImageTextContent(
        product_id=own_product.id,
        platform="doudian",
        title="Own content",
        status="failed",
        platform_content_id="own-remote",
        error_msg="own error",
    )
    other_content = ImageTextContent(
        product_id=other_product.id,
        platform="doudian",
        title="Other content",
        status="failed",
        platform_content_id="other-remote",
        error_msg="other error",
    )
    db_session.add_all([own_content, other_content])
    await db_session.commit()

    response = await async_client.get("/api/jvlang/content-monitor/contents", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["title"] == "Own content"
    assert data["items"][0]["platform_content_id"] == "own-remote"
    assert data["items"][0]["error_msg"] == "own error"


@pytest.mark.asyncio
async def test_content_monitor_stats_are_user_scoped(db_session, auth_headers):
    from jvlang.services.content_monitor_service import get_content_stats
    from jvlang.routers.auth import _hash_password

    user = await _current_user(db_session)
    other = User(
        username="statsother",
        email="statsother@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="operator",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()
    await db_session.refresh(other)

    own_product = await _add_product(db_session, user.id, title="Own Stats")
    other_product = await _add_product(db_session, other.id, title="Other Stats")

    own_content = ImageTextContent(
        product_id=own_product.id,
        platform="doudian",
        title="Own published",
        status="published",
        published_at=datetime.now(),
    )
    other_content = ImageTextContent(
        product_id=other_product.id,
        platform="doudian",
        title="Other published",
        status="published",
        published_at=datetime.now(),
    )
    db_session.add_all([own_content, other_content])
    await db_session.flush()
    db_session.add_all([
        ContentSnapshot(
            content_id=own_content.id,
            product_id=own_product.id,
            platform="doudian",
            snapshot_date=datetime.now().strftime("%Y-%m-%d"),
            views=100,
            likes=10,
        ),
        ContentSnapshot(
            content_id=other_content.id,
            product_id=other_product.id,
            platform="doudian",
            snapshot_date=datetime.now().strftime("%Y-%m-%d"),
            views=900,
            likes=90,
        ),
    ])
    await db_session.commit()

    stats = await get_content_stats(db_session, user_id=user.id)
    assert stats["total_published"] == 1
    assert stats["total_views"] == 100
