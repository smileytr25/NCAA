"""Read everything the analytics store needs for one game from SQLite.

The result is plain JSON (it is also the shape of the saved test fixtures).
Season rows are read through the game date; ``store`` drops anything that is
not strictly before the assessed game, so a later row can never leak in even
if a query here changes.
"""
import math

from psycopg2.extras import RealDictCursor

TEAM_STATS = ('pts', 'poss', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'orb', 'drb', 'trb', 'ast', 'stl', 'blk',
              'tov', 'pf')
PLAYER_COLUMNS = ('gameid', 'player', 'date', 'team', 'opponent', 'result', 'role', 'mp', 'fgm', 'fga', 'fg3m', 'fg3a',
                  'ftm', 'fta', 'orb', 'drb', 'trb', 'ast', 'stl', 'blk', 'tov', 'pf', 'pts', 'gmsc')
ADVANCED_COLUMNS = ('ts_pct', 'efg_pct', 'usg_pct', 'ortg', 'drtg', 'bpm', 'ast_pct', 'tov_pct', 'orb_pct', 'drb_pct',
                    'trb_pct', 'stl_pct', 'blk_pct')
KENPOM_COLUMNS = ('kenpom_rank', 'tempo', 'off_rating', 'def_rating', 'off_rating_rank', 'def_rating_rank', 'net_rating',
                  'ranking_date')


def _rows(connection, sql, params=()):
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]


def _clean(value):
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if hasattr(value, 'isoformat'):
        return value.isoformat()[:10]
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return str(value)


def load_inputs(connection, game, resolve, espn_sides, styles=None, prediction=None):
    """``game`` is the assessment's canonical game dict; ``espn_sides`` maps
    ESPN team ids to canonical names (``espn_game_summary.map_sides``)."""
    away, home, day, season = game['away_team'], game['home_team'], str(game['date'])[:10], game['season']
    stats = ', '.join(f'm.{side}_{stat}' for side in ('team', 'opponent') for stat in TEAM_STATS)
    matchup_rows = _rows(connection, f'''SELECT m.gameid, m.date, m.team, m.opponent, m.location, {stats}
        FROM matchups m WHERE m.season=%s AND m.date<=%s
        AND EXISTS (SELECT 1 FROM display_games g WHERE g.gameid=m.gameid)''', (season, day))
    team_games, seen = {away: [], home: []}, set()
    for row in matchup_rows:
        team = resolve(row['team'])
        if team not in team_games or (row['gameid'], team) in seen:
            continue
        seen.add((row['gameid'], team))
        team_games[team].append({key: _clean(value) for key, value in dict(row, team=team, opponent=resolve(row['opponent'])).items()})
    gameids = sorted({row['gameid'] for rows in team_games.values() for row in rows} | {str(game['gameid'])})
    player_games = {away: [], home: []}
    if gameids:
        marks = ', '.join(['%s'] * len(gameids))
        columns = ', '.join(f'b.{c}' for c in PLAYER_COLUMNS) + ', ' + ', '.join(f'a.{c}' for c in ADVANCED_COLUMNS)
        for row in _rows(connection, f'''SELECT {columns} FROM players_box b LEFT JOIN players_box_advanced a
                ON a.gameid=b.gameid AND a.player=b.player
                WHERE b.gameid IN ({marks}) AND b.player <> 'School Totals' ''', tuple(gameids)):
            team = resolve(row['team'])
            if team in player_games:
                player_games[team].append({key: _clean(value) for key, value in dict(row, team=team).items()})
    kenpom = {}
    for row in _rows(connection, '''SELECT * FROM kenpom_rankings WHERE season=%s AND ranking_date=(
            SELECT MAX(ranking_date) FROM kenpom_rankings WHERE season=%s AND ranking_date < %s)''', (season, season, day)):
        kenpom[resolve(row['team'])] = {key: _clean(row.get(key)) for key in KENPOM_COLUMNS}
    return dict(
        game={key: _clean(game.get(key)) for key in ('gameid', 'date', 'season', 'away_team', 'home_team', 'away_points',
                                                     'home_points', 'neutral_site', 'venue_name', 'espn_event_id')},
        espn_sides={str(key): value for key, value in (espn_sides or {}).items()},
        team_games=team_games, player_games=player_games, kenpom=kenpom,
        styles={team: (styles or {}).get(team) for team in (away, home)},
        prediction=prediction)
