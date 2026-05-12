import pytest


@pytest.mark.asyncio
async def test_risk_audit_returns_200(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/monitor/risk-audit", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "login_states" in data
    assert "operation_frequency" in data
    assert "captcha_alerts" in data


@pytest.mark.asyncio
async def test_hot_products_returns_200(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/monitor/hot-products", headers=auth_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.asyncio
async def test_delist_candidates_returns_200(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/monitor/delist-candidates", headers=auth_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.asyncio
async def test_risk_audit_unauthorized(async_client):
    response = await async_client.get("/api/jvlang/monitor/risk-audit")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_hot_products_unauthorized(async_client):
    response = await async_client.get("/api/jvlang/monitor/hot-products")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_delist_candidates_unauthorized(async_client):
    response = await async_client.get("/api/jvlang/monitor/delist-candidates")
    assert response.status_code == 401
