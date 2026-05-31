import pytest

from jvlang.models import Platform


@pytest.mark.asyncio
async def test_platforms_codes_limits_agent_status_request(
    async_client,
    auth_headers,
    db_session,
    monkeypatch,
):
    db_session.add_all([
        Platform(name="Taobao", code="taobao"),
        Platform(name="XHS Note", code="xhs_note"),
    ])
    await db_session.commit()

    class FakeConn:
        def __init__(self):
            self.params = None

        async def call(self, method, params, timeout):
            self.params = params
            return {"taobao": True, "xhs_note": True}

    fake_conn = FakeConn()

    class FakeRegistry:
        def get_any_for_user(self, user_id):
            return fake_conn

    from jvlang.routers import platforms as platforms_router

    monkeypatch.setattr(platforms_router, "agent_registry", FakeRegistry())

    response = await async_client.get(
        "/api/jvlang/platforms?verify=true&codes=xhs_note",
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert [p["code"] for p in data] == ["xhs_note"]
    assert data[0]["login_active"] is True
    assert fake_conn.params["platforms"] == ["xhs_note"]
