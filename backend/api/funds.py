from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from backend.database import get_db
from backend.models.fund import Fund
from backend.schemas.fund import FundOut, FundDetail, FundListOut
from backend.schemas.common import APIResponse
from typing import Optional

router = APIRouter(prefix="/api/funds", tags=["funds"])


@router.get("")
async def list_funds(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    fund_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Fund)
    count_q = select(func.count(Fund.id))

    if search:
        filter_clause = (Fund.name.ilike(f"%{search}%")) | (Fund.code == search)
        query = query.where(filter_clause)
        count_q = count_q.where(filter_clause)
    if fund_type:
        query = query.where(Fund.fund_type == fund_type)
        count_q = count_q.where(Fund.fund_type == fund_type)

    total = (await db.execute(count_q)).scalar()
    offset = (page - 1) * page_size
    result = await db.execute(query.offset(offset).limit(page_size))
    funds = result.scalars().all()

    return APIResponse(
        data=FundListOut(
            items=[FundOut.model_validate(f) for f in funds],
            total=total or 0,
            page=page,
            page_size=page_size,
        ).model_dump()
    )


@router.get("/{code}")
async def get_fund(code: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Fund).where(Fund.code == code))
    fund = result.scalar_one_or_none()
    if not fund:
        raise HTTPException(status_code=404, detail=f"Fund {code} not found")
    return APIResponse(data=FundDetail.model_validate(fund).model_dump())
