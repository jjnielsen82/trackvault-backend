"""
Configuration settings for TrackVault backend
"""
import os
from pathlib import Path

# Base paths
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "trackvault.db"

# Scraping settings
SCRAPE_DELAY = 2  # seconds between requests
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

# API settings (use environment variables in production)
API_HOST = os.environ.get("HOST", "0.0.0.0")
API_PORT = int(os.environ.get("PORT", 5001))
DEBUG = os.environ.get("DEBUG", "true").lower() == "true"

# Frontend URL for CORS (set in production)
FRONTEND_URL = os.environ.get("FRONTEND_URL", "*")

# Ensure data directory exists
DATA_DIR.mkdir(exist_ok=True)
