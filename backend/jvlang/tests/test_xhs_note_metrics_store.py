import pytest
from sqlalchemy import select

from jvlang.models import XhsNoteMetric
from jvlang.services.xhs_note_metrics_store import (
    make_note_key,
    normalize_ark_note,
    normalize_creator_note,
    save_xhs_note_metrics,
)


def test_xhs_note_key_normalizes_title_and_publish_prefix():
    assert make_note_key(" 上新 ｜ 测试 ", "发布时间：2026-04-11 02:14") == make_note_key(
        "上新｜测试", "2026-04-11 02:14"
    )


def test_xhs_note_key_keeps_shop_scope_when_present():
    assert make_note_key("Metric Note", "2026-06-01", user_id=1, shop_account_id=2) == make_note_key(
        " MetricNote ",
        "2026/06/01",
        user_id=1,
        shop_account_id=2,
    )
    assert make_note_key("Metric Note", "2026-06-01", user_id=1, shop_account_id=2) != make_note_key(
        "Metric Note",
        "2026-06-01",
        user_id=1,
        shop_account_id=3,
    )


def test_xhs_note_normalizers_map_two_sources():
    ark = normalize_ark_note(
        {
            "title": "标题",
            "published_at_text": "发布时间：2026-04-11 02:14",
            "views_text": "1.2万",
            "status": "已发布",
            "pay_gmv": "3",
            "pay_order_count": "4",
        }
    )
    creator = normalize_creator_note(
        {
            "title": "标题",
            "published_at": "2026-04-11 02:14",
            "views": "100",
            "likes": "2",
            "comments": "3",
            "collects": "4",
            "shares": "5",
        }
    )
    assert ark["ark_views"] == 12000
    assert ark["published_at"] == "2026-04-11 02:14"
    assert creator["creator_views"] == 100
    assert creator["likes"] == 2


@pytest.mark.asyncio
async def test_xhs_note_metrics_merge_sources_into_one_row(db_session, monkeypatch):
    from jvlang import database
    from jvlang.services import xhs_note_metrics_store

    class SessionContext:
        async def __aenter__(self):
            return db_session

        async def __aexit__(self, exc_type, exc, tb):
            return None

    async def noop_ensure_table():
        return None

    monkeypatch.setattr(database, "async_session", lambda: SessionContext())
    monkeypatch.setattr(xhs_note_metrics_store, "ensure_xhs_note_metrics_table", noop_ensure_table)

    await save_xhs_note_metrics(
        "ark",
        [
            {
                "title": "标题",
                "published_at_text": "发布时间：2026-04-11 02:14",
                "views": 4,
                "status": "已发布",
            }
        ],
    )
    await save_xhs_note_metrics(
        "creator",
        [
            {
                "title": " 标题 ",
                "published_at": "2026-04-11 02:14",
                "views": 10,
                "likes": 2,
            }
        ],
    )

    result = await db_session.execute(select(XhsNoteMetric))
    rows = result.scalars().all()
    assert len(rows) == 1
    assert rows[0].ark_views == 4
    assert rows[0].creator_views == 10
    assert rows[0].likes == 2
    assert rows[0].status == "已发布"
    assert rows[0].match_status == "unmatched"
    assert rows[0].title_match_key


@pytest.mark.asyncio
async def test_xhs_note_metrics_upgrades_legacy_key_to_shop_scope(db_session, monkeypatch):
    from jvlang import database
    from jvlang.services import xhs_note_metrics_store

    class SessionContext:
        async def __aenter__(self):
            return db_session

        async def __aexit__(self, exc_type, exc, tb):
            return None

    async def noop_ensure_table():
        return None

    monkeypatch.setattr(database, "async_session", lambda: SessionContext())
    monkeypatch.setattr(xhs_note_metrics_store, "ensure_xhs_note_metrics_table", noop_ensure_table)

    legacy_key = make_note_key("Metric Note", "2026-06-01 18:06")
    scoped_key = make_note_key("Metric Note", "2026-06-01 18:06", user_id=1, shop_account_id=2, account_name="xhsn")
    db_session.add(
        XhsNoteMetric(
            note_key=legacy_key,
            title="Metric Note",
            published_at="2026-06-01 18:06",
            ark_views=4,
            status="已发布",
        )
    )
    await db_session.commit()

    result = await save_xhs_note_metrics(
        "creator",
        [{"title": "Metric Note", "published_at": "2026-06-01 18:06", "views": 9, "likes": 2}],
        user_id=1,
        shop_account_id=2,
        account_name="xhsn",
    )

    rows = (await db_session.execute(select(XhsNoteMetric))).scalars().all()
    assert result["inserted"] == 0
    assert result["updated"] == 1
    assert len(rows) == 1
    assert rows[0].note_key == scoped_key
    assert rows[0].user_id == 1
    assert rows[0].shop_account_id == 2
    assert rows[0].account_name == "xhsn"
    assert rows[0].ark_views == 4
    assert rows[0].creator_views == 9
    assert rows[0].likes == 2
