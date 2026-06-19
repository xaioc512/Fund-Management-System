import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import String, Numeric, Date, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base


class Holding(Base):
    __tablename__ = "holdings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    fund_code: Mapped[str] = mapped_column(
        String(6), nullable=False, index=True
    )
    buy_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), nullable=False
    )
    buy_cost: Mapped[Decimal] = mapped_column(
        Numeric(10, 4), nullable=False
    )
    buy_date: Mapped[date] = mapped_column(Date, nullable=False)
    current_shares: Mapped[Decimal] = mapped_column(
        Numeric(15, 4), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
