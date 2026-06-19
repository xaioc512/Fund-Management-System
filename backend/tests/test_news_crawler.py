import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from backend.services.news_crawler import match_funds, classify_sectors, crawl_and_store_news


def test_match_funds_detects_codes():
    text = "易方达蓝筹精选(005827)今日涨幅0.5%，中欧医疗003095表现不佳"
    codes = match_funds(text)
    assert "005827" in codes
    assert "003095" in codes


def test_match_funds_no_codes():
    assert match_funds("今日大盘上涨") == []


def test_classify_sectors_new_energy():
    text = "新能源板块持续走强，宁德时代股价创新高"
    sectors = classify_sectors(text)
    assert "新能源" in sectors


def test_classify_sectors_pharma():
    text = "医药板块估值处于历史低位，药明康德业绩亮眼"
    sectors = classify_sectors(text)
    assert "医药" in sectors


def test_classify_sectors_default():
    sectors = classify_sectors("今日无特殊板块消息")
    assert len(sectors) >= 1  # should default to something


@pytest.mark.asyncio
async def test_crawl_and_store_news_mocked():
    mock_articles = [
        {"title": "央行降准", "content": "央行决定降准0.5个百分点", "url": "https://example.com/1", "source": "东方财富"},
        {"title": "新能源爆发", "content": "宁德时代大涨", "url": "https://example.com/2", "source": "东方财富"},
    ]
    mock_session_cm = AsyncMock()
    mock_session = AsyncMock()

    # session.execute returns a result; awaiting it yields result.scalar_one_or_none
    mock_execute_result = MagicMock()
    mock_execute_result.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = mock_execute_result

    mock_session_cm.__aenter__.return_value = mock_session

    with patch("backend.services.news_crawler.fetch_eastmoney_news", AsyncMock(return_value=mock_articles)), \
         patch("backend.services.news_crawler.async_session", return_value=mock_session_cm):
        result = await crawl_and_store_news()
        assert "inserted" in result
        assert result["inserted"] == 2
