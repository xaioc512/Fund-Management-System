import pytest
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient, ASGITransport
from backend.main import app


@pytest.mark.asyncio
async def test_sync_status_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/sync/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "last_nav_sync" in data["data"]


@pytest.mark.asyncio
async def test_trigger_nav_sync():
    with patch("backend.api.sync.sync_nav_job", AsyncMock(return_value=None)):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/sync/nav")
            assert resp.status_code == 200
