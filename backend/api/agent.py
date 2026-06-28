import json
import asyncio
from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from backend.database import get_db
from backend.models.analysis import AgentAnalysis
from backend.schemas.agent import AnalyzeRequest, AnalysisOut, AnalysisListOut
from backend.schemas.common import APIResponse
from backend.services.agent_service import analyze_articles, analyze_articles_broad, analyze_stream
from backend.services.agent_graph import run_agent_stream
from backend.services.report import export_html
from backend.models.news import NewsArticle

router = APIRouter(prefix="/api/agent", tags=["agent"])


async def _build_title_map(db: AsyncSession, article_ids: list[str]) -> dict[str, str]:
    """Batch-query NewsArticle titles for a list of article IDs."""
    if not article_ids:
        return {}
    from uuid import UUID
    title_map = {}
    try:
        uuids = [UUID(aid) for aid in article_ids]
        art_result = await db.execute(
            select(NewsArticle.id, NewsArticle.title).where(NewsArticle.id.in_(uuids))
        )
        for row in art_result.all():
            title_map[str(row.id)] = row.title
    except ValueError:
        pass  # malformed UUIDs — skip gracefully
    return title_map


def _enrich_analysis_out(a, title_map: dict[str, str]):
    """Populate article_titles on AnalysisOut from title_map."""
    item = AnalysisOut.model_validate(a)
    item.article_titles = [title_map.get(aid, "") for aid in (a.article_ids or [])]
    return item


@router.post("/analyze")
async def run_analysis(body: AnalyzeRequest):
    """Broad analysis — no specific fund required, AI identifies affected sectors/funds."""
    if body.fund_code:
        # Legacy: single-fund analysis
        result = await analyze_articles(body.article_ids, body.fund_code)
    else:
        result = await analyze_articles_broad(body.article_ids)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse(data=result)


@router.post("/analyze-stream")
async def run_analysis_stream(body: AnalyzeRequest):
    """SSE streaming analysis — tokens stream in real-time."""
    async def event_stream():
        async for event in analyze_stream(body.article_ids):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            if event.get("type") in ("done", "error"):
                break
    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/history")
async def list_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    query = select(AgentAnalysis).order_by(AgentAnalysis.created_at.desc())
    count_q = select(func.count(AgentAnalysis.id))
    total = (await db.execute(count_q)).scalar()
    offset = (page - 1) * page_size
    result = await db.execute(query.offset(offset).limit(page_size))
    analyses = result.scalars().all()

    # Collect all article IDs across this page of analyses
    all_article_ids = set()
    for a in analyses:
        for aid in (a.article_ids or []):
            all_article_ids.add(aid)

    title_map = await _build_title_map(db, list(all_article_ids))

    return APIResponse(data=AnalysisListOut(
        items=[_enrich_analysis_out(a, title_map) for a in analyses],
        total=total, page=page, page_size=page_size,
    ).model_dump())


@router.get("/analysis/{analysis_id}")
async def get_analysis(analysis_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AgentAnalysis).where(AgentAnalysis.id == analysis_id))
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    title_map = await _build_title_map(db, analysis.article_ids or [])
    return APIResponse(data=_enrich_analysis_out(analysis, title_map).model_dump())


@router.post("/analyze-multi-agent")
async def run_multi_agent(body: AnalyzeRequest):
    """Multi-Agent Analysis v2: Skill-injected LangGraph pipeline with async streaming.

    SSE streaming with real-time per-agent progress. Uses Three-Gate Review,
    Six-Dimension Scoring, and Sell Trigger Detection from fund-investment-guide.
    """
    from backend.services.agent_service import _aggregate_portfolio_data

    async def event_stream():
        yield _sse("step", {"step": "data", "status": "active", "label": "数据聚合", "message": "正在获取持仓和资讯..."})

        article_ids = body.article_ids if body.article_ids else None
        from backend.database import async_session
        async with async_session() as db:
            portfolio_data = await _aggregate_portfolio_data(db, article_ids)

        if not portfolio_data.get("holdings"):
            yield _sse("error", {"message": "暂无持仓数据"})
            return

        profile = portfolio_data.get("profile")
        profile_dict = None
        if profile:
            profile_dict = {
                "risk_tolerance": profile.risk_tolerance,
                "investment_style": profile.investment_style,
                "preferred_sectors": profile.preferred_sectors,
                "investment_horizon": profile.investment_horizon,
                "max_single_position_pct": profile.max_single_position_pct,
            }

        all_news = []
        for news_list in portfolio_data.get("news_by_fund", {}).values():
            all_news.extend(news_list)

        yield _sse("step", {"step": "data", "status": "done", "label": "数据聚合",
                   "message": f"已加载 {len(portfolio_data['holdings'])} 只基金 + {len(all_news)} 条资讯"})

        # ── Run async streaming agent pipeline ──
        async for event in run_agent_stream(
            holdings=portfolio_data["holdings"],
            total_assets=portfolio_data["total_assets"],
            profile=profile_dict,
            news_context=all_news[:10],
        ):
            if event.get("type") == "agent":
                yield _sse("agent", {"agent": event["agent"], "status": event["status"], "summary": event.get("summary", "")})
            elif event.get("type") == "done":
                result = event["data"]
                # Store
                async with async_session() as db:
                    analysis = AgentAnalysis(
                        article_ids=list({n.get("id", "") for n in all_news}),
                        fund_code="__portfolio_multi__",
                        sentiment=result.get("final_output", {}).get("overall_sentiment", "neutral"),
                        sentiment_score=0, volatility_estimate="N/A",
                        reasoning=result.get("final_output", {}).get("portfolio_summary", ""),
                        raw_response={"multi_agent": result},
                    )
                    db.add(analysis)
                    await db.flush()
                    await db.commit()
                    yield _sse("done", {
                        "id": str(analysis.id),
                        "result": result.get("final_output", {}),
                        "node_timings": result.get("node_timings", {}),
                        "messages": result.get("messages", []),
                    })
            elif event.get("type") == "error":
                yield _sse("error", {"message": str(event.get("message", ""))})
            else:
                yield _sse("step", {"step": event.get("step", ""), "status": "active", "label": event.get("label", ""), "message": event.get("message", "")})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/analysis/{analysis_id}/export")
async def export_analysis(analysis_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AgentAnalysis).where(AgentAnalysis.id == analysis_id))
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    html = export_html({
        "raw_response": analysis.raw_response or {},
    })
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html)


def _sse(event_type: str, data: dict) -> str:
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


@router.post("/portfolio-analysis")
async def run_portfolio_analysis(body: AnalyzeRequest):
    """Portfolio-aware analysis: AI knows user holdings + quantitative signals → per-fund 加减仓 recommendations.

    Streaming SSE endpoint. Accepts optional article_ids for news context.
    """
    article_ids = body.article_ids if body.article_ids else None

    async def event_stream():
        async for event in analyze_portfolio_stream(article_ids):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            if event.get("type") in ("done", "error"):
                break

    return StreamingResponse(event_stream(), media_type="text/event-stream")
