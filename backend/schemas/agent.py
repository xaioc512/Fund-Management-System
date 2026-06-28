from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional, Any
from datetime import datetime


class AnalyzeRequest(BaseModel):
    article_ids: list[str]
    fund_code: str = ""


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    article_ids: list[str]
    fund_code: str
    sentiment: str
    sentiment_score: float
    volatility_estimate: str
    reasoning: str
    raw_response: Optional[dict] = None
    article_titles: Optional[list[str]] = None
    created_at: Optional[datetime] = None

    @field_validator('id', mode='before')
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)


class AnalysisListOut(BaseModel):
    items: list[AnalysisOut]
    total: int
    page: int
    page_size: int
