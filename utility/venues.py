"""Where each game is played, and what getting there cost each team: travel, time zones, altitude and rest.

* ``game_sites``: one row per ESPN event with the venue and its city/state, from ESPN's scoreboard (the broadcasts
  import) or CollegeBasketballData (which carries ESPN's event id). ESPN wins when both have it.
* ``places``: each city's coordinates, elevation and time zone, geocoded once with Open-Meteo (free, no key), by
  exact name and state, so a "Columbia" never lands in the wrong state.
* A team's home is the site of most of its non-neutral home games this season (last season's while it has none).

``game_context`` turns those into, per team: miles from home, time zones crossed (signed: positive when the team
travels east), the site's elevation against home, days since its last game and games in the last 7 days.
"""
from collections import Counter
from datetime import date, datetime, timezone
import math
from zoneinfo import ZoneInfo

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS game_sites (
    espn_event_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    venue_id TEXT,
    venue_name TEXT,
    city TEXT,
    state TEXT,
    neutral_site BOOLEAN,
    attendance INTEGER,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS places (
    city TEXT NOT NULL,
    state TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    elevation_m REAL,
    timezone TEXT,
    source TEXT NOT NULL,
    resolved BOOLEAN NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (city, state)
);
"""

STATES = {
    'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California', 'CO': 'Colorado',
    'CT': 'Connecticut', 'DE': 'Delaware', 'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia',
    'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa', 'KS': 'Kansas', 'KY': 'Kentucky',
    'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland', 'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota',
    'MS': 'Mississippi', 'MO': 'Missouri', 'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire',
    'NJ': 'New Jersey', 'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota',
    'OH': 'Ohio', 'OK': 'Oklahoma', 'OR': 'Oregon', 'PA': 'Pennsylvania', 'RI': 'Rhode Island',
    'SC': 'South Carolina', 'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont',
    'VA': 'Virginia', 'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming',
    'PR': 'Puerto Rico', 'VI': 'U.S. Virgin Islands',
}
PROVINCES = {'AB': 'Alberta', 'BC': 'British Columbia', 'MB': 'Manitoba', 'NB': 'New Brunswick', 'NL': 'Newfoundland and Labrador',
             'NS': 'Nova Scotia', 'ON': 'Ontario', 'PE': 'Prince Edward Island', 'PQ': 'Quebec', 'QC': 'Quebec',
             'SK': 'Saskatchewan'}
# Places a source writes in the state field: (country code for the search, admin1 to require or None).
REGIONS = {'virgin islands': ('VI', None), 'u.s. virgin islands': ('VI', None), 'puerto rico': ('PR', None),
           'bahamas': ('BS', None), 'the bahamas': ('BS', None), 'mexico': ('MX', None), 'italy': ('IT', None),
           'jamaica': ('JM', None), 'canada': ('CA', None), 'ireland': ('IE', None), 'germany': ('DE', None),
           'spain': ('ES', None), 'france': ('FR', None), 'japan': ('JP', None), 'australia': ('AU', None),
           'cayman islands': ('KY', None)}
# City spellings the geocoder knows differently (checked by hand): NYC boroughs and neighborhoods are New York.
CITY_ALIASES = {('Washington', 'DC'): 'Washington D.C.', ('Bronx', 'NY'): 'New York', ('Queens', 'NY'): 'New York',
                ('Riverdale', 'NY'): 'New York', ('Brooklyn', 'NY'): 'New York', ('Staten Island', 'NY'): 'New York',
                ('Manhattan', 'NY'): 'New York', ('Jamaica', 'NY'): 'New York'}
GEOCODER = 'https://geocoding-api.open-meteo.com/v1/search'
FEET_PER_METER = 3.28084
EARTH_MILES = 3958.8


def ensure_schema(connection):
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA_SQL)
    connection.commit()


def table_ready(connection, name):
    with connection.cursor() as cursor:
        cursor.execute('SELECT to_regclass(%s)', (name,))
        return bool(cursor.fetchone()[0])


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def upsert_game_sites(connection, rows):
    """Store sites; an ESPN row replaces a CBBD one, never the other way round, and nothing erases a known city."""
    rows = [row for row in rows if row.get('espn_event_id') and row.get('city')]
    if not rows:
        return 0
    with connection.cursor() as cursor:
        cursor.executemany('''INSERT INTO game_sites (espn_event_id, source, venue_id, venue_name, city, state,
            neutral_site, attendance, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (espn_event_id) DO UPDATE SET
            source=CASE WHEN game_sites.source='espn' AND EXCLUDED.source<>'espn' THEN game_sites.source ELSE EXCLUDED.source END,
            venue_id=CASE WHEN game_sites.source='espn' AND EXCLUDED.source<>'espn' THEN game_sites.venue_id ELSE COALESCE(EXCLUDED.venue_id, game_sites.venue_id) END,
            venue_name=CASE WHEN game_sites.source='espn' AND EXCLUDED.source<>'espn' THEN game_sites.venue_name ELSE COALESCE(EXCLUDED.venue_name, game_sites.venue_name) END,
            city=CASE WHEN game_sites.source='espn' AND EXCLUDED.source<>'espn' THEN game_sites.city ELSE EXCLUDED.city END,
            state=CASE WHEN game_sites.source='espn' AND EXCLUDED.source<>'espn' THEN game_sites.state ELSE COALESCE(EXCLUDED.state, game_sites.state) END,
            neutral_site=COALESCE(game_sites.neutral_site, EXCLUDED.neutral_site),
            attendance=COALESCE(EXCLUDED.attendance, game_sites.attendance),
            updated_at=EXCLUDED.updated_at''',
            [(row['espn_event_id'], row['source'], row.get('venue_id'), row.get('venue_name'), row['city'],
              row.get('state') or '', row.get('neutral_site'), row.get('attendance'), _now()) for row in rows])
    connection.commit()
    return len(rows)


def place_key(name):
    """Compare place names without punctuation, case or Saint/St. spelling: 'St. Louis' == 'St Louis'."""
    words = ''.join(ch if ch.isalnum() else ' ' for ch in (name or '').casefold()).split()
    return ' '.join('st' if word == 'saint' else word for word in words if word != 'the')


def search_params(city, state):
    """(geocoder query, country code or None, admin1 to require or None) for a stored city/state."""
    code = (state or '').strip().upper()
    query = CITY_ALIASES.get((city, code), city)
    if code in STATES:
        return query, 'US' if code not in {'PR', 'VI'} else code, STATES[code]
    if code in PROVINCES:
        return query, 'CA', PROVINCES[code]
    country, admin = REGIONS.get((state or '').strip().casefold(), (None, None))
    return query, country, admin


def pick_place(results, city, state):
    """The geocoder result for exactly ``city`` in ``state`` (most populous if several), or None."""
    query, country, admin = search_params(city, state)
    same = [r for r in results or [] if place_key(r.get('name')) == place_key(query)
            and (not admin or place_key(r.get('admin1')) == place_key(admin))
            and (not country or (r.get('country_code') or '').upper() == country)]
    if not same:
        return None
    return max(same, key=lambda r: (r.get('population') or 0, r.get('feature_code') == 'PPLA'))


def geocode_missing(connection, client=None, limit=400):
    """Geocode every game-site city not yet in ``places`` (one free request per city, kept forever)."""
    from utility.external_http import SourceError, get_json, session
    client = client or session()
    with connection.cursor() as cursor:
        cursor.execute('''SELECT DISTINCT s.city, s.state FROM game_sites s
            LEFT JOIN places p ON p.city = s.city AND p.state = s.state
            WHERE (p.city IS NULL OR NOT p.resolved) AND s.city IS NOT NULL AND s.city <> '' ''')
        todo = cursor.fetchall()[:limit]
    found = 0
    for city, state in todo:
        query, country, _ = search_params(city, state)
        params = dict(name=query, count=20, language='en', format='json')
        if country:
            params['countryCode'] = country
        try:
            data, _ = get_json(client, GEOCODER, per_minute=60, params=params)
        except SourceError as error:
            print(f'Geocoding {city}, {state}: {error}', flush=True)
            continue
        place = pick_place(data.get('results'), city, state)
        with connection.cursor() as cursor:
            cursor.execute('''INSERT INTO places (city, state, latitude, longitude, elevation_m, timezone, source,
                resolved, updated_at) VALUES (%s,%s,%s,%s,%s,%s,'open-meteo',%s,%s)
                ON CONFLICT (city, state) DO UPDATE SET latitude=EXCLUDED.latitude, longitude=EXCLUDED.longitude,
                elevation_m=EXCLUDED.elevation_m, timezone=EXCLUDED.timezone, resolved=EXCLUDED.resolved,
                updated_at=EXCLUDED.updated_at''',
                (city, state or '', place and place['latitude'], place and place['longitude'],
                 place and place.get('elevation'), place and place.get('timezone'), bool(place), _now()))
        connection.commit()
        found += bool(place)
    return found, len(todo)


def miles(a, b):
    """Great-circle miles between two (latitude, longitude) points."""
    (lat1, lon1), (lat2, lon2) = [(math.radians(p[0]), math.radians(p[1])) for p in (a, b)]
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_MILES * math.asin(math.sqrt(min(1.0, h)))


def utc_offset_hours(zone, day):
    try:
        moment = datetime.combine(day, datetime.min.time()).replace(hour=12, tzinfo=ZoneInfo(zone))
    except (KeyError, ValueError):
        return None
    return moment.utcoffset().total_seconds() / 3600


def home_sites(site_rows):
    """``{team: (city, state)}``: where each team plays most of its non-neutral home games.

    ``site_rows`` carry ``home_team``, ``neutral_site``, ``city`` and ``state``. Ties go to the alphabetically first
    site so the answer never depends on row order.
    """
    counts = {}
    for row in site_rows:
        if row.get('neutral_site') in (True, 1) or not row.get('city'):  # SQLite hands COALESCE() back as 1, not True.
            continue
        counts.setdefault(row['home_team'], Counter())[(row['city'], row.get('state') or '')] += 1
    return {team: sorted(counter.items(), key=lambda item: (-item[1], item[0]))[0][0] for team, counter in counts.items()}


def rest(game_dates, day):
    """(days since the previous game, games in the 7 days before ``day``) from a team's game dates."""
    earlier = sorted(d for d in game_dates if d < day)
    since = (day - earlier[-1]).days if earlier else None
    week = sum(1 for d in earlier if (day - d).days <= 7)
    return since, week


def team_context(team, site, home, places, day, game_dates):
    """Travel and rest for one team at one game. ``site`` and ``home`` are (city, state); ``places`` maps them to
    place rows (latitude, longitude, elevation_m, timezone)."""
    since, week = rest(game_dates, day)
    out = dict(team=team, home_city=home[0] if home else None, home_state=home[1] if home else None,
               days_rest=since, games_last_7=week, miles=None, time_zones=None, elevation_change_ft=None,
               at_home=bool(home and site and home == site))
    here, there = places.get(home) if home else None, places.get(site) if site else None
    if here and there and here.get('latitude') is not None and there.get('latitude') is not None:
        out['miles'] = round(miles((here['latitude'], here['longitude']), (there['latitude'], there['longitude'])))
        a, b = utc_offset_hours(here.get('timezone'), day), utc_offset_hours(there.get('timezone'), day)
        out['time_zones'] = round(b - a) if a is not None and b is not None else None
        if here.get('elevation_m') is not None and there.get('elevation_m') is not None:
            out['elevation_change_ft'] = round((there['elevation_m'] - here['elevation_m']) * FEET_PER_METER)
    return out


def game_context(connection, game, event_id):
    """Site, travel and rest for both teams of ``game`` (away_team, home_team, date, season), or None."""
    if not event_id or not table_ready(connection, 'game_sites'):
        return None
    day = date.fromisoformat(str(game['date'])[:10])
    with connection.cursor() as cursor:
        cursor.execute('SELECT * FROM game_sites WHERE espn_event_id=%s', (str(event_id),))
        names = [c[0] for c in cursor.description]
        row = cursor.fetchone()
        if not row:
            return None
        site_row = dict(zip(names, row))
        site = (site_row['city'], site_row['state'] or '')
        teams = (game['away_team'], game['home_team'])
        cursor.execute('''SELECT b.home_team, b.away_team, b.game_date, b.season, s.city, s.state,
            COALESCE(b.neutral_site, s.neutral_site) AS neutral_site
            FROM game_broadcasts b JOIN game_sites s ON s.espn_event_id = b.source_event_id
            WHERE b.source='espn' AND (b.home_team IN (%s, %s) OR b.away_team IN (%s, %s)) AND b.season IN (%s, %s)''',
            (*teams, *teams, game['season'], previous_season(game['season'])))
        names = [c[0] for c in cursor.description]
        rows = [dict(zip(names, r)) for r in cursor.fetchall()]
    homes = {}
    for season in (previous_season(game['season']), game['season']):  # this season overrides last season's
        homes.update(home_sites([r for r in rows if r['season'] == season and r['home_team'] in teams]))
    dates = {team: {date.fromisoformat(str(r['game_date'])[:10]) for r in rows if team in (r['home_team'], r['away_team'])
                    and r['season'] == game['season']} for team in teams}
    wanted = {site, *[homes[t] for t in teams if t in homes]}
    places = {}
    if table_ready(connection, 'places'):
        with connection.cursor() as cursor:
            for city, state in wanted:
                cursor.execute('SELECT latitude, longitude, elevation_m, timezone FROM places WHERE city=%s AND state=%s AND resolved',
                               (city, state))
                hit = cursor.fetchone()
                if hit:
                    places[(city, state)] = dict(latitude=hit[0], longitude=hit[1], elevation_m=hit[2], timezone=hit[3])
    here = places.get(site) or {}
    return dict(venue=site_row.get('venue_name'), city=site[0], state=site[1] or None,
                neutral_site=site_row.get('neutral_site'), attendance=site_row.get('attendance'),
                elevation_ft=round(here['elevation_m'] * FEET_PER_METER) if here.get('elevation_m') is not None else None,
                timezone=here.get('timezone'),
                teams={team: team_context(team, site, homes.get(team), places, day, dates.get(team, set())) for team in teams})


def previous_season(season):
    year = int(season[:4]) - 1
    return f'{year}-{str(year + 1)[-2:]}'
