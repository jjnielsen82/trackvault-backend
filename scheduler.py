#!/usr/bin/env python3
"""
TrackVault Scheduler
Runs scrapers on a schedule to keep data fresh
"""
import schedule
import time
import logging
from datetime import datetime

from database import init_db
from scrapers.tfrrs import run_tfrrs_scrape
from scrapers.milesplit import run_milesplit_scrape

# Try to import worldathletics
try:
    from scrapers.world_athletics import scrape_top_lists, HAS_WA_PACKAGE
except ImportError:
    HAS_WA_PACKAGE = False

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def scrape_job():
    """Main scraping job"""
    year = datetime.now().year
    logger.info(f"Starting scheduled scrape for {year}")

    try:
        # TFRRS - college results
        logger.info("Scraping TFRRS...")
        run_tfrrs_scrape(
            events=['800', '1500', 'mile', '5000', '10000'],
            year=year
        )

        # MileSplit - high school results
        logger.info("Scraping MileSplit...")
        run_milesplit_scrape(
            states=['ca', 'tx', 'ny', 'fl', 'il', 'pa', 'oh', 'va', 'nc', 'co'],
            events=['800m', '1600m', 'Mile', '3200m'],
            year=year
        )

        # World Athletics - elite results
        if HAS_WA_PACKAGE:
            logger.info("Scraping World Athletics...")
            scrape_top_lists(year=year)

        logger.info("Scheduled scrape complete!")

    except Exception as e:
        logger.error(f"Error during scheduled scrape: {e}")


def run_scheduler():
    """Run the scheduler"""
    logger.info("TrackVault Scheduler starting...")

    # Initialize database
    init_db()

    # Schedule jobs
    # Run full scrape daily at 3 AM
    schedule.every().day.at("03:00").do(scrape_job)

    # Also run immediately on start
    logger.info("Running initial scrape...")
    scrape_job()

    logger.info("Scheduler running. Press Ctrl+C to stop.")

    # Keep running
    while True:
        schedule.run_pending()
        time.sleep(60)  # Check every minute


if __name__ == '__main__':
    try:
        run_scheduler()
    except KeyboardInterrupt:
        logger.info("Scheduler stopped.")
