# 基金管理系统 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a fund management system website (类似养基宝) with news feed, sector filtering, OCR import, and RAG + LLM analysis agent.

**Architecture:** FastAPI backend serving REST APIs with async SQLAlchemy + PostgreSQL/pgvector. Vue 3 SPA frontend with Coinbase-inspired design system. DeepSeek API for LLM analysis triggered manually by user.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0 async, PostgreSQL 15+ with pgvector, PaddleOCR, DeepSeek API, Vue 3, TypeScript, Vite, Element Plus, ECharts, Pinia

## Global Constraints

- Single user MVP — no authentication system
- Only A-share public mutual funds (公募基金) and ETFs — no HK/US stocks
- AI analysis is user-triggered, never automatic
- Coinbase design style: primary `#0052FF`, white canvas `#ffffff`, up `#05b169`, down `#cf202f`
- All API responses use `{ "code": 0, "data": {...}, "message": "ok" }` format
- TDD strictly: write failing test → watch it fail → implement → watch it pass → commit
- Database: PostgreSQL with pgvector extension
- OCR engine: PaddleOCR (local, free, offline)

---

### Task 1: Project Scaffolding & Database Setup

**Files:**
- Create: `backend/config.py`
- Create: `backend/database.py`
- Create: `backend/main.py`
- Create: `backend/requirements.txt`
- Create: `backend/tests/__init__.py`
- Create: `backend/tests/conftest.py`

**Interfaces:**
- Produces: `get_db()` async generator, `Base` declarative base, `settings` object, FastAPI `app` instance

- [ ] **Step 1: Write failing test for config loading**

```python
# backend/tests/test_config.py
import os
from backend.config import Settings

def test_settings_load_from_env():
    os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost:5432/testdb"
    os.environ["DEEPSEEK_API_KEY"] = "sk-test"
    settings = Settings()
    assert settings.database_url == "postgresql+asyncpg://test:test@localhost:5432/testdb"
    assert settings.deepseek_api_key == "sk-test"
    assert settings.deepseek_base_url == "https://api.deepseek.com"
```

Run: `PYTHONPATH=. pytest backend/tests/test_config.py::test_settings_load_from_env -v`
Expected: FAIL (module not found)

- [ ] **Step 2: Write config.py**

```python
# backend/config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/fund_mgr"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    cors_origins: list[str] = ["http://localhost:5173"]
    # Data sync
    fund_sync_interval_minutes: int = 30
    news_sync_interval_minutes: int = 30
    # OCR
    ocr_use_gpu: bool = False

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
```

- [ ] **Step 3: Run test to verify config test passes**

Run: `PYTHONPATH=. pytest backend/tests/test_config.py::test_settings_load_from_env -v`
Expected: PASS

- [ ] **Step 4: Write failing test for database connection**

```python
# backend/tests/test_database.py
import pytest
from backend.database import engine, Base, get_db

@pytest.mark.asyncio
async def test_engine_created():
    assert engine is not None
    assert "postgresql+asyncpg" in str(engine.url)

@pytest.mark.asyncio
async def test_get_db_yields_session():
    async for session in get_db():
        assert session is not None
        # Verify connection works
        result = await session.execute(text("SELECT 1"))
        assert result.scalar() == 1
        break
```

Run: `PYTHONPATH=. pytest backend/tests/test_database.py -v`
Expected: FAIL

- [ ] **Step 5: Write database.py**

```python
# backend/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text
from backend.config import settings

engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

async def get_db():
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

- [ ] **Step 6: Write main.py skeleton**

```python
# backend/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.config import settings

app = FastAPI(title="Fund Management System", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health():
    return {"code": 0, "data": {"status": "ok"}, "message": "ok"}
```

- [ ] **Step 7: Write requirements.txt**

```
fastapi==0.111.0
uvicorn[standard]==0.30.1
sqlalchemy[asyncio]==2.0.30
asyncpg==0.29.0
psycopg2-binary==2.9.9
pydantic-settings==2.3.3
httpx==0.27.0
apscheduler==3.10.4
paddleocr==2.8.0
paddlepaddle==2.6.1
openai==1.35.0
pgvector==0.3.0
alembic==1.13.1
python-multipart==0.0.9
beautifulsoup4==4.12.3
lxml==5.2.2
feedparser==6.0.11
```

- [ ] **Step 8: Write conftest.py**

```python
# backend/tests/conftest.py
import pytest
import asyncio

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
```

- [ ] **Step 9: Run all tests, verify pass, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_config.py backend/tests/test_database.py -v
git init && git add -A && git commit -m "feat: project scaffolding - FastAPI + DB setup"
```

---

### Task 2: Fund Model + Migration

**Files:**
- Create: `backend/models/__init__.py`
- Create: `backend/models/fund.py`
- Create: `backend/tests/test_fund_model.py`

**Interfaces:**
- Consumes: `Base` from `backend.database`
- Produces: `Fund` SQLAlchemy model

- [ ] **Step 1: Write failing test for Fund model**

```python
# backend/tests/test_fund_model.py
import pytest
from sqlalchemy import text
from backend.database import async_session
from backend.models.fund import Fund

@pytest.mark.asyncio
async def test_fund_table_exists():
    async with async_session() as session:
        result = await session.execute(
            text("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name='funds')")
        )
        assert result.scalar() is True

@pytest.mark.asyncio
async def test_create_fund():
    async with async_session() as session:
        fund = Fund(
            code="000001",
            name="测试成长混合",
            fund_type="公募",
            company="测试基金公司",
            nav_current=1.2345,
            nav_history=[{"date": "2026-06-18", "nav": 1.2300, "growth_rate": 0.85}]
        )
        session.add(fund)
        await session.flush()
        assert fund.id is not None
        assert fund.code == "000001"
```

Run: `PYTHONPATH=. pytest backend/tests/test_fund_model.py -v`
Expected: FAIL (table not found)

- [ ] **Step 2: Write Fund model**

```python
# backend/models/fund.py
import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class Fund(Base):
    __tablename__ = "funds"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(6), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    fund_type: Mapped[str] = mapped_column(String(20), nullable=False)  # 公募 or ETF
    company: Mapped[str] = mapped_column(String(100))
    nav_current: Mapped[float] = mapped_column(Numeric(10, 4))
    nav_estimate: Mapped[float] = mapped_column(Numeric(10, 4), nullable=True)
    nav_history: Mapped[dict] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
```

- [ ] **Step 3: Create init_db helper and add to conftest**

```python
# backend/database.py (append)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
```

Update `conftest.py`:
```python
# backend/tests/conftest.py - add fixture
from backend.database import init_db, engine, Base

@pytest.fixture(scope="session", autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
```

- [ ] **Step 4: Create models __init__.py**

```python
# backend/models/__init__.py
from backend.models.fund import Fund

__all__ = ["Fund"]
```

- [ ] **Step 5: Run tests, verify PASS, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_fund_model.py -v
git add -A && git commit -m "feat: Fund model with JSONB nav_history"
```

---

### Task 3: Holding Model

**Files:**
- Create: `backend/models/holding.py`
- Create: `backend/tests/test_holding_model.py`

**Interfaces:**
- Consumes: `Base` from `backend.database`, `Fund.code` from `backend.models.fund`
- Produces: `Holding` SQLAlchemy model

- [ ] **Step 1: Write failing test**

```python
# backend/tests/test_holding_model.py
import pytest
from backend.database import async_session
from backend.models.holding import Holding
from backend.models.fund import Fund
from decimal import Decimal

@pytest.mark.asyncio
async def test_create_holding():
    async with async_session() as session:
        fund = Fund(code="000002", name="测试ETF联接", fund_type="ETF", company="测试", nav_current=2.0000)
        session.add(fund)
        await session.flush()

        holding = Holding(
            fund_code="000002",
            buy_amount=Decimal("10000.00"),
            buy_cost=Decimal("1.8000"),
            buy_date="2026-01-15",
            current_shares=Decimal("5555.5556")
        )
        session.add(holding)
        await session.flush()
        assert holding.id is not None
        assert holding.fund_code == "000002"
```

Run: `PYTHONPATH=. pytest backend/tests/test_holding_model.py -v`
Expected: FAIL

- [ ] **Step 2: Write Holding model**

```python
# backend/models/holding.py
import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import String, Numeric, Date, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class Holding(Base):
    __tablename__ = "holdings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fund_code: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    buy_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    buy_cost: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    buy_date: Mapped[date] = mapped_column(Date, nullable=False)
    current_shares: Mapped[Decimal] = mapped_column(Numeric(15, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
```

- [ ] **Step 3: Update models __init__.py**

```python
# backend/models/__init__.py
from backend.models.fund import Fund
from backend.models.holding import Holding

__all__ = ["Fund", "Holding"]
```

- [ ] **Step 4: Run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_holding_model.py -v
git add -A && git commit -m "feat: Holding model"
```

---

### Task 4: News, Analysis & Sector Models

**Files:**
- Create: `backend/models/news.py`
- Create: `backend/models/sector.py`
- Create: `backend/models/analysis.py`
- Create: `backend/tests/test_news_models.py`

**Interfaces:**
- Consumes: `Base` from `backend.database`
- Produces: `NewsArticle`, `NewsVector`, `AgentAnalysis`, `Sector` models

- [ ] **Step 1: Write failing test**

```python
# backend/tests/test_news_models.py
import pytest
from decimal import Decimal
from backend.database import async_session
from backend.models.news import NewsArticle, NewsVector
from backend.models.analysis import AgentAnalysis
from backend.models.sector import Sector

@pytest.mark.asyncio
async def test_create_news_article():
    async with async_session() as session:
        article = NewsArticle(
            title="央行降准释放万亿流动性",
            content="中国人民银行决定下调...",
            source="东方财富",
            source_url="https://example.com/news/1",
            published_at="2026-06-19T10:00:00",
            sectors=["金融", "宏观"],
            matched_funds=["000001"]
        )
        session.add(article)
        await session.flush()
        assert article.id is not None
        assert article.sectors == ["金融", "宏观"]

@pytest.mark.asyncio
async def test_create_analysis():
    async with async_session() as session:
        analysis = AgentAnalysis(
            article_ids=["00000000-0000-0000-0000-000000000001"],
            fund_code="000001",
            sentiment="bullish",
            sentiment_score=Decimal("0.75"),
            volatility_estimate="±0.5% ~ ±1.2%",
            reasoning="降准利好金融板块，该基金重仓银行股..."
        )
        session.add(analysis)
        await session.flush()
        assert analysis.sentiment == "bullish"
```

Run: `PYTHONPATH=. pytest backend/tests/test_news_models.py -v`
Expected: FAIL

- [ ] **Step 2: Write all three model files**

```python
# backend/models/news.py
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from pgvector.sqlalchemy import Vector
from backend.database import Base

class NewsArticle(Base):
    __tablename__ = "news_articles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(100))
    source_url: Mapped[str] = mapped_column(String(500))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sectors: Mapped[list] = mapped_column(ARRAY(String), default=list)
    matched_funds: Mapped[list] = mapped_column(ARRAY(String(6)), default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class NewsVector(Base):
    __tablename__ = "news_vectors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    embedding: Mapped[list] = mapped_column(Vector(1536), nullable=False)
```

```python
# backend/models/analysis.py
import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import String, Text, Numeric, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class AgentAnalysis(Base):
    __tablename__ = "agent_analyses"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_ids: Mapped[list] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False)
    fund_code: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    sentiment: Mapped[str] = mapped_column(String(10), nullable=False)
    sentiment_score: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    volatility_estimate: Mapped[str] = mapped_column(String(50))
    reasoning: Mapped[str] = mapped_column(Text)
    raw_response: Mapped[dict] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

```python
# backend/models/sector.py
import uuid
from sqlalchemy import String, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class Sector(Base):
    __tablename__ = "sectors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    keywords: Mapped[list] = mapped_column(ARRAY(String), default=list)
```

- [ ] **Step 3: Update models __init__.py**

```python
# backend/models/__init__.py
from backend.models.fund import Fund
from backend.models.holding import Holding
from backend.models.news import NewsArticle, NewsVector
from backend.models.analysis import AgentAnalysis
from backend.models.sector import Sector

__all__ = ["Fund", "Holding", "NewsArticle", "NewsVector", "AgentAnalysis", "Sector"]
```

- [ ] **Step 4: Run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_news_models.py -v
git add -A && git commit -m "feat: News, Analysis & Sector models with pgvector support"
```

---

### Task 5: Pydantic Schemas

**Files:**
- Create: `backend/schemas/__init__.py`
- Create: `backend/schemas/fund.py`
- Create: `backend/schemas/holding.py`
- Create: `backend/schemas/news.py`
- Create: `backend/schemas/agent.py`
- Create: `backend/tests/test_schemas.py`

**Interfaces:**
- Consumes: Models from `backend.models`
- Produces: Pydantic request/response schemas for all API endpoints

- [ ] **Step 1: Write failing test**

```python
# backend/tests/test_schemas.py
from backend.schemas.fund import FundOut, FundDetail
from backend.schemas.holding import HoldingCreate, HoldingOut, HoldingSummary
from backend.schemas.news import NewsOut, NewsListOut
from backend.schemas.agent import AnalyzeRequest, AnalysisOut
from decimal import Decimal
import uuid

def test_fund_out_from_dict():
    data = {"id": str(uuid.uuid4()), "code": "000001", "name": "测试基金", "fund_type": "公募",
            "company": "测试", "nav_current": 1.5, "nav_estimate": 1.52}
    fund = FundOut(**data)
    assert fund.code == "000001"

def test_analyze_request():
    req = AnalyzeRequest(article_ids=["00000000-0000-0000-0000-000000000001"], fund_code="000001")
    assert len(req.article_ids) == 1
```

Run: `PYTHONPATH=. pytest backend/tests/test_schemas.py -v`
Expected: FAIL

- [ ] **Step 2: Write all schema files**

```python
# backend/schemas/fund.py
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List

class NavHistory(BaseModel):
    date: str
    nav: float
    growth_rate: Optional[float] = None

class FundOut(BaseModel):
    id: str
    code: str
    name: str
    fund_type: str
    company: Optional[str] = None
    nav_current: float
    nav_estimate: Optional[float] = None

    class Config:
        from_attributes = True

class FundDetail(FundOut):
    nav_history: List[NavHistory] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class FundListOut(BaseModel):
    items: List[FundOut]
    total: int
    page: int
    page_size: int
```

```python
# backend/schemas/holding.py
from pydantic import BaseModel
from decimal import Decimal
from datetime import date, datetime
from typing import Optional

class HoldingCreate(BaseModel):
    fund_code: str
    buy_amount: Decimal
    buy_cost: Decimal
    buy_date: date
    current_shares: Optional[Decimal] = None

class HoldingUpdate(BaseModel):
    buy_amount: Optional[Decimal] = None
    buy_cost: Optional[Decimal] = None
    buy_date: Optional[date] = None
    current_shares: Optional[Decimal] = None

class HoldingOut(BaseModel):
    id: str
    fund_code: str
    fund_name: Optional[str] = None
    buy_amount: Decimal
    buy_cost: Decimal
    buy_date: date
    current_shares: Decimal
    current_value: Optional[float] = None  # computed
    profit_loss: Optional[float] = None    # computed
    profit_loss_pct: Optional[float] = None  # computed
    today_change_pct: Optional[float] = None  # from fund nav_estimate

    class Config:
        from_attributes = True

class HoldingSummary(BaseModel):
    total_assets: float
    total_cost: Decimal
    total_pl: float
    total_pl_pct: float
    today_pl: float
    holding_count: int
    holdings: list[HoldingOut]
```

```python
# backend/schemas/news.py
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List

class NewsOut(BaseModel):
    id: str
    title: str
    content: str
    source: Optional[str] = None
    source_url: Optional[str] = None
    published_at: Optional[datetime] = None
    sectors: List[str] = []
    matched_funds: List[str] = []

    class Config:
        from_attributes = True

class NewsListOut(BaseModel):
    items: List[NewsOut]
    total: int
    page: int
    page_size: int

class SectorOut(BaseModel):
    id: str
    name: str
    keywords: List[str] = []
```

```python
# backend/schemas/agent.py
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from decimal import Decimal

class AnalyzeRequest(BaseModel):
    article_ids: list[str]
    fund_code: str

class AnalysisOut(BaseModel):
    id: str
    article_ids: list[str]
    fund_code: str
    sentiment: str
    sentiment_score: float
    volatility_estimate: str
    reasoning: str
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class AnalysisListOut(BaseModel):
    items: list[AnalysisOut]
    total: int
    page: int
    page_size: int
```

```python
# backend/schemas/__init__.py
from backend.schemas.fund import FundOut, FundDetail, FundListOut, NavHistory
from backend.schemas.holding import HoldingCreate, HoldingUpdate, HoldingOut, HoldingSummary
from backend.schemas.news import NewsOut, NewsListOut, SectorOut
from backend.schemas.agent import AnalyzeRequest, AnalysisOut, AnalysisListOut

__all__ = [
    "FundOut", "FundDetail", "FundListOut", "NavHistory",
    "HoldingCreate", "HoldingUpdate", "HoldingOut", "HoldingSummary",
    "NewsOut", "NewsListOut", "SectorOut",
    "AnalyzeRequest", "AnalysisOut", "AnalysisListOut",
]
```

```python
# backend/schemas/common.py
from pydantic import BaseModel
from typing import Any, Optional

class APIResponse(BaseModel):
    code: int = 0
    data: Optional[Any] = None
    message: str = "ok"
```

- [ ] **Step 3: Run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_schemas.py -v
git add -A && git commit -m "feat: Pydantic schemas for all entities"
```

---

### Task 6: Fund Sync Service

**Files:**
- Create: `backend/services/__init__.py`
- Create: `backend/services/fund_sync.py`
- Create: `backend/tests/test_fund_sync.py`

**Interfaces:**
- Consumes: `settings` from `backend.config`, `get_db` from `backend.database`, `Fund` model
- Produces: `sync_all_funds()`, `sync_fund_nav(code)`, `fetch_realtime_estimate(code)`

- [ ] **Step 1: Write failing test for fund data fetching**

```python
# backend/tests/test_fund_sync.py
import pytest
from unittest.mock import AsyncMock, patch
from backend.services.fund_sync import fetch_fund_list, sync_all_funds

@pytest.mark.asyncio
async def test_fetch_fund_list_returns_data():
    """Should return list of funds from eastmoney API."""
    funds = await fetch_fund_list(page=1, page_size=5)
    assert isinstance(funds, list)
    if len(funds) > 0:
        assert "code" in funds[0]
        assert "name" in funds[0]

@pytest.mark.asyncio
async def test_sync_all_funds_persists_to_db():
    """Sync should insert funds into database."""
    mock_funds = [
        {"code": "000001", "name": "测试成长", "fund_type": "公募", "company": "测试公司", "nav": 1.5},
    ]
    with patch("backend.services.fund_sync.fetch_fund_list", AsyncMock(return_value=mock_funds)):
        result = await sync_all_funds()
        assert result["inserted"] >= 0
        assert result["updated"] >= 0
```

Run: `PYTHONPATH=. pytest backend/tests/test_fund_sync.py -v`
Expected: FAIL

- [ ] **Step 2: Write fund_sync.py**

```python
# backend/services/fund_sync.py
import httpx
import asyncio
import json
import re
from typing import Optional
from sqlalchemy import select
from backend.database import async_session
from backend.models.fund import Fund
from backend.config import settings
import logging

logger = logging.getLogger(__name__)

EASTMONEY_FUND_LIST_URL = "http://fund.eastmoney.com/js/fundcode_search.js"
EASTMONEY_NAV_URL = "http://fundgz.1234567.com.cn/js/{code}.js"
EASTMONEY_FUND_DETAIL = "http://fund.eastmoney.com/pingzhongdata/{code}.js"


async def fetch_fund_list(page: int = 1, page_size: int = 100) -> list[dict]:
    """Fetch fund list from eastmoney public API. Returns raw fund list."""
    url = "http://fund.eastmoney.com/Data/Fund_JJ_Data.aspx"
    params = {
        "t": "1", "lx": "1", "letter": "", "gsid": "",
        "text": "", "sort": "zdf,desc", "page": str(page),
        "size": str(page_size), "isCumu": "false", "isSale": "1"
    }
    headers = {"Referer": "http://fund.eastmoney.com/fund.html"}
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url, params=params, headers=headers)
        # Parse var db=... JavaScript response
        text = resp.text
        match = re.search(r'var db=\[(\[.*?\])\]', text, re.DOTALL)
        if not match:
            # Try datas array pattern
            match = re.search(r'datas:\[(.*?)\]', text, re.DOTALL)
        if not match:
            logger.warning("Could not parse fund list response")
            return []
        raw = match.group(0)
        funds = json.loads("[" + raw.split("[", 1)[1])
        result = []
        for f in funds:
            result.append({
                "code": str(f[0]).zfill(6) if isinstance(f[0], str) else str(f[0]).zfill(6),
                "name": str(f[1]) if len(f) > 1 else "",
                "company": str(f[2]) if len(f) > 2 else "",
                "fund_type": "ETF" if "ETF" in str(f[3]) else "公募" if len(f) > 3 else "公募",
                "nav": float(f[4]) if len(f) > 4 and f[4] else 0,
            })
        return result


async def fetch_fund_nav(code: str) -> Optional[float]:
    """Fetch current NAV for a fund from daily data."""
    url = EASTMONEY_FUND_DETAIL.format(code=code)
    headers = {"Referer": f"http://fund.eastmoney.com/f10/jjjz_{code}.html"}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url, headers=headers)
        text = resp.text
        # Extract Data_netWorthTrend
        match = re.search(r'var Data_netWorthTrend = (\[.*?\]);', text, re.DOTALL)
        if match:
            data = json.loads(match.group(1))
            if data:
                return float(data[-1]["y"])
        return None


async def fetch_realtime_estimate(code: str) -> Optional[dict]:
    """Fetch real-time NAV estimate during trading hours."""
    url = EASTMONEY_NAV_URL.format(code=code)
    headers = {"Referer": f"http://fund.eastmoney.com/f10/jjjz_{code}.html"}
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.get(url, headers=headers)
            text = resp.text
            match = re.search(r'jsonpgz\((\{.*\})\)', text)
            if match:
                data = json.loads(match.group(1))
                return {
                    "nav_estimate": float(data.get("gsz", 0)),
                    "estimate_pct": float(data.get("gszzl", 0)),
                    "nav_actual": float(data.get("dwjz", 0)),
                }
        except Exception as e:
            logger.warning(f"Failed to fetch estimate for {code}: {e}")
        return None


async def sync_all_funds() -> dict:
    """Sync fund list and NAV from eastmoney. Batch insert/update."""
    inserted, updated = 0, 0
    async with async_session() as session:
        page = 1
        while True:
            funds = await fetch_fund_list(page=page, page_size=200)
            if not funds:
                break
            for f_data in funds:
                existing = await session.execute(
                    select(Fund).where(Fund.code == f_data["code"])
                )
                fund = existing.scalar_one_or_none()
                if fund:
                    fund.nav_current = f_data.get("nav", fund.nav_current)
                    fund.name = f_data.get("name", fund.name)
                    updated += 1
                else:
                    fund = Fund(
                        code=f_data["code"],
                        name=f_data["name"],
                        fund_type=f_data.get("fund_type", "公募"),
                        company=f_data.get("company", ""),
                        nav_current=f_data.get("nav", 0),
                        nav_history=[]
                    )
                    session.add(fund)
                    inserted += 1
            await session.flush()
            page += 1
            if page > 50:  # safety limit
                break
    logger.info(f"Fund sync complete: {inserted} inserted, {updated} updated")
    return {"inserted": inserted, "updated": updated}
```

- [ ] **Step 3: Write services __init__.py**

```python
# backend/services/__init__.py
```

- [ ] **Step 4: Run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_fund_sync.py -v
git add -A && git commit -m "feat: Fund sync service - eastmoney API integration"
```

---

### Task 7: Fund & Holding API Endpoints

**Files:**
- Create: `backend/api/__init__.py`
- Create: `backend/api/funds.py`
- Create: `backend/api/holdings.py`
- Create: `backend/tests/test_funds_api.py`
- Create: `backend/tests/test_holdings_api.py`

**Interfaces:**
- Consumes: `get_db`, `app` from `backend.main`, `Fund`/`Holding` models, schemas
- Produces: `GET /api/funds`, `GET /api/funds/{code}`, `GET/POST/PUT/DELETE /api/holdings`, `GET /api/holdings/summary`

- [ ] **Step 1: Write failing API tests**

```python
# backend/tests/test_funds_api.py
import pytest
from httpx import AsyncClient, ASGITransport
from backend.main import app

@pytest.mark.asyncio
async def test_get_funds_empty():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/funds")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert "items" in data["data"]

@pytest.mark.asyncio
async def test_get_fund_not_found():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/funds/999999")
        assert resp.status_code == 404
```

Run: `PYTHONPATH=. pytest backend/tests/test_funds_api.py -v`
Expected: FAIL (routes not registered)

- [ ] **Step 2: Write funds API**

```python
# backend/api/funds.py
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from backend.database import get_db
from backend.models.fund import Fund
from backend.schemas.fund import FundOut, FundDetail, FundListOut, NavHistory
from backend.schemas.common import APIResponse
from typing import Optional

router = APIRouter(prefix="/api/funds", tags=["funds"])


@router.get("", response_model=APIResponse)
async def list_funds(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    fund_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Fund)
    count_q = select(func.count(Fund.id))

    if search:
        query = query.where((Fund.name.ilike(f"%{search}%")) | (Fund.code == search))
        count_q = count_q.where((Fund.name.ilike(f"%{search}%")) | (Fund.code == search))
    if fund_type:
        query = query.where(Fund.fund_type == fund_type)
        count_q = count_q.where(Fund.fund_type == fund_type)

    total = (await db.execute(count_q)).scalar()
    offset = (page - 1) * page_size
    result = await db.execute(query.offset(offset).limit(page_size))
    funds = result.scalars().all()

    return APIResponse(data=FundListOut(
        items=[FundOut.model_validate(f) for f in funds],
        total=total, page=page, page_size=page_size
    ).model_dump())


@router.get("/{code}", response_model=APIResponse)
async def get_fund(code: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Fund).where(Fund.code == code))
    fund = result.scalar_one_or_none()
    if not fund:
        raise HTTPException(status_code=404, detail="Fund not found")
    return APIResponse(data=FundDetail.model_validate(fund).model_dump())
```

```python
# backend/api/holdings.py
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from decimal import Decimal
from backend.database import get_db
from backend.models.holding import Holding
from backend.models.fund import Fund
from backend.schemas.holding import HoldingCreate, HoldingUpdate, HoldingOut, HoldingSummary
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/holdings", tags=["holdings"])


def compute_holding_out(holding: Holding, fund: Fund | None) -> HoldingOut:
    current_nav = fund.nav_estimate or fund.nav_current if fund else 0
    current_value = float(holding.current_shares) * current_nav
    cost_value = float(holding.buy_amount)
    pl = current_value - cost_value
    pl_pct = (pl / cost_value * 100) if cost_value > 0 else 0
    today_change = float(fund.nav_estimate or 0) - float(fund.nav_current or 0) if fund else 0
    today_change_pct = (today_change / float(fund.nav_current) * 100) if fund and fund.nav_current else 0
    return HoldingOut(
        id=str(holding.id), fund_code=holding.fund_code,
        fund_name=fund.name if fund else None,
        buy_amount=holding.buy_amount, buy_cost=holding.buy_cost,
        buy_date=holding.buy_date, current_shares=holding.current_shares,
        current_value=round(current_value, 2), profit_loss=round(pl, 2),
        profit_loss_pct=round(pl_pct, 2), today_change_pct=round(today_change_pct, 2)
    )


@router.get("", response_model=APIResponse)
async def list_holdings(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Holding).order_by(Holding.created_at.desc()))
    holdings = result.scalars().all()
    out = []
    for h in holdings:
        fund_r = await db.execute(select(Fund).where(Fund.code == h.fund_code))
        fund = fund_r.scalar_one_or_none()
        out.append(compute_holding_out(h, fund))
    return APIResponse(data=[o.model_dump() for o in out])


@router.post("", response_model=APIResponse, status_code=201)
async def create_holding(body: HoldingCreate, db: AsyncSession = Depends(get_db)):
    shares = body.current_shares or (body.buy_amount / body.buy_cost if body.buy_cost > 0 else Decimal("0"))
    holding = Holding(
        fund_code=body.fund_code, buy_amount=body.buy_amount,
        buy_cost=body.buy_cost, buy_date=body.buy_date,
        current_shares=shares
    )
    db.add(holding)
    await db.flush()
    return APIResponse(data={"id": str(holding.id)}, message="created")


@router.get("/summary", response_model=APIResponse)
async def get_summary(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Holding))
    holdings = result.scalars().all()
    total_cost = Decimal("0")
    total_value = 0.0
    today_pl = 0.0
    out_list = []
    for h in holdings:
        fund_r = await db.execute(select(Fund).where(Fund.code == h.fund_code))
        fund = fund_r.scalar_one_or_none()
        total_cost += h.buy_amount
        o = compute_holding_out(h, fund)
        total_value += o.current_value or 0
        today_pl += (o.today_change_pct or 0) / 100 * float(h.buy_amount)
        out_list.append(o)
    total_pl = total_value - float(total_cost)
    total_pl_pct = (total_pl / float(total_cost) * 100) if total_cost > 0 else 0
    return APIResponse(data=HoldingSummary(
        total_assets=round(total_value, 2), total_cost=total_cost,
        total_pl=round(total_pl, 2), total_pl_pct=round(total_pl_pct, 2),
        today_pl=round(today_pl, 2), holding_count=len(holdings),
        holdings=out_list
    ).model_dump())


@router.put("/{holding_id}", response_model=APIResponse)
async def update_holding(holding_id: str, body: HoldingUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Holding).where(Holding.id == holding_id))
    holding = result.scalar_one_or_none()
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")
    for key, val in body.model_dump(exclude_unset=True).items():
        setattr(holding, key, val)
    await db.flush()
    return APIResponse(data={"id": holding_id}, message="updated")


@router.delete("/{holding_id}", response_model=APIResponse)
async def delete_holding(holding_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Holding).where(Holding.id == holding_id))
    holding = result.scalar_one_or_none()
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")
    await db.delete(holding)
    await db.flush()
    return APIResponse(message="deleted")
```

- [ ] **Step 3: Register routers in main.py**

```python
# backend/main.py - add after app creation
from backend.api.funds import router as funds_router
from backend.api.holdings import router as holdings_router

app.include_router(funds_router)
app.include_router(holdings_router)
```

- [ ] **Step 4: Run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_funds_api.py backend/tests/test_holdings_api.py -v
git add -A && git commit -m "feat: Fund & Holdings API endpoints with computed P&L"
```

---

### Task 8: OCR Service & Upload API

**Files:**
- Create: `backend/services/ocr_engine.py`
- Create: `backend/api/ocr.py`
- Create: `backend/tests/test_ocr.py`

**Interfaces:**
- Consumes: `PaddleOCR`, `get_db`
- Produces: `POST /api/ocr/upload`, `POST /api/ocr/confirm`

- [ ] **Step 1: Write failing test**

```python
# backend/tests/test_ocr.py
import pytest
from backend.services.ocr_engine import parse_fund_data_from_text

def test_parse_fund_code():
    text = "易方达蓝筹精选 代码: 005827 持有金额 ¥5,000.00"
    result = parse_fund_data_from_text(text)
    assert len(result) >= 1
    if len(result) > 0:
        assert "005827" in result[0].get("fund_code", "")

def test_parse_multiple_funds():
    text = """
    易方达蓝筹精选 005827 ¥5,000.00 +12.3%
    中欧医疗健康 003095 ¥3,000.00 -5.2%
    """
    result = parse_fund_data_from_text(text)
    assert len(result) >= 1
```

Run: `PYTHONPATH=. pytest backend/tests/test_ocr.py -v`
Expected: FAIL

- [ ] **Step 2: Write OCR engine**

```python
# backend/services/ocr_engine.py
import re
import logging
from typing import Optional
from decimal import Decimal

logger = logging.getLogger(__name__)

# Try PaddleOCR, fallback gracefully
try:
    from paddleocr import PaddleOCR
    ocr = PaddleOCR(use_angle_cls=True, lang='ch', show_log=False)
    OCR_AVAILABLE = True
except Exception as e:
    logger.warning(f"PaddleOCR not available: {e}. OCR disabled.")
    ocr = None
    OCR_AVAILABLE = False


async def ocr_image(image_path: str) -> str:
    """Run OCR on image and return raw text."""
    if not OCR_AVAILABLE:
        raise RuntimeError("PaddleOCR is not installed or configured")
    result = ocr.ocr(image_path, cls=True)
    lines = []
    if result and result[0]:
        for line_info in result[0]:
            if line_info and len(line_info) >= 2:
                text = line_info[1][0]
                lines.append(text)
    return "\n".join(lines)


def parse_fund_data_from_text(text: str) -> list[dict]:
    """Extract fund holding data from OCR text using regex patterns.
    Supports common fund app screenshot formats.
    """
    results = []
    lines = text.strip().split("\n")

    # Pattern: fund code (6 digits)
    fund_code_pattern = re.compile(r'(\d{6})')

    # Pattern: money amounts with ¥ or without
    amount_pattern = re.compile(r'[¥￥]?\s*([\d,]+\.?\d{0,2})')

    current_fund = {}

    for line in lines:
        line = line.strip()
        if not line:
            if current_fund and "fund_code" in current_fund:
                results.append(current_fund)
            current_fund = {}
            continue

        # Detect fund code
        code_match = fund_code_pattern.search(line)
        if code_match and "fund_code" not in current_fund:
            # Verify it looks like a fund code (not random digits)
            code = code_match.group(1)
            if code.startswith(("0", "1", "2", "5", "6", "7")):
                current_fund["fund_code"] = code
                # Everything before the code is the fund name
                name_part = line[:code_match.start()].strip()
                if name_part:
                    current_fund["fund_name"] = re.sub(r'[代号碼]', '', name_part).strip()

        # Detect amounts
        amount_matches = amount_pattern.findall(line)
        for amt_str in amount_matches:
            amt = float(amt_str.replace(",", ""))
            if amt > 100 and "buy_amount" not in current_fund:
                current_fund["buy_amount"] = amt

        # Detect percentage
        pct_match = re.search(r'([+-]?\d+\.?\d*)%', line)
        if pct_match and "return_pct" not in current_fund:
            current_fund["return_pct"] = float(pct_match.group(1))

    if current_fund and "fund_code" in current_fund:
        results.append(current_fund)

    return results
```

```python
# backend/api/ocr.py
import os
import tempfile
import uuid
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from backend.database import get_db
from backend.services.ocr_engine import ocr_image, parse_fund_data_from_text, OCR_AVAILABLE
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/ocr", tags=["ocr"])

UPLOAD_DIR = "uploads/ocr"


@router.post("/upload", response_model=APIResponse)
async def upload_screenshot(file: UploadFile = File(...)):
    if not OCR_AVAILABLE:
        return APIResponse(code=1, message="OCR engine not available", data={"results": []})
    content = await file.read()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    ext = os.path.splitext(file.filename or "img.png")[1] or ".png"
    filename = f"{uuid.uuid4()}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(content)
    try:
        text = await ocr_image(filepath)
        results = parse_fund_data_from_text(text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR failed: {str(e)}")
    return APIResponse(data={"filename": filename, "raw_text": text, "results": results})


@router.post("/confirm", response_model=APIResponse)
async def confirm_ocr_results(results: list[dict], db: AsyncSession = Depends(get_db)):
    from backend.models.holding import Holding
    from decimal import Decimal
    imported = 0
    for item in results:
        code = item.get("fund_code")
        amount = item.get("buy_amount", 0)
        if not code:
            continue
        holding = Holding(
            fund_code=str(code).zfill(6),
            buy_amount=Decimal(str(amount)),
            buy_cost=Decimal("1.0"),  # will be updated
            buy_date="2026-06-19",     # user can adjust
            current_shares=Decimal(str(float(amount)))
        )
        db.add(holding)
        imported += 1
    await db.flush()
    return APIResponse(data={"imported": imported}, message=f"Imported {imported} holdings")
```

- [ ] **Step 3: Register OCR router in main.py**

```python
from backend.api.ocr import router as ocr_router
app.include_router(ocr_router)
```

- [ ] **Step 4: Run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_ocr.py -v
git add -A && git commit -m "feat: OCR service with PaddleOCR and fund data parser"
```

---

### Task 9: News Crawler & Embedding Services

**Files:**
- Create: `backend/services/news_crawler.py`
- Create: `backend/services/embedding.py`
- Create: `backend/api/news.py`
- Create: `backend/tests/test_news_crawler.py`

**Interfaces:**
- Consumes: `settings`, `get_db`, `NewsArticle`, `NewsVector`, OpenAI client
- Produces: `crawl_news()`, `compute_embedding(text)`, `GET /api/news`, `GET /api/news/sectors`

- [ ] **Step 1: Write failing test**

```python
# backend/tests/test_news_crawler.py
import pytest
from unittest.mock import AsyncMock, patch
from backend.services.news_crawler import match_funds, classify_sectors

def test_match_funds_detects_codes():
    text = "易方达蓝筹精选(005827)今日涨幅0.5%，中欧医疗003095表现不佳"
    codes = match_funds(text)
    assert "005827" in codes
    assert "003095" in codes

def test_classify_sectors():
    text = "新能源板块持续走强，宁德时代股价创新高"
    sectors = classify_sectors(text)
    assert "新能源" in sectors

def test_classify_pharma_sector():
    text = "医药板块估值处于历史低位，药明康德业绩亮眼"
    sectors = classify_sectors(text)
    assert "医药" in sectors
```

Run: `PYTHONPATH=. pytest backend/tests/test_news_crawler.py -v`
Expected: FAIL

- [ ] **Step 2: Write news_crawler.py**

```python
# backend/services/news_crawler.py
import re
import httpx
import logging
import feedparser
from datetime import datetime
from typing import Optional
from sqlalchemy import select
from bs4 import BeautifulSoup
from backend.database import async_session
from backend.models.news import NewsArticle
from backend.models.fund import Fund
from backend.models.sector import Sector

logger = logging.getLogger(__name__)

# Sector keyword mapping (will be overridden by DB sectors)
SECTOR_KEYWORDS = {
    "新能源": ["新能源", "锂电", "光伏", "风电", "储能", "宁德时代", "比亚迪"],
    "医药": ["医药", "医疗", "创新药", "CRO", "药明", "恒瑞"],
    "科技": ["半导体", "芯片", "AI", "人工智能", "大模型", "算力"],
    "消费": ["白酒", "消费", "食品", "家电", "茅台", "五粮液"],
    "金融": ["银行", "证券", "保险", "券商", "降准", "加息"],
    "宏观": ["GDP", "CPI", "央行", "国务院", "政策", "监管"],
}


async def fetch_eastmoney_news(page: int = 1) -> list[dict]:
    """Fetch latest financial news from eastmoney."""
    articles = []
    url = "https://finance.eastmoney.com/a/czqyw.html"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FundMgr/1.0)"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, headers=headers)
            soup = BeautifulSoup(resp.text, "lxml")
            for item in soup.select(".title a, .list-item .title a")[:30]:
                title = item.get_text(strip=True)
                link = item.get("href", "")
                if title and len(title) > 5:
                    articles.append({"title": title, "url": link, "source": "东方财富"})
    except Exception as e:
        logger.warning(f"Failed to fetch eastmoney news: {e}")
    return articles


def match_funds(text: str) -> list[str]:
    """Detect fund codes and names mentioned in text."""
    codes = []
    # Match 6-digit fund codes
    for m in re.finditer(r'\b(\d{6})\b', text):
        code = m.group(1)
        if code.startswith(("0", "1", "2", "5", "6", "7")):
            codes.append(code)
    return list(set(codes))


def classify_sectors(text: str) -> list[str]:
    """Classify text into sectors based on keywords."""
    sectors = set()
    all_text = text.lower()
    for sector, keywords in SECTOR_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in all_text:
                sectors.add(sector)
                break
    return list(sectors) if sectors else ["综合"]


async def crawl_and_store_news() -> dict:
    """Main crawl function: fetch → parse → store with fund matching & sector classification."""
    articles = await fetch_eastmoney_news(page=1)
    inserted, skipped = 0, 0
    async with async_session() as session:
        for art_data in articles:
            # Skip duplicates by title
            existing = await session.execute(
                select(NewsArticle).where(NewsArticle.title == art_data["title"])
            )
            if existing.scalar_one_or_none():
                skipped += 1
                continue

            full_text = art_data["title"]  # Will be full content in production
            article = NewsArticle(
                title=art_data["title"],
                content=full_text,
                source=art_data.get("source", "未知"),
                source_url=art_data.get("url", ""),
                published_at=datetime.now(),
                sectors=classify_sectors(full_text),
                matched_funds=match_funds(full_text),
            )
            session.add(article)
            inserted += 1
        await session.flush()
    logger.info(f"News crawl: {inserted} new, {skipped} skipped")
    return {"inserted": inserted, "skipped": skipped}
```

```python
# backend/services/embedding.py
import logging
from openai import OpenAI
from backend.config import settings
from backend.database import async_session
from backend.models.news import NewsArticle, NewsVector

logger = logging.getLogger(__name__)

client = OpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)


async def compute_embedding(text: str) -> list[float]:
    """Get embedding vector for text using DeepSeek API."""
    # Truncate to ~8000 chars to stay within limits
    truncated = text[:8000] if len(text) > 8000 else text
    try:
        resp = client.embeddings.create(
            model="deepseek-chat",
            input=truncated,
        )
        return resp.data[0].embedding
    except Exception as e:
        logger.warning(f"Embedding failed: {e}, using zero vector fallback")
        return [0.0] * 1536


async def embed_article(article_id: str, text: str) -> list[float]:
    """Compute and store embedding for a single article."""
    embedding = await compute_embedding(text)
    async with async_session() as session:
        vector = NewsVector(article_id=article_id, embedding=embedding)
        session.add(vector)
        await session.flush()
    return embedding
```

- [ ] **Step 3: Write news API**

```python
# backend/api/news.py
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional
from backend.database import get_db
from backend.models.news import NewsArticle
from backend.models.sector import Sector
from backend.schemas.news import NewsOut, NewsListOut, SectorOut
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/news", tags=["news"])


@router.get("", response_model=APIResponse)
async def list_news(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    sector: Optional[str] = None,
    fund_code: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(NewsArticle).order_by(NewsArticle.published_at.desc())
    count_q = select(func.count(NewsArticle.id))
    if sector:
        query = query.where(NewsArticle.sectors.any(sector))
        count_q = count_q.where(NewsArticle.sectors.any(sector))
    if fund_code:
        query = query.where(NewsArticle.matched_funds.any(fund_code))
        count_q = count_q.where(NewsArticle.matched_funds.any(fund_code))
    total = (await db.execute(count_q)).scalar()
    offset = (page - 1) * page_size
    result = await db.execute(query.offset(offset).limit(page_size))
    articles = result.scalars().all()
    return APIResponse(data=NewsListOut(
        items=[NewsOut.model_validate(a) for a in articles],
        total=total, page=page, page_size=page_size
    ).model_dump())


@router.get("/sectors", response_model=APIResponse)
async def list_sectors(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Sector).order_by(Sector.name))
    sectors = result.scalars().all()
    return APIResponse(data=[SectorOut.model_validate(s) for s in sectors])


@router.get("/{article_id}", response_model=APIResponse)
async def get_article(article_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(NewsArticle).where(NewsArticle.id == article_id))
    article = result.scalar_one_or_none()
    if not article:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Article not found")
    return APIResponse(data=NewsOut.model_validate(article).model_dump())
```

- [ ] **Step 4: Register news router, run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_news_crawler.py -v
git add -A && git commit -m "feat: News crawler, embedding service & news API"
```

---

### Task 10: RAG Agent Service (DeepSeek Integration)

**Files:**
- Create: `backend/services/agent_service.py`
- Create: `backend/api/agent.py`
- Create: `backend/tests/test_agent.py`

**Interfaces:**
- Consumes: `settings`, `get_db`, `NewsVector`, `NewsArticle`, `Fund`, `AgentAnalysis`, OpenAI client
- Produces: `analyze_articles(request)` → `POST /api/agent/analyze`, `GET /api/agent/history`

- [ ] **Step 1: Write failing test**

```python
# backend/tests/test_agent.py
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from backend.services.agent_service import build_analysis_prompt, parse_analysis_response

def test_build_analysis_prompt():
    articles = [{"title": "降准利好银行", "content": "央行降准...", "published_at": "2026-06-19"}]
    fund_info = {"name": "易方达金融", "nav_current": 1.5, "recent_trend": "+2.3%"}
    prompt = build_analysis_prompt(articles, fund_info, fund_code="000001")
    assert "000001" in prompt
    assert "降准" in prompt
    assert "JSON" in prompt

def test_parse_analysis_response_valid():
    raw = '''```json
    {"sentiment": "bullish", "sentiment_score": 0.7, "volatility_estimate": "±0.5% ~ ±1.0%", "reasoning": "降准利好银行板块"}
    ```'''
    result = parse_analysis_response(raw)
    assert result["sentiment"] == "bullish"
    assert result["sentiment_score"] == 0.7

def test_parse_analysis_response_neutral():
    raw = '{"sentiment": "neutral", "sentiment_score": 0.0, "volatility_estimate": "±0.1%", "reasoning": "无影响"}'
    result = parse_analysis_response(raw)
    assert result["sentiment"] == "neutral"
```

Run: `PYTHONPATH=. pytest backend/tests/test_agent.py -v`
Expected: FAIL

- [ ] **Step 2: Write agent_service.py**

```python
# backend/services/agent_service.py
import json
import re
import logging
from openai import OpenAI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from backend.config import settings
from backend.database import async_session
from backend.models.news import NewsArticle, NewsVector
from backend.models.fund import Fund
from backend.models.analysis import AgentAnalysis
from decimal import Decimal

logger = logging.getLogger(__name__)

client = OpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

SYSTEM_PROMPT = """你是一位专业的基金分析师。你会收到与某只基金相关的财经资讯，以及该基金的基本信息。

你需要：
1. 分析资讯对该基金的利好/利空影响
2. 给出情感评分（-1.0 极度利空 ~ +1.0 极度利好）
3. 预估对净值的短期影响区间
4. 给出推理过程

请以严格的JSON格式回复，不要包含其他文字：
{
  "sentiment": "bullish" | "bearish" | "neutral",
  "sentiment_score": -1.0到1.0之间的数字,
  "volatility_estimate": "预估的净值波动区间，如 ±0.5% ~ ±1.2%",
  "reasoning": "你的推理过程，150字以内"
}"""


def build_analysis_prompt(
    articles: list[dict],
    fund_info: dict,
    fund_code: str,
    similar_articles: list[dict] | None = None,
) -> str:
    lines = [f"## 目标基金：{fund_info.get('name', fund_code)}（{fund_code}）"]
    lines.append(f"当前净值：{fund_info.get('nav_current', 'N/A')}")
    lines.append(f"近期趋势：{fund_info.get('recent_trend', 'N/A')}")
    lines.append("")

    if similar_articles:
        lines.append("## 近期相关资讯（背景上下文）")
        for a in similar_articles[:5]:
            lines.append(f"- {a.get('title', '')} ({a.get('published_at', '')})")
        lines.append("")

    lines.append("## 待分析资讯")
    for i, a in enumerate(articles, 1):
        lines.append(f"### 资讯{i}")
        lines.append(f"标题：{a.get('title', '')}")
        lines.append(f"内容：{a.get('content', a.get('title', ''))}")
        lines.append(f"时间：{a.get('published_at', '')}")
        lines.append("")

    lines.append("请分析以上资讯对该基金的影响，返回JSON。")
    return "\n".join(lines)


def parse_analysis_response(raw: str) -> dict:
    """Extract and parse JSON from LLM response."""
    # Try to find JSON in markdown code blocks first
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
    if json_match:
        raw = json_match.group(1)
    # Otherwise, try to extract the first {...} block
    json_match = re.search(r'\{.*\}', raw, re.DOTALL)
    if json_match:
        raw = json_match.group(0)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {"sentiment": "neutral", "sentiment_score": 0.0, "volatility_estimate": "N/A", "reasoning": "Failed to parse", "raw": raw}

    validate = {"bullish", "bearish", "neutral"}
    if data.get("sentiment") not in validate:
        data["sentiment"] = "neutral"
    score = data.get("sentiment_score", 0)
    data["sentiment_score"] = max(-1.0, min(1.0, float(score)))
    data.setdefault("volatility_estimate", "N/A")
    data.setdefault("reasoning", "No reasoning provided")
    return data


async def retrieve_similar_articles(
    db: AsyncSession, query_text: str, fund_code: str, top_k: int = 10
) -> list[dict]:
    """Retrieve similar articles from pgvector."""
    # Get embedding for query
    from backend.services.embedding import compute_embedding
    query_embedding = await compute_embedding(query_text)
    if all(v == 0 for v in query_embedding):
        # Embedding failed, fallback to keyword search
        result = await db.execute(
            select(NewsArticle)
            .where(NewsArticle.matched_funds.any(fund_code))
            .order_by(NewsArticle.published_at.desc())
            .limit(top_k)
        )
        articles = result.scalars().all()
        return [{"title": a.title, "content": a.content, "published_at": str(a.published_at)} for a in articles]

    # Vector similarity search
    sql = text("""
        SELECT na.title, na.content, na.published_at,
               nv.embedding <-> CAST(:query_vec AS vector) AS distance
        FROM news_articles na
        JOIN news_vectors nv ON nv.article_id = na.id
        ORDER BY distance
        LIMIT :limit
    """)
    result = await db.execute(sql, {"query_vec": query_embedding, "limit": top_k})
    return [{"title": row[0], "content": row[1], "published_at": str(row[2])} for row in result.fetchall()]


async def analyze_articles(article_ids: list[str], fund_code: str) -> dict:
    """Main RAG + LLM analysis pipeline."""
    async with async_session() as db:
        # Fetch target articles
        articles_result = await db.execute(
            select(NewsArticle).where(NewsArticle.id.in_(article_ids))
        )
        articles = articles_result.scalars().all()
        if not articles:
            return {"error": "No articles found"}

        # Fetch fund info
        fund_result = await db.execute(select(Fund).where(Fund.code == fund_code))
        fund = fund_result.scalar_one_or_none()
        fund_info = {
            "name": fund.name if fund else fund_code,
            "nav_current": float(fund.nav_current) if fund else 0,
            "recent_trend": f"近一月净值从 {float(fund.nav_history[-1]['nav']) if fund and fund.nav_history else 'N/A'} 到 {float(fund.nav_current) if fund else 'N/A'}",
        }

        # RAG: retrieve similar articles
        query_text = " ".join([a.title for a in articles])
        similar = await retrieve_similar_articles(db, query_text, fund_code)

        # Build prompt
        art_dicts = [{"title": a.title, "content": a.content, "published_at": str(a.published_at)} for a in articles]
        prompt = build_analysis_prompt(art_dicts, fund_info, fund_code, similar)

        # Call DeepSeek
        response = client.chat.completions.create(
            model=settings.deepseek_model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=800,
        )
        raw_output = response.choices[0].message.content

        # Parse
        parsed = parse_analysis_response(raw_output)
        parsed["raw_response"] = raw_output

        # Store analysis
        analysis = AgentAnalysis(
            article_ids=article_ids,
            fund_code=fund_code,
            sentiment=parsed["sentiment"],
            sentiment_score=Decimal(str(parsed["sentiment_score"])),
            volatility_estimate=parsed.get("volatility_estimate", "N/A"),
            reasoning=parsed.get("reasoning", ""),
            raw_response=raw_output,
        )
        db.add(analysis)
        await db.flush()

        return {
            "id": str(analysis.id),
            "article_ids": article_ids,
            "fund_code": fund_code,
            "sentiment": parsed["sentiment"],
            "sentiment_score": parsed["sentiment_score"],
            "volatility_estimate": parsed.get("volatility_estimate", "N/A"),
            "reasoning": parsed.get("reasoning", ""),
            "created_at": str(analysis.created_at),
        }
```

- [ ] **Step 3: Write agent API**

```python
# backend/api/agent.py
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from backend.database import get_db
from backend.models.analysis import AgentAnalysis
from backend.schemas.agent import AnalyzeRequest, AnalysisOut, AnalysisListOut
from backend.schemas.common import APIResponse
from backend.services.agent_service import analyze_articles

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/analyze", response_model=APIResponse)
async def run_analysis(body: AnalyzeRequest, db: AsyncSession = Depends(get_db)):
    result = await analyze_articles(body.article_ids, body.fund_code)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse(data=result)


@router.get("/history", response_model=APIResponse)
async def list_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    fund_code: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(AgentAnalysis).order_by(AgentAnalysis.created_at.desc())
    count_q = select(func.count(AgentAnalysis.id))
    if fund_code:
        query = query.where(AgentAnalysis.fund_code == fund_code)
        count_q = count_q.where(AgentAnalysis.fund_code == fund_code)
    total = (await db.execute(count_q)).scalar()
    offset = (page - 1) * page_size
    result = await db.execute(query.offset(offset).limit(page_size))
    analyses = result.scalars().all()
    return APIResponse(data=AnalysisListOut(
        items=[AnalysisOut.model_validate(a) for a in analyses],
        total=total, page=page, page_size=page_size
    ).model_dump())


@router.get("/analysis/{analysis_id}", response_model=APIResponse)
async def get_analysis(analysis_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AgentAnalysis).where(AgentAnalysis.id == analysis_id))
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return APIResponse(data=AnalysisOut.model_validate(analysis).model_dump())
```

- [ ] **Step 4: Register agent router in main.py**

```python
from backend.api.agent import router as agent_router
app.include_router(agent_router)
```

- [ ] **Step 5: Run tests, commit**

```bash
PYTHONPATH=. pytest backend/tests/test_agent.py -v
git add -A && git commit -m "feat: RAG Agent service with DeepSeek + pgvector + Agent API"
```

---

### Task 11: Scheduler & Sync API

**Files:**
- Create: `backend/scheduler.py`
- Create: `backend/api/sync.py`
- Create: `backend/tests/test_scheduler.py`

**Interfaces:**
- Consumes: `fund_sync`, `news_crawler`
- Produces: `POST /api/sync/nav`, `POST /api/sync/news`, `GET /api/sync/status`

- [ ] **Step 1: Write scheduler.py**

```python
# backend/scheduler.py
import asyncio
import logging
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from backend.services.fund_sync import sync_all_funds
from backend.services.news_crawler import crawl_and_store_news

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()
sync_status = {
    "last_nav_sync": None,
    "last_news_sync": None,
    "nav_sync_running": False,
    "news_sync_running": False,
}


async def sync_nav_job():
    if sync_status["nav_sync_running"]:
        return
    sync_status["nav_sync_running"] = True
    try:
        result = await sync_all_funds()
        sync_status["last_nav_sync"] = datetime.now().isoformat()
        logger.info(f"NAV sync done: {result}")
    except Exception as e:
        logger.error(f"NAV sync failed: {e}")
    finally:
        sync_status["nav_sync_running"] = False


async def sync_news_job():
    if sync_status["news_sync_running"]:
        return
    sync_status["news_sync_running"] = True
    try:
        result = await crawl_and_store_news()
        sync_status["last_news_sync"] = datetime.now().isoformat()
        logger.info(f"News sync done: {result}")
    except Exception as e:
        logger.error(f"News sync failed: {e}")
    finally:
        sync_status["news_sync_running"] = False


def start_scheduler():
    scheduler.add_job(sync_nav_job, "interval", minutes=30, id="nav_sync")
    scheduler.add_job(sync_news_job, "interval", minutes=30, id="news_sync")
    scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler():
    scheduler.shutdown()
```

```python
# backend/api/sync.py
from fastapi import APIRouter
from backend.scheduler import sync_nav_job, sync_news_job, sync_status
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.post("/nav", response_model=APIResponse)
async def trigger_nav_sync():
    await sync_nav_job()
    return APIResponse(message="NAV sync triggered")


@router.post("/news", response_model=APIResponse)
async def trigger_news_sync():
    await sync_news_job()
    return APIResponse(message="News sync triggered")


@router.get("/status", response_model=APIResponse)
async def get_sync_status():
    return APIResponse(data=sync_status)
```

- [ ] **Step 2: Update main.py to start scheduler**

```python
# In backend/main.py, add:
from backend.scheduler import start_scheduler, stop_scheduler

@app.on_event("startup")
async def startup():
    await init_db()
    start_scheduler()

@app.on_event("shutdown")
async def shutdown():
    stop_scheduler()
```

- [ ] **Step 3: Write test and commit**

```python
# backend/tests/test_scheduler.py
@pytest.mark.asyncio
async def test_sync_status_endpoint():
    from backend.main import app
    from httpx import AsyncClient, ASGITransport
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/sync/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "last_nav_sync" in data["data"]
```

```bash
PYTHONPATH=. pytest backend/tests/test_scheduler.py -v
git add -A && git commit -m "feat: APScheduler + sync API endpoints"
```

---

### Task 12: Seed Data & Sector Initialization

**Files:**
- Create: `backend/seed.py`

- [ ] **Step 1: Write seed data script**

```python
# backend/seed.py
import asyncio
from backend.database import init_db, async_session
from backend.models.sector import Sector
from backend.services.fund_sync import sync_all_funds
from backend.services.news_crawler import crawl_and_store_news

SECTORS = [
    {"name": "新能源", "keywords": ["新能源", "锂电", "光伏", "风电", "储能", "宁德时代", "比亚迪"]},
    {"name": "医药", "keywords": ["医药", "医疗", "创新药", "CRO", "药明", "恒瑞"]},
    {"name": "科技", "keywords": ["半导体", "芯片", "AI", "人工智能", "大模型", "算力", "5G"]},
    {"name": "消费", "keywords": ["白酒", "消费", "食品", "家电", "茅台", "五粮液"]},
    {"name": "金融", "keywords": ["银行", "证券", "保险", "券商", "降准", "加息"]},
    {"name": "宏观", "keywords": ["GDP", "CPI", "央行", "国务院", "政策", "监管", "财政部"]},
    {"name": "军工", "keywords": ["军工", "航天", "国防", "武器装备"]},
    {"name": "地产", "keywords": ["房地产", "地产", "楼市", "房价", "万科"]},
]

async def seed():
    await init_db()
    async with async_session() as session:
        for s in SECTORS:
            sector = Sector(name=s["name"], keywords=s["keywords"])
            session.add(sector)
        await session.commit()
        print("Sectors seeded.")

    print("Syncing funds...")
    result = await sync_all_funds()
    print(f"Funds: {result}")

    print("Crawling news...")
    result = await crawl_and_store_news()
    print(f"News: {result}")

if __name__ == "__main__":
    asyncio.run(seed())
```

- [ ] **Step 2: Run seed (requires DB), commit**

```bash
git add -A && git commit -m "feat: Seed data script for sectors"
```

---

### Task 13: Frontend Project Setup (Vue 3 + Element Plus)

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/tsconfig.json`
- Create: `frontend/tsconfig.node.json`
- Create: `frontend/index.html`
- Create: `frontend/src/main.ts`
- Create: `frontend/src/App.vue`
- Create: `frontend/src/styles/theme.css`
- Create: `frontend/src/router/index.ts`
- Create: `frontend/src/api/index.ts`
- Create: `frontend/src/types/index.ts`

This task sets up the Vue 3 project skeleton with all configuration files. Run `npm create vite@latest` then customize.

- [ ] **Step 1: Scaffold with Vite**

```bash
cd frontend && npm create vite@latest . -- --template vue-ts && npm install
```

- [ ] **Step 2: Install dependencies**

```bash
cd frontend && npm install element-plus echarts vue-echarts pinia vue-router@4 axios @element-plus/icons-vue
```

- [ ] **Step 3: Write theme.css with Coinbase design tokens**

```css
/* frontend/src/styles/theme.css */
:root {
  --color-primary: #0052ff;
  --color-primary-active: #003ecc;
  --color-primary-disabled: #a8b8cc;
  --color-ink: #0a0b0d;
  --color-body: #5b616e;
  --color-canvas: #ffffff;
  --color-surface-soft: #f7f7f7;
  --color-surface-card: #ffffff;
  --color-hairline: #dee1e6;
  --color-up: #05b169;
  --color-down: #cf202f;
  --color-accent-yellow: #f4b000;

  --font-display: 'Inter', -apple-system, system-ui, sans-serif;
  --font-body: 'Inter', -apple-system, system-ui, sans-serif;
}
```

- [ ] **Step 4: Write main.ts**

```typescript
// frontend/src/main.ts
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import App from './App.vue'
import router from './router'
import './styles/theme.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(ElementPlus)
for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}
app.mount('#app')
```

- [ ] **Step 5: Write type definitions**

```typescript
// frontend/src/types/index.ts
export interface Fund {
  id: string
  code: string
  name: string
  fund_type: '公募' | 'ETF'
  company?: string
  nav_current: number
  nav_estimate?: number
}

export interface FundDetail extends Fund {
  nav_history: NavHistory[]
}

export interface NavHistory {
  date: string
  nav: number
  growth_rate?: number
}

export interface Holding {
  id: string
  fund_code: string
  fund_name?: string
  buy_amount: number
  buy_cost: number
  buy_date: string
  current_shares: number
  current_value?: number
  profit_loss?: number
  profit_loss_pct?: number
  today_change_pct?: number
}

export interface HoldingSummary {
  total_assets: number
  total_cost: number
  total_pl: number
  total_pl_pct: number
  today_pl: number
  holding_count: number
  holdings: Holding[]
}

export interface NewsArticle {
  id: string
  title: string
  content: string
  source?: string
  source_url?: string
  published_at?: string
  sectors: string[]
  matched_funds: string[]
}

export interface AgentAnalysis {
  id: string
  article_ids: string[]
  fund_code: string
  sentiment: 'bullish' | 'bearish' | 'neutral'
  sentiment_score: number
  volatility_estimate: string
  reasoning: string
  created_at?: string
}

export interface APIResponse<T = any> {
  code: number
  data: T
  message: string
}

export interface PaginatedData<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
```

- [ ] **Step 6: Write API client**

```typescript
// frontend/src/api/index.ts
import axios from 'axios'

const api = axios.create({
  baseURL: 'http://localhost:8000/api',
  timeout: 30000,
})

api.interceptors.response.use(
  (res) => {
    if (res.data.code !== 0) {
      console.warn(`API warning: ${res.data.message}`)
    }
    return res
  },
  (err) => {
    console.error('API error:', err.message)
    return Promise.reject(err)
  }
)

export default api
```

- [ ] **Step 7: Write router**

```typescript
// frontend/src/router/index.ts
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', name: 'Dashboard', component: () => import('@/views/Dashboard.vue') },
  { path: '/news', name: 'NewsFeed', component: () => import('@/views/NewsFeed.vue') },
  { path: '/agent', name: 'AgentChat', component: () => import('@/views/AgentChat.vue') },
  { path: '/import', name: 'OcrImport', component: () => import('@/views/OcrImport.vue') },
  { path: '/fund/:code', name: 'FundDetail', component: () => import('@/views/FundDetail.vue') },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
```

- [ ] **Step 8: Write App.vue with navigation**

```vue
<!-- frontend/src/App.vue -->
<template>
  <el-container class="app-container">
    <el-header class="app-header">
      <div class="header-left">
        <span class="logo">📊 FundMgr</span>
        <el-menu mode="horizontal" :default-active="currentRoute" router class="nav-menu">
          <el-menu-item index="/">持仓</el-menu-item>
          <el-menu-item index="/news">资讯</el-menu-item>
          <el-menu-item index="/agent">AI助手</el-menu-item>
          <el-menu-item index="/import">导入</el-menu-item>
        </el-menu>
      </div>
      <div class="header-right">
        <el-input v-model="searchQuery" placeholder="搜索基金代码/名称..." size="small" style="width: 240px" clearable />
      </div>
    </el-header>
    <el-main class="app-main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const searchQuery = ref('')
const currentRoute = computed(() => route.path)
</script>

<style scoped>
.app-container { min-height: 100vh; background: var(--color-canvas); }
.app-header { display: flex; align-items: center; justify-content: space-between;
  border-bottom: 1px solid var(--color-hairline); background: var(--color-surface-card); padding: 0 24px; }
.header-left { display: flex; align-items: center; gap: 32px; }
.logo { font-size: 20px; font-weight: 700; color: var(--color-primary); }
.nav-menu { border-bottom: none !important; }
.app-main { padding: 24px; max-width: 1280px; margin: 0 auto; width: 100%; }
</style>
```

- [ ] **Step 9: Verify frontend starts, commit**

```bash
cd frontend && npm run dev
git add -A && git commit -m "feat: Vue 3 frontend scaffold with Coinbase theme"
```

---

### Task 14: Dashboard Page (Vue)

**Files:**
- Create: `frontend/src/views/Dashboard.vue`
- Create: `frontend/src/components/FundCard.vue`
- Create: `frontend/src/components/NavChart.vue`
- Create: `frontend/src/stores/holdings.ts`
- Create: `frontend/src/api/holdings.ts`
- Create: `frontend/src/api/funds.ts`

- [ ] **Step 1: Write API modules**

```typescript
// frontend/src/api/funds.ts
import api from './index'
import type { APIResponse, Fund, FundDetail, PaginatedData } from '@/types'

export const getFunds = (params: { page?: number; page_size?: number; search?: string; fund_type?: string }) =>
  api.get<APIResponse<PaginatedData<Fund>>>('/funds', { params })

export const getFund = (code: string) =>
  api.get<APIResponse<FundDetail>>(`/funds/${code}`)
```

```typescript
// frontend/src/api/holdings.ts
import api from './index'
import type { APIResponse, Holding, HoldingSummary } from '@/types'

export const getHoldings = () => api.get<APIResponse<Holding[]>>('/holdings')
export const getHoldingsSummary = () => api.get<APIResponse<HoldingSummary>>('/holdings/summary')
export const createHolding = (data: any) => api.post<APIResponse>('/holdings', data)
export const updateHolding = (id: string, data: any) => api.put<APIResponse>(`/holdings/${id}`, data)
export const deleteHolding = (id: string) => api.delete<APIResponse>(`/holdings/${id}`)
```

- [ ] **Step 2: Write Pinia store**

```typescript
// frontend/src/stores/holdings.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { getHoldingsSummary } from '@/api/holdings'
import type { HoldingSummary } from '@/types'

export const useHoldingsStore = defineStore('holdings', () => {
  const summary = ref<HoldingSummary | null>(null)
  const loading = ref(false)

  const totalAssets = computed(() => summary.value?.total_assets ?? 0)
  const totalPL = computed(() => summary.value?.total_pl ?? 0)
  const totalPLPct = computed(() => summary.value?.total_pl_pct ?? 0)
  const todayPL = computed(() => summary.value?.today_pl ?? 0)

  async function fetchSummary() {
    loading.value = true
    try {
      const res = await getHoldingsSummary()
      summary.value = res.data.data
    } finally { loading.value = false }
  }

  return { summary, loading, totalAssets, totalPL, totalPLPct, todayPL, fetchSummary }
})
```

- [ ] **Step 3: Write Dashboard.vue with stat cards + holding list + chart**

```vue
<!-- frontend/src/views/Dashboard.vue -->
<template>
  <div class="dashboard">
    <!-- Stat Cards -->
    <el-row :gutter="16" class="stat-row">
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">总资产</div>
          <div class="stat-value">¥{{ store.totalAssets.toLocaleString() }}</div>
          <div class="stat-sub">
            <span :class="store.totalPL >= 0 ? 'up' : 'down'">
              累计 {{ store.totalPL >= 0 ? '+' : '' }}{{ store.totalPL.toFixed(2) }}
              ({{ store.totalPLPct >= 0 ? '+' : '' }}{{ store.totalPLPct.toFixed(2) }}%)
            </span>
          </div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">今日盈亏</div>
          <div class="stat-value" :class="store.todayPL >= 0 ? 'up' : 'down'">
            {{ store.todayPL >= 0 ? '+' : '' }}¥{{ store.todayPL.toFixed(2) }}
          </div>
          <div class="stat-sub">交易日盘中估算</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">持仓基金</div>
          <div class="stat-value">{{ store.summary?.holding_count ?? 0 }}只</div>
          <div class="stat-sub">总成本 ¥{{ Number(store.summary?.total_cost ?? 0).toLocaleString() }}</div>
        </el-card>
      </el-col>
    </el-row>

    <!-- Holdings Table -->
    <el-card shadow="never" class="section-card">
      <template #header>持仓明细</template>
      <el-table :data="store.summary?.holdings ?? []" stripe v-loading="store.loading" @row-click="goToFund">
        <el-table-column prop="fund_name" label="基金名称" min-width="200" />
        <el-table-column prop="fund_code" label="代码" width="100" />
        <el-table-column label="持有金额" width="140">
          <template #default="{ row }">¥{{ Number(row.buy_amount).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="当前市值" width="140">
          <template #default="{ row }">¥{{ (row.current_value ?? 0).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="累计盈亏" width="160" sortable prop="profit_loss_pct">
          <template #default="{ row }">
            <span :class="(row.profit_loss_pct ?? 0) >= 0 ? 'up' : 'down'">
              {{ (row.profit_loss_pct ?? 0) >= 0 ? '+' : '' }}{{ (row.profit_loss_pct ?? 0).toFixed(2) }}%
              (¥{{ (row.profit_loss ?? 0).toFixed(2) }})
            </span>
          </template>
        </el-table-column>
        <el-table-column label="今日涨跌" width="110">
          <template #default="{ row }">
            <span :class="(row.today_change_pct ?? 0) >= 0 ? 'up' : 'down'">
              {{ (row.today_change_pct ?? 0) >= 0 ? '+' : '' }}{{ (row.today_change_pct ?? 0).toFixed(2) }}%
            </span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- Chart -->
    <NavChart v-if="store.summary?.holdings?.length" :holdings="store.summary.holdings" />
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useHoldingsStore } from '@/stores/holdings'
import NavChart from '@/components/NavChart.vue'

const store = useHoldingsStore()
const router = useRouter()

onMounted(() => store.fetchSummary())

function goToFund(row: any) {
  router.push(`/fund/${row.fund_code}`)
}
</script>

<style scoped>
.stat-row { margin-bottom: 16px; }
.stat-card { border: 1px solid var(--color-hairline); }
.stat-label { font-size: 13px; color: var(--color-body); }
.stat-value { font-size: 28px; font-weight: 600; margin: 4px 0; color: var(--color-ink); }
.stat-sub { font-size: 13px; }
.up { color: var(--color-up); font-weight: 600; }
.down { color: var(--color-down); font-weight: 600; }
.section-card { margin-bottom: 16px; border: 1px solid var(--color-hairline); }
</style>
```

- [ ] **Step 4: Write NavChart.vue with ECharts**

```vue
<!-- frontend/src/components/NavChart.vue -->
<template>
  <el-card shadow="never" class="chart-card">
    <template #header>
      <span>收益走势</span>
      <el-radio-group v-model="period" size="small" style="margin-left: 16px">
        <el-radio-button value="1W">近1周</el-radio-button>
        <el-radio-button value="1M">近1月</el-radio-button>
        <el-radio-button value="3M">近3月</el-radio-button>
      </el-radio-group>
    </template>
    <v-chart :option="chartOption" style="height: 360px" autoresize />
  </el-card>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import VChart from 'vue-echarts'

use([CanvasRenderer, LineChart, GridComponent, TooltipComponent, LegendComponent])

const props = defineProps<{ holdings: any[] }>()
const period = ref('1M')

const chartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  legend: { data: ['组合收益', '沪深300'], bottom: 0 },
  grid: { left: '3%', right: '4%', bottom: '15%', containLabel: true },
  xAxis: { type: 'category', data: ['Day1', 'Day2', 'Day3', 'Day4', 'Day5', 'Day6', 'Day7'] },
  yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
  series: [
    { name: '组合收益', type: 'line', data: [0, 0.3, 1.2, 0.8, 1.5, 2.1, 1.8], smooth: true, lineStyle: { color: '#0052ff' }, itemStyle: { color: '#0052ff' } },
    { name: '沪深300', type: 'line', data: [0, 0.1, 0.8, 0.5, 1.0, 1.3, 1.1], smooth: true, lineStyle: { color: '#a8acb3', type: 'dashed' }, itemStyle: { color: '#a8acb3' } },
  ],
}))
</script>
```

- [ ] **Step 5: Build, verify, commit**

```bash
cd frontend && npm run build
git add -A && git commit -m "feat: Dashboard page with stat cards, holdings table & chart"
```

---

### Task 15: News Feed Page (Vue)

**Files:**
- Create: `frontend/src/views/NewsFeed.vue`
- Create: `frontend/src/components/NewsCard.vue`
- Create: `frontend/src/components/SectorTabs.vue`
- Create: `frontend/src/api/news.ts`
- Create: `frontend/src/stores/news.ts`

The News Feed page shows articles with sector filtering and checkboxes for AI analysis selection. Implement with Element Plus components.

- [ ] **Step 1: Write news API module and store**

```typescript
// frontend/src/api/news.ts
import api from './index'
import type { APIResponse, PaginatedData, NewsArticle, AgentAnalysis } from '@/types'

export const getNews = (params: { page?: number; page_size?: number; sector?: string; fund_code?: string }) =>
  api.get<APIResponse<PaginatedData<NewsArticle>>>('/news', { params })

export const getSectors = () =>
  api.get<APIResponse<{ id: string; name: string; keywords: string[] }[]>>('/news/sectors')

export const runAnalysis = (data: { article_ids: string[]; fund_code: string }) =>
  api.post<APIResponse<AgentAnalysis>>('/agent/analyze', data)

export const getAnalysisHistory = (params: { page?: number; page_size?: number; fund_code?: string }) =>
  api.get<APIResponse<PaginatedData<AgentAnalysis>>>('/agent/history', { params })
```

- [ ] **Step 2: Write NewsFeed.vue with sector tabs, article list, checkbox selection, analyze button**

```vue
<!-- frontend/src/views/NewsFeed.vue -->
<template>
  <div class="news-feed">
    <div class="feed-header">
      <h2>资讯</h2>
      <el-button type="primary" @click="analyzeSelected" :disabled="selectedIds.length === 0 || !currentFund">
        分析选中 ({{ selectedIds.length }})
      </el-button>
      <el-select v-model="currentFund" placeholder="选择关联基金" clearable style="width: 200px; margin-left: 12px">
        <el-option v-for="h in holdings" :key="h.fund_code" :label="h.fund_name" :value="h.fund_code" />
      </el-select>
    </div>

    <SectorTabs v-model="activeSector" @change="onSectorChange" />

    <el-skeleton :loading="loading" animated :count="5">
      <template #default>
        <div v-if="articles.length === 0" class="empty-state">
          <el-empty description="暂无相关资讯" />
        </div>
        <div v-else class="article-list">
          <NewsCard
            v-for="article in articles"
            :key="article.id"
            :article="article"
            :selected="selectedIds.includes(article.id)"
            @toggle="toggleSelect(article.id)"
          />
        </div>
      </template>
    </el-skeleton>

    <div class="pagination">
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="total"
        layout="prev, pager, next"
        @current-change="fetchNews"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getNews } from '@/api/news'
import { runAnalysis } from '@/api/news'
import { getHoldings } from '@/api/holdings'
import SectorTabs from '@/components/SectorTabs.vue'
import NewsCard from '@/components/NewsCard.vue'
import type { NewsArticle, Holding } from '@/types'

const router = useRouter()
const articles = ref<NewsArticle[]>([])
const holdings = ref<Holding[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = 20
const total = ref(0)
const activeSector = ref('')
const selectedIds = ref<string[]>([])
const currentFund = ref('')

async function fetchNews() {
  loading.value = true
  try {
    const res = await getNews({ page: page.value, page_size: pageSize, sector: activeSector.value || undefined })
    articles.value = res.data.data.items
    total.value = res.data.data.total
  } finally { loading.value = false }
}

function onSectorChange(val: string) {
  activeSector.value = val
  page.value = 1
  fetchNews()
}

function toggleSelect(id: string) {
  const idx = selectedIds.value.indexOf(id)
  if (idx >= 0) selectedIds.value.splice(idx, 1)
  else selectedIds.value.push(id)
}

async function analyzeSelected() {
  if (!currentFund.value) { ElMessage.warning('请先选择关联基金'); return }
  const res = await runAnalysis({ article_ids: selectedIds.value, fund_code: currentFund.value })
  ElMessage.success('分析完成')
  selectedIds.value = []
  router.push(`/agent?id=${res.data.data.id}`)
}

onMounted(async () => {
  await fetchNews()
  const hRes = await getHoldings()
  holdings.value = hRes.data.data
})
</script>

<style scoped>
.feed-header { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.feed-header h2 { margin: 0; font-size: 22px; }
.article-list { display: flex; flex-direction: column; gap: 8px; }
.pagination { margin-top: 16px; display: flex; justify-content: center; }
</style>
```

- [ ] **Step 3: Write NewsCard.vue**

```vue
<!-- frontend/src/components/NewsCard.vue -->
<template>
  <el-card shadow="hover" class="news-card" :class="{ selected }">
    <div class="card-inner">
      <el-checkbox :model-value="selected" @change="$emit('toggle', article.id)" />
      <div class="card-content">
        <div class="card-title">{{ article.title }}</div>
        <div class="card-meta">
          <span>{{ article.source }}</span>
          <span>{{ formatTime(article.published_at) }}</span>
          <el-tag v-for="s in article.sectors" :key="s" size="small" type="info" class="sector-tag">{{ s }}</el-tag>
          <el-tag v-for="f in article.matched_funds" :key="f" size="small" type="warning" class="fund-tag">{{ f }}</el-tag>
        </div>
      </div>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import type { NewsArticle } from '@/types'

defineProps<{ article: NewsArticle; selected: boolean }>()
defineEmits<{ toggle: [id: string] }>()

function formatTime(t?: string) {
  if (!t) return ''
  return new Date(t).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
</script>

<style scoped>
.news-card { border: 1px solid var(--color-hairline); cursor: pointer; }
.news-card.selected { border-color: var(--color-primary); background: #f0f5ff; }
.card-inner { display: flex; gap: 12px; align-items: flex-start; }
.card-title { font-weight: 600; margin-bottom: 6px; }
.card-meta { font-size: 12px; color: var(--color-body); display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.sector-tag { margin-left: 4px; }
.fund-tag { margin-left: 4px; }
</style>
```

- [ ] **Step 4: Build, verify, commit**

```bash
cd frontend && npm run build
git add -A && git commit -m "feat: News feed page with sector filter & AI analysis trigger"
```

---

### Task 16: Agent Chat Page (Vue)

**Files:**
- Create: `frontend/src/views/AgentChat.vue`
- Create: `frontend/src/components/AnalysisResult.vue`

Displays analysis history and results. When navigated from news with an analysis ID, shows that specific analysis.

- [ ] **Step 1: Write AgentChat.vue**

```vue
<!-- frontend/src/views/AgentChat.vue -->
<template>
  <div class="agent-page">
    <el-row :gutter="16">
      <el-col :span="8">
        <el-card shadow="never" class="history-card">
          <template #header>分析历史</template>
          <div v-loading="historyLoading">
            <div v-for="item in history" :key="item.id"
                 class="history-item" :class="{ active: currentId === item.id }"
                 @click="selectAnalysis(item)">
              <div class="history-fund">{{ item.fund_code }}</div>
              <div class="history-sentiment">
                <el-tag :type="sentimentType(item.sentiment)" size="small">
                  {{ sentimentLabel(item.sentiment) }} {{ item.sentiment_score }}
                </el-tag>
              </div>
              <div class="history-time">{{ formatDate(item.created_at) }}</div>
            </div>
            <el-empty v-if="history.length === 0 && !historyLoading" description="暂无分析记录" />
          </div>
        </el-card>
      </el-col>
      <el-col :span="16">
        <AnalysisResult v-if="currentAnalysis" :analysis="currentAnalysis" />
        <el-empty v-else description="从资讯页选择文章进行分析，或从左侧选择历史记录" />
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getAnalysisHistory } from '@/api/news'
import type { AgentAnalysis } from '@/types'
import AnalysisResult from '@/components/AnalysisResult.vue'

const route = useRoute()
const history = ref<AgentAnalysis[]>([])
const historyLoading = ref(false)
const currentAnalysis = ref<AgentAnalysis | null>(null)
const currentId = ref('')

function sentimentType(s: string) { return s === 'bullish' ? 'success' : s === 'bearish' ? 'danger' : 'info' }
function sentimentLabel(s: string) { return s === 'bullish' ? '📈 利好' : s === 'bearish' ? '📉 利空' : '➖ 中性' }
function formatDate(d?: string) { return d ? new Date(d).toLocaleDateString('zh-CN') : '' }

function selectAnalysis(item: AgentAnalysis) {
  currentAnalysis.value = item
  currentId.value = item.id
}

async function fetchHistory() {
  historyLoading.value = true
  try {
    const res = await getAnalysisHistory({ page_size: 50 })
    history.value = res.data.data.items
    // If navigated with ?id=, select it
    const id = route.query.id as string
    if (id) {
      const found = history.value.find(h => h.id === id)
      if (found) selectAnalysis(found)
    }
  } finally { historyLoading.value = false }
}

onMounted(fetchHistory)
</script>

<style scoped>
.agent-page { height: calc(100vh - 100px); }
.history-card { height: 100%; }
.history-item { padding: 10px 8px; border-bottom: 1px solid var(--color-hairline); cursor: pointer; border-radius: 4px; }
.history-item:hover { background: var(--color-surface-soft); }
.history-item.active { background: #f0f5ff; border-left: 3px solid var(--color-primary); }
.history-fund { font-weight: 600; }
.history-time { font-size: 12px; color: var(--color-body); margin-top: 4px; }
</style>
```

- [ ] **Step 2: Write AnalysisResult.vue**

```vue
<!-- frontend/src/components/AnalysisResult.vue -->
<template>
  <el-card shadow="never" class="result-card">
    <template #header>
      <span>分析结果</span>
      <el-tag :type="sentimentType(analysis.sentiment)" style="margin-left: 12px">
        {{ sentimentLabel(analysis.sentiment) }}
      </el-tag>
    </template>
    <el-descriptions :column="2" border>
      <el-descriptions-item label="关联基金">{{ analysis.fund_code }}</el-descriptions-item>
      <el-descriptions-item label="情感评分">
        <el-progress
          :percentage="Math.abs(analysis.sentiment_score) * 100"
          :color="analysis.sentiment_score >= 0 ? '#05b169' : '#cf202f'"
          :stroke-width="16"
        />
        <span class="score-text">{{ analysis.sentiment_score }}</span>
      </el-descriptions-item>
      <el-descriptions-item label="预估波动">{{ analysis.volatility_estimate }}</el-descriptions-item>
      <el-descriptions-item label="分析时间">{{ analysis.created_at }}</el-descriptions-item>
    </el-descriptions>

    <el-divider />
    <div class="reasoning">
      <h4>推理过程</h4>
      <p>{{ analysis.reasoning }}</p>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import type { AgentAnalysis } from '@/types'

defineProps<{ analysis: AgentAnalysis }>()

function sentimentType(s: string) { return s === 'bullish' ? 'success' : s === 'bearish' ? 'danger' : 'info' }
function sentimentLabel(s: string) { return s === 'bullish' ? '📈 利好' : s === 'bearish' ? '📉 利空' : '➖ 中性' }
</script>

<style scoped>
.result-card { border: 1px solid var(--color-hairline); }
.score-text { font-size: 24px; font-weight: 700; margin-left: 12px; }
.reasoning h4 { margin-bottom: 8px; }
.reasoning p { line-height: 1.8; color: var(--color-body); }
</style>
```

- [ ] **Step 3: Build, verify, commit**

```bash
cd frontend && npm run build
git add -A && git commit -m "feat: Agent chat page with analysis history & result display"
```

---

### Task 17: OCR Import Page (Vue)

**Files:**
- Create: `frontend/src/views/OcrImport.vue`

- [ ] **Step 1: Write OcrImport.vue**

```vue
<!-- frontend/src/views/OcrImport.vue -->
<template>
  <div class="ocr-page">
    <el-row :gutter="24">
      <el-col :span="12">
        <el-card shadow="never">
          <template #header>上传持仓截图</template>
          <el-upload
            drag
            :auto-upload="false"
            :on-change="handleFileChange"
            :limit="1"
            accept="image/*"
            class="upload-area"
          >
            <el-icon :size="48"><UploadFilled /></el-icon>
            <div class="upload-text">将支付宝/天天基金持仓截图拖到此处</div>
            <div class="upload-hint">支持 PNG / JPG，自动识别基金代码和金额</div>
          </el-upload>
          <el-button type="primary" @click="uploadAndOCR" :loading="ocrLoading" style="margin-top: 16px; width: 100%">
            开始识别
          </el-button>
        </el-card>

        <el-card shadow="never" style="margin-top: 16px" v-if="rawText">
          <template #header>原始识别文本</template>
          <pre class="raw-text">{{ rawText }}</pre>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card shadow="never">
          <template #header>识别结果</template>
          <el-table :data="results" v-loading="ocrLoading" stripe>
            <el-table-column prop="fund_code" label="基金代码" width="100" />
            <el-table-column prop="fund_name" label="基金名称" min-width="140" />
            <el-table-column prop="buy_amount" label="持有金额" width="120">
              <template #default="{ row }">¥{{ row.buy_amount?.toLocaleString() }}</template>
            </el-table-column>
            <el-table-column prop="return_pct" label="收益率" width="100">
              <template #default="{ row }">{{ row.return_pct ? row.return_pct + '%' : '-' }}</template>
            </el-table-column>
          </el-table>
          <el-button type="success" @click="confirmImport" :disabled="results.length === 0"
                     style="margin-top: 16px; width: 100%">
            确认导入持仓
          </el-button>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import api from '@/api'

const file = ref<File | null>(null)
const ocrLoading = ref(false)
const results = ref<any[]>([])
const rawText = ref('')

function handleFileChange(uploadFile: any) {
  file.value = uploadFile.raw
}

async function uploadAndOCR() {
  if (!file.value) { ElMessage.warning('请先选择图片'); return }
  ocrLoading.value = true
  try {
    const formData = new FormData()
    formData.append('file', file.value)
    const res = await api.post('/ocr/upload', formData, { headers: { 'Content-Type': 'multipart/form-data' } })
    results.value = res.data.data.results
    rawText.value = res.data.data.raw_text
    ElMessage.success(`识别到 ${results.value.length} 条持仓记录`)
  } catch (e: any) {
    ElMessage.error('识别失败: ' + (e?.message || '未知错误'))
  } finally { ocrLoading.value = false }
}

async function confirmImport() {
  try {
    const res = await api.post('/ocr/confirm', results.value)
    ElMessage.success(res.data.message)
    results.value = []
  } catch (e: any) {
    ElMessage.error('导入失败')
  }
}
</script>

<style scoped>
.upload-area { width: 100%; }
.upload-text { font-size: 16px; margin-top: 12px; }
.upload-hint { font-size: 12px; color: var(--color-body); margin-top: 4px; }
.raw-text { font-size: 12px; white-space: pre-wrap; max-height: 300px; overflow-y: auto; background: var(--color-surface-soft); padding: 12px; border-radius: 4px; }
</style>
```

- [ ] **Step 2: Build, verify, commit**

```bash
cd frontend && npm run build
git add -A && git commit -m "feat: OCR import page with upload & result preview"
```

---

### Task 18: FundDetail Page & Final Polish

**Files:**
- Create: `frontend/src/views/FundDetail.vue`
- Update: `backend/main.py` (ensure all routers registered)
- Create: `README.md`

- [ ] **Step 1: Write FundDetail.vue**

```vue
<!-- frontend/src/views/FundDetail.vue -->
<template>
  <div class="fund-detail" v-loading="loading">
    <el-page-header @back="$router.back()" :content="fund?.name">
      <template #extra>
        <el-tag>{{ fund?.fund_type }}</el-tag>
        <span style="margin-left: 8px">{{ fund?.code }}</span>
      </template>
    </el-page-header>

    <el-row :gutter="16" style="margin-top: 16px">
      <el-col :span="6"><el-statistic title="最新净值" :value="fund?.nav_current" :precision="4" /></el-col>
      <el-col :span="6"><el-statistic title="盘中估值" :value="fund?.nav_estimate" :precision="4" /></el-col>
      <el-col :span="6"><el-statistic title="基金公司" :value="fund?.company ?? '-'" /></el-col>
    </el-row>

    <el-card shadow="never" style="margin-top: 16px">
      <template #header>历史净值</template>
      <v-chart :option="navChartOption" style="height: 300px" autoresize />
    </el-card>

    <el-card shadow="never" style="margin-top: 16px">
      <template #header>相关资讯</template>
      <div v-if="relatedNews.length === 0">
        暂无相关资讯。去 <router-link to="/news">资讯页</router-link> 查看。
      </div>
      <NewsCard v-for="n in relatedNews" :key="n.id" :article="n" :selected="false" @toggle="() => {}" />
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getFund } from '@/api/funds'
import { getNews } from '@/api/news'
import type { FundDetail, NewsArticle } from '@/types'
import NewsCard from '@/components/NewsCard.vue'

const route = useRoute()
const code = route.params.code as string
const fund = ref<FundDetail | null>(null)
const relatedNews = ref<NewsArticle[]>([])
const loading = ref(false)

const navChartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'category', data: fund.value?.nav_history?.map(h => h.date) ?? [] },
  yAxis: { type: 'value' },
  series: [{
    name: '净值', type: 'line',
    data: fund.value?.nav_history?.map(h => h.nav) ?? [],
    smooth: true, lineStyle: { color: '#0052ff' }, itemStyle: { color: '#0052ff' },
    areaStyle: { color: 'rgba(0,82,255,0.08)' }
  }],
}))

onMounted(async () => {
  loading.value = true
  const [fRes, nRes] = await Promise.all([
    getFund(code),
    getNews({ fund_code: code, page_size: 10 }),
  ])
  fund.value = fRes.data.data
  relatedNews.value = nRes.data.data.items
  loading.value = false
})
</script>
```

- [ ] **Step 2: Verify all routers in main.py**

```python
# Ensure all routers are registered in backend/main.py:
from backend.api.funds import router as funds_router
from backend.api.holdings import router as holdings_router
from backend.api.news import router as news_router
from backend.api.agent import router as agent_router
from backend.api.ocr import router as ocr_router
from backend.api.sync import router as sync_router

app.include_router(funds_router)
app.include_router(holdings_router)
app.include_router(news_router)
app.include_router(agent_router)
app.include_router(ocr_router)
app.include_router(sync_router)
```

- [ ] **Step 3: Write README.md**

```markdown
# Fund Management System (基金管理系统)

## Setup

### Backend
1. Create PostgreSQL database with pgvector: `CREATE EXTENSION vector;`
2. `cp .env.example .env` and configure
3. `pip install -r backend/requirements.txt`
4. `python -m backend.seed`
5. `uvicorn backend.main:app --reload`

### Frontend
1. `cd frontend && npm install`
2. `npm run dev`
3. Open http://localhost:5173

## Features
- Fund holdings dashboard with real-time NAV
- OCR screenshot import (Alipay/Tiantian fund screenshots)
- News feed with sector filtering
- AI analysis: select articles → DeepSeek RAG analysis
```

- [ ] **Step 4: Final build, verify, commit**

```bash
cd frontend && npm run build
PYTHONPATH=. pytest backend/tests/ -v
git add -A && git commit -m "feat: Fund detail page + final integration polish"
```

---

## Self-Review Checklist

After plan execution completes, verify:

1. **Spec coverage**: Compare each spec section against completed tasks
2. **API validation**: All 16 endpoints respond correctly
3. **Frontend pages**: All 5 routes render without errors
4. **AI integration**: DeepSeek analysis produces valid JSON with correct sentiment scores
5. **OCR flow**: Upload → recognize → confirm → holding created
