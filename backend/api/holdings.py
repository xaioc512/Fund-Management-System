from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from decimal import Decimal
from backend.database import get_db
from backend.models.holding import Holding
from backend.models.fund import Fund
from backend.schemas.holding import (
    HoldingCreate,
    HoldingUpdate,
    HoldingOut,
    HoldingSummary,
)
from backend.services.holding_analysis import analyze_holdings
from backend.services.health_score import compute_health_score
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/holdings", tags=["holdings"])


def _compute_holding_out(holding: Holding, fund: Fund | None) -> HoldingOut:
    """Compute current value and P&L for a holding."""
    current_nav = float(fund.nav_estimate or fund.nav_current or 0) if fund else 0
    current_value = float(holding.current_shares) * current_nav
    cost_value = float(holding.buy_amount)
    pl = current_value - cost_value
    pl_pct = (pl / cost_value * 100) if cost_value > 0 else 0.0
    today_change = 0.0
    if fund and fund.nav_current and fund.nav_estimate:
        today_change = float(fund.nav_estimate) - float(fund.nav_current)
    today_change_pct = (
        (today_change / float(fund.nav_current) * 100) if fund and fund.nav_current else 0.0
    )

    return HoldingOut(
        id=str(holding.id),
        fund_code=holding.fund_code,
        fund_name=fund.name if fund else None,
        buy_amount=holding.buy_amount,
        buy_cost=holding.buy_cost,
        buy_date=holding.buy_date,
        current_shares=holding.current_shares,
        current_value=round(current_value, 2),
        profit_loss=round(pl, 2),
        profit_loss_pct=round(pl_pct, 2),
        today_change_pct=round(today_change_pct, 2),
    )


@router.get("")
async def list_holdings(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Holding).order_by(Holding.created_at.desc()))
    holdings = result.scalars().all()
    out = []
    for h in holdings:
        fund_result = await db.execute(select(Fund).where(Fund.code == h.fund_code))
        fund = fund_result.scalar_one_or_none()
        out.append(_compute_holding_out(h, fund).model_dump())
    return APIResponse(data=out)


@router.post("", status_code=201)
async def create_holding(body: HoldingCreate, db: AsyncSession = Depends(get_db)):
    shares = body.current_shares
    if shares is None and body.buy_cost > 0:
        shares = body.buy_amount / body.buy_cost
    holding = Holding(
        fund_code=body.fund_code,
        buy_amount=body.buy_amount,
        buy_cost=body.buy_cost,
        buy_date=body.buy_date,
        current_shares=shares or Decimal("0"),
    )
    db.add(holding)
    await db.flush()
    return APIResponse(data={"id": str(holding.id)}, message="created")


@router.get("/summary")
async def get_summary(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Holding))
    holdings = result.scalars().all()
    total_cost = Decimal("0")
    total_value = 0.0
    today_pl = 0.0
    out_list = []
    for h in holdings:
        fund_result = await db.execute(select(Fund).where(Fund.code == h.fund_code))
        fund = fund_result.scalar_one_or_none()
        total_cost += h.buy_amount
        o = _compute_holding_out(h, fund)
        total_value += o.current_value or 0
        today_pl += (o.today_change_pct or 0) / 100 * float(h.buy_amount)
        out_list.append(o)

    total_pl = total_value - float(total_cost)
    total_pl_pct = (total_pl / float(total_cost) * 100) if total_cost > 0 else 0.0

    return APIResponse(
        data=HoldingSummary(
            total_assets=round(total_value, 2),
            total_cost=total_cost,
            total_pl=round(total_pl, 2),
            total_pl_pct=round(total_pl_pct, 2),
            today_pl=round(today_pl, 2),
            holding_count=len(holdings),
            holdings=out_list,
        ).model_dump()
    )


@router.put("/{holding_id}")
async def update_holding(
    holding_id: str, body: HoldingUpdate, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Holding).where(Holding.id == holding_id))
    holding = result.scalar_one_or_none()
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")
    for key, val in body.model_dump(exclude_unset=True).items():
        setattr(holding, key, val)
    await db.flush()
    return APIResponse(data={"id": holding_id}, message="updated")


@router.delete("/{holding_id}")
async def delete_holding(holding_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Holding).where(Holding.id == holding_id))
    holding = result.scalar_one_or_none()
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")
    await db.delete(holding)
    await db.flush()
    return APIResponse(message="deleted")


@router.post("/adjust")
async def adjust_holdings(adjustments: list[dict], db: AsyncSession = Depends(get_db)):
    """Batch adjust holdings: positive amount_change=加仓, negative=减仓."""
    from datetime import date as dt
    from decimal import Decimal as D
    from backend.models.fund import Fund
    from backend.api.ocr import find_nav_on_date

    updated = 0
    for adj in adjustments:
        code = str(adj.get("fund_code", "")).zfill(6)
        amount_change = D(str(adj.get("amount_change", 0)))
        if not code or amount_change == 0:
            continue

        r = await db.execute(select(Holding).where(Holding.fund_code == code))
        holding = r.scalar_one_or_none()
        if not holding:
            continue

        buy_date_str = str(adj.get("date", "2026-06-19"))
        try:
            adj_date = dt.fromisoformat(buy_date_str)
        except (ValueError, TypeError):
            adj_date = dt.today()
        before_3pm = adj.get("before_3pm", True)

        if amount_change > 0:
            r = await db.execute(select(Fund).where(Fund.code == code))
            fund = r.scalar_one_or_none()
            nav = await find_nav_on_date(fund, adj_date, before_3pm) if fund else D("1")
            if nav <= 0:
                nav = D(str(fund.nav_current or 1))
            new_shares = amount_change / nav
            total_amount = holding.buy_amount + amount_change
            holding.buy_cost = (holding.buy_cost * holding.buy_amount + nav * amount_change) / total_amount
            holding.buy_amount = total_amount
            holding.current_shares += new_shares
        else:
            reduce_amt = -amount_change
            if reduce_amt > holding.buy_amount:
                reduce_amt = holding.buy_amount
            ratio = reduce_amt / holding.buy_amount if holding.buy_amount > 0 else D("0")
            holding.current_shares -= holding.current_shares * ratio
            holding.buy_amount -= reduce_amt

        if adj_date < holding.buy_date:
            holding.buy_date = adj_date
        updated += 1

    await db.flush()
    await db.commit()
    return APIResponse(data={"updated": updated}, message=f"Adjusted {updated} holdings")


@router.get("/calendar")
async def get_calendar(db: AsyncSession = Depends(get_db)):
    """Daily portfolio value calendar with per-fund breakdown."""
    result = await db.execute(select(Holding))
    holdings = result.scalars().all()
    if not holdings:
        raise HTTPException(status_code=400, detail="No holdings")

    funds_data = []
    daily_total: dict[str, float] = {}

    for h in holdings:
        fr = await db.execute(select(Fund).where(Fund.code == h.fund_code))
        fund = fr.scalar_one_or_none()
        if not fund or not fund.nav_history:
            continue
        shares = float(h.current_shares)
        fund_daily: dict[str, float] = {}
        for item in fund.nav_history:
            date_val = item.get("date", "")
            d_str = _parse_calendar_date(date_val)
            nav = item.get("nav", 0)
            if nav > 0 and d_str:
                val = shares * nav
                fund_daily[d_str] = round(val, 2)
                daily_total[d_str] = daily_total.get(d_str, 0) + val

        if fund_daily:
            sorted_items = sorted(fund_daily.items(), key=lambda x: x[0])
            funds_data.append({
                "code": h.fund_code,
                "name": fund.name if fund else h.fund_code,
                "daily": [{"date": d, "value": v} for d, v in sorted_items[-90:]],
            })

    # Total series with daily change
    total_sorted = sorted(daily_total.items(), key=lambda x: x[0])
    total_data = []
    for i, (d, v) in enumerate(total_sorted[-90:]):
        prev = total_sorted[-90:][i - 1][1] if i > 0 else v
        total_data.append({"date": d, "value": round(v, 2), "change": round(v - prev, 2)})

    return APIResponse(data={"funds": funds_data, "total": total_data})


def _parse_calendar_date(date_val) -> str:
    """Parse nav_history date field to YYYY-MM-DD string."""
    if isinstance(date_val, (int, float)):
        from datetime import datetime as dtdt
        return dtdt.fromtimestamp(date_val / 1000 if date_val > 1e12 else date_val).strftime("%Y-%m-%d")
    s = str(date_val)
    if s.isdigit():
        from datetime import datetime as dtdt
        ts = int(s)
        return dtdt.fromtimestamp(ts / 1000 if ts > 1e12 else ts).strftime("%Y-%m-%d")
    return s[:10]


@router.get("/health")
async def get_health():
    result = await compute_health_score()
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse(data=result)


@router.get("/analysis")
async def get_holding_analysis():
    """Aggregate underlying stock exposure across all holdings."""
    result = await analyze_holdings()
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse(data=result)


@router.post("/convert")
async def convert_fund(conv: dict, db: AsyncSession = Depends(get_db)):
    """Convert from source fund to target fund.
    Body: {from_code, to_code, amount, date, before_3pm}
    """
    from datetime import date as dt
    from decimal import Decimal as D
    from backend.models.fund import Fund
    from backend.api.ocr import find_nav_on_date
    from backend.services.fund_sync import fetch_fund_list, fetch_fund_detail

    from_code = str(conv.get("from_code", "")).zfill(6)
    to_code = str(conv.get("to_code", "")).zfill(6)
    amount = D(str(conv.get("amount", 0)))
    if not from_code or not to_code or amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid parameters")

    # Find source holding
    r = await db.execute(select(Holding).where(Holding.fund_code == from_code))
    src = r.scalar_one_or_none()
    if not src:
        raise HTTPException(status_code=400, detail="Source fund not in holdings")
    if amount > src.buy_amount:
        amount = src.buy_amount

    # Parse date
    buy_date_str = str(conv.get("date", "2026-06-19"))
    try:
        conv_date = dt.fromisoformat(buy_date_str)
    except (ValueError, TypeError):
        conv_date = dt.today()
    before_3pm = conv.get("before_3pm", True)

    # Ensure target fund exists in DB
    r = await db.execute(select(Fund).where(Fund.code == to_code))
    to_fund = r.scalar_one_or_none()
    if not to_fund:
        # On-demand fetch
        all_funds = await fetch_fund_list(page=1, page_size=30000)
        found = next((f for f in all_funds if f["code"] == to_code), None)
        if not found:
            raise HTTPException(status_code=400, detail="Target fund not found")
        to_fund = Fund(
            code=found["code"], name=found["name"],
            fund_type=found.get("fund_type", "公募"),
            company=found.get("company", ""), nav_current=0, nav_history=[]
        )
        db.add(to_fund)
        await db.flush()
        detail = await fetch_fund_detail(to_code)
        if detail:
            to_fund.nav_current = detail.get("nav_current", 0)
            to_fund.nav_history = detail.get("nav_history", [])

    # Get target NAV
    to_nav = D(str(await find_nav_on_date(to_fund, conv_date, before_3pm)))
    if to_nav <= 0:
        to_nav = D(str(to_fund.nav_current or 1))

    # Reduce source holding proportionally
    ratio = amount / src.buy_amount
    src_shares_sold = src.current_shares * ratio
    src.current_shares -= src_shares_sold
    src.buy_amount -= amount
    if src.current_shares <= 0:
        await db.delete(src)
    else:
        src.current_shares = max(src.current_shares, D("0"))

    # Buy target: shares = amount / to_nav
    to_shares = amount / to_nav

    # Check if target already held — merge
    r = await db.execute(select(Holding).where(Holding.fund_code == to_code))
    existing = r.scalar_one_or_none()
    if existing:
        total_amt = existing.buy_amount + amount
        existing.buy_cost = (existing.buy_cost * existing.buy_amount + to_nav * amount) / total_amt
        existing.buy_amount = total_amt
        existing.current_shares += to_shares
        if conv_date < existing.buy_date:
            existing.buy_date = conv_date
    else:
        h = Holding(
            fund_code=to_code, buy_amount=amount, buy_cost=to_nav,
            buy_date=conv_date, current_shares=to_shares,
        )
        db.add(h)

    await db.flush()
    await db.commit()
    return APIResponse(data={"from": from_code, "to": to_code, "amount": float(amount)},
                       message=f"Converted ¥{float(amount):,.0f} from {from_code} to {to_code}")
