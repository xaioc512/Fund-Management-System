import uuid
from datetime import datetime, date
from sqlalchemy import String, Float, Boolean, Date, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base


class DcaPlan(Base):
    __tablename__ = "dca_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    fund_code: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    fund_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    amount_per_period: Mapped[float] = mapped_column(Float, nullable=False, default=1000.0)
    frequency: Mapped[str] = mapped_column(String(10), nullable=False, default="monthly")  # daily/weekly/monthly
    next_date: Mapped[date] = mapped_column(Date, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    total_invested: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    execution_count: Mapped[int] = mapped_column(Float, nullable=False, default=0)  # type: ignore
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
