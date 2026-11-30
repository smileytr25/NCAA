"""Who officiated each game, and how many fouls each official's games get beyond what the teams explain.

``game_officials`` keeps, per ESPN event: the officials ESPN lists (``gameInfo.officials``), each team's fouls and
free-throw attempts from ESPN's team box, and the number of periods. It is filled from the same ESPN summaries the
play-by-play backfill and the officials import read; nothing else is fetched for it.

``fit`` is a ridge regression in the spirit of KenPom's "fouls above average": fouls per 40 minutes in a game are
the national average plus both teams' foul tendencies plus each official's effect. Penalties shrink teams and
officials toward zero; their strength is chosen by held-out games (``choose_penalty``), and ``fit`` reports whether
officials improve that held-out error over a teams-only model at all. Crew effects are small (KenPom: a crew rarely
moves a game by more than a couple of fouls), so the app shows them as context, never as a prediction input.
"""
from datetime import datetime, timezone
import json
import math
import random

import numpy as np

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS game_officials (
    espn_event_id TEXT PRIMARY KEY,
    season TEXT NOT NULL,
    game_date DATE NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    officials JSONB NOT NULL,
    away_fouls INTEGER,
    home_fouls INTEGER,
    away_fta INTEGER,
    home_fta INTEGER,
    periods INTEGER,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_game_officials_date ON game_officials (game_date);
CREATE TABLE IF NOT EXISTS official_ratings (
    official TEXT PRIMARY KEY,
    games INTEGER NOT NULL,
    fouls_above_average REAL NOT NULL,
    fta_above_average REAL,
    first_game DATE,
    last_game DATE,
    seasons TEXT NOT NULL,
    model_json JSONB NOT NULL,
    updated_at TEXT NOT NULL
);
"""

MIN_GAMES_SHOWN = 10
PENALTIES = (2.0, 5.0, 10.0, 20.0, 40.0, 80.0, 160.0)


def ensure_schema(connection):
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA_SQL)
    connection.commit()


def table_ready(connection, name='game_officials'):
    with connection.cursor() as cursor:
        cursor.execute('SELECT to_regclass(%s)', (name,))
        return bool(cursor.fetchone()[0])


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def extract(payload, ids, away, home):
    """``game_officials`` fields from an ESPN summary; ``ids`` maps ESPN team ids to our names (``map_sides``).

    None when ESPN lists no officials or the game is not final.
    """
    payload = payload or {}
    competition = ((payload.get('header') or {}).get('competitions') or [{}])[0]
    if not ((competition.get('status') or {}).get('type') or {}).get('completed'):
        return None
    officials = []
    for item in (payload.get('gameInfo') or {}).get('officials') or []:
        name = ' '.join(str((item or {}).get('fullName') or (item or {}).get('displayName') or '').split())
        if name and name not in officials:
            officials.append(name)
    if not officials:
        return None
    fouls, fta = {}, {}
    for group in (payload.get('boxscore') or {}).get('teams') or []:
        team = ids.get(str(((group or {}).get('team') or {}).get('id')))
        stats = {s.get('name'): s.get('displayValue') for s in group.get('statistics') or [] if isinstance(s, dict)}
        if team:
            fouls[team] = _int(stats.get('fouls'))
            attempts = str(stats.get('freeThrowsMade-freeThrowsAttempted') or '').split('-')
            fta[team] = _int(attempts[1]) if len(attempts) == 2 else None
    periods = max((len(c.get('linescores') or []) for c in competition.get('competitors') or []), default=0) or None
    return dict(officials=officials, away_fouls=fouls.get(away), home_fouls=fouls.get(home),
                away_fta=fta.get(away), home_fta=fta.get(home), periods=periods)


def store(connection, game, record):
    """Upsert one game's officials (``game``: espn_event_id, season, date, away_team, home_team)."""
    if not record:
        return False
    with connection.cursor() as cursor:
        cursor.execute('''INSERT INTO game_officials (espn_event_id, season, game_date, away_team, home_team, officials,
            away_fouls, home_fouls, away_fta, home_fta, periods, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (espn_event_id) DO UPDATE SET officials=EXCLUDED.officials, away_fouls=EXCLUDED.away_fouls,
            home_fouls=EXCLUDED.home_fouls, away_fta=EXCLUDED.away_fta, home_fta=EXCLUDED.home_fta,
            periods=EXCLUDED.periods, updated_at=EXCLUDED.updated_at''',
            (str(game['espn_event_id']), game['season'], str(game['date'])[:10], game['away_team'], game['home_team'],
             json.dumps(record['officials']), record['away_fouls'], record['home_fouls'], record['away_fta'],
             record['home_fta'], record['periods'], datetime.now(timezone.utc).isoformat(timespec='seconds')))
    connection.commit()
    return True


def per_forty(total, periods):
    minutes = 40 + 5 * max(0, (periods or 2) - 2)
    return total * 40 / minutes


def _design(games, column):
    """(y, rows of (team indices, official indices), team names, official names) for games with both counts."""
    teams, officials, rows, y = {}, {}, [], []
    for game in games:
        a, h = game.get(f'away_{column}'), game.get(f'home_{column}')
        if a is None or h is None or not game.get('officials'):
            continue
        y.append(per_forty(a + h, game.get('periods')))
        t = [teams.setdefault(game['away_team'], len(teams)), teams.setdefault(game['home_team'], len(teams))]
        o = [officials.setdefault(name, len(officials)) for name in game['officials']]
        rows.append((t, o))
    return np.array(y, dtype=float), rows, list(teams), list(officials)


def _solve(y, rows, n_teams, n_officials, team_penalty, official_penalty, use_officials=True):
    """Ridge solution: (mean, team effects, official effects) via the normal equations."""
    size = n_teams + (n_officials if use_officials else 0)
    mean = float(y.mean())
    gram = np.zeros((size, size))
    rhs = np.zeros(size)
    for target, (t, o) in zip(y - mean, rows):
        columns = t + ([n_teams + i for i in o] if use_officials else [])
        for i in columns:
            rhs[i] += target
            for j in columns:
                gram[i, j] += 1
    penalty = np.array([team_penalty] * n_teams + ([official_penalty] * n_officials if use_officials else []))
    beta = np.linalg.solve(gram + np.diag(penalty), rhs)
    return mean, beta[:n_teams], beta[n_teams:] if use_officials else np.zeros(n_officials)


def _predict(mean, team_fx, official_fx, row):
    t, o = row
    return mean + sum(team_fx[i] for i in t) + sum(official_fx[i] for i in o)


def choose_penalty(y, rows, n_teams, n_officials, folds=5, seed=7):
    """(team penalty, official penalty, held-out RMSE with officials, held-out RMSE teams only)."""
    order = list(range(len(y)))
    random.Random(seed).shuffle(order)
    fold_of = {index: k % folds for k, index in enumerate(order)}

    def held_out(team_penalty, official_penalty, use_officials):
        errors = []
        for fold in range(folds):
            train = [i for i in range(len(y)) if fold_of[i] != fold]
            test = [i for i in range(len(y)) if fold_of[i] == fold]
            mean, team_fx, official_fx = _solve(y[train], [rows[i] for i in train], n_teams, n_officials,
                                                team_penalty, official_penalty, use_officials)
            errors += [(y[i] - _predict(mean, team_fx, official_fx, rows[i])) ** 2 for i in test]
        return math.sqrt(sum(errors) / len(errors))

    best_team = min(PENALTIES, key=lambda p: held_out(p, 1.0, False))
    teams_only = held_out(best_team, 1.0, False)
    best_official = min(PENALTIES, key=lambda p: held_out(best_team, p, True))
    return best_team, best_official, held_out(best_team, best_official, True), teams_only


def fit(games, column='fouls', penalties=None):
    """Official effects on ``column`` ('fouls' or 'fta') per 40 minutes, with the model's own diagnostics."""
    y, rows, teams, officials = _design(games, column)
    if len(y) < 50 or not officials:
        return None
    if penalties is None:
        team_penalty, official_penalty, rmse, teams_only = choose_penalty(y, rows, len(teams), len(officials))
    else:
        (team_penalty, official_penalty), rmse, teams_only = penalties, None, None
    mean, team_fx, official_fx = _solve(y, rows, len(teams), len(officials), team_penalty, official_penalty)
    counts = {}
    for _, o in rows:
        for i in o:
            counts[i] = counts.get(i, 0) + 1
    return dict(column=column, games=len(y), mean=mean, team_penalty=team_penalty, official_penalty=official_penalty,
                holdout_rmse=rmse, holdout_rmse_teams_only=teams_only,
                officials={name: dict(effect=float(official_fx[i]), games=counts.get(i, 0)) for i, name in enumerate(officials)},
                teams={name: float(team_fx[i]) for i, name in enumerate(teams)})


def crew(ratings, names):
    """A crew's officials with their ratings (None when an official has too few games to say)."""
    out = []
    for name in names or []:
        rating = ratings.get(name)
        shown = rating if rating and rating['games'] >= MIN_GAMES_SHOWN else None
        out.append(dict(official=name, games=rating['games'] if rating else 0,
                        fouls_above_average=round(shown['fouls_above_average'], 1) if shown else None,
                        fta_above_average=round(shown['fta_above_average'], 1) if shown and shown.get('fta_above_average') is not None else None))
    rated = [o for o in out if o['fouls_above_average'] is not None]
    return dict(officials=out,
                crew_fouls_above_average=round(sum(o['fouls_above_average'] for o in rated), 1) if len(rated) == len(out) and out else None,
                crew_fta_above_average=round(sum(o['fta_above_average'] for o in rated if o['fta_above_average'] is not None), 1)
                if rated and len(rated) == len(out) and all(o['fta_above_average'] is not None for o in rated) else None)


def load_games(connection, seasons):
    with connection.cursor() as cursor:
        cursor.execute(f'''SELECT * FROM game_officials WHERE season IN ({", ".join(["%s"] * len(seasons))})''', tuple(seasons))
        names = [c[0] for c in cursor.description]
        rows = [dict(zip(names, row)) for row in cursor.fetchall()]
    for row in rows:
        if isinstance(row['officials'], str):
            row['officials'] = json.loads(row['officials'])
    return rows


def refresh_ratings(connection, seasons):
    """Refit on ``seasons`` and replace ``official_ratings``. Returns the fouls model's diagnostics (or None)."""
    games = load_games(connection, seasons)
    fouls, fta = fit(games, 'fouls'), fit(games, 'fta')
    if not fouls:
        return None
    dates = {}
    for game in games:
        for name in game['officials']:
            day = str(game['game_date'])[:10]
            first, last = dates.get(name, (day, day))
            dates[name] = (min(first, day), max(last, day))
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    model = {key: fouls[key] for key in ('games', 'mean', 'team_penalty', 'official_penalty', 'holdout_rmse',
                                         'holdout_rmse_teams_only')}
    with connection.cursor() as cursor:
        cursor.execute('DELETE FROM official_ratings')
        cursor.executemany('''INSERT INTO official_ratings (official, games, fouls_above_average, fta_above_average,
            first_game, last_game, seasons, model_json, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
            [(name, value['games'], value['effect'],
              (fta or {}).get('officials', {}).get(name, {}).get('effect'), dates.get(name, (None, None))[0],
              dates.get(name, (None, None))[1], ','.join(seasons), json.dumps(model), now)
             for name, value in fouls['officials'].items()])
    connection.commit()
    return model


def ratings(connection):
    if not table_ready(connection, 'official_ratings'):
        return {}
    with connection.cursor() as cursor:
        cursor.execute('SELECT official, games, fouls_above_average, fta_above_average FROM official_ratings')
        return {row[0]: dict(games=row[1], fouls_above_average=row[2], fta_above_average=row[3]) for row in cursor.fetchall()}


def game_crew(connection, event_id):
    """The crew for an ESPN event with ratings, or None when officials are not on file."""
    if not event_id or not table_ready(connection):
        return None
    with connection.cursor() as cursor:
        cursor.execute('SELECT officials, away_fouls, home_fouls, periods FROM game_officials WHERE espn_event_id=%s', (str(event_id),))
        row = cursor.fetchone()
    if not row:
        return None
    names = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    return dict(crew(ratings(connection), names), away_fouls=row[1], home_fouls=row[2])
