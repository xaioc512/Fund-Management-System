import json
import re
import logging
import httpx
from typing import Optional
from sqlalchemy import select
from backend.database import async_session
from backend.models.fund import Fund

logger = logging.getLogger(__name__)

EASTMONEY_FUND_LIST_URL = "http://fund.eastmoney.com/js/fundcode_search.js"
EASTMONEY_FUND_DETAIL = "http://fund.eastmoney.com/pingzhongdata/{code}.js"
EASTMONEY_ESTIMATE_URL = "http://fundgz.1234567.com.cn/js/{code}.js"


def parse_fund_list_response(text: str) -> list[dict]:
    """Parse eastmoney fund list response into structured data."""
    funds = []
    # Extract: var r = [[...], [...], ...]
    array_text = text.split("var r = ")[-1].strip().rstrip(";")
    if not array_text.startswith("[["):
        logger.warning("Could not find fund list array in response")
        return []

    try:
        raw_list = json.loads(array_text)
    except json.JSONDecodeError as e:
        logger.warning(f"Could not parse fund list JSON: {e}")
        return []

    for entry in raw_list:
        if len(entry) < 2:
            continue
        fund_type = "公募"
        if len(entry) > 3 and "ETF" in str(entry[3]):
            fund_type = "ETF"
        # Eastmoney format: [code, pinyin, name, fund_type_desc, pinyin_full]
        # index 0=code, 1=pinyin, 2=name(CN), 3=type, 4=pinyin_full
        funds.append({
            "code": str(entry[0]).zfill(6),
            "name": str(entry[2]) if len(entry) > 2 else str(entry[1]),
            "company": str(entry[3]) if len(entry) > 3 else "",
            "fund_type": fund_type,
            "nav": 0.0,
        })
    return funds


async def fetch_fund_list(page: int = 1, page_size: int = 100) -> list[dict]:
    """Fetch fund list from eastmoney public API."""
    url = f"http://fund.eastmoney.com/js/fundcode_search.js"
    headers = {"Referer": "http://fund.eastmoney.com/fund.html"}
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()
        text = resp.text

    all_funds = parse_fund_list_response(text)
    start = (page - 1) * page_size
    end = start + page_size
    return all_funds[start:end]


async def fetch_fund_detail(code: str) -> Optional[dict]:
    """Fetch fund detail including NAV history."""
    url = EASTMONEY_FUND_DETAIL.format(code=code)
    headers = {"Referer": f"http://fund.eastmoney.com/f10/jjjz_{code}.html"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            text = resp.text

        # --- Parse ALL available data from the JS response ---

        def extract_json_array(name: str) -> list:
            """Extract a JS variable array like var X = [{...}];"""
            idx = text.find(f"var {name}")
            if idx == -1:
                return []
            idx = text.index("=", idx) + 1
            idx = text.index("[", idx)
            depth, end = 0, idx
            for i in range(idx, min(idx + 500000, len(text))):
                if text[i] == '[':
                    depth += 1
                elif text[i] == ']':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            try:
                return json.loads(text[idx:end])
            except json.JSONDecodeError:
                return []

        def extract_number(name: str) -> float:
            """Extract a numeric JS var like var syl_1n="469.92";"""
            m = re.search(rf'var\s+{name}\s*=\s*"([^"]*)"', text)
            if m:
                try: return float(m.group(1))
                except ValueError: pass
            return 0.0

        def extract_json_object(name: str) -> dict:
            """Extract a JS object variable like var X = {...};"""
            idx = text.find(f"var {name}")
            if idx == -1:
                return {}
            idx = text.index("=", idx) + 1
            idx = text.index("{", idx)
            depth, end = 0, idx
            for i in range(idx, min(idx + 100000, len(text))):
                if text[i] == '{':
                    depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            try:
                return json.loads(text[idx:end])
            except json.JSONDecodeError:
                return {}

        # NAV history — all data points, use API-provided equityReturn
        nav_history = []
        current_nav = 0.0
        nav_data = extract_json_array("Data_netWorthTrend")
        for point in nav_data:
            nav_history.append({
                "date": str(point.get("x", "")),
                "nav": float(point.get("y", 0)),
                "growth_rate": float(point.get("equityReturn", 0)),
            })
        if nav_data:
            current_nav = float(nav_data[-1].get("y", 0))

        # Period returns — API stores them under slightly confusing names
        # syl_1y = 近1月, syl_3y = 近3月, syl_6y = 近6月, syl_1n = 近1年
        period_returns = {
            "1M": extract_number("syl_1y"),
            "3M": extract_number("syl_3y"),
            "6M": extract_number("syl_6y"),
            "1Y": extract_number("syl_1n"),
        }

        # Top 10 holdings — fetch from fund holdings API (has names + ratios)
        top_stocks = []
        try:
            holdings_url = "https://fundf10.eastmoney.com/FundArchivesDatas.aspx"
            async with httpx.AsyncClient(timeout=10) as hc:
                hr = await hc.get(holdings_url, params={"type": "jjcc", "code": code, "topline": 10},
                    headers={"Referer": f"http://fund.eastmoney.com/f10/ccmx_{code}.html"})
                if hr.status_code == 200:
                    # Parse HTML table — columns: 序号, 股票代码, 股票名称, 持仓市值, 涨跌幅, 占净值比例, ...
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(hr.text, "html.parser")
                    table = soup.select_one("table.w782.comm.tzxq")
                    if table:
                        for row in table.select("tr")[1:11]:  # skip header, max 10
                            cells = row.select("td")
                            if len(cells) >= 7:
                                stock_code = cells[1].get_text(strip=True)
                                stock_name = cells[2].get_text(strip=True)
                                # Column 6 = 占净值比例
                                ratio_text = cells[6].get_text(strip=True).replace("%", "")
                                try:
                                    ratio = float(ratio_text)
                                except ValueError:
                                    ratio = 0.0
                                if stock_code and len(stock_code) == 6:
                                    top_stocks.append({"code": stock_code, "name": stock_name, "ratio_pct": ratio})
        except Exception as e:
            logger.warning(f"Failed to fetch holdings for {code}: {e}")

        # Stock ratio history — daily position %
        stock_ratio_history = []
        ratio_data = extract_json_array("Data_fundSharesPositions")
        for p in ratio_data:
            stock_ratio_history.append({
                "date": str(p[0]) if p else "",
                "ratio": float(p[1]) if len(p) > 1 else 0,
            })

        # Ranking — within same fund type (format: [{x:ts, y:rank, sc:total}])
        rank_info = {}
        rank_data = extract_json_array("Data_rateInSimilarType")
        if rank_data and len(rank_data) > 0:
            latest = rank_data[-1]
            rank = int(latest.get("y", 0))
            total = int(latest.get("sc", 1))
            rank_info = {
                "rank": rank,
                "total": total,
                "percentile": round(rank / max(total, 1) * 100, 1),
            }

        # Fund manager — array of {id, name, star, workTime, fundSize, power}
        fund_manager = {}
        mgr_data = extract_json_array("Data_currentFundManager")
        if mgr_data and len(mgr_data) > 0:
            m = mgr_data[0]
            fund_manager = {
                "name": str(m.get("name", "")),
                "star": int(m.get("star", 0)),
                "work_time": str(m.get("workTime", "")),
                "fund_size": str(m.get("fundSize", "")),
            }

        # Asset allocation — {series: [{name, data:[]}], categories: [dates]}
        # Take latest data point from each series
        asset_allocation = {}
        asset_obj = extract_json_object("Data_assetAllocation")
        if asset_obj:
            for s in asset_obj.get("series", []):
                name = s.get("name", "")
                values = s.get("data", [])
                if values:
                    asset_allocation[name] = float(values[-1])

        result = {
            "nav_current": current_nav,
            "nav_history": nav_history,
            "period_returns": period_returns,
            "top_stocks": top_stocks,
            "stock_ratio_history": stock_ratio_history,
            "rank_info": rank_info,
            "fund_manager": fund_manager,
            "asset_allocation": asset_allocation,
        }
        return result
    except Exception as e:
        import traceback
        logger.warning(f"Failed to fetch detail for {code}: {e}\n{traceback.format_exc()}")
        return None


async def fetch_realtime_estimate(code: str) -> Optional[dict]:
    """Fetch real-time NAV estimate during trading hours."""
    url = EASTMONEY_ESTIMATE_URL.format(code=code)
    headers = {"Referer": f"http://fund.eastmoney.com/f10/{code}.html"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            text = resp.text

        match = re.search(r"jsonpgz\((\{.*?\})\)", text, re.DOTALL)
        if match:
            data = json.loads(match.group(1))
            return {
                "nav_estimate": float(data.get("gsz", 0)),
                "estimate_change_pct": float(data.get("gszzl", 0)),
                "nav_actual": float(data.get("dwjz", 0)),
            }
    except Exception as e:
        logger.debug(f"No realtime estimate for {code}: {e}")
    return None


async def sync_all_funds() -> dict:
    """Sync all funds from eastmoney. Handles insert and update."""
    inserted, updated = 0, 0
    async with async_session() as session:
        # Fetch first 5000 funds (covers most active funds)
        for page in range(1, 21):
            funds = await fetch_fund_list(page=page, page_size=100)
            if not funds:
                break
            for f_data in funds:
                existing = await session.execute(
                    select(Fund).where(Fund.code == f_data["code"])
                )
                fund = existing.scalar_one_or_none()
                if fund:
                    # Update name and company if changed
                    if fund.name != f_data.get("name"):
                        fund.name = f_data.get("name", fund.name)
                        updated += 1
                else:
                    fund = Fund(
                        code=f_data["code"],
                        name=f_data.get("name", ""),
                        fund_type=f_data.get("fund_type", "公募"),
                        company=f_data.get("company", ""),
                        nav_current=f_data.get("nav", 0.0),
                        nav_history=[],
                    )
                    session.add(fund)
                    inserted += 1
            await session.flush()
        await session.commit()
    logger.info(f"Fund sync: {inserted} inserted, {updated} updated")
    return {"inserted": inserted, "updated": updated}
