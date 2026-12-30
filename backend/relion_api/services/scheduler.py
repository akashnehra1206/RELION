"""Optional in-process scheduler for GitHub repository discovery."""
import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler

from relion_api.db.session import SessionLocal
from relion_api.services.discovery import scan_repositories

logger = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def _scheduled_scan() -> None:
    db = SessionLocal()
    try:
        result = scan_repositories(db)
        logger.info("RELION scheduled discovery completed: %s", result)
    except Exception:
        logger.exception("RELION scheduled discovery failed")
    finally:
        db.close()


def start_discovery_scheduler() -> None:
    global _scheduler
    if os.getenv("RELION_DISCOVERY_ENABLED", "false").lower() not in {"1", "true", "yes"}:
        logger.info("RELION discovery scheduler disabled")
        return
    if _scheduler and _scheduler.running:
        return
    interval = max(60, int(os.getenv("RELION_DISCOVERY_INTERVAL_SECONDS", "300")))
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(_scheduled_scan, "interval", seconds=interval,
                       id="relion-repository-discovery", max_instances=1,
                       coalesce=True, replace_existing=True)
    _scheduler.start()
    logger.info("RELION discovery scheduler started with %s-second interval", interval)


def stop_discovery_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
