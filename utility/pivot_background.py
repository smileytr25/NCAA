"""Background for Pivot's notes: who the players are, what changed since last season, and where everyone ranks.

Built once per game from data dated before it (nothing from tonight or later):

* players (by ESPN id): class year, height, a transfer's old school, a freshman's recruiting rank, last season's line
  (at whichever school), this season's line so far, and national and conference ranks in scoring, rebounding,
  assists and three-point shooting;
* teams (by side): KenPom ranks (overall, offense, defense, tempo) nationally and in the conference, now and at the
  end of last season; and team ranks this season (three-point shooting and defense, scoring, steals) with last
  season's numbers beside them.

``utility.pivot_insights`` turns these into the "Background", "Then and now" and "Rankings" notes.
"""
from utility.analytics.pbp import match_name
from utility.util import get_season

MIN_TEAM_GAMES = 3
MIN_PLAYER_GAMES = 3
MIN_PLAYER_MPG = 10
MIN_THREES = 15  # three-point attempts to be ranked or compared
LAST_SEASON_GAMES = 8  # games last season before its numbers are quoted
CLASS = {'FR': 'freshman', 'SO': 'sophomore', 'JR': 'junior', 'SR': 'senior', 'GR': 'graduate student'}


def _rows(connection, sql, params=()):
    from utility.analytics.inputs import _rows as rows
    return rows(connection, sql, params)


def _seasons(day):
    season = get_season(day)
    start = int(season[:4])
    return season, f'{start - 1}-{str(start)[-2:]}', (f'{start}-10-01', day), (f'{start - 1}-10-01', f'{start}-07-01')


def _rank(rows, key, high_good=True, qualified=lambda row: True):
    """``{id: rank}`` (1 = best) among qualified rows with a value; ties share the better rank."""
    values = sorted(((row[key], ident) for ident, row in rows.items() if row.get(key) is not None and qualified(row)),
                    reverse=high_good)
    ranks, last, last_rank = {}, None, 0
    for position, (value, ident) in enumerate(values, start=1):
        if value != last:
            last, last_rank = value, position
        ranks[ident] = last_rank
    return ranks


def _ranks(rows, conference, keys):
    """``{id: {key: [national, conference, of_in_conference]}}`` for ``keys`` = [(key, high_good, qualified)]."""
    out = {ident: {} for ident in rows}
    for key, high_good, qualified in keys:
        national = _rank(rows, key, high_good, qualified)
        by_conference = {}
        for ident in national:
            by_conference.setdefault(conference.get(_team_of(ident)), {})[ident] = rows[ident]
        for conf, members in by_conference.items():
            local = _rank(members, key, high_good, qualified)
            for ident, rank in local.items():
                out[ident][key] = [national[ident], rank if conf else None, len(local)]
    return out


def _team_of(ident):
    return ident[1] if isinstance(ident, tuple) else ident


# ------------------------------------------------------------------ teams

def _team_lines(connection, resolve, start, end):
    """Per-team season lines from ``matchups`` between two dates."""
    rows = _rows(connection, '''SELECT team, COUNT(*) AS games, SUM(team_pts) AS pts, SUM(opponent_pts) AS opp_pts,
            SUM(team_fg3m) AS fg3m, SUM(team_fg3a) AS fg3a, SUM(opponent_fg3m) AS opp_fg3m, SUM(opponent_fg3a) AS opp_fg3a,
            SUM(team_stl) AS stl, SUM(team_poss) AS poss, SUM(opponent_tov) AS opp_tov, SUM(opponent_poss) AS opp_poss
            FROM matchups WHERE date >= %s AND date < %s GROUP BY team''', (start, end))
    out = {}
    for row in rows:
        games = row['games'] or 0
        if not games:
            continue
        ratio = lambda a, b: (row[a] / row[b]) if row.get(a) is not None and row.get(b) else None
        out[resolve(row['team'])] = dict(
            games=games, ppg=round(row['pts'] / games, 1) if row['pts'] is not None else None,
            three_pct=ratio('fg3m', 'fg3a'), threes_pg=round(row['fg3m'] / games, 1) if row['fg3m'] is not None else None,
            opp_three_pct=ratio('opp_fg3m', 'opp_fg3a'), spg=round(row['stl'] / games, 1) if row['stl'] is not None else None,
            forced_tov=ratio('opp_tov', 'opp_poss'))
    return out


def _kenpom(connection, resolve, season, before):
    rows = _rows(connection, '''SELECT team, conference, kenpom_rank, off_rating, off_rating_rank, def_rating, def_rating_rank,
            tempo, tempo_rank FROM kenpom_rankings WHERE season=%s AND ranking_date=(
            SELECT MAX(ranking_date) FROM kenpom_rankings WHERE season=%s AND ranking_date < %s)''', (season, season, before))
    teams = {resolve(row['team']): row for row in rows}
    by_conf = {}
    for team, row in teams.items():
        by_conf.setdefault(row.get('conference'), []).append(team)
    out = {}
    for team, row in teams.items():
        peers = by_conf.get(row.get('conference')) or [team]
        conf_rank = lambda key, high: 1 + sum(1 for other in peers if teams[other].get(key) is not None and row.get(key) is not None
                                              and (teams[other][key] > row[key] if high else teams[other][key] < row[key]))
        out[team] = dict(rank=row.get('kenpom_rank'), off=row.get('off_rating_rank'), defense=row.get('def_rating_rank'),
                         tempo=row.get('tempo_rank'), conference=row.get('conference'), teams=len(teams), conf_teams=len(peers),
                         off_conf=conf_rank('off_rating', True), def_conf=conf_rank('def_rating', False))
    return out


def team_background(connection, resolve, game, conference):
    day = str(game['date'])[:10]
    season, last, (now_start, now_end), (last_start, last_end) = _seasons(day)
    now_lines, last_lines = _team_lines(connection, resolve, now_start, now_end), _team_lines(connection, resolve, last_start, last_end)
    now_lines = {team: line for team, line in now_lines.items() if team in conference}  # Division I only
    qualified = lambda row: row['games'] >= MIN_TEAM_GAMES
    ranks = _ranks(now_lines, conference, [('three_pct', True, qualified), ('opp_three_pct', False, qualified),
                                           ('ppg', True, qualified), ('spg', True, qualified), ('forced_tov', True, qualified)])
    kenpom_now, kenpom_last = _kenpom(connection, resolve, season, day), _kenpom(connection, resolve, last, f'{int(season[:4])}-07-01')
    out = {}
    for side, team in (('away', game['away_team']), ('home', game['home_team'])):
        out[side] = dict(team=team, conference=conference.get(team), teams=len([r for r in now_lines.values() if qualified(r)]),
                         now=now_lines.get(team), last=last_lines.get(team), ranks=ranks.get(team, {}),
                         kenpom=kenpom_now.get(team), kenpom_last=kenpom_last.get(team))
    return out


# ------------------------------------------------------------------ players

def _player_lines(connection, resolve, start, end):
    rows = _rows(connection, '''SELECT player, team, COUNT(*) AS games, SUM(mp) AS mp, SUM(pts) AS pts, SUM(trb) AS trb,
            SUM(ast) AS ast, SUM(fg3m) AS fg3m, SUM(fg3a) AS fg3a, SUM(ftm) AS ftm, SUM(fta) AS fta
            FROM players_box WHERE date >= %s AND date < %s AND player <> 'School Totals' AND mp > 0
            GROUP BY player, team''', (start, end))
    out = {}
    for row in rows:
        games = row['games'] or 0
        if not games:
            continue
        per = lambda key: round((row[key] or 0) / games, 1)
        out[(row['player'], resolve(row['team']))] = dict(
            games=games, mpg=per('mp'), ppg=per('pts'), rpg=per('trb'), apg=per('ast'),
            three_pct=(row['fg3m'] / row['fg3a']) if row['fg3a'] else None, threes_made=int(row['fg3m'] or 0),
            threes_tried=int(row['fg3a'] or 0), ft_pct=(row['ftm'] / row['fta']) if row['fta'] else None)
    return out


def _recruit(connection, name, team, class_year):
    rows = _rows(connection, '''SELECT player, committed_team, stars, national_rank FROM recruits WHERE class_year=%s''', (class_year,))
    names = [row['player'] for row in rows if row.get('committed_team')]
    found = match_name(name, names)
    for row in rows:
        if row['player'] == found:
            return dict(stars=row.get('stars'), rank=row.get('national_rank'), year=class_year, team=row.get('committed_team'))
    return None


def player_background(connection, resolve, game, roster, conference):
    """``{espn id: {...}}`` for the players in ``roster`` (ESPN id -> {name, side})."""
    day = str(game['date'])[:10]
    season, last, (now_start, now_end), (last_start, last_end) = _seasons(day)
    teams = {'away': game['away_team'], 'home': game['home_team']}
    listed = {}
    for row in _rows(connection, '''SELECT team, player, class_year, height FROM team_season_roster WHERE season=%s''', (season,)):
        listed.setdefault(resolve(row['team']), {})[row['player']] = row
    last_rosters = {}
    for row in _rows(connection, '''SELECT team, player FROM team_season_roster WHERE season=%s''', (last,)):
        last_rosters.setdefault(row['player'], set()).add(resolve(row['team']))
    now_lines, last_lines = _player_lines(connection, resolve, now_start, now_end), _player_lines(connection, resolve, last_start, last_end)
    qualified = lambda row: row['games'] >= MIN_PLAYER_GAMES and row['mpg'] >= MIN_PLAYER_MPG
    ranked = {key: line for key, line in now_lines.items() if key[1] in conference}  # Division I only
    shooter = lambda row: qualified(row) and row['threes_tried'] >= MIN_THREES
    ranks = _ranks(ranked, conference, [('ppg', True, qualified), ('rpg', True, qualified), ('apg', True, qualified),
                                        ('three_pct', True, shooter)])
    by_team_last = {}
    for (name, team) in last_lines:
        by_team_last.setdefault(name, []).append(team)
    out = {}
    for pid, person in roster.items():
        team = teams.get(person.get('side'))
        names = list((listed.get(team) or {}).keys())
        found = match_name(person.get('name') or '', names) if names else None
        if not found:
            continue
        row = listed[team][found]
        record = dict(name=found, class_year=row.get('class_year'), height=row.get('height'), team=team,
                      conference=conference.get(team))
        # Last season: the same name on exactly one other roster is a transfer; on this one, a returning player.
        # (Not for freshmen: a name on last season's rosters is someone else.)
        freshman = row.get('class_year') == 'FR'
        before = set() if freshman else last_rosters.get(match_name(found, list(last_rosters)) or '', set())
        if team in before:
            record['returning'] = True
            last_team = team
        elif len(before) == 1:
            last_team = record['transfer_from'] = next(iter(before))
        else:
            last_team = None
        if last_team:
            key = (match_name(found, [n for n, t in last_lines if t == last_team]), last_team)
            line = last_lines.get(key)
            if line and line['games'] >= LAST_SEASON_GAMES:
                record['last'] = line
        key = (match_name(found, [n for n, t in now_lines if t == team]), team)
        if key in now_lines:
            record['now'] = now_lines[key]
            record['ranks'] = ranks.get(key, {})
        if freshman:
            recruit = _recruit(connection, found, team, int(season[:4]))
            if recruit and recruit.get('stars'):
                record['recruit'] = recruit
        out[pid] = record
    return out


def background(connection, game, roster, resolve=None):
    """``{teams: {away, home}, players: {espn id: ...}}``; empty parts when the data isn't there."""
    from utility.game_assessment_context import _resolver
    day = str(game['date'])[:10]
    resolve = resolve or _resolver(connection, get_season(day))
    conference = {resolve(row['team']): row['conference']
                  for row in _rows(connection, 'SELECT team, conference FROM conferences WHERE season=%s', (get_season(day),))}
    return dict(teams=team_background(connection, resolve, game, conference),
                players=player_background(connection, resolve, game, roster, conference))
