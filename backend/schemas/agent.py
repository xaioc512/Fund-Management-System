from pydantic import BaseModel, ConfigDict
from typing import Optional
from datetime import datetime


class AnalyzeRequest(BaseModel):
    article_ids: list[str]
    fund_code: str


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    article_ids: list[str]
    fund_code: str
    sentiment: str
    sentiment_score: float
    volatility_estimate: str
    reasoning: str
    created_at: Optional[datetime] = None


class AnalysisListOut(BaseModel):
    items: list[AnalysisOut]
    total: int
    page: int
    page_size: int
