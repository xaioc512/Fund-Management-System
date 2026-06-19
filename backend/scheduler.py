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
