from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional, List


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


class FundDetail(FundOut):
    nav_history: List[NavHistory] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class FundListOut(BaseModel):
    items: List[FundOut]
    total: int
    page: int
    page_size: int
