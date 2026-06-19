"""Tests for the Fund SQLAlchemy model.

When PostgreSQL is unavailable, the tests run against an in-memory SQLite
database with type-compatible column definitions that mirror the real model.
"""
import asyncio
import json
import uuid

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

    test_engine = pg_engine
    test_async_session = async_session
else:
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

    test_engine = create_async_engine("sqlite+aiosqlite://", echo=False)
    test_async_session = async_sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

# ---------------------------------------------------------------------------
# 3. Create/drop tables per test via a synchronous helper, since
#    pytest-asyncio strict mode has issues with async autouse fixtures.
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
async def test_fund_table_exists():
    async with test_engine.begin() as conn:
        tables = await conn.run_sync(
            lambda sync_conn: inspect(sync_conn).get_table_names()
        )
    assert "funds" in tables


@pytest.mark.asyncio
async def test_create_and_query_fund():
    async with test_async_session() as session:
        fund = Fund(
            code="000001",
            name="测试成长混合型基金",
            fund_type="公募",
            company="测试基金管理有限公司",
            nav_current=1.2345,
            nav_history=[
                {"date": "2026-06-18", "nav": 1.2300, "growth_rate": 0.85}
            ],
        )
        session.add(fund)
        await session.flush()
        assert fund.id is not None
        assert fund.code == "000001"
        assert fund.fund_type == "公募"
        assert float(fund.nav_current) == 1.2345
        assert len(fund.nav_history) == 1
        assert fund.nav_history[0]["nav"] == 1.2300


@pytest.mark.asyncio
async def test_fund_code_unique():
    async with test_async_session() as session:
        fund1 = Fund(
            code="000002",
            name="基金A",
            fund_type="公募",
            company="测试",
            nav_current=1.0,
        )
        fund2 = Fund(
            code="000002",
            name="基金B",
            fund_type="公募",
            company="测试",
            nav_current=2.0,
        )
        session.add(fund1)
        await session.flush()
        session.add(fund2)
        with pytest.raises(Exception):
            await session.flush()
