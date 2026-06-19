import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from backend.services.agent_service import build_analysis_prompt, parse_analysis_response
from decimal import Decimal


def test_build_analysis_prompt_includes_fund_code():
    articles = [{"title": "降准利好银行", "content": "央行降准...", "published_at": "2026-06-19"}]
    fund_info = {"name": "易方达金融", "nav_current": 1.5, "recent_trend": "+2.3%"}
    prompt = build_analysis_prompt(articles, fund_info, fund_code="000001")
    assert "000001" in prompt
    assert "降准" in prompt
    assert "json" in prompt.lower()


def test_parse_analysis_response_valid_json():
    raw = '{"sentiment": "bullish", "sentiment_score": 0.7, "volatility_estimate": "±0.5% ~ ±1.0%", "reasoning": "降准利好银行板块"}'
    result = parse_analysis_response(raw)
    assert result["sentiment"] == "bullish"
    assert result["sentiment_score"] == 0.7
    assert "±0.5%" in result["volatility_estimate"]


def test_parse_analysis_response_markdown_wrapped():
    raw = '```json\n{"sentiment": "neutral", "sentiment_score": 0.0, "volatility_estimate": "±0.1%", "reasoning": "无显著影响"}\n```'
    result = parse_analysis_response(raw)
    assert result["sentiment"] == "neutral"


def test_parse_analysis_response_invalid():
    result = parse_analysis_response("not valid json at all")
    assert result["sentiment"] == "neutral"
    assert result["sentiment_score"] == 0.0


def test_parse_analysis_response_bearish():
    raw = '{"sentiment": "bearish", "sentiment_score": -0.6, "volatility_estimate": "-0.8% ~ -0.3%", "reasoning": "利空"}'
    result = parse_analysis_response(raw)
    assert result["sentiment"] == "bearish"
    assert result["sentiment_score"] == -0.6


def test_parse_analysis_clamps_score():
    raw = '{"sentiment": "bullish", "sentiment_score": 5.0, "volatility_estimate": "N/A", "reasoning": "test"}'
    result = parse_analysis_response(raw)
    assert result["sentiment_score"] == 1.0  # clamped
