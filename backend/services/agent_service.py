import json
import re
import logging
from decimal import Decimal
from typing import Optional
from openai import OpenAI
from backend.config import settings
from backend.database import async_session
from backend.models.news import NewsArticle
from backend.models.fund import Fund
from backend.models.holding import Holding
from backend.models.analysis import AgentAnalysis

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一位专业的基金分析师。分析财经资讯对市场的影响。

你需要：
1. 用一段话概括资讯核心内容
2. 识别受影响的行业板块（如：半导体、医药、新能源、消费等）
3. 判断整体利好/利空方向
4. 列出可能受影响的基金类型（如"科技成长类"、"医药主题类"、"大盘蓝筹类"等），对每类给出：
   - 匹配关键词（用于搜索基金名称）
   - 情感评分（-1.0 极度利空 ~ +1.0 极度利好）
   - 预估净值波动区间
   - 简短推理

请只返回JSON，格式：
{
  "summary": "一句话概括资讯核心",
  "affected_sectors": ["板块1", "板块2"],
  "sentiment": "bullish|bearish|neutral",
  "fund_impacts": [
    {
      "fund_type": "基金类型描述",
      "match_keywords": ["关键词1", "关键词2"],
      "sentiment": "bullish|bearish|neutral",
      "score": 0.5,
      "volatility": "±0.5%~1.0%",
      "reasoning": "简短推理"
    }
  ],
  "overall_reasoning": "整体分析逻辑，150字以内"
}"""

# ── Portfolio-Aware Analysis ──

PORTFOLIO_SYSTEM_PROMPT = """你是一位专业的基金投资顾问。你需要基于用户的真实持仓数据和最新市场资讯，为每只持仓基金提供量化分析和加减仓策略建议。

## 分析框架

对每只持仓基金，从以下四个维度分析：

### 1. 技术面（基于净值走势）
- 分析近期（5日/20日）净值趋势
- 判断短期动量方向

### 2. 基本面（基于基金数据）
- 评估持仓结构、基金经理能力
- 参考历史业绩和同类排名

### 3. 资讯面（基于最新资讯）
- 判断资讯对该基金是利好还是利空
- 评估资讯影响的持续性和强度

### 4. 仓位面（基于持仓数据）
- 评估当前仓位权重是否合理
- 浮动盈亏状态对操作的影响

### 5. ⭐ 偏好匹配（基于用户投资偏好）
- **必须**根据用户的投资风格和风险偏好调整建议：
  * 激进型用户：对高成长/高波动基金的短期回撤容忍度更高，可对趋势向好的成长类基金给予更大胆的加仓建议（ratio可达+0.3）
  * 稳健型用户：优先考虑回撤控制和分散化，对高波动基金即使技术面好也应保守建议
  * 保守型用户：以防守为主，偏好低波动、红利、债券类基金，对高估值成长类建议减仓或持有
- 用户偏好的板块（如科技、消费、红利等）匹配的基金在评分上应获得加成
- 不符合用户风格的基金（如保守型用户持有科技基金），即使基本面正常也应提示风险并建议适度减仓
- 投资期限影响：长期投资者可以忽略短期波动，短期投资者应更关注近期趋势和回撤保护

## 输出要求

对每只基金输出：
- sentiment: 情绪判断 ("bullish" | "bearish" | "neutral")
- score: 综合评分（-1.0=极度看空 ~ +1.0=极度看多）
- recommendation: 操作建议 ("加仓" | "减仓" | "持有")
- suggested_action_ratio: 建议调仓比例（如 0.2 表示加仓20%，-0.15 表示减仓15%，0 表示不动）
- risk_level: 风险等级 ("低" | "中" | "高")
- reasoning: 分析逻辑（100字以内，**必须提及用户偏好如何影响判断**）
- key_signals: 关键量化信号摘要

组合层面：
- portfolio_risk: 组合整体风险评估
- concentration_warning: 集中度预警（如有某只基金占比过高）
- overall_strategy: 整体策略建议（**必须结合用户偏好**）

请只返回JSON，格式：
{
  "portfolio_summary": "组合整体评估，150字以内",
  "overall_sentiment": "bullish|bearish|neutral",
  "fund_analyses": [
    {
      "fund_code": "000001",
      "fund_name": "基金名称",
      "sentiment": "bullish",
      "score": 0.65,
      "recommendation": "加仓",
      "suggested_action_ratio": 0.2,
      "risk_level": "中",
      "reasoning": "技术面趋势向上，近期资讯利好，仓位适中可适度加仓",
      "key_signals": "5日涨+2.3%，同类排名前30%，资讯面偏正面"
    }
  ],
  "portfolio_risk": "组合以科技成长类为主，集中度偏高，建议关注分散化",
  "concentration_warning": "科技成长类基金占比超过60%，集中度风险较高",
  "overall_strategy": "当前市场环境下建议保持7成仓位，科技类逢高适度减仓，增配消费防御类"
}"""


def get_llm_client():
    return OpenAI(
        api_key=settings.deepseek_api_key or "sk-placeholder",
        base_url=settings.deepseek_base_url,
    )


async def match_funds_by_keywords(db, keywords: list[str]) -> list[dict]:
    """Match funds by keywords in fund name/type."""
    from sqlalchemy import select as sa_select, or_
    conditions = [Fund.name.ilike(f"%{kw}%") for kw in keywords]
    if not conditions:
        return []
    r = await db.execute(sa_select(Fund).where(or_(*conditions)).limit(20))
    funds = r.scalars().all()
    return [{"code": f.code, "name": f.name, "fund_type": f.fund_type, "nav_current": float(f.nav_current or 0)} for f in funds]


async def analyze_articles_broad(article_ids: list[str]) -> dict:
    """Analyze articles without a specific fund — AI identifies affected sectors/funds.
    Returns {analysis_id, summary, affected_sectors, fund_impacts, matched_funds, raw_output}.
    This is NOT a streaming function — it returns the full result.
    """
    if not settings.deepseek_api_key:
        return {"error": "DeepSeek API key not configured."}

    from sqlalchemy import select as sa_select
    from uuid import UUID as _UUID
    try:
        uuids = [_UUID(aid) for aid in article_ids]
    except ValueError as e:
        return {"error": f"Invalid article ID: {e}"}

    async with async_session() as db:
        r = await db.execute(sa_select(NewsArticle).where(NewsArticle.id.in_(uuids)))
        articles = r.scalars().all()
        if not articles:
            return {"error": "No articles found"}

        # Build prompt
        lines = ["## 待分析资讯"]
        for i, a in enumerate(articles, 1):
            lines.append(f"### 资讯{i}")
            lines.append(f"标题：{a.title}")
            lines.append(f"内容：{a.content or a.title}")
            lines.append("")
        lines.append("请分析以上资讯，识别受影响板块和基金类型，返回JSON。")
        prompt = "\n".join(lines)

        # Call DeepSeek
        try:
            client = get_llm_client()
            response = client.chat.completions.create(
                model=settings.deepseek_model,
                messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
                temperature=0.3, max_tokens=1200,
            )
            raw_output = response.choices[0].message.content
        except Exception as e:
            return {"error": f"LLM API call failed: {str(e)}"}

        # Parse JSON
        parsed = parse_broad_response(raw_output)

        # Match each fund_impact against DB
        all_matched = []
        for impact in parsed.get("fund_impacts", []):
            keywords = impact.get("match_keywords", [])
            matched = await match_funds_by_keywords(db, keywords)
            impact["matched_funds"] = matched
            all_matched.extend(matched)

        # Store analysis
        analysis = AgentAnalysis(
            article_ids=article_ids, fund_code="__broad__",
            sentiment=parsed.get("sentiment", "neutral"),
            sentiment_score=Decimal("0"),
            volatility_estimate="N/A",
            reasoning=parsed.get("overall_reasoning", ""),
            raw_response={"text": raw_output, "parsed": parsed},
        )
        db.add(analysis)
        await db.flush()
        await db.commit()

        return {
            "id": str(analysis.id),
            "article_ids": article_ids,
            "summary": parsed.get("summary", ""),
            "affected_sectors": parsed.get("affected_sectors", []),
            "sentiment": parsed.get("sentiment", "neutral"),
            "fund_impacts": parsed.get("fund_impacts", []),
            "overall_reasoning": parsed.get("overall_reasoning", ""),
            "raw_output": raw_output,
            "created_at": str(analysis.created_at),
        }


def parse_broad_response(raw: str) -> dict:
    """Parse the broad analysis JSON response."""
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
    if json_match:
        raw = json_match.group(1)
    if not raw.strip().startswith('{'):
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(0)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {"summary": "解析失败", "affected_sectors": [], "sentiment": "neutral", "fund_impacts": [], "overall_reasoning": raw[:200]}
    data.setdefault("affected_sectors", [])
    data.setdefault("fund_impacts", [])
    data.setdefault("overall_reasoning", "")
    data.setdefault("summary", "")
    return data


def _step(step: str, status: str, label: str, message: str = "") -> dict:
    return {"type": "step", "step": step, "status": status, "label": label, "message": message}


async def analyze_stream(article_ids: list[str]):
    """Generator: 4-phase step events → token stream → done with article_titles."""
    if not settings.deepseek_api_key:
        yield {"type": "error", "message": "DeepSeek API key not configured."}
        return

    from sqlalchemy import select as sa_select
    from uuid import UUID as _UUID

    # ── Phase 1: Fetch articles ──
    yield _step("fetch", "active", "检索资讯", "正在检索资讯...")

    try:
        uuids = [_UUID(aid) for aid in article_ids]
    except ValueError as e:
        yield {"type": "error", "message": f"Invalid article ID: {str(e)}"}
        return

    async with async_session() as db:
        r = await db.execute(sa_select(NewsArticle).where(NewsArticle.id.in_(uuids)))
        articles = r.scalars().all()
        if not articles:
            yield {"type": "error", "message": "No articles found"}
            return

        # Collect article titles for the done event
        article_titles = [a.title for a in articles]
        yield _step("fetch", "done", "检索资讯", f"已检索 {len(articles)} 条资讯")

        # ── Phase 2: Read & build prompt ──
        yield _step("read", "active", "读取内容", "正在读取资讯内容...")

        lines = ["## 待分析资讯"]
        for i, a in enumerate(articles, 1):
            lines.append(f"### 资讯{i}\n标题：{a.title}\n内容：{a.content or a.title}\n")
        prompt = "\n".join(lines) + "\n请分析以上资讯，识别受影响板块和基金类型，返回JSON。"

        yield _step("read", "done", "读取内容", "资讯内容加载完毕")

        # ── Phase 3: AI analysis with token streaming ──
        yield _step("analyze", "active", "AI 分析", "DeepSeek 分析中...")

        try:
            client = get_llm_client()
            stream = client.chat.completions.create(
                model=settings.deepseek_model,
                messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
                temperature=0.3, max_tokens=1200, stream=True,
            )
            full_text = ""
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    token = chunk.choices[0].delta.content
                    full_text += token
                    yield {"type": "token", "text": token}
        except Exception as e:
            yield {"type": "error", "message": f"LLM API call failed: {str(e)}"}
            return

        yield _step("analyze", "done", "AI 分析", "AI 分析完成")

        # ── Phase 4: Parse + match funds + store ──
        yield _step("match", "active", "匹配基金", "正在匹配基金...")

        parsed = parse_broad_response(full_text)
        all_matched = []
        for impact in parsed.get("fund_impacts", []):
            keywords = impact.get("match_keywords", [])
            matched = await match_funds_by_keywords(db, keywords)
            impact["matched_funds"] = matched
            all_matched.extend(matched)

        analysis = AgentAnalysis(
            article_ids=article_ids, fund_code="__broad__",
            sentiment=parsed.get("sentiment", "neutral"),
            sentiment_score=Decimal("0"), volatility_estimate="N/A",
            reasoning=parsed.get("overall_reasoning", ""),
            raw_response={"text": full_text, "parsed": parsed},
        )
        db.add(analysis)
        await db.flush()
        await db.commit()

        all_fund_count = len(set(f["code"] for f in all_matched))
        yield _step("match", "done", "匹配基金", f"匹配完成，发现 {all_fund_count} 只基金")

        # ── Final: done ──
        yield {"type": "done", "data": {
            "id": str(analysis.id),
            "article_ids": article_ids,
            "article_titles": article_titles,
            "summary": parsed.get("summary", ""),
            "affected_sectors": parsed.get("affected_sectors", []),
            "sentiment": parsed.get("sentiment", "neutral"),
            "fund_impacts": parsed.get("fund_impacts", []),
            "overall_reasoning": parsed.get("overall_reasoning", ""),
            "raw_output": full_text,
            "created_at": str(analysis.created_at),
        }}


async def build_analysis_prompt(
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
            lines.append(f"- {a.get('title', '')}")
        lines.append("")

    lines.append("## 待分析资讯")
    for i, a in enumerate(articles, 1):
        lines.append(f"### 资讯{i}")
        lines.append(f"标题：{a.get('title', '')}")
        lines.append(f"内容：{a.get('content', a.get('title', ''))}")
        lines.append("")

    lines.append("请分析以上资讯对该基金的影响，返回JSON。")
    return "\n".join(lines)


def parse_analysis_response(raw: str) -> dict:
    """Extract and parse JSON from LLM response."""
    # Try markdown code block first
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
    if json_match:
        raw = json_match.group(1)

    # Try to find first {...} block
    if not raw.strip().startswith('{'):
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(0)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {
            "sentiment": "neutral", "sentiment_score": 0.0,
            "volatility_estimate": "N/A", "reasoning": f"Failed to parse response: {raw[:100]}",
        }

    # Validate and clamp
    valid_sentiments = {"bullish", "bearish", "neutral"}
    if data.get("sentiment") not in valid_sentiments:
        data["sentiment"] = "neutral"

    score = float(data.get("sentiment_score", 0))
    data["sentiment_score"] = max(-1.0, min(1.0, score))

    data.setdefault("volatility_estimate", "N/A")
    data.setdefault("reasoning", "")
    return data


async def analyze_articles(article_ids: list[str], fund_code: str) -> dict:
    """Main RAG + LLM analysis pipeline."""
    if not settings.deepseek_api_key:
        return {"error": "DeepSeek API key not configured. Set DEEPSEEK_API_KEY in .env."}

    from sqlalchemy import select as sa_select, desc
    from uuid import UUID as _UUID

    try:
        uuids = [_UUID(aid) for aid in article_ids]
    except ValueError as e:
        return {"error": f"Invalid article ID format: {e}"}

    async with async_session() as db:
        # Fetch articles
        result = await db.execute(sa_select(NewsArticle).where(NewsArticle.id.in_(uuids)))
        articles = result.scalars().all()
        if not articles:
            return {"error": "No articles found"}

        # Fetch fund info
        result = await db.execute(sa_select(Fund).where(Fund.code == fund_code))
        fund = result.scalar_one_or_none()
        fund_info = {
            "name": fund.name if fund else fund_code,
            "nav_current": float(fund.nav_current) if fund else 0,
            "recent_trend": f"近一月净值 {float(fund.nav_current):.4f}" if fund and fund.nav_current else "N/A",
        }

        # RAG: keyword search for articles matching this fund
        r = await db.execute(
            sa_select(NewsArticle).where(NewsArticle.matched_funds.any(fund_code))
            .order_by(desc(NewsArticle.published_at)).limit(5)
        )
        similar_articles = [{"title": a.title, "content": a.content, "published_at": str(a.published_at)} for a in r.scalars().all()]

        # Build prompt
        art_dicts = [{"title": a.title, "content": a.content, "published_at": str(a.published_at)} for a in articles]
        prompt = build_analysis_prompt(art_dicts, fund_info, fund_code, similar_articles)

        # Call DeepSeek
        try:
            client = get_llm_client()
            response = client.chat.completions.create(
                model=settings.deepseek_model,
                messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
                temperature=0.3, max_tokens=800,
            )
            raw_output = response.choices[0].message.content
        except Exception as e:
            logger.error(f"DeepSeek API call failed: {e}")
            return {"error": f"LLM API call failed: {str(e)}"}

        # Parse + store
        parsed = parse_analysis_response(raw_output)
        analysis = AgentAnalysis(
            article_ids=article_ids, fund_code=fund_code,
            sentiment=parsed["sentiment"],
            sentiment_score=Decimal(str(parsed["sentiment_score"])),
            volatility_estimate=parsed.get("volatility_estimate", "N/A"),
            reasoning=parsed.get("reasoning", ""),
            raw_response={"text": raw_output},
        )
        db.add(analysis)
        await db.flush()
        await db.commit()
        logger.info(f"Analysis saved id={analysis.id} for {fund_code}")

        return {
            "id": str(analysis.id), "article_ids": article_ids, "fund_code": fund_code,
            "sentiment": parsed["sentiment"], "sentiment_score": float(parsed["sentiment_score"]),
            "volatility_estimate": parsed.get("volatility_estimate", "N/A"),
            "reasoning": parsed.get("reasoning", ""), "created_at": str(analysis.created_at),
        }


# ═══════════════════════════════════════════════════════════════
# Portfolio-Aware Analysis
# ═══════════════════════════════════════════════════════════════

def _compute_nav_trend(nav_history: list, days: int) -> Optional[float]:
    """Compute NAV change over the last `days` trading days. Returns % change."""
    if not nav_history or len(nav_history) < 2:
        return None
    sorted_history = sorted(nav_history, key=lambda x: str(x.get("date", "")), reverse=True)
    if len(sorted_history) < days:
        days = len(sorted_history) - 1
    if days <= 0:
        return None
    latest = sorted_history[0].get("nav", 0)
    earlier = sorted_history[days].get("nav", 0)
    if earlier and earlier > 0:
        return round((latest - earlier) / earlier * 100, 2)
    return None


def _compute_recent_volatility(nav_history: list, days: int = 20) -> Optional[float]:
    """Compute annualized volatility from recent NAV daily returns."""
    if not nav_history or len(nav_history) < 5:
        return None
    sorted_history = sorted(nav_history, key=lambda x: str(x.get("date", "")), reverse=True)[:days]
    if len(sorted_history) < 3:
        return None
    navs = [h.get("nav", 0) for h in sorted_history if h.get("nav", 0) > 0]
    if len(navs) < 3:
        return None
    # Daily log returns
    import math
    returns = []
    for i in range(len(navs) - 1):
        if navs[i + 1] > 0 and navs[i] > 0:
            returns.append(math.log(navs[i] / navs[i + 1]))
    if not returns:
        return None
    mean_r = sum(returns) / len(returns)
    variance = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1) if len(returns) > 1 else 0
    # Annualize: daily vol * sqrt(252)
    annual_vol = math.sqrt(variance) * math.sqrt(252) * 100
    return round(annual_vol, 2)


async def _aggregate_portfolio_data(
    db,
    article_ids: Optional[list[str]] = None,
) -> dict:
    """Gather all holdings with fund details, news, and quantitative signals."""
    from sqlalchemy import select as sa_select, desc
    from backend.models.user_profile import UserProfile

    # Fetch all holdings
    r = await db.execute(sa_select(Holding).order_by(Holding.buy_amount.desc()))
    holdings = r.scalars().all()

    if not holdings:
        return {"holdings": [], "total_assets": 0, "total_cost": 0, "total_pl": 0, "total_pl_pct": 0, "news_by_fund": {}, "profile": None}

    # Fetch user profile
    pr = await db.execute(sa_select(UserProfile).limit(1))
    profile = pr.scalar_one_or_none()

    # Compute total assets
    total_cost = Decimal("0")
    total_value = 0.0

    portfolio_items = []
    fund_codes = []

    for h in holdings:
        fund_codes.append(h.fund_code)
        # Fetch fund detail
        fr = await db.execute(sa_select(Fund).where(Fund.code == h.fund_code))
        fund = fr.scalar_one_or_none()

        current_nav = float(fund.nav_estimate or fund.nav_current or 0) if fund else 0
        current_value = float(h.current_shares) * current_nav
        cost_value = float(h.buy_amount)
        pl = current_value - cost_value
        pl_pct = (pl / cost_value * 100) if cost_value > 0 else 0.0
        today_change = 0.0
        if fund and fund.nav_current and fund.nav_estimate:
            today_change = (float(fund.nav_estimate) - float(fund.nav_current)) / float(fund.nav_current) * 100

        total_cost += h.buy_amount
        total_value += current_value

        # Quantitative signals
        nav_history = fund.nav_history if fund else []
        trend_5d = _compute_nav_trend(nav_history, 5)
        trend_20d = _compute_nav_trend(nav_history, 20)
        volatility = _compute_recent_volatility(nav_history)

        # Period returns
        period_ret = fund.period_returns if fund else {}
        ret_1m = period_ret.get("近1月") if period_ret else None
        ret_3m = period_ret.get("近3月") if period_ret else None
        ret_1y = period_ret.get("近1年") if period_ret else None

        # Rank info
        rank_info = fund.rank_info if fund else {}
        rank_pct = rank_info.get("percentile") if rank_info else None

        # Fund manager
        manager = fund.fund_manager if fund else {}
        manager_star = manager.get("star") if manager else None

        portfolio_items.append({
            "fund_code": h.fund_code,
            "fund_name": fund.name if fund else h.fund_code,
            "fund_type": fund.fund_type if fund else "未知",
            "buy_amount": float(h.buy_amount),
            "buy_cost": float(h.buy_cost),
            "buy_date": str(h.buy_date),
            "current_shares": float(h.current_shares),
            "current_nav": current_nav,
            "current_value": round(current_value, 2),
            "profit_loss": round(pl, 2),
            "profit_loss_pct": round(pl_pct, 2),
            "today_change_pct": round(today_change, 2),
            "quant_signals": {
                "trend_5d_pct": trend_5d,
                "trend_20d_pct": trend_20d,
                "annual_volatility_pct": volatility,
                "return_1m": ret_1m,
                "return_3m": ret_3m,
                "return_1y": ret_1y,
                "rank_percentile": rank_pct,
                "manager_star": manager_star,
            },
        })

    total_pl = total_value - float(total_cost)
    total_pl_pct = (total_pl / float(total_cost) * 100) if total_cost > 0 else 0.0

    # Compute position weights
    for item in portfolio_items:
        item["position_weight_pct"] = round(item["current_value"] / total_value * 100, 1) if total_value > 0 else 0

    # Fetch related news for each fund using vector similarity search
    news_by_fund: dict[str, list[dict]] = {}
    all_news_ids: set = set()
    try:
        from backend.services.embedding import compute_embedding, search_similar_articles
        for item in portfolio_items:
            code = item["fund_code"]
            fund_name = item["fund_name"]
            fund_type = item["fund_type"]
            # Create query embedding from fund name + type
            query_text = f"{fund_name} {fund_type} 基金 投资 市场"
            query_emb = await compute_embedding(query_text)
            if query_emb and not all(v == 0.0 for v in query_emb):
                similar = await search_similar_articles(query_emb, limit=5, exclude_ids=list(all_news_ids))
                news_by_fund[code] = [
                    {"id": a["id"], "title": a["title"], "source": a.get("source", ""),
                     "published_at": a.get("published_at", ""), "similarity": a.get("similarity", 0)}
                    for a in similar
                ]
                for a in similar:
                    all_news_ids.add(a["id"])
    except Exception as e:
        logger.warning(f"Vector search failed, falling back to keyword: {e}")

    # Fallback: keyword match for funds that got no vector results
    for code in fund_codes:
        if code not in news_by_fund or not news_by_fund[code]:
            nr = await db.execute(
                sa_select(NewsArticle)
                .where(NewsArticle.matched_funds.any(code))
                .order_by(desc(NewsArticle.published_at))
                .limit(5)
            )
            articles = nr.scalars().all()
            news_by_fund[code] = [
                {"id": str(a.id), "title": a.title, "source": a.source or "",
                 "published_at": str(a.published_at) if a.published_at else ""}
                for a in articles
            ]
            for a in articles:
                all_news_ids.add(str(a.id))

    # If specific article_ids requested, fetch them too
    specified_articles = []
    if article_ids:
        from uuid import UUID as _UUID
        try:
            uuids = [_UUID(aid) for aid in article_ids]
            ar = await db.execute(sa_select(NewsArticle).where(NewsArticle.id.in_(uuids)))
            for a in ar.scalars().all():
                specified_articles.append({"id": str(a.id), "title": a.title, "content": a.content or a.title, "source": a.source or ""})
                all_news_ids.add(str(a.id))
        except ValueError:
            pass

    return {
        "holdings": portfolio_items,
        "total_assets": round(total_value, 2),
        "total_cost": float(total_cost),
        "total_pl": round(total_pl, 2),
        "total_pl_pct": round(total_pl_pct, 2),
        "holding_count": len(holdings),
        "news_by_fund": news_by_fund,
        "specified_articles": specified_articles,
        "all_article_ids": list(all_news_ids),
        "profile": profile,
    }


def _build_portfolio_prompt(portfolio_data: dict) -> str:
    """Build the user prompt for portfolio analysis."""
    lines = []

    # ═══ User Investment Profile ═══
    profile = portfolio_data.get("profile")
    if profile:
        risk_labels = {"conservative": "保守型（厌恶风险，重视回撤控制）",
                       "moderate": "稳健型（可接受适度波动）",
                       "aggressive": "激进型（可接受较大回撤，追求高收益）"}
        style_labels = {"growth": "成长型（偏好科技/创新等高成长基金）",
                        "value": "价值型（偏好低估值蓝筹）",
                        "dividend": "红利型（偏好高分红、稳定现金流）",
                        "balanced": "均衡型（成长与价值并重）"}
        horizon_labels = {"short": "短期（1年以内）", "medium": "中期（1-3年）", "long": "长期（3年以上）"}

        lines.append("## ⭐ 用户投资偏好（请务必根据以下偏好调整分析结论）")
        lines.append(f"- 风险承受：{risk_labels.get(profile.risk_tolerance, profile.risk_tolerance)}")
        lines.append(f"- 投资风格：{style_labels.get(profile.investment_style, profile.investment_style)}")
        if profile.preferred_sectors:
            lines.append(f"- 偏好板块：{'、'.join(profile.preferred_sectors)}")
        lines.append(f"- 投资期限：{horizon_labels.get(profile.investment_horizon, profile.investment_horizon)}")
        lines.append(f"- 单只仓位上限：{profile.max_single_position_pct:.0f}%")
        lines.append("")
        lines.append("**偏好应用规则：**")
        if profile.risk_tolerance == "aggressive":
            lines.append("- 你偏好激进，对高成长基金的短期回撤容忍度高，趋势向好时可大胆加仓（ratio 可达 +0.3）")
            lines.append("- 红利/债券等低波动基金除非有特殊机会，否则不建议作为加仓首选")
        elif profile.risk_tolerance == "conservative":
            lines.append("- 你偏好保守，应优先控制回撤和分散风险，对高波动基金建议减仓或仅轻仓持有")
            lines.append("- 红利/债券等稳健类基金应给予更高评分")
        if profile.preferred_sectors:
            lines.append(f"- 偏好板块（{'、'.join(profile.preferred_sectors)}）的基金在评分上应获得加成")
            lines.append("- 不符合偏好板块的基金，即使基本面正常也应提示风格不匹配")
        lines.append("")

    # Portfolio overview
    lines.append("## 用户持仓概览")
    lines.append(f"总资产：¥{portfolio_data['total_assets']:,.0f}")
    lines.append(f"总成本：¥{portfolio_data['total_cost']:,.0f}")
    lines.append(f"累计盈亏：¥{portfolio_data['total_pl']:+,.2f}（{portfolio_data['total_pl_pct']:+.2f}%）")
    lines.append(f"持仓数量：{portfolio_data['holding_count']} 只基金")
    lines.append("")

    # Per-fund detail
    lines.append("## 持仓明细与量化指标")
    for i, h in enumerate(portfolio_data["holdings"], 1):
        q = h["quant_signals"]
        lines.append(f"### 基金{i}：{h['fund_name']}（{h['fund_code']}）")
        lines.append(f"- 类型：{h['fund_type']}")
        lines.append(f"- 持仓成本：¥{h['buy_amount']:,.0f}（成本净值 {h['buy_cost']:.4f}）")
        lines.append(f"- 当前市值：¥{h['current_value']:,.0f}（净值 {h['current_nav']:.4f}）")
        lines.append(f"- 持仓占比：{h['position_weight_pct']:.1f}%")
        lines.append(f"- 浮动盈亏：{h['profit_loss_pct']:+.2f}%（¥{h['profit_loss']:+,.2f}）")
        lines.append(f"- 今日涨跌：{h['today_change_pct']:+.2f}%")

        # Quantitative signals
        signals_strs = []
        if q.get("trend_5d_pct") is not None:
            signals_strs.append(f"5日趋势 {q['trend_5d_pct']:+.2f}%")
        if q.get("trend_20d_pct") is not None:
            signals_strs.append(f"20日趋势 {q['trend_20d_pct']:+.2f}%")
        if q.get("annual_volatility_pct") is not None:
            signals_strs.append(f"年化波动率 {q['annual_volatility_pct']:.1f}%")
        if q.get("return_1m") is not None:
            signals_strs.append(f"近1月回报 {q['return_1m']:+.2f}%")
        if q.get("return_3m") is not None:
            signals_strs.append(f"近3月回报 {q['return_3m']:+.2f}%")
        if q.get("return_1y") is not None:
            signals_strs.append(f"近1年回报 {q['return_1y']:+.2f}%")
        if q.get("rank_percentile") is not None:
            signals_strs.append(f"同类排名前{q['rank_percentile']:.0f}%")
        if q.get("manager_star") is not None:
            signals_strs.append(f"基金经理{q['manager_star']}星")

        if signals_strs:
            lines.append(f"- 量化指标：{' | '.join(signals_strs)}")
        lines.append("")

    # Related news per fund
    news_by_fund = portfolio_data.get("news_by_fund", {})
    if any(news_by_fund.values()):
        lines.append("## 各基金相关最新资讯")
        for h in portfolio_data["holdings"]:
            code = h["fund_code"]
            articles = news_by_fund.get(code, [])
            if articles:
                lines.append(f"### {h['fund_name']}（{code}）相关资讯：")
                for a in articles[:3]:
                    lines.append(f"- [{a.get('source', '')}] {a['title']}")
                lines.append("")

    # Specified articles (user-selected from NewsFeed)
    specified = portfolio_data.get("specified_articles", [])
    if specified:
        lines.append("## 用户指定分析的资讯")
        for i, a in enumerate(specified, 1):
            lines.append(f"### 资讯{i}：{a['title']}")
            lines.append(f"内容：{a.get('content', a['title'])}")
            lines.append("")

    lines.append("## 分析要求")
    lines.append("请基于以上持仓数据、量化指标和相关资讯，对每只持仓基金进行分析，给出加减仓建议。")
    lines.append("注意：suggested_action_ratio 是相对于该基金当前持仓金额的调仓比例，正值=加仓，负值=减仓，范围建议在 -0.3 ~ +0.3 之间。")

    return "\n".join(lines)


def parse_portfolio_response(raw: str) -> dict:
    """Parse the portfolio analysis JSON response from LLM."""
    # Try markdown code block first
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
    if json_match:
        raw = json_match.group(1)
    if not raw.strip().startswith('{'):
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(0)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {
            "portfolio_summary": "解析失败", "overall_sentiment": "neutral",
            "fund_analyses": [], "portfolio_risk": "", "concentration_warning": "",
            "overall_strategy": raw[:300],
        }

    data.setdefault("portfolio_summary", "")
    data.setdefault("overall_sentiment", "neutral")
    data.setdefault("fund_analyses", [])
    data.setdefault("portfolio_risk", "")
    data.setdefault("concentration_warning", "")
    data.setdefault("overall_strategy", "")

    # Validate each fund analysis
    for fa in data.get("fund_analyses", []):
        fa.setdefault("fund_code", "")
        fa.setdefault("fund_name", "")
        fa.setdefault("sentiment", "neutral")
        fa.setdefault("recommendation", "持有")
        fa.setdefault("risk_level", "中")
        fa.setdefault("reasoning", "")
        fa.setdefault("key_signals", "")
        # Clamp score and ratio
        score = float(fa.get("score", 0))
        fa["score"] = max(-1.0, min(1.0, score))
        ratio = float(fa.get("suggested_action_ratio", 0))
        fa["suggested_action_ratio"] = max(-0.5, min(0.5, ratio))

    return data


async def analyze_portfolio_stream(
    article_ids: Optional[list[str]] = None,
):
    """Generator: Portfolio-aware analysis with SSE streaming.

    Phases: fetch → quantitative → analyze → done
    """
    if not settings.deepseek_api_key:
        yield {"type": "error", "message": "DeepSeek API key not configured."}
        return

    # ── Phase 1: Fetch portfolio data ──
    yield _step("fetch", "active", "获取持仓", "正在获取持仓数据...")

    async with async_session() as db:
        portfolio_data = await _aggregate_portfolio_data(db, article_ids)

        if not portfolio_data["holdings"]:
            yield {"type": "error", "message": "暂无持仓数据，请先添加持仓"}
            return

        yield _step("fetch", "done", "获取持仓",
                    f"已获取 {portfolio_data['holding_count']} 只持仓基金")

        # ── Phase 2: Quantitative signals ──
        yield _step("quant", "active", "量化计算", "正在计算技术指标...")

        # Signals are already computed in _aggregate_portfolio_data
        # Summarize for the step message
        signal_count = sum(
            1 for h in portfolio_data["holdings"]
            for v in h["quant_signals"].values() if v is not None
        )
        yield _step("quant", "done", "量化计算",
                    f"计算完成，共 {signal_count} 个量化指标")

        # ── Phase 3: Build prompt ──
        yield _step("read", "active", "构建分析", "正在整合持仓与资讯...")

        prompt = _build_portfolio_prompt(portfolio_data)
        total_news = sum(len(v) for v in portfolio_data["news_by_fund"].values())
        yield _step("read", "done", "构建分析",
                    f"已整合 {portfolio_data['holding_count']} 只基金 + {total_news} 条资讯")

        # ── Phase 4: AI Analysis with token streaming ──
        yield _step("analyze", "active", "AI 深度分析", "DeepSeek 分析中...")

        try:
            client = get_llm_client()
            stream = client.chat.completions.create(
                model=settings.deepseek_model,
                messages=[
                    {"role": "system", "content": PORTFOLIO_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3, max_tokens=2500, stream=True,
            )
            full_text = ""
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    token = chunk.choices[0].delta.content
                    full_text += token
                    yield {"type": "token", "text": token}
        except Exception as e:
            yield {"type": "error", "message": f"LLM API call failed: {str(e)}"}
            return

        yield _step("analyze", "done", "AI 深度分析", "AI 分析完成")

        # ── Phase 5: Parse + store ──
        yield _step("done_step", "active", "保存结果", "正在保存分析结果...")

        parsed = parse_portfolio_response(full_text)

        # Enrich fund analyses with holding quantitative data
        holdings_map = {h["fund_code"]: h for h in portfolio_data["holdings"]}
        for fa in parsed.get("fund_analyses", []):
            code = fa.get("fund_code", "")
            h = holdings_map.get(code)
            if h:
                fa["current_value"] = h["current_value"]
                fa["profit_loss_pct"] = h["profit_loss_pct"]
                fa["position_weight_pct"] = h["position_weight_pct"]
                fa["quant_signals"] = h["quant_signals"]
                fa["today_change_pct"] = h["today_change_pct"]
                # Compute suggested amount
                ratio = fa.get("suggested_action_ratio", 0)
                fa["suggested_amount"] = round(h["current_value"] * ratio, 0)

        # Store analysis
        analysis = AgentAnalysis(
            article_ids=portfolio_data.get("all_article_ids", []),
            fund_code="__portfolio__",
            sentiment=parsed.get("overall_sentiment", "neutral"),
            sentiment_score=Decimal("0"),
            volatility_estimate="N/A",
            reasoning=parsed.get("portfolio_summary", ""),
            raw_response={"text": full_text, "parsed": parsed, "portfolio_data": {
                "total_assets": portfolio_data["total_assets"],
                "total_pl_pct": portfolio_data["total_pl_pct"],
                "holding_count": portfolio_data["holding_count"],
            }},
        )
        db.add(analysis)
        await db.flush()
        await db.commit()

        yield _step("done_step", "done", "保存结果", "分析结果已保存")

        # ── Final: done ──
        yield {
            "type": "done", "data": {
                "id": str(analysis.id),
                "portfolio_summary": parsed.get("portfolio_summary", ""),
                "overall_sentiment": parsed.get("overall_sentiment", "neutral"),
                "fund_analyses": parsed.get("fund_analyses", []),
                "portfolio_risk": parsed.get("portfolio_risk", ""),
                "concentration_warning": parsed.get("concentration_warning", ""),
                "overall_strategy": parsed.get("overall_strategy", ""),
                "portfolio_data": {
                    "total_assets": portfolio_data["total_assets"],
                    "total_pl_pct": portfolio_data["total_pl_pct"],
                    "holding_count": portfolio_data["holding_count"],
                },
                "created_at": str(analysis.created_at),
            },
        }
