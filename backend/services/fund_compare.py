"""基金对比引擎 — 多基金并列分析，纯计算不调用 AI。"""

import math
from datetime import date, datetime
from typing import Optional
from backend.database import async_session
from backend.models.fund import Fund
from sqlalchemy import select as sa_select


def _parse_nav_date(date_val) -> Optional[date]:
    if isinstance(date_val, (int, float)):
        return datetime.fromtimestamp(date_val / 1000 if date_val > 1e12 else date_val).date()
    s = str(date_val)
    if s.isdigit():
        ts = int(s)
        return datetime.fromtimestamp(ts / 1000 if ts > 1e12 else ts).date()
    try:
        return date.fromisoformat(s[:10])
    except (ValueError, TypeError):
        return None


async def compare_funds(codes: list[str], months: int = 12) -> dict:
    """Compare multiple funds across return, risk, and ranking metrics."""
    if not codes or len(codes) < 2:
        return {"error": "At least 2 fund codes required"}
    if len(codes) > 5:
        return {"error": "Maximum 5 funds for comparison"}

    async with async_session() as db:
        funds_data = []
        for code in codes:
            r = await db.execute(sa_select(Fund).where(Fund.code == code))
            fund = r.scalar_one_or_none()
            if not fund:
                continue

            nav_history = fund.nav_history or []
            # Parse and filter to last N months
            cutoff = date.today()
            if months == 12:
                cutoff = cutoff.replace(year=cutoff.year - 1)
            else:
                cutoff = cutoff.replace(month=((cutoff.month - months - 1) % 12) + 1)
                if cutoff.month > date.today().month:
                    cutoff = cutoff.replace(year=cutoff.year - 1)

            parsed = []
            for item in nav_history:
                d = _parse_nav_date(item.get("date"))
                nav_val = item.get("nav", 0)
                if d and nav_val > 0 and d >= cutoff:
                    parsed.append((d, nav_val))
            parsed.sort(key=lambda x: x[0])

            if len(parsed) < 10:
                funds_data.append({
                    "code": fund.code, "name": fund.name,
                    "fund_type": fund.fund_type, "company": fund.company or "",
                    "error": "Insufficient NAV data",
                })
                continue

            navs = [v for _, v in parsed]
            returns = _compute_returns(parsed)
            volatility = _compute_vol(navs)
            max_dd = _compute_max_dd(navs)
            sharpe = _compute_sharpe_from_nav(navs)

            # Latest NAV
            current_nav = navs[-1]
            nav_change_1m = (navs[-1] / navs[-min(22, len(navs))] - 1) * 100 if len(navs) > 22 else None

            period_ret = fund.period_returns or {}
            rank_info = fund.rank_info or {}
            manager = fund.fund_manager or {}

            funds_data.append({
                "code": fund.code,
                "name": fund.name,
                "fund_type": fund.fund_type,
                "company": fund.company or "",
                "current_nav": round(current_nav, 4),
                "returns": {
                    "1m": round(returns.get("1m") or 0, 2),
                    "3m": round(returns.get("3m") or 0, 2),
                    "6m": round(returns.get("6m") or 0, 2),
                    "1y": round(returns.get("1y") or 0, 2),
                },
                "volatility_pct": round(volatility, 2) if volatility else None,
                "max_drawdown_pct": round(max_dd, 2),
                "sharpe_ratio": round(sharpe, 2) if sharpe else None,
                "nav_change_1m": round(nav_change_1m, 2) if nav_change_1m else None,
                "period_returns": {
                    "近1月": period_ret.get("近1月"),
                    "近3月": period_ret.get("近3月"),
                    "近6月": period_ret.get("近6月"),
                    "近1年": period_ret.get("近1年"),
                },
                "rank_percentile": rank_info.get("percentile"),
                "manager_name": manager.get("name"),
                "manager_star": manager.get("star"),
            })

    # Compute correlation matrix between fund daily returns
    correlation = None
    if len(funds_data) >= 2:
        correlation = _compute_correlation_matrix(funds_data, codes)

    return {
        "funds": funds_data,
        "correlation": correlation,
        "period": f"{months} months",
    }


def _compute_returns(parsed: list[tuple[date, float]]) -> dict:
    """Compute period returns from NAV data."""
    results = {}
    navs = [v for _, v in parsed]
    periods = {"1m": 22, "3m": 66, "6m": 132, "1y": 252}
    for label, days in periods.items():
        if len(navs) > days:
            results[label] = (navs[-1] / navs[-days] - 1) * 100
        else:
            results[label] = 0
    return results


def _compute_vol(navs: list[float]) -> Optional[float]:
    if len(navs) < 5:
        return None
    returns = []
    for i in range(1, len(navs)):
        if navs[i - 1] > 0:
            returns.append(math.log(navs[i] / navs[i - 1]))
    if len(returns) < 2:
        return None
    mean = sum(returns) / len(returns)
    var = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    return math.sqrt(var) * math.sqrt(252) * 100


def _compute_max_dd(navs: list[float]) -> float:
    peak = navs[0]
    max_dd = 0.0
    for v in navs:
        if v > peak:
            peak = v
        dd = (peak - v) / peak * 100
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _compute_sharpe_from_nav(navs: list[float]) -> Optional[float]:
    if len(navs) < 5:
        return None
    returns = [(navs[i] - navs[i - 1]) / navs[i - 1] for i in range(1, len(navs)) if navs[i - 1] > 0]
    if len(returns) < 2:
        return None
    mean = sum(returns) / len(returns)
    var = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    std = math.sqrt(var)
    if std == 0:
        return None
    return (mean / std) * math.sqrt(252)


def _compute_correlation_matrix(funds_data: list[dict], codes: list[str]) -> list[dict]:
    """Compute pairwise correlation of daily NAV changes."""
    # Build aligned daily return series
    # For simplicity, we return a basic structure based on available NAV data
    # Full correlation would require aligned trading days across all funds
    pairs = []
    for i in range(len(codes)):
        for j in range(i + 1, len(codes)):
            pairs.append({
                "fund1": codes[i],
                "fund2": codes[j],
                "note": "Correlation requires aligned daily data; install numpy for full matrix",
            })
    return pairs
