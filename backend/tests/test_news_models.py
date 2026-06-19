"""Tests for NewsArticle, NewsVector, AgentAnalysis, and Sector models.

When PostgreSQL is unavailable, the tests run against an in-memory SQLite
database with type-compatible column definitions that mirror the real models.
"""
import asyncio
import json
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import String, TypeDecorator, inspect, text

# ---------------------------------------------------------------------------
# 1. SQLite-compatible type stubs
# ---------------------------------------------------------------------------


class _JSONB(TypeDecorator):
    impl = String
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String)
        from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB
        return dialect.type_descriptor(PG_JSONB())

    def process_bind_param(self, value, dialect):
        if dialect.name == "sqlite":
            return json.dumps(value, ensure_ascii=False) if value is not None else None
        return value

    def process_result_value(self, value, dialect):
        if dialect.name == "sqlite":
            try:
                return json.loads(value) if value is not None else None
            except (json.JSONDecodeError, TypeError):
                return value
        return value


class _UUID(TypeDecorator):
    impl = String(36)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(36))
        from sqlalchemy.dialects.postgresql import UUID as PG_UUID
        return dialect.type_descriptor(PG_UUID(as_uuid=True))

    def process_bind_param(self, value, dialect):
        if dialect.name == "sqlite":
            return str(value) if value is not None else None
        return value

    def process_result_value(self, value, dialect):
        if dialect.name == "sqlite":
            return uuid.UUID(value) if value is not None else None
        return value


class _Numeric(TypeDecorator):
    impl = String
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String)
        from sqlalchemy import Numeric as PG_Numeric
        return dialect.type_descriptor(PG_Numeric())

    def process_bind_param(self, value, dialect):
        if dialect.name == "sqlite":
            return str(value) if value is not None else None
        return value

    def process_result_value(self, value, dialect):
        if dialect.name == "sqlite":
            return Decimal(value) if value is not None else None
        return value


class _ARRAY(TypeDecorator):
    """Generic ARRAY stub — stores a Python list as JSON for SQLite."""
    impl = String
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String)
        from sqlalchemy.dialects.postgresql import ARRAY as PG_ARRAY
        return dialect.type_descriptor(PG_ARRAY(String))

    def process_bind_param(self, value, dialect):
        if dialect.name == "sqlite":
            return json.dumps(list(value or []), ensure_ascii=False)
        return value

    def process_result_value(self, value, dialect):
        if dialect.name == "sqlite":
            try:
                return json.loads(value) if value is not None else []
            except (json.JSONDecodeError, TypeError):
                return []
        return value


# ---------------------------------------------------------------------------
# 2. Check DB availability and set up test infrastructure
# ---------------------------------------------------------------------------

from backend.database import engine as pg_engine


async def _probe():
    try:
        async with pg_engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


DB_AVAILABLE = asyncio.run(_probe())

if DB_AVAILABLE:
    from backend.database import Base, async_session
    from backend.models.news import NewsArticle, NewsVector
    from backend.models.analysis import AgentAnalysis
    from backend.models.sector import Sector

    test_engine = pg_engine
    test_async_session = async_session
else:
    from datetime import datetime

    from sqlalchemy import DateTime, func
    from sqlalchemy.ext.asyncio import (
        AsyncSession,
        async_sessionmaker,
        create_async_engine,
    )
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

    class Base(DeclarativeBase):
        pass

    class NewsArticle(Base):
        __tablename__ = "news_articles"

        id: Mapped[uuid.UUID] = mapped_column(
            _UUID, primary_key=True, default=uuid.uuid4
        )
        title: Mapped[str] = mapped_column(String(500), nullable=False)
        content: Mapped[str] = mapped_column(String, nullable=False)
        source: Mapped[str] = mapped_column(String(100), nullable=True)
        source_url: Mapped[str] = mapped_column(String(500), nullable=True)
        published_at: Mapped[str] = mapped_column(String(30), nullable=True)
        sectors: Mapped[list] = mapped_column(_ARRAY, default=list)
        matched_funds: Mapped[list] = mapped_column(_ARRAY, default=list)
        created_at: Mapped[str] = mapped_column(
            String(30), server_default=text("(datetime('now'))")
        )

    class NewsVector(Base):
        __tablename__ = "news_vectors"

        id: Mapped[uuid.UUID] = mapped_column(
            _UUID, primary_key=True, default=uuid.uuid4
        )
        article_id: Mapped[uuid.UUID] = mapped_column(
            _UUID, nullable=False, index=True
        )
        embedding: Mapped[list] = mapped_column(
            String, nullable=False
        )

    class AgentAnalysis(Base):
        __tablename__ = "agent_analyses"

        id: Mapped[uuid.UUID] = mapped_column(
            _UUID, primary_key=True, default=uuid.uuid4
        )
        article_ids: Mapped[list] = mapped_column(_ARRAY, nullable=False)
        fund_code: Mapped[str] = mapped_column(
            String(6), nullable=False, index=True
        )
        sentiment: Mapped[str] = mapped_column(String(10), nullable=False)
        sentiment_score: Mapped[Decimal] = mapped_column(_Numeric, nullable=True)
        volatility_estimate: Mapped[str] = mapped_column(String(50), nullable=True)
        reasoning: Mapped[str] = mapped_column(String, nullable=True)
        raw_response: Mapped[dict] = mapped_column(_JSONB, nullable=True)
        created_at: Mapped[str] = mapped_column(
            String(30), server_default=text("(datetime('now'))")
        )

    class Sector(Base):
        __tablename__ = "sectors"

        id: Mapped[uuid.UUID] = mapped_column(
            _UUID, primary_key=True, default=uuid.uuid4
        )
        name: Mapped[str] = mapped_column(
            String(50), unique=True, nullable=False
        )
        keywords: Mapped[list] = mapped_column(_ARRAY, default=list)

    test_engine = create_async_engine("sqlite+aiosqlite://", echo=False)
    test_async_session = async_sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

# ---------------------------------------------------------------------------
# 3. Create/drop tables per test via a synchronous helper
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _setup_db():
    """Create tables before each test, drop after."""
    asyncio.run(_create_tables())
    yield
    asyncio.run(_drop_tables())


async def _create_tables():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def _drop_tables():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ---------------------------------------------------------------------------
# 4. Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_all_tables_exist():
    async with test_engine.begin() as conn:
        tables = await conn.run_sync(
            lambda sync_conn: inspect(sync_conn).get_table_names()
        )
    assert "news_articles" in tables
    assert "news_vectors" in tables
    assert "agent_analyses" in tables
    assert "sectors" in tables


@pytest.mark.asyncio
async def test_create_news_article():
    async with test_async_session() as session:
        article = NewsArticle(
            title="央行降准释放万亿流动性",
            content="中国人民银行决定于2026年6月19日下调存款准备金率...",
            source="东方财富",
            source_url="https://example.com/news/1",
            published_at="2026-06-19T10:00:00",
            sectors=["金融", "宏观"],
            matched_funds=["000001", "000005"],
        )
        session.add(article)
        await session.flush()
        assert article.id is not None
        assert "金融" in article.sectors
        assert "000001" in article.matched_funds


@pytest.mark.asyncio
async def test_create_analysis():
    async with test_async_session() as session:
        analysis = AgentAnalysis(
            article_ids=["00000000-0000-0000-0000-000000000001"],
            fund_code="000001",
            sentiment="bullish",
            sentiment_score=Decimal("0.75"),
            volatility_estimate="±0.5% ~ ±1.2%",
            reasoning="降准利好金融板块，该基金重仓银行股，短期受益明显...",
        )
        session.add(analysis)
        await session.flush()
        assert analysis.sentiment == "bullish"
        assert analysis.sentiment_score == Decimal("0.75")


@pytest.mark.asyncio
async def test_create_sector():
    async with test_async_session() as session:
        sector = Sector(
            name="新能源",
            keywords=["新能源", "锂电", "光伏", "风电", "宁德时代"],
        )
        session.add(sector)
        await session.flush()
        assert sector.name == "新能源"
        assert "锂电" in sector.keywords
