import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from backend.services.fund_sync import fetch_fund_list, parse_fund_list_response


def test_parse_fund_list_response():
    """Test parsing of eastmoney fund list JavaScript response."""
    # Sample response format from eastmoney
    sample_text = 'var db=[[["000001","HXCZHH","华夏成长混合","华夏基金","1.2345","混合型"]]]'
    result = parse_fund_list_response(sample_text)
    assert isinstance(result, list)


@pytest.mark.asyncio
async def test_fetch_fund_list_makes_request():
    """fetch_fund_list should make HTTP request and return parsed data."""
    mock_response = MagicMock()
    mock_response.text = 'var db=[[["000001","HXCZHH","华夏成长混合","华夏基金","1.2345","混合型"]]]'
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.get", AsyncMock(return_value=mock_response)):
        result = await fetch_fund_list(page=1, page_size=5)
        assert isinstance(result, list)


@pytest.mark.asyncio
async def test_sync_all_funds_handles_empty_response():
    """sync_all_funds should handle empty API response gracefully."""
    with patch("backend.services.fund_sync.fetch_fund_list", AsyncMock(return_value=[])):
        result = await __import__("backend.services.fund_sync", fromlist=["sync_all_funds"]).sync_all_funds()
        assert result["inserted"] == 0
        assert result["updated"] == 0
