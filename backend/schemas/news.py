from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional, List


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


class NewsListOut(BaseModel):
    items: List[NewsOut]
    total: int
    page: int
    page_size: int


class SectorOut(BaseModel):
    id: str
    name: str
    keywords: List[str] = []
