from datetime import date, timedelta
from decimal import Decimal as D
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.database import get_db
from backend.models.dca_plan import DcaPlan
from backend.models.holding import Holding
from backend.models.fund import Fund
from backend.schemas.dca_plan import DcaPlanCreate, DcaPlanUpdate, DcaPlanOut
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/dca", tags=["dca"])


def _next_date_after(current: date, freq: str) -> date:
    """Calculate next investment date after current."""
    if freq == "daily":
        return current + timedelta(days=1)
    elif freq == "weekly":
        return current + timedelta(days=7)
    else:  # monthly
        m = current.month + 1
        y = current.year
        if m > 12:
            m = 1
            y += 1
        d = min(current.day, 28)
        try:
            return date(y, m, d)
        except ValueError:
            return date(y, m, 28)


@router.get("")
async def list_plans(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(DcaPlan).order_by(DcaPlan.created_at.desc()))
    plans = result.scalars().all()
    # Compute overdue status
    out = []
    today = date.today()
    for p in plans:
        d = DcaPlanOut.model_validate(p).model_dump()
        d["overdue"] = p.next_date <= today if p.enabled else False
        out.append(d)
    return APIResponse(data=out)


@router.post("", status_code=201)
async def create_plan(body: DcaPlanCreate, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(DcaPlan).where(DcaPlan.fund_code == body.fund_code))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="DCA plan already exists for this fund")
    plan = DcaPlan(**body.model_dump())
    db.add(plan)
    await db.flush()
    return APIResponse(data=DcaPlanOut.model_validate(plan).model_dump(), message="created")


@router.put("/{plan_id}")
async def update_plan(plan_id: str, body: DcaPlanUpdate, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(DcaPlan).where(DcaPlan.id == plan_id))
    plan = r.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(plan, k, v)
    await db.flush()
    return APIResponse(data=DcaPlanOut.model_validate(plan).model_dump(), message="updated")


@router.delete("/{plan_id}")
async def delete_plan(plan_id: str, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(DcaPlan).where(DcaPlan.id == plan_id))
    plan = r.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    await db.delete(plan)
    await db.flush()
    return APIResponse(message="deleted")


@router.post("/{plan_id}/execute")
async def execute_plan(plan_id: str, db: AsyncSession = Depends(get_db)):
    """Execute one DCA purchase: add to holdings at current NAV and advance next_date."""
    r = await db.execute(select(DcaPlan).where(DcaPlan.id == plan_id))
    plan = r.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    if not plan.enabled:
        raise HTTPException(status_code=400, detail="Plan is disabled")

    # Get fund NAV
    fr = await db.execute(select(Fund).where(Fund.code == plan.fund_code))
    fund = fr.scalar_one_or_none()
    nav = D(str(fund.nav_current or fund.nav_estimate or 1))
    if nav <= 0:
        raise HTTPException(status_code=400, detail="Fund NAV not available")

    amount = D(str(plan.amount_per_period))
    shares = amount / nav

    # Find or create holding
    hr = await db.execute(select(Holding).where(Holding.fund_code == plan.fund_code))
    holding = hr.scalar_one_or_none()

    today = date.today()
    if holding:
        total_amt = holding.buy_amount + amount
        holding.buy_cost = (holding.buy_cost * holding.buy_amount + nav * amount) / total_amt
        holding.buy_amount = total_amt
        holding.current_shares += shares
    else:
        holding = Holding(
            fund_code=plan.fund_code, buy_amount=amount, buy_cost=nav,
            buy_date=today, current_shares=shares,
        )
        db.add(holding)

    # Update plan
    plan.total_invested += float(amount)
    plan.execution_count += 1  # type: ignore
    plan.next_date = _next_date_after(plan.next_date, plan.frequency)

    await db.flush()
    return APIResponse(data={
        "plan": DcaPlanOut.model_validate(plan).model_dump(),
        "nav": float(nav),
        "shares_bought": float(shares),
        "amount": float(amount),
        "fund_name": plan.fund_name,
    }, message=f"定投执行: ¥{float(amount):,.0f} @ NAV {float(nav):.4f}")
