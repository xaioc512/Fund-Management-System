from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional, Any
from datetime import date, datetime


class DcaPlanCreate(BaseModel):
    fund_code: str
    fund_name: str = ""
    amount_per_period: float = 1000.0
    frequency: str = "monthly"
    next_date: date


class DcaPlanUpdate(BaseModel):
    amount_per_period: Optional[float] = None
    frequency: Optional[str] = None
    next_date: Optional[date] = None
    enabled: Optional[bool] = None


class DcaPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    fund_code: str
    fund_name: str
    amount_per_period: float
    frequency: str
    next_date: date
    enabled: bool
    total_invested: float
    execution_count: int
    created_at: Optional[datetime] = None

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)
