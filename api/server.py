"""
TrackVault API Server
Serves data to the frontend from the scraped database
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, jsonify, request
from flask_cors import CORS
from sqlalchemy import desc, func
from datetime import datetime

from database import get_session, Athlete, Meet, Result, Ranking, Team, init_db
from config import API_HOST, API_PORT, DEBUG

# Import World Athletics data module
try:
    from scrapers.world_athletics import WorldAthleticsData
    HAS_WA_DATA = True
    wa_client = WorldAthleticsData()
except ImportError as e:
    HAS_WA_DATA = False
    wa_client = None
    print(f"World Athletics data not available: {e}")

app = Flask(__name__)
CORS(app)  # Allow frontend to access API


# ============================================
# Helper Functions
# ============================================

def format_time(seconds):
    """Convert seconds to display time string"""
    if seconds is None:
        return None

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


def athlete_to_dict(athlete):
    """Convert Athlete model to dict"""
    return {
        'id': athlete.id,
        'name': athlete.name,
        'gender': athlete.gender,
        'team': athlete.team,
        'state': athlete.state,
        'country': athlete.country,
        'level': athlete.level
    }


def result_to_dict(result, include_athlete=True, include_meet=True):
    """Convert Result model to dict"""
    data = {
        'id': result.id,
        'event': result.event,
        'mark': result.mark,
        'time_seconds': result.time_seconds,
        'time_display': format_time(result.time_seconds),
        'place': result.place,
        'grade': result.grade,
        'is_pr': result.is_pr,
        'is_sr': result.is_sr,
    }

    if include_athlete and result.athlete:
        data['athlete'] = athlete_to_dict(result.athlete)

    if include_meet and result.meet:
        data['meet'] = {
            'id': result.meet.id,
            'name': result.meet.name,
            'date': result.meet.date.isoformat() if result.meet.date else None,
            'venue': result.meet.venue,
            'city': result.meet.city,
            'state': result.meet.state
        }

    return data


def meet_to_dict(meet):
    """Convert Meet model to dict"""
    return {
        'id': meet.id,
        'name': meet.name,
        'date': meet.date.isoformat() if meet.date else None,
        'end_date': meet.end_date.isoformat() if meet.end_date else None,
        'venue': meet.venue,
        'city': meet.city,
        'state': meet.state,
        'country': meet.country,
        'level': meet.level,
        'indoor': meet.indoor
    }


# ============================================
# API Routes
# ============================================

@app.route('/')
def index():
    """API status"""
    return jsonify({
        'name': 'TrackVault API',
        'version': '1.0.0',
        'status': 'running'
    })


@app.route('/api/stats')
def get_stats():
    """Get database statistics"""
    session = get_session()

    stats = {
        'athletes': session.query(Athlete).count(),
        'results': session.query(Result).count(),
        'meets': session.query(Meet).count(),
        'teams': session.query(Team).count(),
        'last_updated': datetime.utcnow().isoformat()
    }

    session.close()
    return jsonify(stats)


# ============================================
# Athletes
# ============================================

@app.route('/api/athletes')
def get_athletes():
    """
    Get athletes with optional filters

    Query params:
        - q: Search query (name)
        - gender: M or F
        - state: State code
        - level: HS, College, Pro
        - limit: Max results (default 50)
        - offset: Pagination offset
    """
    session = get_session()

    query = session.query(Athlete)

    # Search by name
    search = request.args.get('q')
    if search:
        query = query.filter(Athlete.name.ilike(f'%{search}%'))

    # Filters
    gender = request.args.get('gender')
    if gender:
        query = query.filter(Athlete.gender == gender.upper())

    state = request.args.get('state')
    if state:
        query = query.filter(Athlete.state == state.upper())

    level = request.args.get('level')
    if level:
        query = query.filter(Athlete.level == level)

    # Pagination
    limit = min(int(request.args.get('limit', 50)), 100)
    offset = int(request.args.get('offset', 0))

    total = query.count()
    athletes = query.offset(offset).limit(limit).all()

    session.close()

    return jsonify({
        'total': total,
        'limit': limit,
        'offset': offset,
        'data': [athlete_to_dict(a) for a in athletes]
    })


@app.route('/api/athletes/<int:athlete_id>')
def get_athlete(athlete_id):
    """Get athlete by ID with their results"""
    session = get_session()

    athlete = session.query(Athlete).filter_by(id=athlete_id).first()
    if not athlete:
        session.close()
        return jsonify({'error': 'Athlete not found'}), 404

    # Get their results
    results = session.query(Result).filter_by(athlete_id=athlete_id)\
        .order_by(desc(Result.created_at)).limit(50).all()

    data = athlete_to_dict(athlete)
    data['results'] = [result_to_dict(r, include_athlete=False) for r in results]

    # Calculate PRs per event
    prs = {}
    for result in results:
        if result.event not in prs:
            prs[result.event] = result
        elif result.time_seconds and prs[result.event].time_seconds:
            if result.time_seconds < prs[result.event].time_seconds:
                prs[result.event] = result

    data['prs'] = {event: result_to_dict(r, include_athlete=False) for event, r in prs.items()}

    session.close()
    return jsonify(data)


# ============================================
# Results & Rankings
# ============================================

@app.route('/api/results')
def get_results():
    """
    Get results/performances with filters

    Query params:
        - event: Event name (e.g., '1600m', '800m')
        - gender: M or F
        - level: HS, College, Pro
        - state: State code
        - year: Year
        - limit: Max results
        - offset: Pagination offset
    """
    session = get_session()

    query = session.query(Result).join(Athlete)

    event = request.args.get('event')
    if event:
        query = query.filter(Result.event.ilike(f'%{event}%'))

    gender = request.args.get('gender')
    if gender:
        query = query.filter(Athlete.gender == gender.upper())

    level = request.args.get('level')
    if level:
        query = query.filter(Athlete.level == level)

    state = request.args.get('state')
    if state:
        query = query.filter(Athlete.state == state.upper())

    # Order by time (fastest first)
    query = query.filter(Result.time_seconds.isnot(None))\
        .order_by(Result.time_seconds)

    # Pagination
    limit = min(int(request.args.get('limit', 50)), 100)
    offset = int(request.args.get('offset', 0))

    total = query.count()
    results = query.offset(offset).limit(limit).all()

    session.close()

    return jsonify({
        'total': total,
        'limit': limit,
        'offset': offset,
        'data': [result_to_dict(r) for r in results]
    })


@app.route('/api/rankings/<event>')
def get_event_rankings(event):
    """
    Get rankings for a specific event

    Query params:
        - gender: M or F
        - level: HS, College, Pro
        - state: State code (for state rankings)
        - year: Year
        - limit: Max results (default 100)
    """
    session = get_session()

    query = session.query(Result).join(Athlete)\
        .filter(Result.event.ilike(f'%{event}%'))\
        .filter(Result.time_seconds.isnot(None))

    gender = request.args.get('gender', 'M')
    query = query.filter(Athlete.gender == gender.upper())

    level = request.args.get('level')
    if level:
        query = query.filter(Athlete.level == level)

    state = request.args.get('state')
    if state:
        query = query.filter(Athlete.state == state.upper())

    # Order by fastest time
    query = query.order_by(Result.time_seconds)

    limit = min(int(request.args.get('limit', 100)), 200)
    results = query.limit(limit).all()

    session.close()

    # Format as rankings
    rankings = []
    for i, result in enumerate(results, 1):
        data = result_to_dict(result)
        data['rank'] = i
        rankings.append(data)

    return jsonify({
        'event': event,
        'gender': gender,
        'level': level,
        'state': state,
        'count': len(rankings),
        'data': rankings
    })


# ============================================
# Meets
# ============================================

@app.route('/api/meets')
def get_meets():
    """
    Get meets with optional filters

    Query params:
        - q: Search query
        - state: State code
        - level: HS, College, Pro
        - upcoming: true to show future meets
        - limit: Max results
        - offset: Pagination offset
    """
    session = get_session()

    query = session.query(Meet)

    search = request.args.get('q')
    if search:
        query = query.filter(Meet.name.ilike(f'%{search}%'))

    state = request.args.get('state')
    if state:
        query = query.filter(Meet.state == state.upper())

    level = request.args.get('level')
    if level:
        query = query.filter(Meet.level == level)

    upcoming = request.args.get('upcoming')
    if upcoming == 'true':
        query = query.filter(Meet.date >= datetime.utcnow())
        query = query.order_by(Meet.date)
    else:
        query = query.order_by(desc(Meet.date))

    limit = min(int(request.args.get('limit', 50)), 100)
    offset = int(request.args.get('offset', 0))

    total = query.count()
    meets = query.offset(offset).limit(limit).all()

    session.close()

    return jsonify({
        'total': total,
        'limit': limit,
        'offset': offset,
        'data': [meet_to_dict(m) for m in meets]
    })


@app.route('/api/meets/<int:meet_id>')
def get_meet(meet_id):
    """Get meet by ID with results"""
    session = get_session()

    meet = session.query(Meet).filter_by(id=meet_id).first()
    if not meet:
        session.close()
        return jsonify({'error': 'Meet not found'}), 404

    results = session.query(Result).filter_by(meet_id=meet_id)\
        .order_by(Result.event, Result.place).all()

    data = meet_to_dict(meet)

    # Group results by event
    events = {}
    for result in results:
        if result.event not in events:
            events[result.event] = []
        events[result.event].append(result_to_dict(result, include_meet=False))

    data['events'] = events
    data['result_count'] = len(results)

    session.close()
    return jsonify(data)


# ============================================
# Teams
# ============================================

@app.route('/api/teams')
def get_teams():
    """Get teams with optional filters"""
    session = get_session()

    query = session.query(Team)

    search = request.args.get('q')
    if search:
        query = query.filter(Team.name.ilike(f'%{search}%'))

    state = request.args.get('state')
    if state:
        query = query.filter(Team.state == state.upper())

    level = request.args.get('level')
    if level:
        query = query.filter(Team.level == level)

    limit = min(int(request.args.get('limit', 50)), 100)
    offset = int(request.args.get('offset', 0))

    teams = query.offset(offset).limit(limit).all()

    session.close()

    return jsonify({
        'data': [{
            'id': t.id,
            'name': t.name,
            'short_name': t.short_name,
            'city': t.city,
            'state': t.state,
            'level': t.level,
            'division': t.division,
            'conference': t.conference
        } for t in teams]
    })


# ============================================
# Search
# ============================================

@app.route('/api/search')
def search():
    """
    Universal search across athletes, teams, meets

    Query params:
        - q: Search query (required)
        - type: athlete, team, meet, or all (default)
    """
    query = request.args.get('q', '').strip()
    if not query or len(query) < 2:
        return jsonify({'error': 'Query must be at least 2 characters'}), 400

    search_type = request.args.get('type', 'all')
    session = get_session()

    results = {
        'query': query,
        'athletes': [],
        'teams': [],
        'meets': []
    }

    if search_type in ['all', 'athlete']:
        athletes = session.query(Athlete)\
            .filter(Athlete.name.ilike(f'%{query}%'))\
            .limit(10).all()
        results['athletes'] = [athlete_to_dict(a) for a in athletes]

    if search_type in ['all', 'team']:
        teams = session.query(Team)\
            .filter(Team.name.ilike(f'%{query}%'))\
            .limit(10).all()
        results['teams'] = [{
            'id': t.id,
            'name': t.name,
            'state': t.state,
            'level': t.level
        } for t in teams]

    if search_type in ['all', 'meet']:
        meets = session.query(Meet)\
            .filter(Meet.name.ilike(f'%{query}%'))\
            .order_by(desc(Meet.date))\
            .limit(10).all()
        results['meets'] = [meet_to_dict(m) for m in meets]

    session.close()
    return jsonify(results)


# ============================================
# World Athletics Data (Pro/Elite)
# ============================================

@app.route('/api/wa/stats')
def wa_stats():
    """Get World Athletics dataset statistics"""
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    stats = wa_client.get_stats()
    return jsonify(stats)


@app.route('/api/wa/search')
def wa_search():
    """
    Search World Athletics athletes

    Query params:
        - q: Search query (required, min 2 chars)
        - limit: Max results (default 20)
    """
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    query = request.args.get('q', '').strip()
    if len(query) < 2:
        return jsonify({'error': 'Query must be at least 2 characters'}), 400

    limit = min(int(request.args.get('limit', 20)), 50)
    results = wa_client.search_athletes(query, limit)

    return jsonify({
        'query': query,
        'count': len(results),
        'data': results
    })


@app.route('/api/wa/athlete/<name>')
def wa_athlete(name):
    """
    Get athlete performances and personal bests

    Query params:
        - event: Filter to specific event (optional)
    """
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    event = request.args.get('event')

    # Get performances
    performances = wa_client.get_athlete_history(name, event)

    # Get personal bests
    pbs = wa_client.get_personal_bests(name)

    return jsonify({
        'name': name,
        'performances': performances[:100],  # Limit to recent 100
        'personal_bests': pbs,
        'performance_count': len(performances)
    })


@app.route('/api/wa/top/<event>')
def wa_top_list(event):
    """
    Get top performances for an event

    Query params:
        - gender: M or F (default M)
        - year: Filter to specific year
        - country: Filter to country code
        - limit: Max results (default 100)
    """
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    gender = request.args.get('gender', 'M')
    year = request.args.get('year', type=int)
    country = request.args.get('country')
    limit = min(int(request.args.get('limit', 100)), 200)

    results = wa_client.get_top_list(
        event=event,
        gender=gender,
        year=year,
        country=country,
        limit=limit
    )

    return jsonify({
        'event': event,
        'gender': gender,
        'year': year,
        'country': country,
        'count': len(results),
        'data': results
    })


@app.route('/api/wa/records/<event>')
def wa_records(event):
    """Get world records for an event"""
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    records = wa_client.get_world_records(event)
    return jsonify({
        'event': event,
        'records': records
    })


@app.route('/api/wa/yearly/<event>')
def wa_yearly(event):
    """
    Get yearly world-leading times for an event

    Query params:
        - gender: M or F (default M)
    """
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    gender = request.args.get('gender', 'M')
    results = wa_client.get_yearly_bests(event, gender)

    return jsonify({
        'event': event,
        'gender': gender,
        'data': results
    })


@app.route('/api/wa/countries/<event>')
def wa_countries(event):
    """
    Get country rankings for an event

    Query params:
        - gender: M or F (default M)
        - limit: Number of countries (default 20)
    """
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    gender = request.args.get('gender', 'M')
    limit = min(int(request.args.get('limit', 20)), 50)

    results = wa_client.get_country_rankings(event, gender, limit)

    return jsonify({
        'event': event,
        'gender': gender,
        'data': results
    })


@app.route('/api/wa/compare')
def wa_compare():
    """
    Compare two athletes

    Query params:
        - athlete1: First athlete name (required)
        - athlete2: Second athlete name (required)
        - event: Filter to specific event (optional)
    """
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    athlete1 = request.args.get('athlete1', '').strip()
    athlete2 = request.args.get('athlete2', '').strip()

    if not athlete1 or not athlete2:
        return jsonify({'error': 'Both athlete1 and athlete2 are required'}), 400

    event = request.args.get('event')
    result = wa_client.compare_athletes(athlete1, athlete2, event)

    return jsonify(result)


@app.route('/api/wa/events')
def wa_events():
    """Get list of all available events"""
    if not HAS_WA_DATA:
        return jsonify({'error': 'World Athletics data not available'}), 503

    events = wa_client.list_events()
    return jsonify({'events': events})


# ============================================
# Run Server
# ============================================

if __name__ == '__main__':
    print("Initializing database...")
    init_db()

    if HAS_WA_DATA:
        print("World Athletics data loaded successfully")
    else:
        print("Warning: World Athletics data not available")

    print(f"Starting TrackVault API on http://{API_HOST}:{API_PORT}")
    app.run(host=API_HOST, port=API_PORT, debug=DEBUG)
