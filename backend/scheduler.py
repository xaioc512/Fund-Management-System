import logging
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from backend.services.fund_sync import sync_all_funds
from backend.services.news_crawler import crawl_and_store_news
from backend.config import settings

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


async def check_alerts_job():
    """Check all enabled price alerts using real-time NAV estimates."""
    from backend.database import async_session
    from backend.models.alert import PriceAlert
    from backend.services.fund_sync import fetch_realtime_estimate
    from sqlalchemy import select as sa_select

    async with async_session() as db:
        r = await db.execute(sa_select(PriceAlert).where(PriceAlert.enabled == True))
        alerts = r.scalars().all()
        if not alerts:
            return

        for alert in alerts:
            try:
                estimate = await fetch_realtime_estimate(alert.fund_code)
                if not estimate or not estimate.get("estimate_change_pct"):
                    continue
                change_pct = float(estimate["estimate_change_pct"])
                if abs(change_pct) >= alert.threshold_pct:
                    direction = "📈" if change_pct >= 0 else "📉"
                    logger.info(
                        f"ALERT {direction} {alert.fund_name}({alert.fund_code}) "
                        f"日内涨跌 {change_pct:+.2f}% 触发阈值 ±{alert.threshold_pct}%"
                    )
                    alert.last_triggered_at = datetime.now().astimezone()
            except Exception as e:
                logger.warning(f"Alert check failed for {alert.fund_code}: {e}")
        await db.commit()


def start_scheduler():
    scheduler.add_job(sync_nav_job, "interval", minutes=settings.fund_sync_interval_minutes, id="nav_sync")
    scheduler.add_job(sync_news_job, "interval", minutes=settings.news_sync_interval_minutes, id="news_sync")
    # Check alerts every 5 minutes during trading hours (job runs always; actual API data only available during market hours)
    scheduler.add_job(check_alerts_job, "interval", minutes=5, id="check_alerts")
    scheduler.start()
    logger.info(f"Scheduler started: nav={settings.fund_sync_interval_minutes}min, news={settings.news_sync_interval_minutes}min, alerts=5min")


def stop_scheduler():
    scheduler.shutdown()
