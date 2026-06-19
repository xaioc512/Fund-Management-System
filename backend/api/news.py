from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional
from backend.database import get_db
from backend.models.news import NewsArticle
from backend.models.sector import Sector
from backend.schemas.news import NewsOut, NewsListOut, SectorOut
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/news", tags=["news"])


@router.get("")
async def list_news(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    sector: Optional[str] = None,
    fund_code: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(NewsArticle).order_by(NewsArticle.published_at.desc().nulls_last())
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
        total=total, page=page, page_size=page_size,
    ).model_dump())


@router.get("/sectors")
async def list_sectors(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Sector).order_by(Sector.name))
    sectors = result.scalars().all()
    return APIResponse(data=[SectorOut.model_validate(s) for s in sectors])


@router.get("/{article_id}")
async def get_article(article_id: str, db: AsyncSession = Depends(get_db)):
    from uuid import UUID
    try:
        uid = UUID(article_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid article ID")
    result = await db.execute(select(NewsArticle).where(NewsArticle.id == uid))
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return APIResponse(data=NewsOut.model_validate(article).model_dump())
