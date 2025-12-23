"""
MileSplit scraper for high school track & field and cross country results
Note: Some features require MileSplit subscription for full access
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

from database import get_session, Athlete, Meet, Result, init_db
from config import SCRAPE_DELAY, USER_AGENT

BASE_URL = "https://www.milesplit.com"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# State subdomains
STATES = [
    'al', 'ak', 'az', 'ar', 'ca', 'co', 'ct', 'de', 'fl', 'ga',
    'hi', 'id', 'il', 'in', 'ia', 'ks', 'ky', 'la', 'me', 'md',
    'ma', 'mi', 'mn', 'ms', 'mo', 'mt', 'ne', 'nv', 'nh', 'nj',
    'nm', 'ny', 'nc', 'nd', 'oh', 'ok', 'or', 'pa', 'ri', 'sc',
    'sd', 'tn', 'tx', 'ut', 'vt', 'va', 'wa', 'wv', 'wi', 'wy', 'dc'
]

EVENT_CODES = {
    '100m': '100', '200m': '200', '400m': '400',
    '800m': '800', '1600m': '1600', 'Mile': 'mile',
    '3200m': '3200', '2 Mile': '2mile',
    '100mH': '100h', '110mH': '110h', '300mH': '300h', '400mH': '400h',
    '5K XC': '5k',
}


def parse_time_to_seconds(time_str: str) -> Optional[float]:
    """Convert time string to seconds"""
    if not time_str:
        return None

    time_str = time_str.strip()
    time_str = re.sub(r'[a-zA-Z*#]', '', time_str)  # Remove letters and symbols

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


def get_state_url(state: str) -> str:
    """Get the MileSplit URL for a state"""
    return f"https://{state.lower()}.milesplit.com"


def scrape_state_rankings(state: str, event: str, gender: str = 'boys', year: int = None) -> List[Dict]:
    """
    Scrape state rankings for an event

    Args:
        state: Two-letter state code (e.g., 'ca', 'tx')
        event: Event name (e.g., '1600m', '800m')
        gender: 'boys' or 'girls'
        year: Year to search
    """
    if year is None:
        year = datetime.now().year

    rankings = []
    state_url = get_state_url(state)

    # MileSplit ranking URL structure (approximate)
    event_code = EVENT_CODES.get(event, event.lower().replace(' ', ''))
    url = f"{state_url}/rankings/events/high-school-{gender}/{event_code}/{year}"

    soup = fetch_page(url)
    if not soup:
        return rankings

    # Find ranking table
    table = soup.select_one('table.rankings, table.leaderboard, table')
    if not table:
        return rankings

    rows = table.select('tr')
    rank = 0

    for row in rows:
        cells = row.select('td')
        if len(cells) >= 3:
            rank += 1

            # Try to get athlete link
            athlete_link = row.select_one('a[href*="/athletes/"]')
            athlete_id = None
            if athlete_link:
                href = athlete_link.get('href', '')
                match = re.search(r'/athletes/(\d+)', href)
                if match:
                    athlete_id = match.group(1)

            rankings.append({
                'rank': rank,
                'athlete': cells[0].get_text(strip=True) if len(cells) > 0 else None,
                'athlete_id': athlete_id,
                'grade': cells[1].get_text(strip=True) if len(cells) > 1 else None,
                'team': cells[2].get_text(strip=True) if len(cells) > 2 else None,
                'mark': cells[3].get_text(strip=True) if len(cells) > 3 else None,
                'meet': cells[4].get_text(strip=True) if len(cells) > 4 else None,
                'state': state.upper(),
            })

    return rankings


def scrape_meet_results(meet_url: str) -> Dict:
    """
    Scrape results from a MileSplit meet page
    """
    results = {
        'meet_info': {},
        'events': []
    }

    soup = fetch_page(meet_url)
    if not soup:
        return results

    # Get meet info
    title = soup.select_one('h1, .meet-name')
    if title:
        results['meet_info']['name'] = title.get_text(strip=True)

    date_elem = soup.select_one('.meet-date, .date')
    if date_elem:
        results['meet_info']['date'] = date_elem.get_text(strip=True)

    venue_elem = soup.select_one('.venue, .location')
    if venue_elem:
        results['meet_info']['venue'] = venue_elem.get_text(strip=True)

    # Find event sections
    event_sections = soup.select('.event-results, .event-section')

    for section in event_sections:
        event_name_elem = section.select_one('h2, h3, .event-name')
        event_name = event_name_elem.get_text(strip=True) if event_name_elem else "Unknown"

        table = section.select_one('table')
        if not table:
            continue

        event_results = []
        rows = table.select('tr')

        for row in rows[1:]:  # Skip header
            cells = row.select('td')
            if len(cells) >= 3:
                event_results.append({
                    'place': cells[0].get_text(strip=True),
                    'athlete': cells[1].get_text(strip=True),
                    'team': cells[2].get_text(strip=True) if len(cells) > 2 else None,
                    'mark': cells[3].get_text(strip=True) if len(cells) > 3 else None,
                })

        if event_results:
            results['events'].append({
                'event': event_name,
                'results': event_results
            })

    return results


def scrape_athlete_profile(state: str, athlete_id: str) -> Dict:
    """
    Scrape an athlete's profile
    """
    profile = {
        'info': {},
        'prs': [],
        'results': []
    }

    state_url = get_state_url(state)
    url = f"{state_url}/athletes/{athlete_id}"

    soup = fetch_page(url)
    if not soup:
        return profile

    # Basic info
    name_elem = soup.select_one('h1, .athlete-name')
    if name_elem:
        profile['info']['name'] = name_elem.get_text(strip=True)

    team_elem = soup.select_one('.team, .school')
    if team_elem:
        profile['info']['team'] = team_elem.get_text(strip=True)

    grade_elem = soup.select_one('.grade, .class-year')
    if grade_elem:
        profile['info']['grade'] = grade_elem.get_text(strip=True)

    # PRs
    pr_section = soup.select_one('.personal-bests, .prs')
    if pr_section:
        pr_items = pr_section.select('li, tr')
        for item in pr_items:
            text = item.get_text(strip=True)
            # Parse "1600m: 4:12.34" format
            match = re.match(r'([^:]+):\s*(.+)', text)
            if match:
                profile['prs'].append({
                    'event': match.group(1).strip(),
                    'mark': match.group(2).strip()
                })

    return profile


def save_rankings_to_db(rankings: List[Dict], event: str, gender: str, state: str):
    """
    Save scraped rankings to database
    """
    session = get_session()

    for entry in rankings:
        # Find or create athlete
        athlete = None
        if entry.get('athlete_id'):
            athlete = session.query(Athlete).filter_by(
                external_id=f"ms_{state}_{entry['athlete_id']}"
            ).first()

        if not athlete:
            athlete = Athlete(
                external_id=f"ms_{state}_{entry.get('athlete_id', '')}" if entry.get('athlete_id') else None,
                name=entry.get('athlete', 'Unknown'),
                team=entry.get('team'),
                state=state.upper(),
                gender='M' if gender.lower() == 'boys' else 'F',
                level='HS'
            )
            session.add(athlete)
            session.flush()

        # Create result
        time_seconds = parse_time_to_seconds(entry.get('mark', ''))

        result = Result(
            athlete_id=athlete.id,
            event=event,
            event_type='track',
            mark=entry.get('mark'),
            time_seconds=time_seconds,
            place=entry.get('rank'),
            grade=entry.get('grade')
        )
        session.add(result)

    session.commit()
    session.close()
    print(f"Saved {len(rankings)} rankings for {state.upper()} {event}")


def run_milesplit_scrape(states: List[str] = None, events: List[str] = None, year: int = None):
    """
    Run MileSplit scrape for specified states and events
    """
    if states is None:
        states = ['ca', 'tx', 'ny', 'fl', 'il']  # Top states by participation

    if events is None:
        events = ['800m', '1600m', 'Mile', '3200m']

    if year is None:
        year = datetime.now().year

    init_db()

    for state in states:
        for event in events:
            for gender in ['boys', 'girls']:
                print(f"Scraping MileSplit: {state.upper()} {year} {gender} {event}...")

                rankings = scrape_state_rankings(state, event, gender, year)

                if rankings:
                    save_rankings_to_db(
                        rankings,
                        event=event,
                        gender=gender,
                        state=state
                    )

                time.sleep(SCRAPE_DELAY)

    print("MileSplit scrape complete!")


if __name__ == "__main__":
    # Test with a sample scrape
    print("Testing MileSplit scraper...")
    print("Fetching California 1600m rankings...")

    rankings = scrape_state_rankings('ca', '1600m', 'boys')
    print(f"Found {len(rankings)} rankings")

    if rankings:
        print("Top 5:")
        for r in rankings[:5]:
            print(f"  {r['rank']}. {r['athlete']} ({r['team']}) - {r['mark']}")
