from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional, Any
from datetime import datetime


class ProfileParseRequest(BaseModel):
    text: str


class ProfileParseResponse(BaseModel):
    risk_tolerance: str
    investment_style: str
    preferred_sectors: list[str]
    max_single_position_pct: float
    investment_horizon: str
    confidence_note: str = ""  # AI explains how it interpreted the text


class UserProfileUpdate(BaseModel):
    risk_tolerance: Optional[str] = None
    investment_style: Optional[str] = None
    preferred_sectors: Optional[list[str]] = None
    max_single_position_pct: Optional[float] = None
    investment_horizon: Optional[str] = None


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    risk_tolerance: str
    investment_style: str
    preferred_sectors: list[str]
    max_single_position_pct: float
    investment_horizon: str
    updated_at: Optional[datetime] = None

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: Any) -> str:
        return str(v)
