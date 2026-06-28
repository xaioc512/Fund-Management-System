"""穿透持仓分析 — 汇总所有基金底层股票暴露，不调用 AI。"""

from backend.database import async_session
from backend.models.holding import Holding
from backend.models.fund import Fund
from sqlalchemy import select as sa_select

# Stock → Sector mapping (common A-share stocks found in fund top 10 holdings)
STOCK_SECTOR: dict[str, str] = {
    "300750": "电力设备", "002594": "汽车", "601012": "光伏",
    "600519": "白酒", "000858": "白酒", "000568": "白酒",
    "300760": "医药", "603259": "医药", "600276": "医药", "000538": "医药",
    "002371": "半导体", "688981": "半导体", "603986": "半导体", "688041": "半导体",
    "688256": "AI/人工智能", "688111": "AI/人工智能",
    "002475": "消费电子", "601138": "消费电子", "002241": "消费电子",
    "300502": "光通信", "300308": "光通信", "300394": "光通信",
    "600900": "电力", "601985": "电力", "600886": "电力",
    "601318": "保险", "600036": "银行", "601166": "银行",
    "000333": "家电", "000651": "家电",
    "601899": "有色金属", "603993": "有色金属",
    "600030": "券商", "601688": "券商",
    "002714": "农林牧渔", "300498": "农林牧渔",
    "600048": "地产", "001979": "地产",
    "600585": "建材", "000002": "地产",
    "601088": "煤炭", "601857": "石油",
    "688183": "PCB/半导体", "002916": "PCB",
    "300124": "自动化", "002230": "AI/人工智能",
    "600809": "白酒", "000596": "白酒",
    "002415": "安防", "300274": "光伏",
}


async def analyze_holdings() -> dict:
    """Aggregate all holdings' underlying stock exposures."""
    async with async_session() as db:
        # Fetch all holdings
        hr = await db.execute(sa_select(Holding))
        holdings = hr.scalars().all()

        if not holdings:
            return {"error": "No holdings found"}

        # Get total portfolio value
        total_value = 0.0
        holding_info = []
        for h in holdings:
            fr = await db.execute(sa_select(Fund).where(Fund.code == h.fund_code))
            fund = fr.scalar_one_or_none()
            nav = float(fund.nav_estimate or fund.nav_current or 0) if fund else 0
            value = float(h.current_shares) * nav
            total_value += value
            holding_info.append({
                "fund_code": h.fund_code,
                "fund_name": fund.name if fund else h.fund_code,
                "value": value,
                "top_stocks": fund.top_stocks if fund else [],
            })

        if total_value == 0:
            return {"error": "Portfolio has zero value"}

        # Aggregate stock exposures
        stock_exposure: dict[str, dict] = {}  # code → {name, value, sector}
        for hi in holding_info:
            weight = hi["value"] / total_value
            for stock in hi.get("top_stocks", []) or []:
                code = stock.get("code", "")
                if not code:
                    continue
                ratio = stock.get("ratio_pct", 0) / 100  # e.g. 8.5% → 0.085
                exposure = hi["value"] * ratio  # absolute exposure amount
                if code not in stock_exposure:
                    stock_exposure[code] = {
                        "code": code,
                        "name": stock.get("name", code),
                        "value": 0.0,
                        "sector": _get_sector(code, stock.get("name", "")),
                    }
                stock_exposure[code]["value"] += exposure

        # Sort by exposure descending
        stocks = sorted(stock_exposure.values(), key=lambda x: x["value"], reverse=True)

        # Aggregate by sector
        sector_exposure: dict[str, float] = {}
        for s in stocks:
            sec = s["sector"]
            sector_exposure[sec] = sector_exposure.get(sec, 0) + s["value"]

        sectors = sorted(
            [{"sector": k, "value": round(v, 2), "pct": round(v / total_value * 100, 1)}
             for k, v in sector_exposure.items()],
            key=lambda x: x["value"], reverse=True,
        )

        return {
            "total_value": round(total_value, 2),
            "holding_count": len(holdings),
            "top_stocks": [
                {**s, "value": round(s["value"], 2), "pct": round(s["value"] / total_value * 100, 1)}
                for s in stocks[:15]
            ],
            "sectors": sectors,
            "concentration": _compute_concentration(stocks, total_value),
        }


def _get_sector(code: str, name: str) -> str:
    """Determine sector for a stock."""
    if code in STOCK_SECTOR:
        return STOCK_SECTOR[code]
    # Fallback: guess from name keywords
    n = name
    if any(k in n for k in ["银行", "保险", "券商", "证券"]):
        return "金融"
    if any(k in n for k in ["医药", "药", "医疗", "生物"]):
        return "医药"
    if any(k in n for k in ["白酒", "茅台", "五粮液", "食品", "饮料", "消费"]):
        return "消费"
    if any(k in n for k in ["半导体", "芯片", "电子"]):
        return "半导体"
    if any(k in n for k in ["新能源", "锂电", "电池", "光伏", "风电", "储能"]):
        return "新能源"
    if any(k in n for k in ["汽车", "比亚迪"]):
        return "汽车"
    if any(k in n for k in ["AI", "人工智能", "软件", "数据"]):
        return "AI/人工智能"
    return "其他"


def _compute_concentration(stocks: list[dict], total_value: float) -> dict:
    """Compute concentration metrics."""
    top3 = sum(s["value"] for s in stocks[:3]) / total_value * 100 if total_value > 0 else 0
    top5 = sum(s["value"] for s in stocks[:5]) / total_value * 100 if total_value > 0 else 0
    top10 = sum(s["value"] for s in stocks[:10]) / total_value * 100 if total_value > 0 else 0
    return {
        "top3_pct": round(top3, 1),
        "top5_pct": round(top5, 1),
        "top10_pct": round(top10, 1),
        "unique_stocks": len(stocks),
    }
