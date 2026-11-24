"""Database access and context assembly for postgame assessments.

Everything authoritative (scores, forecasts, ranks, averages) is read from the
application's SQLite data here; the browser only supplies a game ID. The pure
packet builder, model call and validator live in ``utility.game_assessment``.
"""
from datetime import date as Date, datetime, timezone
import json
import logging
import math
import os

from psycopg2.extras import RealDictCursor

from utility.game_assessment import (ContextUnavailable, build_game_context, game_key, stat_comparisons,
                                     validate_distribution)
from utility.game_broadcasts import alias_index, names_match, pair_matches

LOGGER = logging.getLogger(__name__)
BOX_STATS = ('fgm', 'fg3m', 'fga', 'fta', 'ftm', 'tov', 'orb', 'drb', 'fg3a', 'ast', 'stl', 'blk', 'poss', 'pts')


def _rows(connection, sql, params=()):
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]


def _table(connection, name):
    with connection.cursor() as cursor:
        cursor.execute('SELECT to_regclass(%s)', (name,))
        return bool(cursor.fetchone()[0])


def _day(value):
    return str(value)[:10] if value is not None else None


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _int(value):
    number = _number(value)
    return None if number is None else int(round(number))


def _when(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _resolver(connection, season):
    from scraper.roster_scraper import team_resolver
    try:
        resolve = team_resolver(connection, season)
    except Exception:  # A broken alias table must not block the assessment.
        LOGGER.exception('Team resolver unavailable for %s', season)
        return lambda name: name

    def safe(name):
        try:
            return resolve(str(name or '').replace('–', '-'))
        except ValueError:
            return name
    return safe


def _mappings(connection):
    return _rows(connection, "SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")


def _listing(connection, day, away, home, aliases):
    """The game's ESPN listing. Same date first; otherwise a listing within a
    day whose tipoff falls on this date in Eastern time (a moved game can keep
    its old ESPN date). Moved-date retirements do not hide the listing here."""
    if not _table(connection, 'game_broadcasts'):
        return None
    rows = _rows(connection, 'SELECT * FROM display_broadcasts WHERE game_date=%s', (day,))
    matches = [row for row in rows if pair_matches(away, home, row['away_team'], row['home_team'], aliases)]
    if len(matches) == 1:
        return matches[0]
    if matches:
        return None
    from datetime import date as _date, timedelta
    from scraper.pbp_backfill import _eastern_day
    around = _date.fromisoformat(str(day)[:10])
    rows = _rows(connection, """SELECT * FROM game_broadcasts b WHERE source='espn' AND game_date IN (%s, %s)
        AND NOT EXISTS (SELECT 1 FROM schedule_exclusions x WHERE x.active AND x.source_url <> 'courtside:moved-date'
            AND x.game_date = b.game_date AND ((x.away_team = b.away_team AND x.home_team = b.home_team)
                OR (x.away_team = b.home_team AND x.home_team = b.away_team)))""",
                 (str(around - timedelta(days=1)), str(around + timedelta(days=1))))
    matches = [row for row in rows if _eastern_day(row.get('scheduled_at')) == str(day)[:10]
               and pair_matches(away, home, row['away_team'], row['home_team'], aliases)]
    return matches[0] if len(matches) == 1 else None


def resolve_game(connection, gameid):
    """Return the canonical identity of a *completed* game or raise.

    Box-score games come from ``display_games``. Finals that only exist in the
    ESPN listing (Film Room cards before box scores arrive) use the ESPN event
    ID as their game ID.
    """
    gameid = str(gameid or '').strip()
    if not gameid or len(gameid) > 120:
        raise ContextUnavailable('A valid game ID is required')
    mappings = _mappings(connection)
    aliases = alias_index(mappings)
    rows = _rows(connection, '''SELECT gameid, date, season, away_team, home_team, away_points, home_points
        FROM display_games WHERE gameid=%s ORDER BY date DESC LIMIT 1''', (gameid,))
    if rows:
        game = dict(rows[0], date=_day(rows[0]['date']), score_source='canonical box-score game record')
        listing = _listing(connection, game['date'], game['away_team'], game['home_team'], aliases)
    else:
        found = _rows(connection, "SELECT * FROM display_broadcasts WHERE source='espn' AND source_event_id=%s",
                      (gameid,)) if gameid.isdigit() and _table(connection, 'game_broadcasts') else []
        listing = found[0] if len(found) == 1 else None
        if listing is None:
            raise ContextUnavailable('This game was not found in the local database', code='game_not_found')
        # The box score may have arrived since the Film Room card was built: prefer it.
        canonical = _rows(connection, '''SELECT gameid FROM display_games WHERE date=%s
            AND ((home_team=%s AND away_team=%s) OR (home_team=%s AND away_team=%s))''',
                          (listing['game_date'], listing['home_team'], listing['away_team'],
                           listing['away_team'], listing['home_team']))
        if len(canonical) == 1:
            return resolve_game(connection, canonical[0]['gameid'])
        resolve = _resolver(connection, listing['season'])
        game = dict(gameid=gameid, date=_day(listing['game_date']), season=listing['season'],
                    away_team=resolve(listing['away_team']), home_team=resolve(listing['home_team']),
                    away_points=listing.get('away_points'), home_points=listing.get('home_points'),
                    score_source='ESPN final score (box score not yet imported)')
        if listing.get('is_final') is not True:
            raise ContextUnavailable('This game does not have a final score yet', code='game_not_final')
    if listing and listing.get('status_state') == 'in':
        raise ContextUnavailable('This game is still in progress', code='game_not_final')
    if game.get('away_points') is None or game.get('home_points') is None or game['away_points'] == game['home_points']:
        raise ContextUnavailable('This game does not have a final score yet', code='game_not_final')
    game['game_key'] = game_key(game['date'], game['away_team'], game['home_team'])
    game['listing'] = listing
    game['mappings'] = mappings
    return game


def verified_archive(connection, game, aliases):
    """Return a verified pre-tipoff forecast from ``model_prediction_archive``."""
    if not _table(connection, 'model_prediction_archive'):
        return None
    for row in _rows(connection, 'SELECT * FROM model_prediction_archive WHERE game_date=%s ORDER BY captured_at',
                     (game['date'],)):
        if not pair_matches(game['away_team'], game['home_team'], row['away_team'], row['home_team'], aliases):
            continue
        captured, scheduled = _when(row.get('captured_at')), _when(row.get('scheduled_at'))
        if not captured or not scheduled or captured >= scheduled:
            continue  # Captured at or after tipoff: never a pregame forecast.
        prediction = row['prediction_json']
        if isinstance(prediction, str):
            try:
                prediction = json.loads(prediction)
            except ValueError:
                continue
        teams = _prediction_teams(prediction, game, aliases)
        if teams is None or prediction.get('method') == 'gamma_poisson_live':
            continue
        through = prediction.get('data_through')
        if through and _day(through) >= game['date']:
            continue
        return dict(provenance='verified_archive', teams=teams, captured_at=captured.isoformat(),
                    scheduled_at=scheduled.isoformat(), data_through=_day(through),
                    model_version=row.get('model_version') or prediction.get('model_version'),
                    method=prediction.get('method'))
    return None


def _prediction_teams(prediction, game, aliases):
    if not isinstance(prediction, dict):
        return None
    teams = {}
    for team in (game['away_team'], game['home_team']):
        candidates = [key for key, value in prediction.items()
                      if isinstance(value, dict) and 'median_pts' in value and names_match(key, team, aliases)]
        if len(candidates) != 1:
            return None
        try:
            validate_distribution(prediction[candidates[0]])
        except ValueError:
            return None
        teams[team] = {key: float(prediction[candidates[0]][key]) for key in
                       ('q5', 'q10', 'q25', 'median_pts', 'q75', 'q90', 'q95')}
    return teams


def reconstruct_prediction(connection, game):
    """Recompute the site's forecast using only data dated before the game.

    ``load_history``/``load_pregame_kenpom`` use strict ``<`` cutoffs, and the
    result is re-checked here. It is labeled ``reconstructed`` and is never
    presented as captured before tipoff.
    """
    from modeling.adjusted_efficiency import AdjustedEfficiencyModel
    from modeling.data import game_location, load_history, load_net_rankings, load_pregame_kenpom
    from modeling.form_projection import estimate_matchup
    from modeling.game_prediction import get_or_create_prediction

    day = Date.fromisoformat(game['date'])
    history = load_history(connection, day)
    net = load_net_rankings(connection, day)
    kenpom = load_pregame_kenpom(connection, day)
    try:
        model = AdjustedEfficiencyModel(history) if not history.empty else None
    except ValueError:
        model = None
    location = 'neutral' if game.get('neutral_site') is True else game_location(connection, game['gameid'], game['away_team'], 'away')
    try:
        prediction = get_or_create_prediction(game['away_team'], game['home_team'], day.isoformat(), location,
                                              connection, history, net, model, kenpom_rankings=kenpom)
    except Exception:
        connection.rollback()
        prediction = estimate_matchup(game['away_team'], game['home_team'], location, history)
    connection.commit()
    return prediction


def pregame_prediction(connection, game, aliases, reconstruct=reconstruct_prediction):
    archived = verified_archive(connection, game, aliases)
    if archived:
        return archived
    try:
        prediction = reconstruct(connection, game)
    except Exception as error:
        connection.rollback()
        LOGGER.warning('Could not reconstruct a pregame forecast for %s: %s', game['gameid'], error)
        return dict(provenance='unavailable', reason='no verified archive, and reconstruction from pregame data failed')
    if not isinstance(prediction, dict) or prediction.get('method') == 'gamma_poisson_live':
        return dict(provenance='unavailable', reason='no pregame forecast could be reconstructed')
    for key in ('data_through', 'input_history_through', 'input_kenpom_date', 'kenpom_date'):
        if prediction.get(key) and _day(prediction[key]) >= game['date']:
            return dict(provenance='unavailable', reason='the only available forecast used data from the game date or later')
    teams = _prediction_teams(prediction, game, aliases)
    if teams is None:
        return dict(provenance='unavailable', reason='the reconstructed forecast did not cover both teams')
    return dict(provenance='reconstructed', teams=teams, generated_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                data_through=_day(prediction.get('data_through') or prediction.get('input_history_through')),
                model_version=prediction.get('model_version'), method=prediction.get('method'))


def _box_profile(rows):
    from utility.march_lab import _profile
    profile = _profile(rows)
    points = [_number(row.get('team_pts')) for row in rows]
    possessions = [_number(row.get('team_poss')) for row in rows]
    total_points = sum(points) if rows and all(v is not None for v in points) else None
    total_possessions = sum(possessions) if rows and all(v is not None for v in possessions) else None
    profile.update(points=total_points, possessions=total_possessions,
                   offensive_rating=100 * total_points / total_possessions
                   if total_points is not None and total_possessions else None)
    return profile


def team_context(connection, game, resolve):
    """Pregame KenPom, AP ranks, conferences, styles and box comparisons."""
    from utility.scouting import playing_style
    away, home, day, season = game['away_team'], game['home_team'], game['date'], game['season']
    kenpom_rows = _rows(connection, '''SELECT * FROM kenpom_rankings WHERE season=%s AND ranking_date=(
        SELECT MAX(ranking_date) FROM kenpom_rankings WHERE season=%s AND ranking_date < %s)''', (season, season, day))
    ratings = {}
    for row in kenpom_rows:
        rating = dict(row, **{key: _number(row.get(key)) for key in ('tempo', 'off_rating', 'def_rating', 'net_rating')})
        ratings[resolve(row['team'])] = rating
    stats = ', '.join(f'm.{side}_{stat}' for side in ('team', 'opponent') for stat in BOX_STATS)
    boxes = _rows(connection, f'''SELECT m.gameid, m.season, m.date, m.team, {stats} FROM matchups m
        WHERE m.season=%s AND m.date<=%s AND EXISTS (SELECT 1 FROM display_games g WHERE g.gameid=m.gameid)''',
                  (season, day))
    by_team, seen = {away: [], home: []}, set()
    game_rows = {}
    for row in boxes:
        team = resolve(row['team'])
        if team not in by_team or (row['gameid'], team) in seen:
            continue
        seen.add((row['gameid'], team))
        if str(row['gameid']) == str(game['gameid']):
            game_rows[team] = row
        elif _day(row['date']) < day:
            by_team[team].append(row)
    conferences = {resolve(row['team']): row['conference'] for row in
                   _rows(connection, 'SELECT team, conference FROM conferences WHERE season=%s', (season,))}
    poll = _rows(connection, '''SELECT team, rank, poll_date FROM ap_polls WHERE poll_id=(
        SELECT poll_id FROM ap_polls WHERE season=%s AND poll_date::date < %s
        ORDER BY poll_date::date DESC, poll_id DESC LIMIT 1)''', (season, day))
    ranks = {resolve(row['team']): row['rank'] for row in poll}
    poll_date = _day(poll[0]['poll_date']) if poll else None
    contexts, comparisons = {}, {}
    for team in (away, home):
        rating = ratings.get(team)
        baseline = _box_profile(by_team[team])
        contexts[team] = dict(
            kenpom=None if not rating else dict(
                kenpom_rank=rating.get('kenpom_rank'), net_rating=rating.get('net_rating'), off_rating=rating.get('off_rating'),
                off_rating_rank=rating.get('off_rating_rank'), def_rating=rating.get('def_rating'),
                def_rating_rank=rating.get('def_rating_rank'), tempo=rating.get('tempo'),
                ranking_date=_day(rating.get('ranking_date'))),
            style=playing_style(rating or {}, baseline, ratings),
            ap_rank=ranks.get(team), sample_games=len(by_team[team]),
            source_date=_day(rating.get('ranking_date')) if rating else None)
        if team in game_rows:
            comparisons[team] = stat_comparisons(_box_profile([game_rows[team]]), baseline, len(by_team[team]))
    records = {away: [0, 0], home: [0, 0]}
    for row in _rows(connection, '''SELECT gameid, away_team, home_team, away_points, home_points FROM display_games
            WHERE season=%s AND date < %s AND away_points IS NOT NULL AND home_points IS NOT NULL''', (season, day)):
        if row['away_points'] == row['home_points']:
            continue
        winner = resolve(row['away_team'] if row['away_points'] > row['home_points'] else row['home_team'])
        for team in {resolve(row['away_team']), resolve(row['home_team'])} & set(records):
            records[team][0 if team == winner else 1] += 1
    metadata = dict(away_record=records[away], home_record=records[home],
                    away_conference=conferences.get(away), home_conference=conferences.get(home),
                    away_ap_rank=ranks.get(away), home_ap_rank=ranks.get(home), ap_poll_date=poll_date)
    box = dict(available=len(comparisons) == 2, teams=comparisons if len(comparisons) == 2 else {})
    return contexts, box, metadata


def player_lines(connection, game, resolve, limit=5):
    rows = _rows(connection, '''SELECT player, team, mp, pts, fgm, fga, fg3m, fg3a, ftm, fta, trb, ast, tov
        FROM players_box WHERE gameid=%s AND player <> 'School Totals' ''', (game['gameid'],))
    teams = {game['away_team']: [], game['home_team']: []}
    for row in rows:
        team = resolve(row['team'])
        if team in teams and row.get('pts') is not None:
            teams[team].append(row)

    def count(value):
        number = _number(value)
        return '—' if number is None else str(int(number))
    result = {}
    for team, players in teams.items():
        players.sort(key=lambda row: (-(_number(row['pts']) or 0), row['player']))
        result[team] = [dict(player=row['player'], line=(
            f"{count(row['pts'])} pts, {count(row['fgm'])}-{count(row['fga'])} FG, {count(row['fg3m'])}-{count(row['fg3a'])} 3PT, "
            f"{count(row['ftm'])}-{count(row['fta'])} FT, {count(row['trb'])} reb, {count(row['ast'])} ast, "
            f"{count(row['tov'])} tov in {count(row['mp'])} min"),
            stats=dict(points=_int(row['pts']), minutes=_int(row['mp']), fg=[_int(row['fgm']), _int(row['fga'])],
                       three=[_int(row['fg3m']), _int(row['fg3a'])], ft=[_int(row['ftm']), _int(row['fta'])],
                       rebounds=_int(row['trb']), assists=_int(row['ast']), turnovers=_int(row['tov']))) for row in players[:limit]]
    return result if all(result.values()) else {}


def load_assessment_context(connection, gameid, question=None, reconstruct=reconstruct_prediction, espn=None):
    """Assemble the complete frozen packet for one completed game."""
    from utility.espn_game_summary import fetch_summary, game_details
    game = resolve_game(connection, gameid)
    aliases = alias_index(game['mappings'])
    resolve = _resolver(connection, game['season'])
    listing = game.pop('listing')
    mappings = game.pop('mappings')
    if listing:
        game.update(neutral_site=listing.get('neutral_site'), venue_name=listing.get('venue_name'),
                    venue_source='ESPN game listing', scheduled_at=_when(listing.get('scheduled_at')) and
                    _when(listing.get('scheduled_at')).isoformat(),
                    espn_event_id=listing.get('source_event_id') if listing.get('source') == 'espn' else None)
    contexts, box, metadata = team_context(connection, game, resolve)
    game.update(metadata)
    prediction = pregame_prediction(connection, game, aliases, reconstruct)
    players = player_lines(connection, game, resolve)
    player_box = dict(source='players_box (canonical box score)', teams=players) if players else None
    details = None
    fetched = {}

    def fetch_once(event_id):
        """Fetch the ESPN summary once; the digest and the analytics store share it."""
        if 'result' not in fetched:
            fetched['result'] = fetch_summary(event_id)
        return fetched['result']
    if os.getenv('GAME_ASSESSMENT_ESPN_ENABLED', '1') != '0':
        fetch = espn or (lambda *args, **kwargs: game_details(*args, fetch=fetch_once, **kwargs))
        try:
            details = fetch(game.get('espn_event_id'), game['away_team'], game['home_team'],
                            game['away_points'], game['home_points'], mappings=mappings, listing=listing)
        except Exception:  # Optional, undocumented feed: never fail the job.
            LOGGER.exception('ESPN summary failed for %s', game['gameid'])
            details = dict(availability='unavailable', reason='the ESPN summary could not be processed', facts=[], players={})
        if not player_box and details.get('players') and len(details['players']) == 2:
            player_box = dict(source=f"ESPN box score (unofficial feed, event {details.get('event_id')})",
                              teams=details['players'])
    else:
        details = dict(availability='unavailable', reason='ESPN details are disabled by configuration', facts=[])
    context = build_game_context(game, prediction, contexts, box, player_box, details, question)
    payload = (fetched.get('result') or (None, None))[0]
    context['analytics'] = analytics_store(connection, game, resolve, contexts, context, payload, mappings, listing)
    add_store_evidence(context)
    return context


def add_store_evidence(context):
    """Freeze the analytics store's metrics as evidence items. Items in the
    standard salience cut are tier ``salient``; the rest are tier ``extra``
    and reach Claude only in a deep dive."""
    store = context.get('analytics')
    if not store:
        return context
    from utility.analytics import store_evidence
    standard = {item['id'] for item in store_evidence(store)}
    present = {item['id'] for item in context['evidence']}
    for item in store_evidence(store, full=True):
        if item['id'] not in present:
            context['evidence'].append(dict(item, tier='salient' if item['id'] in standard else 'extra'))
            present.add(item['id'])
    return context


def analytics_store(connection, game, resolve, contexts, context, payload, mappings=(), listing=None):
    """Build the Stage 1 analytics store for the frozen context; ``None`` on
    failure so the assessment never depends on it."""
    if os.getenv('PIVOT_ANALYTICS_ENABLED', '1') == '0':
        return None
    from utility.analytics import build_store
    from utility.analytics.inputs import load_inputs
    from utility.espn_game_summary import map_sides
    try:
        mapped = map_sides(payload, game['away_team'], game['home_team'], mappings, listing) if payload else None
        inputs = load_inputs(connection, game, resolve, (mapped or {}).get('ids'),
                             styles={team: (contexts.get(team) or {}).get('style') for team in contexts},
                             prediction=context.get('pregame_prediction'))
        return build_store(payload, inputs)
    except Exception:
        connection.rollback()
        LOGGER.exception('Analytics store failed for %s', game['gameid'])
        return None

