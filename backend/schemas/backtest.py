from pydantic import BaseModel
from datetime import date


class BacktestRequest(BaseModel):
    fund_code: str
    amount_per_period: float = 1000.0
    frequency: str = "monthly"  # daily | weekly | monthly
    start_date: date
    end_date: date
    weekday: int = 0  # 0=Mon for weekly
    month_day: int = 1  # 1-28 for monthly
