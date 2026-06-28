import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base


class Fund(Base):
    __tablename__ = "funds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(
        String(6), unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    fund_type: Mapped[str] = mapped_column(String(20), nullable=False)
    company: Mapped[str] = mapped_column(String(100), nullable=True)
    nav_current: Mapped[float] = mapped_column(
        Numeric(10, 4), nullable=False, default=0
    )
    nav_estimate: Mapped[float] = mapped_column(Numeric(10, 4), nullable=True)
    nav_history: Mapped[dict] = mapped_column(JSONB, default=list)
    period_returns: Mapped[dict] = mapped_column(JSONB, nullable=True)
    top_stocks: Mapped[dict] = mapped_column(JSONB, nullable=True)
    stock_ratio_history: Mapped[dict] = mapped_column(JSONB, nullable=True)
    rank_info: Mapped[dict] = mapped_column(JSONB, nullable=True)
    fund_manager: Mapped[dict] = mapped_column(JSONB, nullable=True)
    asset_allocation: Mapped[dict] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
