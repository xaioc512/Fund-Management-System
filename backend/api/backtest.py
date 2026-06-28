from fastapi import APIRouter, HTTPException
from backend.schemas.backtest import BacktestRequest
from backend.schemas.common import APIResponse
from backend.services.backtest import run_backtest

router = APIRouter(prefix="/api/backtest", tags=["backtest"])


@router.post("")
async def backtest(body: BacktestRequest):
    result = await run_backtest(
        fund_code=body.fund_code,
        amount_per_period=body.amount_per_period,
        frequency=body.frequency,
        start_date=body.start_date,
        end_date=body.end_date,
        weekday=body.weekday,
        month_day=body.month_day,
    )
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse(data=result)
