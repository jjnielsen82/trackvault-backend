#!/usr/bin/env python3
"""
TrackVault Scraper Runner
Run all scrapers to populate the database
"""
import argparse
import sys
from datetime import datetime

from database import init_db, get_session, Athlete, Result
from scrapers.tfrrs import run_tfrrs_scrape, scrape_top_performances
from scrapers.milesplit import run_milesplit_scrape, scrape_state_rankings

# Try to import worldathletics
try:
    from scrapers.world_athletics import scrape_top_lists, fetch_world_athletics_sample, HAS_WA_PACKAGE
except ImportError:
    HAS_WA_PACKAGE = False


def print_db_stats():
    """Print current database statistics"""
    session = get_session()

    athletes = session.query(Athlete).count()
    results = session.query(Result).count()

    print(f"\n📊 Database Stats:")
    print(f"   Athletes: {athletes:,}")
    print(f"   Results:  {results:,}")

    session.close()


def run_all(year: int = None):
    """Run all scrapers"""
    if year is None:
        year = datetime.now().year

    print("=" * 50)
    print("🏃 TrackVault Scraper")
    print("=" * 50)

    # Initialize database
    print("\n📦 Initializing database...")
    init_db()

    # World Athletics (if available)
    if HAS_WA_PACKAGE:
        print("\n🌍 Scraping World Athletics (elite results)...")
        scrape_top_lists(year=year)
    else:
        print("\n⚠️  Skipping World Athletics (package not installed)")
        print("   Install with: pip install worldathletics")

    # TFRRS (college)
    print("\n🎓 Scraping TFRRS (college results)...")
    run_tfrrs_scrape(
        events=['800', '1500', 'mile', '5000'],
        year=year
    )

    # MileSplit (high school)
    print("\n🏫 Scraping MileSplit (high school results)...")
    run_milesplit_scrape(
        states=['ca', 'tx', 'ny', 'fl', 'il'],
        events=['800m', '1600m', '3200m'],
        year=year
    )

    print_db_stats()
    print("\n✅ Scraping complete!")


def run_quick_test():
    """Run a quick test scrape"""
    print("🧪 Running quick test scrape...")

    init_db()

    # Just scrape one state, one event
    print("Scraping CA 1600m rankings...")
    rankings = scrape_state_rankings('ca', '1600m', 'boys')
    print(f"Found {len(rankings)} rankings")

    if rankings:
        print("\nTop 5:")
        for r in rankings[:5]:
            print(f"  {r.get('rank', '?')}. {r.get('athlete', 'Unknown')} - {r.get('mark', 'N/A')}")

    print_db_stats()


def main():
    parser = argparse.ArgumentParser(description='TrackVault Data Scraper')

    parser.add_argument('--source', choices=['all', 'tfrrs', 'milesplit', 'worldathletics'],
                        default='all', help='Data source to scrape')
    parser.add_argument('--year', type=int, default=datetime.now().year,
                        help='Year to scrape (default: current year)')
    parser.add_argument('--test', action='store_true',
                        help='Run quick test scrape')
    parser.add_argument('--stats', action='store_true',
                        help='Show database stats only')

    args = parser.parse_args()

    if args.stats:
        init_db()
        print_db_stats()
        return

    if args.test:
        run_quick_test()
        return

    if args.source == 'all':
        run_all(args.year)
    elif args.source == 'tfrrs':
        init_db()
        run_tfrrs_scrape(year=args.year)
        print_db_stats()
    elif args.source == 'milesplit':
        init_db()
        run_milesplit_scrape(year=args.year)
        print_db_stats()
    elif args.source == 'worldathletics':
        if HAS_WA_PACKAGE:
            init_db()
            scrape_top_lists(year=args.year)
            print_db_stats()
        else:
            print("❌ worldathletics package not installed")
            print("   Install with: pip install worldathletics")
            sys.exit(1)


if __name__ == '__main__':
    main()
