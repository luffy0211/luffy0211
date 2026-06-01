from datetime import datetime

import pytest
from sqlalchemy import select

from jvlang.models import ContentSnapshot, ImageTextContent, Product, User, XhsNoteMetric
from jvlang.services.xhs_note_monitor_service import list_xhs_note_metrics, sync_xhs_note_metrics_to_content_snapshots


async def _current_user(db_session):
    result = await db_session.execute(select(User).where(User.username == "testuser"))
    return result.scalar_one()


@pytest.mark.asyncio
async def test_xhs_note_metrics_sync_to_content_snapshot(db_session, auth_headers):
    user = await _current_user(db_session)
    product = Product(user_id=user.id, title="Metric Product", status="listed")
    db_session.add(product)
    await db_session.flush()
    content = ImageTextContent(
        product_id=product.id,
        platform="xhs",
        title="Title Match Note",
        status="published",
        published_at=datetime.now(),
    )
    metric = XhsNoteMetric(
        note_key="metric-key",
        title=" Title Match Note ",
        published_at="2026-06-01 12:00",
        ark_views=4,
        creator_views=12,
        likes=2,
        comments=3,
        collects=4,
        shares=5,
        status="published",
    )
    db_session.add_all([content, metric])
    await db_session.commit()

    result = await sync_xhs_note_metrics_to_content_snapshots(db_session, user_id=user.id)

    assert result["snapshots_count"] == 1
    rows = (await db_session.execute(select(ContentSnapshot))).scalars().all()
    assert len(rows) == 1
    assert rows[0].content_id == content.id
    assert rows[0].views == 12
    assert rows[0].likes == 2
    assert rows[0].collects == 4


@pytest.mark.asyncio
async def test_list_xhs_note_metrics_enriches_matched_content(db_session, auth_headers):
    user = await _current_user(db_session)
    product = Product(user_id=user.id, title="Metric Product", sale_title="Sale Title", status="listed")
    db_session.add(product)
    await db_session.flush()
    content = ImageTextContent(product_id=product.id, platform="xhs", title="Metric Note", status="published", published_at=datetime.now())
    failed_content = ImageTextContent(product_id=product.id, platform="xhs", title="Failed Metric Note", status="failed")
    metric = XhsNoteMetric(
        note_key="metric-list-key",
        title="Metric Note",
        published_at="2026-06-01 12:00",
        creator_views=7,
        likes=1,
    )
    failed_metric = XhsNoteMetric(
        note_key="failed-metric-key",
        title="Failed Metric Note",
        published_at="2026-06-01 13:00",
        creator_views=9,
    )
    unmatched_metric = XhsNoteMetric(
        note_key="unmatched-metric-key",
        title="Unmatched Note",
        published_at="2026-06-01 14:00",
        creator_views=11,
    )
    db_session.add_all([content, failed_content, metric, failed_metric, unmatched_metric])
    await db_session.commit()

    result = await list_xhs_note_metrics(db_session, user_id=user.id)

    assert result["total"] == 3
    matched = [item for item in result["items"] if item["matched"]]
    assert len(matched) == 1
    assert matched[0]["content_id"] == content.id
    assert matched[0]["product_title"] == "Sale Title"

    matched_only = await list_xhs_note_metrics(db_session, user_id=user.id, matched_only=True)
    assert matched_only["total"] == 1
    assert len(matched_only["items"]) == 1
    assert matched_only["items"][0]["title"] == "Metric Note"
