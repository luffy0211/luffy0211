import pytest
from datetime import datetime, timedelta

FUTURE = (datetime.utcnow() + timedelta(days=30)).isoformat()


async def _add_task_via_api(async_client, auth_headers, task_type="crawl", **kwargs):
    if task_type == "crawl":
        defaults = {
            "urls": ["https://example.com/item1"],
            "source": "tmall",
            "schedule_type": "once",
            "scheduled_at": FUTURE,
        }
        defaults.update(kwargs)
        return await async_client.post(
            "/api/jvlang/tasks/crawl", headers=auth_headers, json=defaults
        )
    elif task_type == "upload":
        defaults = {
            "product_ids": [],
            "platforms": ["tmall"],
            "schedule_type": "once",
            "scheduled_at": FUTURE,
        }
        defaults.update(kwargs)
        return await async_client.post(
            "/api/jvlang/tasks/upload", headers=auth_headers, json=defaults
        )
    elif task_type == "tracking-export":
        defaults = {
            "schedule_type": "once",
            "scheduled_at": FUTURE,
            "account_id": 1,
        }
        defaults.update(kwargs)
        return await async_client.post(
            "/api/jvlang/tasks/tracking-export", headers=auth_headers, json=defaults
        )


# -- List tests --


@pytest.mark.asyncio
async def test_list_tasks_empty(async_client, auth_headers):
    response = await async_client.get("/api/jvlang/tasks", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


@pytest.mark.asyncio
async def test_list_tasks_filter_type(async_client, auth_headers):
    await _add_task_via_api(async_client, auth_headers, "crawl")
    await _add_task_via_api(async_client, auth_headers, "upload")

    response = await async_client.get(
        "/api/jvlang/tasks?type=crawl", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["type"] == "crawl"


@pytest.mark.asyncio
async def test_list_tasks_filter_status(async_client, auth_headers):
    await _add_task_via_api(async_client, auth_headers, "crawl")
    await _add_task_via_api(async_client, auth_headers, "upload")

    response = await async_client.get(
        "/api/jvlang/tasks?status=pending", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2
    for item in data["items"]:
        assert item["status"] == "pending"


@pytest.mark.asyncio
async def test_list_tasks_pagination(async_client, auth_headers):
    for i in range(25):
        await _add_task_via_api(async_client, auth_headers, "tracking-export")

    response = await async_client.get("/api/jvlang/tasks", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 25
    assert len(data["items"]) == 20

    response = await async_client.get(
        "/api/jvlang/tasks?page=2", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 5


# -- Create task tests --


@pytest.mark.asyncio
async def test_create_crawl_task(async_client, auth_headers):
    response = await _add_task_via_api(async_client, auth_headers, "crawl")
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "crawl"
    assert data["status"] == "pending"
    assert len(data["items"]) == 1
    assert data["items"][0]["url"] == "https://example.com/item1"


@pytest.mark.asyncio
async def test_create_upload_task(async_client, auth_headers):
    response = await _add_task_via_api(async_client, auth_headers, "upload")
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "upload"
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_create_tracking_export_task(async_client, auth_headers):
    response = await _add_task_via_api(async_client, auth_headers, "tracking-export")
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "tracking-export"
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_create_crawl_task_invalid_schedule(async_client, auth_headers):
    response = await _add_task_via_api(
        async_client, auth_headers, "crawl", schedule_type="invalid_type"
    )
    assert response.status_code == 400


# -- Get task detail --


@pytest.mark.asyncio
async def test_get_task(async_client, auth_headers):
    r = await _add_task_via_api(async_client, auth_headers, "crawl")
    task_id = r.json()["id"]

    response = await async_client.get(
        f"/api/jvlang/tasks/{task_id}", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == task_id
    assert data["type"] == "crawl"


@pytest.mark.asyncio
async def test_get_task_not_found(async_client, auth_headers):
    response = await async_client.get(
        "/api/jvlang/tasks/99999", headers=auth_headers
    )
    assert response.status_code == 404


# -- Unauth tests --


@pytest.mark.asyncio
async def test_tasks_unauthorized(async_client):
    response = await async_client.get("/api/jvlang/tasks")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_task_unauthorized(async_client):
    response = await async_client.post("/api/jvlang/tasks/crawl", json={
        "urls": ["https://example.com/item1"],
    })
    assert response.status_code == 401


# ── Edge case tests ──

@pytest.mark.asyncio
async def test_create_crawl_task_url_too_long(async_client, auth_headers):
    long_url = "https://example.com/" + "a" * 2000
    response = await _add_task_via_api(
        async_client, auth_headers, "crawl", urls=[long_url]
    )
    assert response.status_code == 400
