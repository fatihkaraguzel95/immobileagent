import logging
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

import database
from scraper_service import ScraperService

logger = logging.getLogger(__name__)

_scheduler: Optional[BackgroundScheduler] = None


def _scrape_all_profiles():
    """Her sabah 08:00'de çalışacak görev."""
    logger.info("Scheduled scrape başlıyor...")
    try:
        rows = database.execute(
            "SELECT * FROM search_profiles WHERE is_active = TRUE",
            fetch="all"
        )
        if not rows:
            logger.info("Aktif profil bulunamadı, scrape atlandı")
            return

        for row in rows:
            profile = dict(row)
            logger.info(f"Profil taraniyor: {profile.get('name')} ({profile.get('city')})")
            try:
                service = ScraperService(profile)
                result = service.run()
                logger.info(f"Profil tamamlandı: {result['found']} bulundu, {result['new']} yeni")
            except Exception as e:
                logger.error(f"Profil scraping hatası ({profile.get('name')}): {e}")

    except Exception as e:
        logger.error(f"Scheduled scrape hatası: {e}")


def start_scheduler():
    global _scheduler
    _scheduler = BackgroundScheduler(timezone="Europe/Berlin")
    _scheduler.add_job(
        _scrape_all_profiles,
        trigger=CronTrigger(hour=8, minute=0, timezone="Europe/Berlin"),
        id="daily_scrape",
        name="Günlük Emlak Tarama (08:00)",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    _scheduler.start()
    logger.info("Scheduler başlatıldı - sonraki çalışma: her gün 08:00 (Europe/Berlin)")


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler durduruldu")


def run_now(profile_id: Optional[str] = None):
    """Manuel tetikleme."""
    logger.info(f"Manuel scrape tetiklendi (profile_id={profile_id})")
    try:
        if profile_id:
            row = database.execute(
                "SELECT * FROM search_profiles WHERE id = %s AND is_active = TRUE",
                [profile_id], fetch="one"
            )
            if row:
                service = ScraperService(dict(row))
                result = service.run()
                logger.info(f"Manuel scrape tamamlandı: {result}")
            else:
                logger.warning(f"Profil bulunamadı: {profile_id}")
        else:
            _scrape_all_profiles()
    except Exception as e:
        logger.error(f"Manuel scrape hatası: {e}")
