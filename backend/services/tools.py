"""
Agent Tools — Structured function definitions for AI Agent tool calling.

Each tool has:
- name: unique identifier
- description: natural language description for the LLM
- parameters: JSON Schema for input validation
- execute: async function implementing the tool

Compatible with OpenAI Function Calling / DeepSeek Tool Use protocol.
"""

import math
import logging
from typing import Optional
from datetime import date, datetime
from backend.database import async_session
from backend.models.fund import Fund
from backend.models.holding import Holding
from backend.models.news import NewsArticle
from sqlalchemy import select as sa_select, desc

logger = logging.getLogger(__name__)


# ── Tool Definitions (JSON Schema format) ──

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "get_fund_info",
            "description": "获取指定基金的基本信息，包括净值、类型、排名、基金经理等",
            "parameters": {
                "type": "object",
                "properties": {
                    "fund_code": {"type": "string", "description": "6位基金代码"},
                },
                "required": ["fund_code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_holdings_summary",
            "description": "获取用户当前持仓概况，包括每只基金的市值、盈亏、占比",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_nav_metrics",
            "description": "计算指定基金的量化指标：近期趋势、波动率、夏普比率",
            "parameters": {
                "type": "object",
                "properties": {
                    "fund_code": {"type": "string", "description": "6位基金代码"},
                    "days": {"type": "integer", "description": "计算周期（天），默认 60"},
                },
                "required": ["fund_code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_fund_news",
            "description": "搜索与指定基金相关的最新资讯",
            "parameters": {
                "type": "object",
                "properties": {
                    "fund_code": {"type": "string", "description": "6位基金代码"},
                    "limit": {"type": "integer", "description": "返回条数，默认5"},
                },
                "required": ["fund_code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_market_temperature",
            "description": "获取当前市场温度，包括主要指数PE分位数",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


# ── Tool Implementation ──

async def execute_tool(tool_name: str, arguments: dict) -> dict:
    """Execute a tool by name with given arguments."""
    tools = {
        "get_fund_info": _get_fund_info,
        "get_holdings_summary": _get_holdings_summary,
        "compute_nav_metrics": _compute_nav_metrics,
        "search_fund_news": _search_fund_news,
        "get_market_temperature": _get_market_temperature,
    }
    handler = tools.get(tool_name)
    if not handler:
        return {"error": f"Unknown tool: {tool_name}"}
    try:
        return await handler(**arguments)
    except Exception as e:
        logger.error(f"Tool {tool_name} failed: {e}")
        return {"error": str(e)}


def get_tool_schemas() -> list[dict]:
    """Return tool definitions for LLM function calling."""
    return TOOL_DEFINITIONS


# ── Individual Tool Implementations ──

async def _get_fund_info(fund_code: str) -> dict:
    async with async_session() as db:
        r = await db.execute(sa_select(Fund).where(Fund.code == fund_code))
        fund = r.scalar_one_or_none()
        if not fund:
            return {"error": f"Fund {fund_code} not found"}

        nav_history = fund.nav_history or []
        recent_navs = sorted(nav_history, key=lambda x: str(x.get("date", "")), reverse=True)[:5]

        return {
            "fund_code": fund.code,
            "fund_name": fund.name,
            "fund_type": fund.fund_type,
            "company": fund.company or "",
            "nav_current": float(fund.nav_current or 0),
            "nav_estimate": float(fund.nav_estimate) if fund.nav_estimate else None,
            "recent_navs": [{"date": str(n.get("date", "")), "nav": n.get("nav", 0)} for n in recent_navs],
            "rank_info": fund.rank_info or {},
            "fund_manager": fund.fund_manager or {},
            "period_returns": fund.period_returns or {},
        }


async def _get_holdings_summary() -> dict:
    async with async_session() as db:
        r = await db.execute(sa_select(Holding))
        holdings = r.scalars().all()
        result = []
        total_value = 0.0
        for h in holdings:
            fr = await db.execute(sa_select(Fund).where(Fund.code == h.fund_code))
            fund = fr.scalar_one_or_none()
            nav = float(fund.nav_estimate or fund.nav_current or 0) if fund else 0
            value = float(h.current_shares) * nav
            total_value += value
            result.append({
                "fund_code": h.fund_code,
                "fund_name": fund.name if fund else h.fund_code,
                "buy_amount": float(h.buy_amount),
                "current_value": round(value, 2),
                "cost_nav": float(h.buy_cost),
                "buy_date": str(h.buy_date),
            })
        # Add weights
        for item in result:
            item["weight_pct"] = round(item["current_value"] / total_value * 100, 1) if total_value > 0 else 0
        return {"holdings": result, "total_value": round(total_value, 2), "count": len(result)}


async def _compute_nav_metrics(fund_code: str, days: int = 60) -> dict:
    async with async_session() as db:
        r = await db.execute(sa_select(Fund).where(Fund.code == fund_code))
        fund = r.scalar_one_or_none()
        if not fund or not fund.nav_history:
            return {"error": "No data available"}

        # Parse and sort NAV data, take last N days
        parsed = []
        for item in fund.nav_history:
            d = _parse_nav_date(item.get("date"))
            nav = item.get("nav", 0)
            if d and nav > 0:
                parsed.append((d, nav))
        parsed.sort(key=lambda x: x[0])
        parsed = parsed[-days:]

        if len(parsed) < 5:
            return {"error": "Insufficient data"}

        navs = [v for _, v in parsed]
        returns = [(navs[i] - navs[i - 1]) / navs[i - 1] for i in range(1, len(navs)) if navs[i - 1] > 0]

        # Annualized volatility
        mean_r = sum(returns) / len(returns) if returns else 0
        var = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1) if len(returns) > 1 else 0
        vol = math.sqrt(var) * math.sqrt(252) * 100

        # Sharpe
        sharpe = (mean_r / math.sqrt(var)) * math.sqrt(252) if var > 0 else 0

        # Max drawdown
        peak = navs[0]
        max_dd = 0.0
        for v in navs:
            if v > peak: peak = v
            dd = (peak - v) / peak * 100
            if dd > max_dd: max_dd = dd

        # Trend
        trend_5d = (navs[-1] / navs[-min(5, len(navs))] - 1) * 100 if len(navs) > 5 else 0
        trend_20d = (navs[-1] / navs[-min(20, len(navs))] - 1) * 100 if len(navs) > 20 else 0

        return {
            "fund_code": fund_code,
            "fund_name": fund.name,
            "current_nav": navs[-1],
            "trend_5d_pct": round(trend_5d, 2),
            "trend_20d_pct": round(trend_20d, 2),
            "volatility_annual_pct": round(vol, 1),
            "sharpe_ratio": round(sharpe, 2),
            "max_drawdown_pct": round(max_dd, 1),
            "data_points": len(parsed),
        }


async def _search_fund_news(fund_code: str, limit: int = 5) -> dict:
    async with async_session() as db:
        # Try vector search first
        try:
            from backend.services.embedding import compute_embedding, search_similar_articles
            fr = await db.execute(sa_select(Fund).where(Fund.code == fund_code))
            fund = fr.scalar_one_or_none()
            query = f"{fund.name if fund else fund_code} 基金 投资"
            emb = await compute_embedding(query)
            if emb and not all(v == 0.0 for v in emb):
                articles = await search_similar_articles(emb, limit=limit)
                return {"fund_code": fund_code, "articles": articles, "source": "vector"}
        except Exception:
            pass

        # Fallback: keyword match
        r = await db.execute(
            sa_select(NewsArticle)
            .where(NewsArticle.matched_funds.any(fund_code))
            .order_by(desc(NewsArticle.published_at))
            .limit(limit)
        )
        articles = r.scalars().all()
        return {
            "fund_code": fund_code,
            "articles": [{"id": str(a.id), "title": a.title, "source": a.source or "",
                          "published_at": str(a.published_at) if a.published_at else ""} for a in articles],
            "source": "keyword",
        }


async def _get_market_temperature() -> dict:
    from backend.services.market_temp import get_market_temperature
    return await get_market_temperature()


def _parse_nav_date(date_val) -> Optional[date]:
    if isinstance(date_val, (int, float)):
        return datetime.fromtimestamp(date_val / 1000 if date_val > 1e12 else date_val).date()
    s = str(date_val)
    if s.isdigit():
        return datetime.fromtimestamp(int(s) / 1000 if int(s) > 1e12 else int(s)).date()
    try:
        return date.fromisoformat(s[:10])
    except (ValueError, TypeError):
        return None
