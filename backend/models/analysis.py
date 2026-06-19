import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import String, Text, Numeric, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base


class AgentAnalysis(Base):
    __tablename__ = "agent_analyses"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    article_ids: Mapped[list] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False
    )
    fund_code: Mapped[str] = mapped_column(
        String(6), nullable=False, index=True
    )
    sentiment: Mapped[str] = mapped_column(String(10), nullable=False)
    sentiment_score: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=True)
    volatility_estimate: Mapped[str] = mapped_column(String(50), nullable=True)
    reasoning: Mapped[str] = mapped_column(Text, nullable=True)
    raw_response: Mapped[dict] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
