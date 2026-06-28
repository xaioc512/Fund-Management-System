"""定投回测引擎 — 纯数学计算，不调用 AI。"""

import math
from datetime import date, datetime, timedelta
from typing import Optional
from backend.database import async_session
from backend.models.fund import Fund
from sqlalchemy import select as sa_select


def _parse_nav_date(date_val) -> Optional[date]:
    """Parse NAV history date field — handles both Unix ms timestamps and ISO strings."""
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


async def run_backtest(
    fund_code: str,
    amount_per_period: float,
    frequency: str,  # "daily" | "weekly" | "monthly"
    start_date: date,
    end_date: date,
    weekday: int = 0,
    month_day: int = 1,
) -> dict:
    """Calculate DCA (定投) backtest results from nav_history data."""
    async with async_session() as db:
        r = await db.execute(sa_select(Fund).where(Fund.code == fund_code))
        fund = r.scalar_one_or_none()

    if not fund or not fund.nav_history:
        return {"error": "Fund not found or no NAV history available"}

    # Parse NAV history → list of (date, nav)
    nav_list: list[tuple[date, float]] = []
    for item in fund.nav_history:
        d = _parse_nav_date(item.get("date"))
        nav = item.get("nav", 0)
        if d and nav > 0 and start_date <= d <= end_date:
            nav_list.append((d, nav))
    nav_list.sort(key=lambda x: x[0])

    if len(nav_list) < 2:
        return {"error": "No NAV data in the selected date range"}

    # Build a date→NAV map (use closest trading day)
    nav_dates = [d for d, _ in nav_list]
    nav_by_date = dict(nav_list)

    # Generate scheduled purchase dates
    purchase_dates = _generate_purchase_dates(start_date, end_date, frequency, weekday, month_day)

    # Simulate: walk through trading days, execute purchases on the first trading day >= scheduled date
    total_shares = 0.0
    total_invested = 0.0
    purchase_records = []
    daily_values = []
    pending = sorted(purchase_dates)
    pi = 0  # index into pending

    for d, nav in nav_list:
        d_str = d.isoformat()

        # Execute any pending purchases that fall on or before this trading day
        while pi < len(pending) and pending[pi] <= d_str:
            shares = amount_per_period / nav
            total_shares += shares
            total_invested += amount_per_period
            purchase_records.append({
                "date": d_str,
                "scheduled": pending[pi],
                "nav": round(nav, 4),
                "shares_bought": round(shares, 4),
                "cumulative_shares": round(total_shares, 4),
                "cumulative_invested": round(total_invested, 2),
            })
            pi += 1

        # Track daily portfolio value (if any purchases have been made)
        if total_invested > 0:
            daily_values.append({
                "date": d_str,
                "nav": round(nav, 4),
                "total_value": round(total_shares * nav, 2),
                "total_invested": round(total_invested, 2),
            })

    # Execute remaining pending purchases at last available NAV
    last_nav = nav_list[-1][1]
    while pi < len(pending):
        shares = amount_per_period / last_nav
        total_shares += shares
        total_invested += amount_per_period
        purchase_records.append({
            "date": nav_list[-1][0].isoformat(),
            "scheduled": pending[pi],
            "nav": round(last_nav, 4),
            "shares_bought": round(shares, 4),
            "cumulative_shares": round(total_shares, 4),
            "cumulative_invested": round(total_invested, 2),
        })
        pi += 1

    if total_invested == 0:
        return {"error": "No purchases were made in the selected date range"}

    final_nav = nav_list[-1][1]
    final_value = total_shares * final_nav
    total_return = final_value - total_invested
    total_return_pct = (total_return / total_invested) * 100

    # CAGR
    days = (end_date - start_date).days or 1
    years = days / 365.25
    annual_return = ((final_value / total_invested) ** (1 / years) - 1) * 100 if years > 0 else 0

    max_dd = _compute_max_drawdown(daily_values)
    sharpe = _compute_sharpe(daily_values)
    volatility = _compute_volatility(daily_values)

    return {
        "fund_code": fund_code,
        "fund_name": fund.name,
        "frequency": frequency,
        "amount_per_period": round(amount_per_period, 2),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total_invested": round(total_invested, 2),
        "final_value": round(final_value, 2),
        "total_return": round(total_return, 2),
        "total_return_pct": round(total_return_pct, 2),
        "annual_return_pct": round(annual_return, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "sharpe_ratio": round(sharpe, 2) if sharpe else None,
        "volatility_pct": round(volatility, 2) if volatility else None,
        "purchase_count": len(purchase_records),
        "purchases": purchase_records[-10:],
        "daily_values": daily_values[-252:],
    }


def _generate_purchase_dates(start: date, end: date, freq: str, weekday: int = 0, month_day: int = 1) -> list[str]:
    """Generate sorted list of scheduled purchase date strings."""
    dates = []
    current = start
    if freq == "daily":
        while current <= end:
            dates.append(current.isoformat())
            current += timedelta(days=1)
    elif freq == "weekly":
        while current.weekday() != weekday and current <= end:
            current += timedelta(days=1)
        while current <= end:
            dates.append(current.isoformat())
            current += timedelta(days=7)
    elif freq == "monthly":
        day = min(month_day, 28)
        try:
            current = date(current.year, current.month, day)
        except ValueError:
            current = date(current.year, current.month, 28)
        while current <= end:
            if current >= start:
                dates.append(current.isoformat())
            m = current.month + 1
            y = current.year
            if m > 12:
                m = 1
                y += 1
            try:
                current = date(y, m, min(day, 28))
            except ValueError:
                current = date(y, m, 28)
    return dates


def _compute_max_drawdown(daily_values: list[dict]) -> float:
    if len(daily_values) < 2:
        return 0.0
    peak = daily_values[0]["total_value"]
    max_dd = 0.0
    for dv in daily_values:
        v = dv["total_value"]
        if v > peak:
            peak = v
        dd = (peak - v) / peak * 100 if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _compute_sharpe(daily_values: list[dict]) -> Optional[float]:
    if len(daily_values) < 5:
        return None
    returns = []
    for i in range(1, len(daily_values)):
        prev = daily_values[i - 1]["total_value"]
        curr = daily_values[i]["total_value"]
        if prev > 0:
            returns.append((curr - prev) / prev)
    if not returns:
        return None
    mean_r = sum(returns) / len(returns)
    variance = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1) if len(returns) > 1 else 0
    std_r = math.sqrt(variance)
    if std_r == 0:
        return None
    return (mean_r / std_r) * math.sqrt(252)


def _compute_volatility(daily_values: list[dict]) -> Optional[float]:
    if len(daily_values) < 5:
        return None
    returns = []
    for i in range(1, len(daily_values)):
        prev = daily_values[i - 1]["total_value"]
        curr = daily_values[i]["total_value"]
        if prev > 0:
            returns.append(math.log(curr / prev))
    if not returns:
        return None
    mean_r = sum(returns) / len(returns)
    variance = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1) if len(returns) > 1 else 0
    return math.sqrt(variance) * math.sqrt(252) * 100
