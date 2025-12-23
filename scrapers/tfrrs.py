"""
TFRRS (Track & Field Results Reporting System) scraper
Pulls college track & field and cross country results
"""
import sys
sys.path.append('..')

import requests
from bs4 import BeautifulSoup
import time
import re
from datetime import datetime
from typing import Optional, List, Dict
from urllib.parse import urljoin

from database import get_session, Athlete, Meet, Result, Team, init_db
from config import SCRAPE_DELAY, USER_AGENT

BASE_URL = "https://www.tfrrs.org"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def parse_time_to_seconds(time_str: str) -> Optional[float]:
    """Convert time string to seconds"""
    if not time_str:
        return None

    time_str = time_str.strip()

    # Remove any trailing characters like 'a' for auto-time
    time_str = re.sub(r'[a-zA-Z]$', '', time_str)

    try:
        parts = time_str.split(':')

        if len(parts) == 1:
            return float(parts[0])
        elif len(parts) == 2:
            mins, secs = parts
            return float(mins) * 60 + float(secs)
        elif len(parts) == 3:
            hours, mins, secs = parts
            return float(hours) * 3600 + float(mins) * 60 + float(secs)
    except (ValueError, TypeError):
        pass

    return None


def fetch_page(url: str) -> Optional[BeautifulSoup]:
    """Fetch a page and return BeautifulSoup object"""
    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()
        return BeautifulSoup(response.text, 'lxml')
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return None


def scrape_meet_list(year: int = None, division: str = None) -> List[Dict]:
    """
    Scrape list of meets from TFRRS
    """
    if year is None:
        year = datetime.now().year

    meets = []

    # TFRRS meet calendar URL structure
    url = f"{BASE_URL}/results.html"

    soup = fetch_page(url)
    if not soup:
        return meets

    # Find meet links - structure varies, this is approximate
    meet_links = soup.select('a[href*="/results/"]')

    for link in meet_links[:50]:  # Limit to avoid too many requests
        href = link.get('href', '')
        name = link.get_text(strip=True)

        if name and '/results/' in href:
            meets.append({
                'name': name,
                'url': urljoin(BASE_URL, href),
                'external_id': href.split('/')[-1] if '/' in href else None
            })

    return meets


def scrape_meet_results(meet_url: str) -> Dict:
    """
    Scrape all results from a specific meet
    """
    results = {
        'meet_info': {},
        'events': []
    }

    soup = fetch_page(meet_url)
    if not soup:
        return results

    # Get meet name and info
    title = soup.select_one('h1, .meet-title, title')
    if title:
        results['meet_info']['name'] = title.get_text(strip=True)

    # Find event result tables
    # TFRRS typically has tables with class patterns like 'results-table'
    tables = soup.select('table')

    for table in tables:
        # Try to identify event name from headers or preceding elements
        event_header = table.find_previous(['h2', 'h3', 'h4'])
        event_name = event_header.get_text(strip=True) if event_header else "Unknown"

        rows = table.select('tr')
        event_results = []

        for row in rows[1:]:  # Skip header row
            cells = row.select('td')
            if len(cells) >= 3:
                result = {
                    'place': cells[0].get_text(strip=True) if len(cells) > 0 else None,
                    'athlete': cells[1].get_text(strip=True) if len(cells) > 1 else None,
                    'team': cells[2].get_text(strip=True) if len(cells) > 2 else None,
                    'mark': cells[3].get_text(strip=True) if len(cells) > 3 else None,
                }
                event_results.append(result)

        if event_results:
            results['events'].append({
                'event': event_name,
                'results': event_results
            })

    return results


def scrape_athlete_profile(athlete_url: str) -> Dict:
    """
    Scrape an athlete's profile and all their results
    """
    profile = {
        'info': {},
        'prs': [],
        'results': []
    }

    soup = fetch_page(athlete_url)
    if not soup:
        return profile

    # Get athlete name
    name_elem = soup.select_one('h1, .athlete-name')
    if name_elem:
        profile['info']['name'] = name_elem.get_text(strip=True)

    # Get team/school
    team_elem = soup.select_one('.team-name, a[href*="/teams/"]')
    if team_elem:
        profile['info']['team'] = team_elem.get_text(strip=True)

    # Find PR table
    pr_table = soup.select_one('table.prs, .personal-records table')
    if pr_table:
        rows = pr_table.select('tr')
        for row in rows[1:]:
            cells = row.select('td')
            if len(cells) >= 2:
                profile['prs'].append({
                    'event': cells[0].get_text(strip=True),
                    'mark': cells[1].get_text(strip=True)
                })

    return profile


def scrape_top_performances(event: str, gender: str = 'm', year: int = None, division: str = 'd1') -> List[Dict]:
    """
    Scrape top performance list for an event

    Args:
        event: Event code (e.g., '800', '1500', '5000', 'mile')
        gender: 'm' or 'f'
        year: Year to search (defaults to current)
        division: 'd1', 'd2', 'd3', 'naia', 'juco'
    """
    if year is None:
        year = datetime.now().year

    performances = []

    # Build URL - structure may vary
    # Example: https://www.tfrrs.org/lists/3989/2024_NCAA_Div_I_Outdoor_Qualifying/800m
    url = f"{BASE_URL}/lists/{year}_NCAA_Div_I_Outdoor_Qualifying/{event}{gender}"

    soup = fetch_page(url)
    if not soup:
        return performances

    # Find performance table
    table = soup.select_one('table.performances, table.results, table')
    if not table:
        return performances

    rows = table.select('tr')
    rank = 0

    for row in rows:
        cells = row.select('td')
        if len(cells) >= 4:
            rank += 1

            # Extract athlete link for external ID
            athlete_link = row.select_one('a[href*="/athletes/"]')
            athlete_id = None
            if athlete_link:
                href = athlete_link.get('href', '')
                match = re.search(r'/athletes/(\d+)', href)
                if match:
                    athlete_id = match.group(1)

            performances.append({
                'rank': rank,
                'athlete': cells[0].get_text(strip=True) if len(cells) > 0 else None,
                'athlete_id': athlete_id,
                'team': cells[1].get_text(strip=True) if len(cells) > 1 else None,
                'mark': cells[2].get_text(strip=True) if len(cells) > 2 else None,
                'meet': cells[3].get_text(strip=True) if len(cells) > 3 else None,
                'date': cells[4].get_text(strip=True) if len(cells) > 4 else None,
            })

    return performances


def save_performances_to_db(performances: List[Dict], event: str, gender: str, level: str = 'College'):
    """
    Save scraped performances to database
    """
    session = get_session()

    for perf in performances:
        # Find or create athlete
        athlete = None
        if perf.get('athlete_id'):
            athlete = session.query(Athlete).filter_by(
                external_id=f"tfrrs_{perf['athlete_id']}"
            ).first()

        if not athlete and perf.get('athlete'):
            # Try to find by name and team
            athlete = session.query(Athlete).filter_by(
                name=perf['athlete'],
                team=perf.get('team')
            ).first()

        if not athlete:
            athlete = Athlete(
                external_id=f"tfrrs_{perf.get('athlete_id', '')}" if perf.get('athlete_id') else None,
                name=perf.get('athlete', 'Unknown'),
                team=perf.get('team'),
                gender='M' if gender.lower() == 'm' else 'F',
                level=level
            )
            session.add(athlete)
            session.flush()

        # Create result
        time_seconds = parse_time_to_seconds(perf.get('mark', ''))

        result = Result(
            athlete_id=athlete.id,
            event=event,
            event_type='track',
            mark=perf.get('mark'),
            time_seconds=time_seconds,
            place=perf.get('rank')
        )
        session.add(result)

    session.commit()
    session.close()
    print(f"Saved {len(performances)} performances for {event}")


def run_tfrrs_scrape(events: List[str] = None, year: int = None):
    """
    Run full TFRRS scrape for specified events
    """
    if events is None:
        events = ['800', '1500', 'mile', '3000', '5000', '10000']

    if year is None:
        year = datetime.now().year

    init_db()

    for event in events:
        for gender in ['m', 'f']:
            print(f"Scraping TFRRS: {year} {gender.upper()} {event}...")

            performances = scrape_top_performances(event, gender, year)

            if performances:
                save_performances_to_db(
                    performances,
                    event=event,
                    gender=gender,
                    level='College'
                )

            time.sleep(SCRAPE_DELAY)

    print("TFRRS scrape complete!")


if __name__ == "__main__":
    # Test with a sample scrape
    print("Testing TFRRS scraper...")
    meets = scrape_meet_list()
    print(f"Found {len(meets)} recent meets")

    if meets:
        print("Sample meets:")
        for meet in meets[:5]:
            print(f"  - {meet['name']}")
