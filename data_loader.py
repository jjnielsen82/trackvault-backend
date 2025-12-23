"""
Data loader for World Athletics historical data
Provides fast analytics on 461K+ performances from 1935-2023
"""
import os
import pandas as pd
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path

# Data file path
DATA_DIR = Path(__file__).parent / "data"
WA_DATA_FILE = DATA_DIR / "world_athletics.csv"

# Cache for loaded data
_cached_df = None


def load_world_athletics_data(force_reload: bool = False) -> pd.DataFrame:
    """
    Load the World Athletics dataset into a pandas DataFrame.
    Data is cached in memory for subsequent calls.

    Returns:
        DataFrame with columns: Rank, Mark, Competitor, DOB, Nat, Pos, Venue,
        Date, Results Score, Mark [meters or seconds], Event, Wind, Sex
    """
    global _cached_df

    if _cached_df is not None and not force_reload:
        return _cached_df

    if not WA_DATA_FILE.exists():
        raise FileNotFoundError(
            f"World Athletics data not found at {WA_DATA_FILE}. "
            "Run the data download script first."
        )

    df = pd.read_csv(WA_DATA_FILE, delimiter=';')

    # Parse dates
    df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
    df['DOB'] = pd.to_datetime(df['DOB'], errors='coerce')

    # Add derived columns
    df['Year'] = df['Date'].dt.year
    df['Month'] = df['Date'].dt.month

    # Normalize gender
    df['Gender'] = df['Sex'].map({'male': 'M', 'female': 'F'})

    # Rename for consistency
    df = df.rename(columns={
        'Mark [meters or seconds]': 'MarkSeconds',
        'Results Score': 'Score'
    })

    _cached_df = df
    return df


def get_events() -> List[str]:
    """Get list of all available events"""
    df = load_world_athletics_data()
    return sorted(df['Event'].unique().tolist())


def get_countries() -> List[str]:
    """Get list of all countries"""
    df = load_world_athletics_data()
    return sorted(df['Nat'].dropna().unique().tolist())


def get_date_range() -> tuple:
    """Get earliest and latest date in dataset"""
    df = load_world_athletics_data()
    return df['Date'].min(), df['Date'].max()


# =============================================================================
# ANALYTICS FUNCTIONS
# =============================================================================

def get_top_performances(
    event: str,
    gender: str = 'M',
    limit: int = 100,
    year: Optional[int] = None,
    country: Optional[str] = None
) -> pd.DataFrame:
    """
    Get top all-time performances for an event.

    Args:
        event: Event name (e.g., "1500 Metres", "100 Metres", "Marathon")
        gender: 'M' or 'F'
        limit: Number of results to return
        year: Filter to specific year (optional)
        country: Filter to specific country code (optional)

    Returns:
        DataFrame sorted by performance (fastest/best first)
    """
    df = load_world_athletics_data()

    # Filter
    mask = (df['Event'] == event) & (df['Gender'] == gender)

    if year:
        mask &= (df['Year'] == year)

    if country:
        mask &= (df['Nat'] == country)

    result = df[mask].copy()

    # Sort by performance (lower is better for time events)
    result = result.sort_values('MarkSeconds').head(limit)

    return result[['Rank', 'Mark', 'Competitor', 'DOB', 'Nat', 'Venue', 'Date', 'Score', 'Wind']]


def get_athlete_performances(
    name: str,
    event: Optional[str] = None
) -> pd.DataFrame:
    """
    Get all performances for an athlete.

    Args:
        name: Athlete name (partial match supported)
        event: Filter to specific event (optional)

    Returns:
        DataFrame of athlete's performances
    """
    df = load_world_athletics_data()

    # Case-insensitive partial match
    mask = df['Competitor'].str.contains(name, case=False, na=False)

    if event:
        mask &= (df['Event'] == event)

    result = df[mask].sort_values('Date', ascending=False)

    return result[['Date', 'Event', 'Mark', 'MarkSeconds', 'Venue', 'Nat', 'Rank']]


def get_athlete_prs(name: str) -> pd.DataFrame:
    """
    Get personal records for an athlete across all events.

    Args:
        name: Athlete name

    Returns:
        DataFrame with best performance per event
    """
    df = load_world_athletics_data()

    mask = df['Competitor'].str.contains(name, case=False, na=False)
    athlete_df = df[mask]

    # Group by event and get best (minimum time/distance)
    prs = athlete_df.loc[athlete_df.groupby('Event')['MarkSeconds'].idxmin()]

    return prs[['Event', 'Mark', 'MarkSeconds', 'Date', 'Venue']].sort_values('Event')


def get_yearly_progression(
    event: str,
    gender: str = 'M',
    stat: str = 'best'
) -> pd.DataFrame:
    """
    Get yearly progression of performances for an event.

    Args:
        event: Event name
        gender: 'M' or 'F'
        stat: 'best' for world lead, 'top10' for average of top 10

    Returns:
        DataFrame with year and performance metric
    """
    df = load_world_athletics_data()

    mask = (df['Event'] == event) & (df['Gender'] == gender)
    event_df = df[mask]

    if stat == 'best':
        result = event_df.groupby('Year')['MarkSeconds'].min().reset_index()
        result.columns = ['Year', 'WorldLead']
    else:
        # Average of top 10 per year
        result = event_df.groupby('Year').apply(
            lambda x: x.nsmallest(10, 'MarkSeconds')['MarkSeconds'].mean()
        ).reset_index()
        result.columns = ['Year', 'Top10Average']

    return result.sort_values('Year')


def get_country_stats(
    event: str,
    gender: str = 'M',
    top_n: int = 20
) -> pd.DataFrame:
    """
    Get country statistics for an event.

    Args:
        event: Event name
        gender: 'M' or 'F'
        top_n: Number of top countries to return

    Returns:
        DataFrame with country, count, best mark, average
    """
    df = load_world_athletics_data()

    mask = (df['Event'] == event) & (df['Gender'] == gender)
    event_df = df[mask]

    stats = event_df.groupby('Nat').agg({
        'MarkSeconds': ['count', 'min', 'mean'],
        'Competitor': 'nunique'
    }).reset_index()

    stats.columns = ['Country', 'Performances', 'Best', 'Average', 'Athletes']
    stats = stats.sort_values('Best').head(top_n)

    return stats


def search_athletes(query: str, limit: int = 20) -> List[Dict[str, Any]]:
    """
    Search for athletes by name.

    Args:
        query: Search string
        limit: Max results to return

    Returns:
        List of athlete dictionaries with name, country, events
    """
    df = load_world_athletics_data()

    mask = df['Competitor'].str.contains(query, case=False, na=False)
    matches = df[mask]

    # Get unique athletes with their info
    athletes = matches.groupby('Competitor').agg({
        'Nat': 'first',
        'DOB': 'first',
        'Gender': 'first',
        'Event': lambda x: list(x.unique())
    }).reset_index()

    athletes = athletes.head(limit)

    return athletes.to_dict('records')


def get_event_records(event: str) -> Dict[str, Dict]:
    """
    Get world records (best performances) for an event.

    Returns dict with 'men' and 'women' records.
    """
    df = load_world_athletics_data()

    results = {}

    for gender, gender_name in [('M', 'men'), ('F', 'women')]:
        mask = (df['Event'] == event) & (df['Gender'] == gender)
        event_df = df[mask]

        if len(event_df) > 0:
            best = event_df.loc[event_df['MarkSeconds'].idxmin()]
            results[gender_name] = {
                'mark': best['Mark'],
                'seconds': best['MarkSeconds'],
                'athlete': best['Competitor'],
                'country': best['Nat'],
                'date': best['Date'].strftime('%Y-%m-%d') if pd.notna(best['Date']) else None,
                'venue': best['Venue']
            }

    return results


def get_head_to_head(
    athlete1: str,
    athlete2: str,
    event: Optional[str] = None
) -> pd.DataFrame:
    """
    Compare two athletes' performances.

    Args:
        athlete1: First athlete name
        athlete2: Second athlete name
        event: Optional event filter

    Returns:
        DataFrame comparing their performances
    """
    df = load_world_athletics_data()

    a1_mask = df['Competitor'].str.contains(athlete1, case=False, na=False)
    a2_mask = df['Competitor'].str.contains(athlete2, case=False, na=False)

    if event:
        a1_mask &= (df['Event'] == event)
        a2_mask &= (df['Event'] == event)

    a1_df = df[a1_mask][['Event', 'Mark', 'MarkSeconds', 'Date']].copy()
    a1_df.columns = ['Event', f'{athlete1}_Mark', f'{athlete1}_Seconds', f'{athlete1}_Date']

    a2_df = df[a2_mask][['Event', 'Mark', 'MarkSeconds', 'Date']].copy()
    a2_df.columns = ['Event', f'{athlete2}_Mark', f'{athlete2}_Seconds', f'{athlete2}_Date']

    # Get best by event for each
    a1_best = a1_df.loc[a1_df.groupby('Event')[f'{athlete1}_Seconds'].idxmin()]
    a2_best = a2_df.loc[a2_df.groupby('Event')[f'{athlete2}_Seconds'].idxmin()]

    comparison = pd.merge(a1_best, a2_best, on='Event', how='outer')

    return comparison


def get_statistics_summary() -> Dict[str, Any]:
    """
    Get overall dataset statistics.
    """
    df = load_world_athletics_data()

    return {
        'total_performances': len(df),
        'unique_athletes': df['Competitor'].nunique(),
        'unique_countries': df['Nat'].nunique(),
        'events': len(df['Event'].unique()),
        'date_range': {
            'earliest': df['Date'].min().strftime('%Y-%m-%d') if pd.notna(df['Date'].min()) else None,
            'latest': df['Date'].max().strftime('%Y-%m-%d') if pd.notna(df['Date'].max()) else None
        },
        'gender_breakdown': df['Gender'].value_counts().to_dict(),
        'top_events': df['Event'].value_counts().head(10).to_dict()
    }


# =============================================================================
# FORMAT HELPERS
# =============================================================================

def seconds_to_time(seconds: float) -> str:
    """Convert seconds to display time format"""
    if pd.isna(seconds):
        return ""

    if seconds < 60:
        return f"{seconds:.2f}"
    elif seconds < 3600:
        mins = int(seconds // 60)
        secs = seconds % 60
        return f"{mins}:{secs:05.2f}"
    else:
        hours = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours}:{mins:02d}:{secs:05.2f}"


def format_performances_table(df: pd.DataFrame) -> str:
    """Format a performances DataFrame for display"""
    lines = []
    for _, row in df.iterrows():
        date_str = row['Date'].strftime('%Y-%m-%d') if pd.notna(row.get('Date')) else ''
        lines.append(f"{row.get('Rank', '')}. {row['Competitor']} ({row['Nat']}) - {row['Mark']} | {row['Venue']} | {date_str}")
    return '\n'.join(lines)


if __name__ == "__main__":
    # Test the data loader
    print("Loading World Athletics data...")
    df = load_world_athletics_data()

    print(f"\n=== Dataset Statistics ===")
    stats = get_statistics_summary()
    print(f"Total performances: {stats['total_performances']:,}")
    print(f"Unique athletes: {stats['unique_athletes']:,}")
    print(f"Countries: {stats['unique_countries']}")
    print(f"Date range: {stats['date_range']['earliest']} to {stats['date_range']['latest']}")

    print(f"\n=== Top 10 Men's 1500m All-Time ===")
    top_1500 = get_top_performances("1500 Metres", "M", limit=10)
    print(format_performances_table(top_1500))

    print(f"\n=== World Records: 100 Metres ===")
    records = get_event_records("100 Metres")
    for gender, data in records.items():
        print(f"  {gender.title()}: {data['mark']} - {data['athlete']} ({data['country']}) - {data['date']}")

    print(f"\n=== Search: 'Ingebrigtsen' ===")
    athletes = search_athletes("Ingebrigtsen", limit=5)
    for a in athletes:
        print(f"  {a['Competitor']} ({a['Nat']}) - Events: {', '.join(a['Event'][:3])}")
