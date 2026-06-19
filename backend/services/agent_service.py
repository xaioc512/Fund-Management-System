import json
import re
import logging
from decimal import Decimal
from openai import OpenAI
from backend.config import settings
from backend.database import async_session
from backend.models.news import NewsArticle
from backend.models.fund import Fund
from backend.models.analysis import AgentAnalysis

logger = logging.getLogger(__name__)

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
  "reasoning": "推理过程，150字以内"
}"""


def get_llm_client():
    return OpenAI(
        api_key=settings.deepseek_api_key or "sk-placeholder",
        base_url=settings.deepseek_base_url,
    )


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
    """Main RAG + LLM analysis pipeline. Stores results in AgentAnalysis."""
    # Check API key
    if not settings.deepseek_api_key:
        return {
            "id": "mock-no-api-key",
            "article_ids": article_ids,
            "fund_code": fund_code,
            "sentiment": "neutral",
            "sentiment_score": 0.0,
            "volatility_estimate": "N/A",
            "reasoning": "DeepSeek API key not configured. Set DEEPSEEK_API_KEY in .env.",
            "created_at": "2026-01-01T00:00:00",
        }

    async with async_session() as db:
        from sqlalchemy import select as sa_select

        # Fetch articles
        result = await db.execute(
            sa_select(NewsArticle).where(NewsArticle.id.in_(article_ids))
        )
        articles = result.scalars().all()
        if not articles:
            return {"error": "No articles found"}

        # Fetch fund info
        result = await db.execute(
            sa_select(Fund).where(Fund.code == fund_code)
        )
        fund = result.scalar_one_or_none()
        fund_info = {
            "name": fund.name if fund else fund_code,
            "nav_current": float(fund.nav_current) if fund else 0,
            "recent_trend": "N/A",
        }

        # Build prompt
        art_dicts = [
            {"title": a.title, "content": a.content, "published_at": str(a.published_at)}
            for a in articles
        ]
        prompt = build_analysis_prompt(art_dicts, fund_info, fund_code)

        # Call DeepSeek
        try:
            client = get_llm_client()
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
        except Exception as e:
            logger.error(f"DeepSeek API call failed: {e}")
            return {"error": f"LLM API call failed: {str(e)}"}

        # Parse response
        parsed = parse_analysis_response(raw_output)

        # Store in DB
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
