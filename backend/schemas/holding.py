from pydantic import BaseModel, ConfigDict, field_validator
from decimal import Decimal
from datetime import date, datetime
from typing import Optional, Any


class HoldingCreate(BaseModel):
    fund_code: str
    buy_amount: Decimal
    buy_cost: Decimal
    buy_date: date
    current_shares: Optional[Decimal] = None


class HoldingUpdate(BaseModel):
    buy_amount: Optional[Decimal] = None
    buy_cost: Optional[Decimal] = None
    buy_date: Optional[date] = None
    current_shares: Optional[Decimal] = None


class HoldingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    fund_code: str
    fund_name: Optional[str] = None
    buy_amount: Decimal
    buy_cost: Decimal
    buy_date: date
    current_shares: Decimal
    current_value: Optional[float] = None
    profit_loss: Optional[float] = None
    profit_loss_pct: Optional[float] = None
    today_change_pct: Optional[float] = None

    @field_validator('id', mode='before')
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)


class HoldingSummary(BaseModel):
    total_assets: float
    total_cost: Decimal
    total_pl: float
    total_pl_pct: float
    today_pl: float
    holding_count: int
    holdings: list[HoldingOut]
