"""Tests for Fund API endpoints."""
import pytest
from unittest.mock import AsyncMock, MagicMock
from httpx import AsyncClient, ASGITransport
from backend.main import app


@pytest.fixture
def mock_db():
    """Fixture that returns a mock AsyncSession."""
    return AsyncMock()


@pytest.fixture(autouse=True)
def override_get_db(mock_db):
    """Override the get_db dependency in the app with a mock."""
    from backend.database import get_db

    async def _override():
        yield mock_db

    app.dependency_overrides[get_db] = _override
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_funds_empty(mock_db):
    """GET /api/funds returns empty list."""
    # Mock the execute -> scalars() -> all() chain
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_db.execute.return_value = mock_result

    # For count query: execute -> scalar()
    mock_count_result = MagicMock()
    mock_count_result.scalar.return_value = 0

    async def execute_side_effect(query, **kw):
        from sqlalchemy import func, select
        from backend.models.fund import Fund

        q_str = str(query)
        # Return count result for count queries, regular result otherwise
        if "count" in q_str.lower():
            return mock_count_result
        return mock_result

    mock_db.execute.side_effect = execute_side_effect

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/funds")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert "items" in data["data"]
        assert isinstance(data["data"]["items"], list)
        assert data["data"]["total"] == 0
        assert data["data"]["page"] == 1
        assert data["data"]["page_size"] == 20


@pytest.mark.asyncio
async def test_get_fund_not_found(mock_db):
    """GET /api/funds/{code} returns 404 for unknown fund."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/funds/999999")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_funds_with_search_and_type(mock_db):
    """GET /api/funds with search and fund_type filters."""
    from backend.models.fund import Fund

    # Mock the count query
    mock_count_result = MagicMock()
    mock_count_result.scalar.return_value = 1

    # Mock a fund object returned from query
    mock_fund = MagicMock(spec=Fund)
    mock_fund.id = "00000000-0000-0000-0000-000000000001"
    mock_fund.code = "000001"
    mock_fund.name = "测试基金"
    mock_fund.fund_type = "公募"
    mock_fund.company = "测试公司"
    mock_fund.nav_current = 1.2345
    mock_fund.nav_estimate = 1.2400

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [mock_fund]
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/api/funds",
            params={"search": "测试", "fund_type": "公募", "page": 2, "page_size": 5},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["page"] == 2
        assert data["data"]["page_size"] == 5
        assert data["data"]["total"] == 1
        assert len(data["data"]["items"]) == 1
        assert data["data"]["items"][0]["code"] == "000001"


@pytest.mark.asyncio
async def test_get_fund_detail(mock_db):
    """GET /api/funds/{code} returns fund detail with nav_history."""
    from backend.models.fund import Fund

    mock_fund = MagicMock(spec=Fund)
    mock_fund.id = "00000000-0000-0000-0000-000000000001"
    mock_fund.code = "000001"
    mock_fund.name = "测试基金"
    mock_fund.fund_type = "公募"
    mock_fund.company = "测试公司"
    mock_fund.nav_current = 1.2345
    mock_fund.nav_estimate = 1.2400
    mock_fund.nav_history = [
        {"date": "2026-06-18", "nav": 1.2300, "growth_rate": 0.85}
    ]

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_fund
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/funds/000001")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["code"] == "000001"
        assert len(data["data"]["nav_history"]) == 1
        assert data["data"]["nav_history"][0]["date"] == "2026-06-18"
