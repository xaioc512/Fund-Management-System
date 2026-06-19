from fastapi import APIRouter
from backend.scheduler import sync_nav_job, sync_news_job, sync_status
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.post("/nav")
async def trigger_nav_sync():
    await sync_nav_job()
    return APIResponse(message="NAV sync triggered")


@router.post("/news")
async def trigger_news_sync():
    await sync_news_job()
    return APIResponse(message="News sync triggered")


@router.get("/status")
async def get_sync_status():
    return APIResponse(data=sync_status)
