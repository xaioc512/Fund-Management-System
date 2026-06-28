import uuid
from datetime import datetime
from sqlalchemy import String, Float, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    risk_tolerance: Mapped[str] = mapped_column(
        String(20), nullable=False, default="moderate"
    )  # conservative / moderate / aggressive
    investment_style: Mapped[str] = mapped_column(
        String(20), nullable=False, default="balanced"
    )  # growth / value / dividend / balanced
    preferred_sectors: Mapped[list] = mapped_column(
        ARRAY(String), default=list
    )  # e.g. ["科技", "新能源", "消费"]
    max_single_position_pct: Mapped[float] = mapped_column(
        Float, nullable=False, default=30.0
    )
    investment_horizon: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium"
    )  # short / medium / long
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
