"""Betting markets for each game: point spreads, totals and moneylines, plus title futures.

Three sources fill ``market_lines``, every row joined to the game's ESPN event:

* ``espn``: the DraftKings line on ESPN's scoreboard, read by the broadcasts import (twice a day, free) for games
  that have not started, so the last one stored before tipoff is close to the closing line.
* ``cbbd``: CollegeBasketballData.com (several books, opening and closing lines), back to 2013-14; its games carry
  ESPN's event id (``sourceId``).
* ``odds_api``: The Odds API (every US book), averaged into one ``consensus`` row plus one row per book; snapshots go
  to ``market_line_snapshots`` so line movement is kept.

Signs: ``home_spread`` is the line on the team the source lists at home, negative when it is favored (ESPN's and
CBBD's convention). Teams are our canonical names; ``spread_for`` re-expresses a line for either team.

``SPREAD_SD`` is the spread of final margins around the market's expected margin: 11.17 points over 39,587 games
(2014-15 through 2022-23, SportsDataverse's ESPN play-by-play; mean miss +0.16), so a spread alone implies
P(home wins) = Phi(-home_spread / 11.17).
"""
from datetime import datetime, timezone
import math
from statistics import median

from scipy.stats import norm

SPREAD_SD = 11.17
# Share of the way the in-game win probability's prior moves from our forecast to the market (margin and total).
# scripts/market_prior_backtest.py, 800 finished games with a forecast, a closing line and a full play-by-play:
# held-out log loss after every score 0.3431 (our forecast) -> 0.3277 (w=1), at tipoff 0.536 -> 0.495, improving
# steadily all the way to 1.
MARKET_PRIOR_WEIGHT = 1.0

MARKET_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS market_lines (
    source TEXT NOT NULL,
    provider TEXT NOT NULL,
    espn_event_id TEXT NOT NULL,
    season TEXT NOT NULL,
    game_date DATE NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_spread REAL,
    total REAL,
    home_moneyline INTEGER,
    away_moneyline INTEGER,
    open_home_spread REAL,
    open_total REAL,
    books INTEGER,
    commence_at TEXT,
    captured_at TEXT NOT NULL,
    PRIMARY KEY (source, provider, espn_event_id)
);
CREATE INDEX IF NOT EXISTS idx_market_lines_event ON market_lines (espn_event_id);
CREATE INDEX IF NOT EXISTS idx_market_lines_date ON market_lines (game_date);
CREATE TABLE IF NOT EXISTS market_line_snapshots (
    source TEXT NOT NULL,
    provider TEXT NOT NULL,
    espn_event_id TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    home_spread REAL,
    total REAL,
    home_moneyline INTEGER,
    away_moneyline INTEGER,
    books INTEGER,
    PRIMARY KEY (source, provider, espn_event_id, captured_at)
);
CREATE TABLE IF NOT EXISTS market_futures (
    source TEXT NOT NULL,
    market TEXT NOT NULL,
    season TEXT NOT NULL,
    team TEXT NOT NULL,
    source_team TEXT NOT NULL,
    probability REAL NOT NULL,
    american_odds INTEGER,
    books INTEGER,
    captured_on DATE NOT NULL,
    captured_at TEXT NOT NULL,
    PRIMARY KEY (source, market, season, team, captured_on)
);
CREATE TABLE IF NOT EXISTS external_api_usage (
    service TEXT NOT NULL,
    month TEXT NOT NULL,
    calls INTEGER NOT NULL DEFAULT 0,
    credits INTEGER NOT NULL DEFAULT 0,
    remaining INTEGER,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (service, month)
);
"""

LINE_FIELDS = ('season', 'game_date', 'home_team', 'away_team', 'home_spread', 'total', 'home_moneyline',
               'away_moneyline', 'open_home_spread', 'open_total', 'books', 'commence_at', 'captured_at')


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def moneyline(value):
    result = number(value)
    if result is None or -100 < result < 100:  # American odds are never inside (-100, +100).
        return None
    return int(result)


def implied_probability(american):
    """The break-even probability of American odds (vig included)."""
    if american is None:
        return None
    return 100 / (american + 100) if american > 0 else -american / (-american + 100)


def american_odds(probability):
    if not probability or probability <= 0 or probability >= 1:
        return None
    return round(-100 * probability / (1 - probability)) if probability >= 0.5 else round(100 * (1 - probability) / probability)


def no_vig(home_moneyline, away_moneyline):
    """P(home wins) with the bookmaker's margin removed (proportional method), or None."""
    home, away = implied_probability(home_moneyline), implied_probability(away_moneyline)
    if home is None or away is None or home + away <= 0:
        return None
    return home / (home + away)


def spread_probability(home_spread, sd=SPREAD_SD):
    """P(home wins) implied by the spread alone."""
    return None if home_spread is None else float(norm.cdf(-home_spread / sd))


def spread_for(line, team):
    """The spread on ``team`` (negative: favored) from a line row with ``home_team``/``home_spread``."""
    if line is None or line.get('home_spread') is None:
        return None
    if team == line['home_team']:
        return line['home_spread']
    if team == line['away_team']:
        return -line['home_spread']
    return None


def _book_key(provider):
    return ''.join(ch for ch in (provider or '').lower() if ch.isalnum()).replace('sportsbook', '')


def consensus(rows):
    """One line from every stored row of a game: the median of each book's latest numbers.

    A book seen through two sources (DraftKings on ESPN and on The Odds API) counts once, at its most recent value;
    an Odds API ``consensus`` row stands for its books and is used only when no per-book rows exist. Rows must share
    the game's orientation (same ``home_team``); others are flipped.
    """
    rows = [row for row in rows if row]
    if not rows:
        return None
    home, away = rows[0]['home_team'], rows[0]['away_team']
    books = {}
    for row in sorted(rows, key=lambda r: str(r.get('captured_at') or '')):
        flip = row['home_team'] != home
        entry = dict(row, home_team=home, away_team=away,
                     home_spread=(-row['home_spread'] if flip and row.get('home_spread') is not None else row.get('home_spread')),
                     open_home_spread=(-row['open_home_spread'] if flip and row.get('open_home_spread') is not None else row.get('open_home_spread')),
                     home_moneyline=row.get('away_moneyline') if flip else row.get('home_moneyline'),
                     away_moneyline=row.get('home_moneyline') if flip else row.get('away_moneyline'))
        earlier = books.get(_book_key(row['provider']))
        if earlier:  # A newer read of the same book keeps the opening numbers an older one carried.
            for field in ('open_home_spread', 'open_total'):
                if entry.get(field) is None:
                    entry[field] = earlier.get(field)
        books[_book_key(row['provider'])] = entry
    individual = {key: row for key, row in books.items() if key != 'consensus'}
    chosen = list(individual.values()) or list(books.values())

    def mid(field):
        values = [row[field] for row in chosen if row.get(field) is not None]
        return float(median(values)) if values else None

    spread, total = mid('home_spread'), mid('total')
    probabilities = [p for p in (no_vig(r.get('home_moneyline'), r.get('away_moneyline')) for r in chosen) if p is not None]
    home_probability = float(median(probabilities)) if probabilities else spread_probability(spread)
    opens = [row for row in chosen if row.get('open_home_spread') is not None or row.get('open_total') is not None]
    return dict(home_team=home, away_team=away, home_spread=spread, total=total,
                home_probability=home_probability,
                probability_source='moneyline' if probabilities else 'spread' if spread is not None else None,
                open_home_spread=float(median([r['open_home_spread'] for r in opens if r.get('open_home_spread') is not None]))
                if any(r.get('open_home_spread') is not None for r in opens) else None,
                open_total=float(median([r['open_total'] for r in opens if r.get('open_total') is not None]))
                if any(r.get('open_total') is not None for r in opens) else None,
                books=sum(int(r.get('books') or 1) for r in chosen) if not individual else len(individual),
                providers=sorted({r['provider'] for r in chosen}),
                sources=sorted({r['source'] for r in chosen}),
                captured_at=max(str(r.get('captured_at') or '') for r in chosen) or None)


def market_view(line, team_a, team_b):
    """A consensus line restated for a game shown as ``team_a`` (away) at ``team_b`` (home)."""
    if not line:
        return None
    a_spread, b_spread = spread_for(line, team_a), spread_for(line, team_b)
    p_home = line.get('home_probability')
    probability = {line['home_team']: p_home, line['away_team']: (1 - p_home) if p_home is not None else None}
    favorite = None
    if b_spread is not None and b_spread != 0:
        favorite = team_b if b_spread < 0 else team_a
    elif p_home is not None and p_home != 0.5:
        favorite = line['home_team'] if p_home > 0.5 else line['away_team']
    return dict(spread={team_a: a_spread, team_b: b_spread}, total=line.get('total'),
                win_probability={team_a: probability.get(team_a), team_b: probability.get(team_b)},
                probability_source=line.get('probability_source'), favorite=favorite,
                favorite_spread=abs(b_spread) if b_spread is not None else None,
                open_spread={team_a: spread_for(dict(line, home_spread=line.get('open_home_spread')), team_a),
                             team_b: spread_for(dict(line, home_spread=line.get('open_home_spread')), team_b)},
                open_total=line.get('open_total'), books=line.get('books'), providers=line.get('providers'),
                sources=line.get('sources'), captured_at=line.get('captured_at'))


def ensure_schema(connection):
    with connection.cursor() as cursor:
        cursor.execute(MARKET_SCHEMA_SQL)
    connection.commit()


def table_ready(connection, name='market_lines'):
    with connection.cursor() as cursor:
        cursor.execute('SELECT to_regclass(%s)', (name,))
        return bool(cursor.fetchone()[0])


def upsert_lines(connection, rows, snapshot=False):
    """Insert or refresh ``market_lines`` rows (dicts with ``source``, ``provider``, ``espn_event_id`` and LINE_FIELDS).

    A refresh never erases a stored number with a missing one, and keeps the first opening line seen.
    """
    if not rows:
        return 0
    with connection.cursor() as cursor:
        cursor.executemany(f'''INSERT INTO market_lines (source, provider, espn_event_id, {", ".join(LINE_FIELDS)})
            VALUES (%s, %s, %s, {", ".join(["%s"] * len(LINE_FIELDS))})
            ON CONFLICT (source, provider, espn_event_id) DO UPDATE SET
            season=EXCLUDED.season, game_date=EXCLUDED.game_date, home_team=EXCLUDED.home_team,
            away_team=EXCLUDED.away_team,
            home_spread=COALESCE(EXCLUDED.home_spread, market_lines.home_spread),
            total=COALESCE(EXCLUDED.total, market_lines.total),
            home_moneyline=COALESCE(EXCLUDED.home_moneyline, market_lines.home_moneyline),
            away_moneyline=COALESCE(EXCLUDED.away_moneyline, market_lines.away_moneyline),
            open_home_spread=COALESCE(market_lines.open_home_spread, EXCLUDED.open_home_spread),
            open_total=COALESCE(market_lines.open_total, EXCLUDED.open_total),
            books=COALESCE(EXCLUDED.books, market_lines.books),
            commence_at=COALESCE(EXCLUDED.commence_at, market_lines.commence_at),
            captured_at=EXCLUDED.captured_at''',
            [(row['source'], row['provider'], row['espn_event_id'], *[row.get(field) for field in LINE_FIELDS]) for row in rows])
        if snapshot:
            cursor.executemany('''INSERT INTO market_line_snapshots (source, provider, espn_event_id, captured_at,
                home_spread, total, home_moneyline, away_moneyline, books) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT DO NOTHING''', [(row['source'], row['provider'], row['espn_event_id'], row['captured_at'],
                row.get('home_spread'), row.get('total'), row.get('home_moneyline'), row.get('away_moneyline'),
                row.get('books')) for row in rows])
    connection.commit()
    return len(rows)


def lines_for_events(connection, event_ids):
    """``{espn_event_id: consensus}`` for these events (empty when the table is not installed yet)."""
    event_ids = sorted({str(e) for e in event_ids if e})
    if not event_ids or not table_ready(connection):
        return {}
    found = {}
    with connection.cursor() as cursor:
        for start in range(0, len(event_ids), 500):
            chunk = event_ids[start:start + 500]
            cursor.execute(f'SELECT * FROM market_lines WHERE espn_event_id IN ({", ".join(["%s"] * len(chunk))})', chunk)
            names = [column[0] for column in cursor.description]
            for row in cursor.fetchall():
                row = dict(zip(names, row))
                found.setdefault(row['espn_event_id'], []).append(row)
    return {event: consensus(rows) for event, rows in found.items()}


def line_history(connection, event_id):
    """Odds API snapshots of one game's consensus (with the teams they are oriented by), oldest first."""
    if not table_ready(connection, 'market_line_snapshots'):
        return []
    with connection.cursor() as cursor:
        cursor.execute('''SELECT s.captured_at, s.home_spread, s.total, s.home_moneyline, s.away_moneyline, s.books,
                l.home_team, l.away_team
            FROM market_line_snapshots s JOIN market_lines l ON l.source = s.source AND l.provider = s.provider
              AND l.espn_event_id = s.espn_event_id
            WHERE s.espn_event_id=%s AND s.provider='consensus' ORDER BY s.captured_at''', (str(event_id),))
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]


def record_usage(connection, service, calls=1, credits=0, remaining=None):
    month = datetime.now(timezone.utc).strftime('%Y-%m')
    with connection.cursor() as cursor:
        cursor.execute('''INSERT INTO external_api_usage (service, month, calls, credits, remaining, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (service, month) DO UPDATE SET
            calls=external_api_usage.calls + EXCLUDED.calls, credits=external_api_usage.credits + EXCLUDED.credits,
            remaining=COALESCE(EXCLUDED.remaining, external_api_usage.remaining), updated_at=EXCLUDED.updated_at''',
            (service, month, calls, credits, remaining, now_iso()))
    connection.commit()


def usage(connection, service):
    month = datetime.now(timezone.utc).strftime('%Y-%m')
    if not table_ready(connection, 'external_api_usage'):
        return dict(calls=0, credits=0, remaining=None)
    with connection.cursor() as cursor:
        cursor.execute('SELECT calls, credits, remaining FROM external_api_usage WHERE service=%s AND month=%s', (service, month))
        row = cursor.fetchone()
    return dict(calls=row[0], credits=row[1], remaining=row[2]) if row else dict(calls=0, credits=0, remaining=None)


def anchor_priors(teams, away, home, line, weight=MARKET_PRIOR_WEIGHT):
    """``teams`` ({team: score distribution}) with both medians moved ``weight`` of the way to the market.

    The margin moves toward minus the away spread and the total toward the market total; each team's quantiles move
    with its median, so the forecast's uncertainty is kept. Returns ``teams`` unchanged without a usable line.
    """
    away_spread = spread_for(line, away) if line else None
    if away_spread is None or away not in teams or home not in teams:
        return teams
    try:
        a_mid, h_mid = float(teams[away]['median_pts']), float(teams[home]['median_pts'])
    except (KeyError, TypeError, ValueError):
        return teams
    margin, points = a_mid - h_mid, a_mid + h_mid
    target_margin = (1 - weight) * margin + weight * -away_spread
    total = line.get('total')
    target_total = points if total is None else (1 - weight) * points + weight * total
    targets = {away: (target_total + target_margin) / 2, home: (target_total - target_margin) / 2}
    out = dict(teams)
    for team, target in targets.items():
        delta = target - float(teams[team]['median_pts'])
        out[team] = {key: (float(value) + delta if key in ('median_pts', 'q5', 'q10', 'q25', 'q75', 'q90', 'q95')
                           and value is not None else value) for key, value in teams[team].items()}
        out[team]['market_anchored'] = True
    return out


def pregame_line(connection, event_id):
    """The stored consensus for an ESPN event (every stored line is from before tipoff), or None."""
    return lines_for_events(connection, [event_id]).get(str(event_id)) if event_id else None


def title_board(rows, cutoff, week=7):
    """Title chances per team from ``market_futures`` rows: each source's latest day on or before ``cutoff``, the
    average of the sources a team has, and the change since that source's snapshot ``week`` days earlier.

    Each source's day is scaled to sum to 1 across the field first (Kalshi's prices sum to about 1.04 and the median
    of each book's no-vig prices to about 1.05), so the sources are compared like for like.
    """
    from datetime import date as Date, timedelta
    cutoff = Date.fromisoformat(str(cutoff)[:10])
    by_source = {}
    for row in rows:
        by_source.setdefault(row['source'], []).append(dict(row, captured_on=Date.fromisoformat(str(row['captured_on'])[:10])))
    latest, earlier, sources = {}, {}, {}
    for source, items in by_source.items():
        sums = {}
        for r in items:
            sums[r['captured_on']] = sums.get(r['captured_on'], 0.0) + r['probability']
        items = [dict(r, probability=r['probability'] / sums[r['captured_on']]) for r in items if sums[r['captured_on']] > 0]
        days = sorted({r['captured_on'] for r in items if r['captured_on'] <= cutoff})
        if not days:
            continue
        day = days[-1]
        before = [d for d in days if d <= day - timedelta(days=week)]
        sources[source] = dict(date=day.isoformat(), compared_to=before[-1].isoformat() if before else None)
        for r in items:
            if r['captured_on'] == day:
                latest.setdefault(r['team'], {})[source] = r
            elif before and r['captured_on'] == before[-1]:
                earlier.setdefault(r['team'], {})[source] = r['probability']
    board = []
    for team, found in latest.items():
        probability = sum(r['probability'] for r in found.values()) / len(found)
        changes = [found[s]['probability'] - earlier[team][s] for s in found if s in earlier.get(team, {})]
        any_row = next(iter(found.values()))
        board.append(dict(team=team, logo_url=any_row.get('logo_url'), probability=probability,
                          change=sum(changes) / len(changes) if changes else None,
                          by_source={s: r['probability'] for s, r in found.items()},
                          american_odds=american_odds(probability)))
    board.sort(key=lambda r: -r['probability'])
    return dict(rows=board, sources=sources)
