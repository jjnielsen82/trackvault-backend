"""
World Athletics data module
Uses local historical data (461K+ performances from 1935-2023)
Data source: github.com/thomascamminady/world-athletics-database
"""
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime
from typing import Optional, List, Dict, Any

# Import the data loader
try:
    from data_loader import (
        load_world_athletics_data,
        get_top_performances,
        get_athlete_performances,
        get_athlete_prs,
        get_yearly_progression,
        get_country_stats,
        search_athletes,
        get_event_records,
        get_head_to_head,
        get_statistics_summary,
        get_events,
        get_countries,
        seconds_to_time,
        format_performances_table
    )
    HAS_DATA = True
except ImportError:
    HAS_DATA = False
    print("Data loader not available. Run from backend directory.")


def parse_time_to_seconds(time_str: str) -> Optional[float]:
    """Convert time string to seconds (e.g., '9.58', '3:43.13', '2:01:39')"""
    if not time_str:
        return None

    time_str = time_str.strip()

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


def get_event_distance_meters(event: str) -> Optional[float]:
    """Map event name to distance in meters"""
    event_distances = {
        '100 metres': 100, '200 metres': 200, '400 metres': 400,
        '800 metres': 800, '1500 metres': 1500, 'one mile': 1609.34,
        '3000 metres': 3000, '5000 metres': 5000, '10000 metres': 10000,
        'half marathon': 21097.5, 'marathon': 42195,
        '110 metres hurdles': 110, '100 metres hurdles': 100,
        '400 metres hurdles': 400, '3000 metres steeplechase': 3000,
    }

    event_lower = event.lower()
    for name, dist in event_distances.items():
        if name in event_lower:
            return dist

    return None


# Event name mappings (display name -> database name)
EVENT_MAPPINGS = {
    '100m': '100 Metres',
    '200m': '200 Metres',
    '400m': '400 Metres',
    '800m': '800 Metres',
    '1500m': '1500 Metres',
    'mile': 'One Mile',
    '3000m': '3000 Metres',
    '5000m': '5000 Metres',
    '10000m': '10000 Metres',
    '10k': '10000 Metres',
    'half marathon': 'Half Marathon',
    'marathon': 'Marathon',
    '110mh': '110 Metres Hurdles',
    '100mh': '100 Metres Hurdles',
    '400mh': '400 Metres Hurdles',
    'steeple': '3000 Metres Steeplechase',
    '3000m sc': '3000 Metres Steeplechase',
}


def normalize_event_name(event: str) -> str:
    """Convert common event abbreviations to database format"""
    return EVENT_MAPPINGS.get(event.lower(), event)


class WorldAthleticsData:
    """Client for accessing World Athletics historical data"""

    def __init__(self):
        if not HAS_DATA:
            raise ImportError("Data loader module required")
        # Pre-load data
        load_world_athletics_data()

    def search_athletes(self, query: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Search for athletes by name"""
        return search_athletes(query, limit)

    def get_top_list(
        self,
        event: str,
        gender: str = 'M',
        year: Optional[int] = None,
        country: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get top performances for an event.

        Args:
            event: Event name (e.g., "1500m", "100m", "Marathon")
            gender: "M" or "F"
            year: Filter to specific year (optional)
            country: Filter to country code (optional)
            limit: Max results

        Returns:
            List of performance dictionaries
        """
        event_name = normalize_event_name(event)

        df = get_top_performances(
            event=event_name,
            gender=gender.upper(),
            year=year,
            country=country,
            limit=limit
        )

        results = []
        for _, row in df.iterrows():
            results.append({
                'rank': row.get('Rank'),
                'mark': row['Mark'],
                'athlete': row['Competitor'],
                'country': row['Nat'],
                'venue': row['Venue'],
                'date': row['Date'].strftime('%Y-%m-%d') if hasattr(row['Date'], 'strftime') else str(row['Date']),
                'score': row.get('Score'),
                'wind': row.get('Wind')
            })

        return results

    def get_athlete_history(self, name: str, event: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get all performances for an athlete"""
        event_name = normalize_event_name(event) if event else None
        df = get_athlete_performances(name, event_name)

        results = []
        for _, row in df.iterrows():
            results.append({
                'date': row['Date'].strftime('%Y-%m-%d') if hasattr(row['Date'], 'strftime') else str(row['Date']),
                'event': row['Event'],
                'mark': row['Mark'],
                'seconds': row['MarkSeconds'],
                'venue': row['Venue'],
                'rank': row.get('Rank')
            })

        return results

    def get_personal_bests(self, name: str) -> List[Dict[str, Any]]:
        """Get personal records for an athlete"""
        df = get_athlete_prs(name)

        results = []
        for _, row in df.iterrows():
            results.append({
                'event': row['Event'],
                'mark': row['Mark'],
                'seconds': row['MarkSeconds'],
                'date': row['Date'].strftime('%Y-%m-%d') if hasattr(row['Date'], 'strftime') else str(row['Date']),
                'venue': row['Venue']
            })

        return results

    def get_world_records(self, event: str) -> Dict[str, Dict]:
        """Get world records for an event"""
        event_name = normalize_event_name(event)
        return get_event_records(event_name)

    def get_yearly_bests(self, event: str, gender: str = 'M') -> List[Dict[str, Any]]:
        """Get world-leading performance for each year"""
        event_name = normalize_event_name(event)
        df = get_yearly_progression(event_name, gender.upper(), 'best')

        results = []
        for _, row in df.iterrows():
            results.append({
                'year': int(row['Year']),
                'best_seconds': row['WorldLead'],
                'best_mark': seconds_to_time(row['WorldLead'])
            })

        return results

    def compare_athletes(self, athlete1: str, athlete2: str, event: Optional[str] = None) -> Dict:
        """Compare two athletes' performances"""
        event_name = normalize_event_name(event) if event else None
        df = get_head_to_head(athlete1, athlete2, event_name)

        return {
            'comparison': df.to_dict('records'),
            'athlete1': athlete1,
            'athlete2': athlete2
        }

    def get_country_rankings(self, event: str, gender: str = 'M', top_n: int = 20) -> List[Dict]:
        """Get country rankings for an event"""
        event_name = normalize_event_name(event)
        df = get_country_stats(event_name, gender.upper(), top_n)

        return df.to_dict('records')

    def get_stats(self) -> Dict[str, Any]:
        """Get overall dataset statistics"""
        return get_statistics_summary()

    def list_events(self) -> List[str]:
        """Get all available events"""
        return get_events()

    def list_countries(self) -> List[str]:
        """Get all available countries"""
        return get_countries()


def fetch_world_athletics_sample() -> Dict[str, Any]:
    """
    Fetch sample data to verify everything is working.
    """
    if not HAS_DATA:
        return {"error": "Data loader not available"}

    try:
        client = WorldAthleticsData()

        # Get stats
        stats = client.get_stats()

        # Sample search
        athletes = client.search_athletes("Ingebrigtsen", limit=3)

        # Sample top list
        top_1500 = client.get_top_list("1500m", "M", limit=5)

        # World records
        records_100m = client.get_world_records("100m")

        return {
            "status": "connected",
            "total_performances": stats['total_performances'],
            "unique_athletes": stats['unique_athletes'],
            "date_range": stats['date_range'],
            "sample_search": athletes,
            "sample_top_list": top_1500,
            "sample_records": records_100m
        }

    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    print("=" * 60)
    print("WORLD ATHLETICS DATA MODULE")
    print("=" * 60)

    result = fetch_world_athletics_sample()

    if "error" in result:
        print(f"Error: {result['error']}")
    else:
        print(f"\nStatus: {result['status']}")
        print(f"Total performances: {result['total_performances']:,}")
        print(f"Unique athletes: {result['unique_athletes']:,}")
        print(f"Date range: {result['date_range']['earliest']} to {result['date_range']['latest']}")

        print(f"\n--- Search: 'Ingebrigtsen' ---")
        for a in result['sample_search']:
            events = a.get('Event', [])[:3]
            print(f"  {a['Competitor']} ({a['Nat']}) - {', '.join(events)}")

        print(f"\n--- Top 5 Men's 1500m All-Time ---")
        for p in result['sample_top_list']:
            print(f"  {p['rank']}. {p['athlete']} ({p['country']}) - {p['mark']} | {p['venue']} | {p['date']}")

        print(f"\n--- 100m World Records ---")
        for gender, data in result['sample_records'].items():
            print(f"  {gender.title()}: {data['mark']} - {data['athlete']} ({data['country']}) - {data['date']}")

    print("\n" + "=" * 60)

    # Additional demos
    print("\n--- Jakob Ingebrigtsen Personal Bests ---")
    client = WorldAthleticsData()
    pbs = client.get_personal_bests("Jakob INGEBRIGTSEN")
    for pb in pbs:
        print(f"  {pb['event']}: {pb['mark']} ({pb['date']})")

    print("\n--- Yearly 1500m World Leads (Last 10 Years) ---")
    yearly = client.get_yearly_bests("1500m", "M")
    for y in yearly[-10:]:
        print(f"  {y['year']}: {y['best_mark']}")
