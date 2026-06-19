"""Tests for Holding API endpoints."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from decimal import Decimal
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
async def test_list_holdings_empty(mock_db):
    """GET /api/holdings returns empty list."""
    # Mock execute for holdings query
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/holdings")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert isinstance(data["data"], list)
        assert len(data["data"]) == 0


@pytest.mark.asyncio
async def test_create_holding(mock_db):
    """POST /api/holdings creates a new holding."""
    from backend.models.holding import Holding

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/holdings",
            json={
                "fund_code": "000001",
                "buy_amount": 10000.00,
                "buy_cost": 1.2000,
                "buy_date": "2026-06-01",
                "current_shares": 8333.3333,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["code"] == 0
        assert data["message"] == "created"
        assert "id" in data["data"]

        # Verify Holding was added to the session
        mock_db.add.assert_called_once()
        added: Holding = mock_db.add.call_args[0][0]
        assert added.fund_code == "000001"
        assert added.buy_amount == Decimal("10000.00")
        assert added.current_shares == Decimal("8333.3333")
        mock_db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_holding_without_shares(mock_db):
    """POST /api/holdings without current_shares should compute from cost."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/holdings",
            json={
                "fund_code": "000001",
                "buy_amount": 10000.00,
                "buy_cost": 2.0000,
                "buy_date": "2026-06-01",
            },
        )
        assert resp.status_code == 201
        added = mock_db.add.call_args[0][0]
        assert added.current_shares == Decimal("5000.0000")


@pytest.mark.asyncio
async def test_summary_empty(mock_db):
    """GET /api/holdings/summary returns zero values."""
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/holdings/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["holding_count"] == 0
        assert data["data"]["total_assets"] == 0.0
        # Decimal serializes as string; accept both numeric and string forms
        assert data["data"]["total_cost"] in ("0", 0.0, 0)


@pytest.mark.asyncio
async def test_update_holding(mock_db):
    """PUT /api/holdings/{id} updates an existing holding."""
    from backend.models.holding import Holding

    mock_holding = MagicMock(spec=Holding)
    mock_holding.id = "test-holding-id"
    mock_holding.fund_code = "000001"
    mock_holding.buy_amount = Decimal("10000.00")

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_holding
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.put(
            "/api/holdings/test-holding-id",
            json={"buy_amount": 20000.00, "buy_cost": 1.5000},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert data["message"] == "updated"
        # Verify the attributes were updated
        assert mock_holding.buy_amount == Decimal("20000.00")
        mock_db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_holding_not_found(mock_db):
    """PUT /api/holdings/{id} returns 404 for non-existent holding."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.put(
            "/api/holdings/non-existent",
            json={"buy_amount": 20000.00},
        )
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_holding(mock_db):
    """DELETE /api/holdings/{id} deletes an existing holding."""
    from backend.models.holding import Holding

    mock_holding = MagicMock(spec=Holding)
    mock_holding.id = "test-holding-id"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_holding
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.delete("/api/holdings/test-holding-id")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert data["message"] == "deleted"
        mock_db.delete.assert_awaited_once_with(mock_holding)
        mock_db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_holding_not_found(mock_db):
    """DELETE /api/holdings/{id} returns 404 for non-existent holding."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.delete("/api/holdings/non-existent")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_summary_with_holdings(mock_db):
    """GET /api/holdings/summary with actual holdings."""
    from backend.models.holding import Holding
    from backend.models.fund import Fund

    # Mock a holding
    mock_holding = MagicMock(spec=Holding)
    mock_holding.id = "test-holding-1"
    mock_holding.fund_code = "000001"
    mock_holding.buy_amount = Decimal("10000.00")
    mock_holding.buy_cost = Decimal("2.0000")
    mock_holding.buy_date = "2026-06-01"
    mock_holding.current_shares = Decimal("5000.0000")

    # Mock a fund
    mock_fund = MagicMock(spec=Fund)
    mock_fund.code = "000001"
    mock_fund.name = "测试基金"
    mock_fund.nav_current = 2.0000
    mock_fund.nav_estimate = 2.1000

    # holdings query return
    mock_holdings_result = MagicMock()
    mock_holdings_result.scalars.return_value.all.return_value = [mock_holding]

    # fund query return
    mock_fund_result = MagicMock()
    mock_fund_result.scalar_one_or_none.return_value = mock_fund

    # First call returns holdings, subsequent calls return fund
    mock_db.execute.side_effect = [mock_holdings_result, mock_fund_result]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/holdings/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        s = data["data"]
        assert s["holding_count"] == 1
        # current_value = 5000 shares * 2.1 nav_estimate = 10500, profit_loss = 500
        # total_cost is Decimal, serializes as string in JSON
        assert s["total_cost"] in ("10000.00", 10000.0)
        assert s["total_pl"] == 500.0
        assert s["total_assets"] == 10500.0
        assert len(s["holdings"]) == 1
        assert s["holdings"][0]["fund_name"] == "测试基金"
