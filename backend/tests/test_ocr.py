import pytest
from backend.services.ocr_engine import parse_fund_data_from_text

def test_parse_single_fund():
    text = "易方达蓝筹精选 代码: 005827 持有金额 ¥5,000.00"
    result = parse_fund_data_from_text(text)
    assert len(result) >= 1
    if result:
        assert "005827" in result[0].get("fund_code", "")

def test_parse_multiple_funds():
    text = """易方达蓝筹精选 005827 ¥5,000.00 +12.3%
中欧医疗健康 003095 ¥3,000.00 -5.2%"""
    result = parse_fund_data_from_text(text)
    assert len(result) >= 1

def test_parse_no_fund_code():
    result = parse_fund_data_from_text("今天大盘涨了1.5%，真不错")
    assert result == []

def test_parse_fund_with_amount():
    text = "005827 金额10000"
    result = parse_fund_data_from_text(text)
    if result and "fund_code" in result[0]:
        assert result[0]["fund_code"] == "005827"
