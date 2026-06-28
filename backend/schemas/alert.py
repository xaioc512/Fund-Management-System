from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional, Any
from datetime import datetime


class AlertCreate(BaseModel):
    fund_code: str
    fund_name: str = ""
    threshold_pct: float = 3.0


class AlertUpdate(BaseModel):
    threshold_pct: Optional[float] = None
    enabled: Optional[bool] = None


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    fund_code: str
    fund_name: str
    threshold_pct: float
    enabled: bool
    last_triggered_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)
