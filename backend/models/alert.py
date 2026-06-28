import uuid
from datetime import datetime
from sqlalchemy import String, Float, Boolean, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base


class PriceAlert(Base):
    __tablename__ = "price_alerts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    fund_code: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    fund_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    threshold_pct: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
