from pydantic import BaseModel, ConfigDict, field_validator
from datetime import datetime
from typing import Optional, List, Any


class NewsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    content: str
    source: Optional[str] = None
    source_url: Optional[str] = None
    published_at: Optional[datetime] = None
    sectors: List[str] = []
    matched_funds: List[str] = []

    @field_validator('id', mode='before')
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)


class NewsListOut(BaseModel):
    items: List[NewsOut]
    total: int
    page: int
    page_size: int


class SectorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    keywords: List[str] = []

    @field_validator('id', mode='before')
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)
