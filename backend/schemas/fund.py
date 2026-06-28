from pydantic import BaseModel, ConfigDict, field_validator
from datetime import datetime
from typing import Optional, List, Any


class NavHistory(BaseModel):
    date: str
    nav: float
    growth_rate: Optional[float] = None


class FundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    code: str
    name: str
    fund_type: str
    company: Optional[str] = None
    nav_current: float
    nav_estimate: Optional[float] = None

    @field_validator('id', mode='before')
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)


class FundDetail(FundOut):
    nav_history: List[NavHistory] = []
    period_returns: Optional[dict] = None
    top_stocks: Optional[list] = None
    stock_ratio_history: Optional[list] = None
    rank_info: Optional[dict] = None
    fund_manager: Optional[dict] = None
    asset_allocation: Optional[dict] = None


class FundListOut(BaseModel):
    items: List[FundOut]
    total: int
    page: int
    page_size: int
