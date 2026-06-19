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
