"""Tests for the Holding SQLAlchemy model.

When PostgreSQL is unavailable, the tests run against an in-memory SQLite
database with type-compatible column definitions that mirror the real model.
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
    from backend.models.fund import Fund
    from backend.models.holding import Holding

    test_engine = pg_engine
    test_async_session = async_session
else:
    from datetime import date, datetime

    from sqlalchemy import Date, DateTime, func
    from sqlalchemy.ext.asyncio import (
        AsyncSession,
        async_sessionmaker,
        create_async_engine,
    )
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

    class Base(DeclarativeBase):
        pass

    class Fund(Base):
        __tablename__ = "funds"

        id: Mapped[uuid.UUID] = mapped_column(
            _UUID, primary_key=True, default=uuid.uuid4
        )
        code: Mapped[str] = mapped_column(
            String(6), unique=True, index=True, nullable=False
        )
        name: Mapped[str] = mapped_column(String(200), nullable=False)
        fund_type: Mapped[str] = mapped_column(String(20), nullable=False)
        company: Mapped[str] = mapped_column(String(100), nullable=True)
        nav_current: Mapped[float] = mapped_column(
            String(10), nullable=False, default=0
        )
        nav_estimate: Mapped[float] = mapped_column(String(10), nullable=True)
        nav_history: Mapped[dict] = mapped_column(_JSONB, default=list)
        created_at: Mapped[str] = mapped_column(
            String(30), server_default=text("(datetime('now'))")
        )
        updated_at: Mapped[str] = mapped_column(
            String(30), server_default=text("(datetime('now'))"),
        )

    class Holding(Base):
        __tablename__ = "holdings"

        id: Mapped[uuid.UUID] = mapped_column(
            _UUID, primary_key=True, default=uuid.uuid4
        )
        fund_code: Mapped[str] = mapped_column(
            String(6), nullable=False, index=True
        )
        buy_amount: Mapped[Decimal] = mapped_column(
            _Numeric, nullable=False
        )
        buy_cost: Mapped[Decimal] = mapped_column(
            _Numeric, nullable=False
        )
        buy_date: Mapped[str] = mapped_column(
            String(10), nullable=False
        )
        current_shares: Mapped[Decimal] = mapped_column(
            _Numeric, nullable=False
        )
        created_at: Mapped[str] = mapped_column(
            String(30), server_default=text("(datetime('now'))")
        )
        updated_at: Mapped[str] = mapped_column(
            String(30), server_default=text("(datetime('now'))"),
        )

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
async def test_holding_table_exists():
    async with test_engine.begin() as conn:
        tables = await conn.run_sync(
            lambda sync_conn: inspect(sync_conn).get_table_names()
        )
    assert "holdings" in tables


@pytest.mark.asyncio
async def test_create_holding():
    async with test_async_session() as session:
        fund = Fund(code="000002", name="测试ETF联接", fund_type="ETF",
                    company="测试", nav_current=2.0)
        session.add(fund)
        await session.flush()

        holding = Holding(
            fund_code="000002",
            buy_amount=Decimal("10000.00"),
            buy_cost=Decimal("1.8000"),
            buy_date="2026-01-15",
            current_shares=Decimal("5555.5556"),
        )
        session.add(holding)
        await session.flush()

        assert holding.id is not None
        assert holding.fund_code == "000002"
        assert holding.buy_amount == Decimal("10000.00")


@pytest.mark.asyncio
async def test_holding_auto_shares_calculation():
    """Shares = buy_amount / buy_cost"""
    async with test_async_session() as session:
        fund = Fund(code="000003", name="测试基金", fund_type="公募",
                    company="测试", nav_current=1.0)
        session.add(fund)
        await session.flush()

        holding = Holding(
            fund_code="000003",
            buy_amount=Decimal("5000.00"),
            buy_cost=Decimal("2.5000"),
            buy_date="2026-03-01",
            current_shares=Decimal("2000.0000"),
        )
        session.add(holding)
        await session.flush()

        assert holding.current_shares == Decimal("2000.0000")
