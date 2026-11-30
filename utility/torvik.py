"""Barttorvik T-Rank: team ratings (daily snapshots) and player season ratings.

Team ratings come from ``YYYY_team_results.json`` (today's) and the time machine's
``timemachine/team_results/YYYYMMDD_team_results.json.gz`` (any past day). A snapshot dated D includes the games
played on D (checked against our results: 344 of 365 records match through D, 239 through D-1), so like
``kenpom_rankings`` a row is only used for games strictly after its ``ranking_date``.

Player ratings come from ``getadvstats.php?year=YYYY&csv=1``, which has no header. Its column order was pinned
against our own box scores (games, free throws, twos, threes and per-game rebounds, assists, steals, blocks and
points all agree for the same players) and every file is re-checked with the same identities
(``validate_player_rows``) before anything is stored, since the order is known to have shifted between years.
"""
import math
import re

TORVIK_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS torvik_ratings (
    season TEXT NOT NULL,
    ranking_date DATE NOT NULL,
    team TEXT NOT NULL,
    source_team TEXT NOT NULL,
    conference TEXT,
    record TEXT,
    trank INTEGER,
    adj_oe REAL,
    adj_oe_rank INTEGER,
    adj_de REAL,
    adj_de_rank INTEGER,
    barthag REAL,
    adj_tempo REAL,
    wab REAL,
    wab_rank INTEGER,
    sos REAL,
    ncsos REAL,
    proj_wins REAL,
    proj_losses REAL,
    proj_conf_wins REAL,
    proj_conf_losses REAL,
    conf_record TEXT,
    qual_barthag REAL,
    qual_games REAL,
    fetched_at TEXT,
    PRIMARY KEY (season, ranking_date, team)
);
CREATE INDEX IF NOT EXISTS idx_torvik_ratings_team ON torvik_ratings (team, ranking_date DESC);
CREATE TABLE IF NOT EXISTS torvik_players (
    season TEXT NOT NULL,
    torvik_pid TEXT NOT NULL,
    player TEXT NOT NULL,
    team TEXT NOT NULL,
    source_team TEXT NOT NULL,
    conference TEXT,
    class_year TEXT,
    height TEXT,
    jersey TEXT,
    role TEXT,
    hometown TEXT,
    games INTEGER,
    min_pct REAL,
    mpg REAL,
    ortg REAL,
    usage REAL,
    efg REAL,
    ts REAL,
    orb_pct REAL,
    drb_pct REAL,
    ast_pct REAL,
    tov_pct REAL,
    blk_pct REAL,
    stl_pct REAL,
    ftr REAL,
    ft_pct REAL,
    two_pct REAL,
    three_pct REAL,
    three_attempts INTEGER,
    rim_pct REAL,
    rim_attempts INTEGER,
    mid_pct REAL,
    mid_attempts INTEGER,
    dunks INTEGER,
    porpag REAL,
    dporpag REAL,
    adj_oe REAL,
    drtg REAL,
    adj_drtg REAL,
    bpm REAL,
    obpm REAL,
    dbpm REAL,
    ppg REAL,
    rpg REAL,
    apg REAL,
    recruit_rank REAL,
    fetched_at TEXT,
    PRIMARY KEY (season, torvik_pid)
);
CREATE INDEX IF NOT EXISTS idx_torvik_players_team ON torvik_players (season, team);
"""

# Team results columns (same order in the CSV header, the JSON and the time machine; header checked on import).
TEAM_HEADER = ('rank', 'team', 'conf', 'record', 'adjoe', 'oe Rank', 'adjde', 'de Rank', 'barthag', 'rank')
TEAM_COLUMNS = dict(trank=0, source_team=1, conference=2, record=3, adj_oe=4, adj_oe_rank=5, adj_de=6,
                    adj_de_rank=7, barthag=8, proj_wins=10, proj_losses=11, proj_conf_wins=12, proj_conf_losses=13,
                    conf_record=14, sos=15, ncsos=16, qual_barthag=31, qual_games=32, wab=41, wab_rank=42,
                    adj_tempo=44)
TEAM_WIDTH = 45

# Player CSV columns (no header; see the module docstring).
PLAYER_COLUMNS = dict(player=0, source_team=1, conference=2, games=3, min_pct=4, ortg=5, usage=6, efg=7, ts=8,
                      orb_pct=9, drb_pct=10, ast_pct=11, tov_pct=12, ftm=13, fta=14, ft_pct=15, two_m=16, two_a=17,
                      two_pct=18, three_m=19, three_attempts=20, three_pct=21, blk_pct=22, stl_pct=23, ftr=24,
                      class_year=25, height=26, jersey=27, porpag=28, adj_oe=29, year=31, torvik_pid=32,
                      hometown=33, recruit_rank=34, rim_made=36, rim_attempts=37, mid_made=38, mid_attempts=39,
                      rim_pct=40, mid_pct=41, dunks=42, drtg=46, adj_drtg=47, dporpag=48, bpm=50, obpm=51, dbpm=52,
                      mpg=54, rpg=59, apg=60, ppg=63, role=64)
PLAYER_MIN_WIDTH = 65
CLASSES = {'Fr', 'So', 'Jr', 'Sr', 'Gr', ''}


def season_label(year):
    """Torvik's year (the spring of the season) as our ``YYYY-YY`` season."""
    return f'{int(year) - 1}-{str(int(year))[-2:]}'


def torvik_year(season):
    return int(season[:4]) + 1


def _float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _int(value):
    number = _float(value)
    return int(round(number)) if number is not None else None


def _text(value):
    text = str(value).strip() if value is not None else ''
    return text or None


class LayoutError(ValueError):
    """A Torvik file whose columns no longer mean what the importer expects."""


def check_team_header(header):
    if tuple(column.strip() for column in header[:len(TEAM_HEADER)]) != TEAM_HEADER or len(header) != TEAM_WIDTH \
            or header[44].strip() != 'adjt' or header[41].strip() != 'WAB':
        raise LayoutError(f'Unexpected T-Rank team columns: {header[:12]} ... {header[40:]}')


def parse_team_rows(rows):
    """Team results rows (JSON arrays or CSV rows without the header) as ``torvik_ratings`` dicts (no team/date)."""
    out = []
    for row in rows:
        if len(row) != TEAM_WIDTH:
            raise LayoutError(f'T-Rank team row has {len(row)} columns, expected {TEAM_WIDTH}')
        item = {key: row[index] for key, index in TEAM_COLUMNS.items()}
        for key in ('trank', 'adj_oe_rank', 'adj_de_rank', 'wab_rank'):
            item[key] = _int(item[key])
        for key in ('adj_oe', 'adj_de', 'barthag', 'adj_tempo', 'wab', 'sos', 'ncsos', 'proj_wins', 'proj_losses',
                    'proj_conf_wins', 'proj_conf_losses', 'qual_barthag', 'qual_games'):
            item[key] = _float(item[key])
        for key in ('source_team', 'conference', 'record', 'conf_record'):
            item[key] = _text(item[key])
        out.append(item)
    plausible = [r for r in out if r['adj_oe'] and 70 <= r['adj_oe'] <= 150 and r['adj_de'] and 70 <= r['adj_de'] <= 150
                 and r['adj_tempo'] and 50 <= r['adj_tempo'] <= 90 and r['barthag'] is not None and 0 <= r['barthag'] <= 1]
    if len(out) < 300 or len(plausible) < 0.98 * len(out):
        raise LayoutError(f'T-Rank team file failed its checks: {len(plausible)} plausible of {len(out)} rows')
    return out


def _ratio_ok(made, attempts, pct):
    if not attempts:
        return True
    if made is None or pct is None:
        return False
    return abs(made / attempts - pct) < 0.0015


def validate_player_rows(rows, year):
    """Raise ``LayoutError`` unless the identities that pinned the column order still hold on this file."""
    if len(rows) < 1000:
        raise LayoutError(f'T-Rank player file has only {len(rows)} rows')
    bad = 0
    for row in rows:
        if len(row) < PLAYER_MIN_WIDTH:
            raise LayoutError(f'T-Rank player row has {len(row)} columns')
        c = PLAYER_COLUMNS
        made = lambda key: _float(row[c[key]])
        fta, fga = _float(row[c['fta']]) or 0, (_float(row[c['two_a']]) or 0) + (_float(row[c['three_attempts']]) or 0)
        checks = (
            _int(row[c['year']]) == int(year),
            _ratio_ok(made('ftm'), _float(row[c['fta']]), made('ft_pct')),
            _ratio_ok(made('two_m'), _float(row[c['two_a']]), made('two_pct')),
            _ratio_ok(made('three_m'), _float(row[c['three_attempts']]), made('three_pct')),
            not fga or abs(100 * fta / fga - (made('ftr') or 0)) < 0.15,
            str(row[c['class_year']]).strip() in CLASSES,
            bool(re.fullmatch(r'\d+', str(row[c['torvik_pid']]).strip())),
        )
        bad += not all(checks)
    if bad > 0.01 * len(rows):
        raise LayoutError(f'T-Rank player columns failed their identity checks on {bad} of {len(rows)} rows')


def parse_player_rows(rows, year):
    validate_player_rows(rows, year)
    out = []
    for row in rows:
        item = {key: row[index] for key, index in PLAYER_COLUMNS.items()}
        record = dict(player=_text(item['player']), source_team=_text(item['source_team']),
                      conference=_text(item['conference']), class_year=_text(item['class_year']),
                      height=_text(item['height']), jersey=_text(item['jersey']), role=_text(item['role']),
                      hometown=_text(item['hometown']), torvik_pid=_text(item['torvik_pid']),
                      games=_int(item['games']), three_attempts=_int(item['three_attempts']),
                      rim_attempts=_int(item['rim_attempts']), mid_attempts=_int(item['mid_attempts']),
                      dunks=_int(item['dunks']))
        for key in ('min_pct', 'mpg', 'ortg', 'usage', 'efg', 'ts', 'orb_pct', 'drb_pct', 'ast_pct', 'tov_pct',
                    'blk_pct', 'stl_pct', 'ftr', 'ft_pct', 'two_pct', 'three_pct', 'rim_pct', 'mid_pct', 'porpag',
                    'dporpag', 'adj_oe', 'drtg', 'adj_drtg', 'bpm', 'obpm', 'dbpm', 'ppg', 'rpg', 'apg',
                    'recruit_rank'):
            record[key] = _float(item[key])
        if record['player'] and record['torvik_pid'] and record['source_team']:
            out.append(record)
    return out


def latest_ratings(connection, before, season=None):
    """``{team: row}`` from the newest T-Rank snapshot dated strictly before ``before`` (a date or ISO string)."""
    from utility.util import get_season
    season = season or get_season(before)
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('torvik_ratings')")
        if not cursor.fetchone()[0]:
            return {}
        cursor.execute('''SELECT MAX(ranking_date) FROM torvik_ratings WHERE season=%s AND ranking_date<%s''',
                       (season, str(before)[:10]))
        day = cursor.fetchone()[0]
        if not day:
            return {}
        cursor.execute('SELECT * FROM torvik_ratings WHERE season=%s AND ranking_date=%s', (season, day))
        names = [column[0] for column in cursor.description]
        return {row[names.index('team')]: dict(zip(names, row)) for row in cursor.fetchall()}


def national_averages(ratings):
    """(efficiency, tempo): the snapshot's mean adjusted efficiency (offense and defense) and tempo."""
    rows = [r for r in ratings.values() if r.get('adj_oe') and r.get('adj_de') and r.get('adj_tempo')]
    if not rows:
        return None
    return (sum(r['adj_oe'] + r['adj_de'] for r in rows) / (2 * len(rows)),
            sum(r['adj_tempo'] for r in rows) / len(rows))


def predicted_margin(home, away, averages, neutral=False, home_court=3.0):
    """T-Rank-style projection from two rating rows: (home margin, total points, possessions).

    Efficiencies are points per 100 possessions against an average D-I opponent, so each side's expected efficiency
    is its offense times the opponent's defense over the national average efficiency; possessions are the two
    tempos' product over the national tempo. ``averages`` is ``national_averages(snapshot)``. Home court is worth
    ``home_court`` points (split evenly between the two scores) unless the game is neutral.
    """
    efficiency, tempo = averages
    possessions = home['adj_tempo'] * away['adj_tempo'] / tempo
    home_points = possessions * home['adj_oe'] * away['adj_de'] / efficiency / 100
    away_points = possessions * away['adj_oe'] * home['adj_de'] / efficiency / 100
    site = 0.0 if neutral else home_court
    return home_points - away_points + site, home_points + away_points, possessions
