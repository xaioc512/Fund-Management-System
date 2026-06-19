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
    # Pattern: var r = [[...], [...], ...]
    # Each fund entry: [code, pinyin, name, company, type]
    match = re.search(r"var\s+r\s*=\s*(\[\[.*?\]\])", text, re.DOTALL)
    if not match:
        if text.startswith("var r = [[") or "[[" in text:
            # Try to extract array directly
            array_text = text.split("var r = ")[-1].strip().rstrip(";")
        else:
            return funds
    else:
        array_text = match.group(1)

    try:
        raw_list = json.loads(array_text)
    except json.JSONDecodeError:
        logger.warning("Could not parse fund list JSON")
        return []

    for entry in raw_list:
        if len(entry) < 2:
            continue
        fund_type = "公募"
        if len(entry) > 3 and "ETF" in str(entry[3]):
            fund_type = "ETF"
        funds.append({
            "code": str(entry[0]).zfill(6),
            "name": str(entry[1]) if len(entry) > 1 else "",
            "company": str(entry[2]) if len(entry) > 2 else "",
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

        # Extract NAV data
        nav_match = re.search(
            r"var\s+Data_netWorthTrend\s*=\s*(\[.*?\]);", text, re.DOTALL
        )
        nav_history = []
        current_nav = 0.0
        if nav_match:
            nav_data = json.loads(nav_match.group(1))
            for point in nav_data[-30:]:  # Last 30 days
                nav_history.append({
                    "date": str(point.get("x", "")),
                    "nav": float(point.get("y", 0)),
                    "growth_rate": 0.0,
                })
            if nav_data:
                current_nav = float(nav_data[-1].get("y", 0))

        return {"nav_current": current_nav, "nav_history": nav_history}
    except Exception as e:
        logger.warning(f"Failed to fetch detail for {code}: {e}")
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
        # Fetch first 500 funds (enough for MVP)
        for page in range(1, 6):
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
    logger.info(f"Fund sync: {inserted} inserted, {updated} updated")
    return {"inserted": inserted, "updated": updated}
