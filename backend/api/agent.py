from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from backend.database import get_db
from backend.models.analysis import AgentAnalysis
from backend.schemas.agent import AnalyzeRequest, AnalysisOut, AnalysisListOut
from backend.schemas.common import APIResponse
from backend.services.agent_service import analyze_articles

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/analyze")
async def run_analysis(body: AnalyzeRequest, db: AsyncSession = Depends(get_db)):
    result = await analyze_articles(body.article_ids, body.fund_code)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse(data=result)


@router.get("/history")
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
        total=total, page=page, page_size=page_size,
    ).model_dump())


@router.get("/analysis/{analysis_id}")
async def get_analysis(analysis_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AgentAnalysis).where(AgentAnalysis.id == analysis_id)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return APIResponse(data=AnalysisOut.model_validate(analysis).model_dump())
