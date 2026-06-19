from backend.schemas.fund import FundOut, FundDetail, FundListOut, NavHistory
from backend.schemas.holding import HoldingCreate, HoldingUpdate, HoldingOut, HoldingSummary
from backend.schemas.news import NewsOut, NewsListOut, SectorOut
from backend.schemas.agent import AnalyzeRequest, AnalysisOut, AnalysisListOut
from backend.schemas.common import APIResponse
from decimal import Decimal
from datetime import date


def test_fund_out():
    data = {"id": "abc-123", "code": "000001", "name": "测试基金", "fund_type": "公募",
            "company": "测试公司", "nav_current": 1.5, "nav_estimate": 1.52}
    fund = FundOut(**data)
    assert fund.code == "000001"
    assert fund.nav_current == 1.5


def test_fund_detail_with_history():
    data = {"id": "abc-123", "code": "000001", "name": "测试基金", "fund_type": "公募",
            "company": "测试", "nav_current": 1.5,
            "nav_history": [{"date": "2026-06-18", "nav": 1.48, "growth_rate": 0.5}]}
    fund = FundDetail(**data)
    assert len(fund.nav_history) == 1


def test_holding_create():
    h = HoldingCreate(fund_code="000001", buy_amount=Decimal("10000"),
                      buy_cost=Decimal("1.5"), buy_date=date(2026, 1, 15))
    assert h.fund_code == "000001"


def test_holding_out():
    h = HoldingOut(id="abc", fund_code="000001", fund_name="测试", buy_amount=Decimal("10000"),
                   buy_cost=Decimal("1.5"), buy_date=date(2026, 1, 15),
                   current_shares=Decimal("6666.67"), current_value=10000.0,
                   profit_loss=500.0, profit_loss_pct=5.0, today_change_pct=0.8)
    assert h.profit_loss_pct == 5.0


def test_holding_summary():
    h = HoldingOut(id="abc", fund_code="000001", fund_name="测试", buy_amount=Decimal("10000"),
                   buy_cost=Decimal("1.5"), buy_date=date(2026, 1, 15),
                   current_shares=Decimal("6666.67"), current_value=10000.0,
                   profit_loss=500.0, profit_loss_pct=5.0, today_change_pct=0.8)
    summary = HoldingSummary(total_assets=10000.0, total_cost=Decimal("9500"),
                             total_pl=500.0, total_pl_pct=5.26, today_pl=80.0,
                             holding_count=1, holdings=[h])
    assert summary.holding_count == 1


def test_news_out():
    n = NewsOut(id="n1", title="降准新闻", content="央行降准...", source="东方财富",
                sectors=["金融"], matched_funds=["000001"])
    assert n.sectors == ["金融"]


def test_analyze_request():
    req = AnalyzeRequest(article_ids=["00000000-0000-0000-0000-000000000001"], fund_code="000001")
    assert len(req.article_ids) == 1


def test_analysis_out():
    a = AnalysisOut(id="a1", article_ids=["00000000-0000-0000-0000-000000000001"],
                    fund_code="000001", sentiment="bullish", sentiment_score=0.75,
                    volatility_estimate="±0.5%", reasoning="利好")
    assert a.sentiment == "bullish"


def test_api_response():
    resp = APIResponse(code=0, data={"key": "value"}, message="ok")
    assert resp.code == 0
    assert resp.data["key"] == "value"
