"""Import ESPN's public men's scoreboard TV/streaming listings for stored games.

The endpoint is undocumented. Network failures and invalid responses fail the run
without clearing existing listings. --dry-run performs no schema/data writes.
"""
import argparse
import json
import time
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor, Json
from utility.sqlite_compat import execute_values
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from utility.db import get_db_connection
from utility.market_lines import ensure_schema as ensure_market_schema, now_iso, upsert_lines
from utility.venues import ensure_schema as ensure_venue_schema, upsert_game_sites
from utility.game_broadcasts import alias_index, names_match, name_key, safe_espn_url, pair_matches
from utility.util import arizona_today, get_season, ARIZONA_TIMEZONE

SCOREBOARD_URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard'
# Explicit source aliases verified against stored schedule pairs. These do not
# collapse distinct campuses (Miami OH/FL, bridgewater schools, etc.).
ESPN_TEAM_ALIASES = {
    'Miami': 'Miami (FL)', 'Miami (OH) Middletown': 'Miami Middletown',
    'Virginia Lynchburg': 'Virginia University of Lynchburg', 'UAlbany': 'Albany (NY)',
    'Cheyney (PA)': 'Cheyney', 'Long Island University': 'LIU',
    'South Carolina Upstate': 'USC Upstate', 'Bridgewater': 'Bridgewater (VA)',
    'UL Monroe': 'Louisiana-Monroe', 'SE Louisiana': 'Southeastern Louisiana', 'Crookston (MN)': 'Minnesota-Crookston',
    'UNT Dallas': 'North Texas at Dallas', 'IU Kokomo': 'Indiana University Kokomo',
    'Lane College': 'Lane', 'Southwestern Christian U': 'Southwestern Christian',
    'Jessup': 'William Jessup',
}


def arizona_date(scheduled_at):
    """The Arizona calendar date (UTC-7, no daylight saving) of an ESPN start time, or None when it is unreadable."""
    try:
        moment = datetime.fromisoformat(str(scheduled_at).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        return None
    return (moment.astimezone(timezone.utc) - timedelta(hours=7)).date()


def parse_events(payload, target):
    if not isinstance(payload, dict) or not isinstance(payload.get('events'), list):
        raise ValueError('ESPN scoreboard response has no events array')
    events = []
    for event in payload['events']:
        for competition in event.get('competitions', []):
            teams = {c.get('homeAway'): c.get('team', {}) for c in competition.get('competitors', [])}
            if not event.get('id') or not teams.get('away') or not teams.get('home'):
                continue
            candidates = lambda team: list(dict.fromkeys(v for v in
                [team.get('location'), team.get('shortDisplayName'), team.get('displayName')] if v))
            broadcasts = {}
            for broadcast in competition.get('geoBroadcasts', []):
                # Only US television/streaming; radio and overseas coverage are
                # not substitutes for a US watch option.
                kind = broadcast.get('type', {}).get('shortName', '')
                if broadcast.get('region', 'us').lower() != 'us' or kind.lower() not in {'tv', 'television', 'streaming'}:
                    continue
                name = broadcast.get('media', {}).get('shortName')
                if name:
                    broadcasts[name.casefold()] = {'name': name, 'type': kind,
                        'market': broadcast.get('market', {}).get('type', 'Unknown')}
            if not competition.get('geoBroadcasts'):
                for broadcast in competition.get('broadcasts', []):
                    for name in broadcast.get('names', []):
                        if name:
                            broadcasts.setdefault(name.casefold(), {'name': name, 'type': 'TV / streaming',
                                'market': broadcast.get('market', 'Unknown')})
            source = next((safe_espn_url(link.get('href')) for link in event.get('links', [])
                           if 'summary' in link.get('rel', []) and safe_espn_url(link.get('href'))), None)
            status_container = competition.get('status') or event.get('status') or {}
            status = status_container.get('type', {})
            status_state = status.get('state')
            status_name = status.get('name')
            status_period = status_container.get('period')
            status_display_clock = status_container.get('displayClock')
            competitors = {c.get('homeAway'): c for c in competition.get('competitors', [])}
            scores = {}
            for side in ('away', 'home'):
                raw = str(competitors.get(side, {}).get('score', ''))
                scores[side] = int(raw) if raw.isdigit() else None
            final = (status.get('completed') is True and status.get('state') == 'post'
                     and status.get('name', '').startswith('STATUS_FINAL')
                     and all(value is not None for value in scores.values())
                     and scores['away'] != scores['home'])
            exhibition = (competition.get('exhibition') is True or
                          str((event.get('season') or {}).get('type')) == '1' or
                          (competition.get('type') or {}).get('abbreviation', '').upper() in {'EXH', 'EXHIBITION'})
            excluded_reason = ('exhibition' if exhibition else
                               'cancelled' if status_name == 'STATUS_CANCELED' else
                               'postponed' if status_name == 'STATUS_POSTPONED' else None)
            events.append({'source_event_id': str(event['id']), 'game_date': target,
                           'away_names': candidates(teams['away']), 'home_names': candidates(teams['home']),
                           'scheduled_at': competition.get('date') or event.get('date'),
                           'broadcasts': list(broadcasts.values()), 'source_url': source,
                           'status_state': status_state, 'status_name': status_name,
                           'status_period': status_period, 'status_display_clock': status_display_clock,
                           'neutral_site': competition.get('neutralSite'),
                           # ESPN's own flag: False on a finished game means it never posted the plays.
                           'play_by_play_available': competition.get('playByPlayAvailable'),
                           'venue_name': (competition.get('venue') or {}).get('fullName'),
                           'venue_id': str((competition.get('venue') or {}).get('id') or '') or None,
                           'venue_city': ((competition.get('venue') or {}).get('address') or {}).get('city'),
                           'venue_state': ((competition.get('venue') or {}).get('address') or {}).get('state'),
                           'attendance': competition.get('attendance') or None,
                           'odds': parse_odds(competition.get('odds')),
                           'excluded_reason': excluded_reason,
                           'is_final': final, 'away_points': scores['away'],
                           'home_points': scores['home']})
    return events


def parse_odds(entries):
    """The scoreboard's first sportsbook line (ESPN orientation: ``home_spread`` is the listed home team's), or None.

    ESPN shows odds only until tipoff, so the last stored value for a game is its line shortly before the start.
    """
    from utility.market_lines import moneyline, number
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        provider = ((entry.get('provider') or {}).get('displayName') or (entry.get('provider') or {}).get('name') or '').strip()
        moneylines = entry.get('moneyline') or {}
        home_ml = ((moneylines.get('home') or {}).get('close') or {}).get('odds')
        away_ml = ((moneylines.get('away') or {}).get('close') or {}).get('odds')
        opening_total = str((((entry.get('total') or {}).get('over') or {}).get('open') or {}).get('line') or '').lstrip('ou')
        line = dict(provider=provider[:60] or 'ESPN', home_spread=number(entry.get('spread')),
                    total=number(entry.get('overUnder')),
                    open_home_spread=number((((entry.get('pointSpread') or {}).get('home') or {}).get('open') or {}).get('line')),
                    open_total=number(opening_total),
                    home_moneyline=moneyline(home_ml if home_ml is not None else (entry.get('homeTeamOdds') or {}).get('moneyLine')),
                    away_moneyline=moneyline(away_ml if away_ml is not None else (entry.get('awayTeamOdds') or {}).get('moneyLine')))
        if any(line[key] is not None for key in ('home_spread', 'total', 'home_moneyline')):
            return line
    return None


def espn_side_rows(event, game, aliases, captured_at):
    """The event's line and site as ``market_lines`` / ``game_sites`` rows, teams in ESPN's home/away order."""
    same = any(names_match(name, game['away_team'], aliases) for name in event['away_names'])
    away, home = (game['away_team'], game['home_team']) if same else (game['home_team'], game['away_team'])
    line = None
    if event.get('odds') and event.get('status_state') == 'pre':
        line = dict(event['odds'], source='espn', espn_event_id=event['source_event_id'], season=game['season'],
                    game_date=str(game['date'])[:10], home_team=home, away_team=away, books=1,
                    commence_at=event.get('scheduled_at'), captured_at=captured_at)
    site = None
    if event.get('venue_city'):
        site = dict(espn_event_id=event['source_event_id'], source='espn', venue_id=event.get('venue_id'),
                    venue_name=event.get('venue_name'), city=event['venue_city'], state=event.get('venue_state'),
                    neutral_site=event.get('neutral_site'), attendance=event.get('attendance'))
    return line, site


def match_event(event, games, aliases):
    matches = {}
    for game in games:
        def side(candidates, team):
            return any(names_match(name, team, aliases) for name in candidates)
        if ((side(event['away_names'], game['away_team']) and side(event['home_names'], game['home_team'])) or
                (side(event['away_names'], game['home_team']) and side(event['home_names'], game['away_team']))):
            key = tuple(sorted((name_key(game['away_team']), name_key(game['home_team']))))
            matches.setdefault(key, game)
    return next(iter(matches.values())) if len(matches) == 1 else None


def matched_scores(event, game, aliases):
    """Map ESPN's home/away scores to the stored schedule's orientation."""
    if event['away_points'] is None or event['home_points'] is None:
        return False, None, None
    same = any(names_match(name, game['away_team'], aliases) for name in event['away_names'])
    away, home = event['away_points'], event['home_points']
    return (event['is_final'], away, home) if same else (event['is_final'], home, away)


def session():
    client = requests.Session()
    client.headers['User-Agent'] = 'Courtside broadcast importer/1.0'
    client.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504], respect_retry_after_header=True)))
    return client


def espn_only_fixtures(target, events, games, teams, aliases, source_day):
    """ESPN games for ``target`` that match nothing stored: bracket games set by results (third place, finals).

    Added only when both sides match exactly one Division I team and neither team already has a game that day,
    so a known game is never duplicated and a conflicting slot is still left to the corroboration path.
    """
    def team(candidates):
        found = {name for name in teams if any(names_match(candidate, name, aliases) for candidate in candidates)}
        return found.pop() if len(found) == 1 else None
    busy = {name_key(name) for game in games for name in (game['away_team'], game['home_team'])}
    fixtures = []
    for event in events:
        if event.get('excluded_reason') or source_day(event) != target or match_event(event, games, aliases):
            continue
        away, home = team(event['away_names']), team(event['home_names'])
        if not away or not home or away == home or name_key(away) in busy or name_key(home) in busy:
            continue
        fixtures.append(dict(date=target, away_team=away, home_team=home, espn_event_id=event['source_event_id']))
        busy.update((name_key(away), name_key(home)))
    return fixtures


def reconcile_day(connection, target, events, games, aliases, teams=()):
    """Use explicit status flags or independent schedule corroboration to hide bad slots, and add ESPN-only games."""
    from utility.schedule_guards import record_exclusion, upsert_fixture, corroborated_replacements
    def source_day(event):
        try:
            scheduled = datetime.fromisoformat(event['scheduled_at'].replace('Z', '+00:00'))
            return scheduled.astimezone(ARIZONA_TIMEZONE).date() if scheduled.tzinfo else None
        except (ValueError, TypeError, AttributeError):
            return None
    eligible, excluded = [], []
    for event in events:
        game = match_event(event, games, aliases)
        reason = event.get('excluded_reason')
        if game and reason and source_day(event) == target:
            completed = any(g.get('canonical_score') and pair_matches(g['away_team'], g['home_team'], game['away_team'], game['home_team'], aliases) for g in games)
            if reason == 'exhibition' or not completed:
                with connection.cursor() as cursor:
                    record_exclusion(cursor, dict(game, date=target), reason, event.get('source_url') or SCOREBOARD_URL,
                                     f'ESPN explicitly reports {reason}.')
                excluded.append(game)
        elif not reason:
            eligible.append(event)
    games = [g for g in games if not any(pair_matches(g['away_team'], g['home_team'], old['away_team'], old['home_team'], aliases) for old in excluded)]
    connection.commit()
    discovered = []
    fixtures = espn_only_fixtures(target, [e for e in eligible], games, teams, aliases, source_day)
    if fixtures:
        with connection.cursor() as cursor:
            for fixture in fixtures:
                print(f"{target}: adding ESPN-only game {fixture['away_team']} at {fixture['home_team']} "
                      f"(event {fixture['espn_event_id']})", flush=True)
                discovered.append(upsert_fixture(cursor, {k: v for k, v in fixture.items() if k != 'espn_event_id'}))
        connection.commit()
        games = games + discovered
    conflicts = []
    for event in eligible:
        if source_day(event) == target and not match_event(event, games, aliases) and any(
                any(names_match(name, team, aliases) for name in event['away_names'] + event['home_names'])
                for game in games for team in (game['away_team'], game['home_team'])):
            conflicts.append(event)
    if not conflicts:
        return games, discovered
    # At most one rate-limited Sports Reference request for a conflicted day.
    # A failed/empty/partial page never removes existing games.
    try:
        from scraper.schedule_scraper import get_day_schedule
        fresh_rows = get_day_schedule(target)
    except (requests.RequestException, ValueError) as error:
        print(f'Schedule reconciliation deferred for {target}: {type(error).__name__}', flush=True)
        return games, []
    fresh = [dict(season=row[0], gameid=row[1], date=row[2], away_team=row[3], home_team=row[4])
             for row in fresh_rows if row[5] == 'away']
    confirmed = [game for event in conflicts if (game := match_event(event, fresh, aliases)) is not None]
    unique = {}
    for game in games:
        key = tuple(sorted((name_key(game['away_team']), name_key(game['home_team']))))
        unique.setdefault(key, game)
    changes = corroborated_replacements(list(unique.values()), fresh, confirmed, aliases,
                                        completed=[g for g in games if g.get('canonical_score')])
    added = []
    source = f'https://www.sports-reference.com/cbb/boxscores/index.cgi?month={target.month}&day={target.day}&year={target.year}'
    with connection.cursor() as cursor:
        for old, new in changes:
            proof = next(event for event in conflicts if match_event(event, [new], aliases))
            record_exclusion(cursor, dict(old, date=target), 'superseded', source,
                             'Updated Sports Reference schedule and ESPN confirm a different opponent for this unique slot.',
                             {'replacement_gameid': new['gameid'], 'corroborated_by': 'ESPN',
                              'espn_event_id': proof['source_event_id'], 'espn_source_url': proof.get('source_url')})
            added.append(upsert_fixture(cursor, new))
            games = [g for g in games if not pair_matches(g['away_team'], g['home_team'], old['away_team'], old['home_team'], aliases)]
    connection.commit()
    return games + added, discovered + added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-date', type=date.fromisoformat)
    parser.add_argument('--end-date', type=date.fromisoformat)
    parser.add_argument('--season', help='Limit stored game dates to YYYY-YY')
    parser.add_argument('--all-stored', action='store_true', help='Backfill every stored date (optionally within --season)')
    parser.add_argument('--recent-scores', action='store_true', help='Only yesterday and today; no future-date scan')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    start = args.start_date or (None if args.all_stored else arizona_today()-timedelta(days=1))
    end = args.end_date or (None if args.all_stored else arizona_today()+timedelta(days=0 if args.recent_scores else 14))
    if start and end and end < start:
        parser.error('--end-date must be on or after --start-date')
    load_dotenv()
    with get_db_connection() as connection:
        if not args.dry_run:
            from utility.schedule_guards import apply_schedule_corrections
            apply_schedule_corrections(connection)
            with connection.cursor() as cursor:
                cursor.execute('ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS play_by_play_available BOOLEAN')
            connection.commit()
        game_table = 'display_games' if not args.dry_run else 'games'
        schedule_table = 'display_schedule' if not args.dry_run else 'schedule'
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(f'''SELECT DISTINCT season,date,away_team,home_team,TRUE AS canonical_score FROM {game_table}
                UNION SELECT DISTINCT season,date,team,opponent,FALSE AS canonical_score FROM {schedule_table} WHERE location='away' ''')
            games = [dict(row) for row in cursor.fetchall() if (not start or row['date'] >= start)
                     and (not end or row['date'] <= end) and (not args.season or row['season'] == args.season)]
            cursor.execute("SELECT season,team FROM conferences WHERE conference <> 'Not D1'")
            division_one = {}
            for row in cursor.fetchall():
                division_one.setdefault(row['season'], set()).add(row['team'])
            cursor.execute("SELECT source_name,canonical_name FROM name_mappings WHERE mapping_type='team'")
            aliases = alias_index(list(cursor.fetchall()) + [dict(source_name=a, canonical_name=b)
                for a, b in ESPN_TEAM_ALIASES.items()])
        # Release the read transaction before fetching remote pages.
        connection.commit()
        candidate_keys = None
        if args.recent_scores and not args.dry_run:
            cutoff = datetime.now(timezone.utc)
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("""SELECT *
                    FROM game_broadcasts
                    WHERE game_date BETWEEN %s AND %s
                    """, (start, end))
                listings = cursor.fetchall()
            candidate_keys = {
                (g['date'], tuple(sorted((name_key(g['away_team']), name_key(g['home_team'])))))
                for g in games
                if not any(final.get('canonical_score') and final['date'] == g['date'] and
                           pair_matches(g['away_team'],g['home_team'],final['away_team'],final['home_team'],aliases) for final in games)
                and not any(row['game_date'] == g['date'] and pair_matches(g['away_team'],g['home_team'],row['away_team'],row['home_team'],aliases)
                            and (row.get('is_final') or (row.get('scheduled_at') and row['scheduled_at'] > cutoff)) for row in listings)
            }
            if not candidate_keys:
                print('No unresolved stored games have reached scheduled start; checking ESPN for new games only.',
                      flush=True)
        totals = {'dates': 0, 'source_events': 0, 'matched': 0, 'with_listings': 0, 'unmatched': 0}
        captured_at = now_iso()
        if not args.dry_run:
            ensure_market_schema(connection)
            ensure_venue_schema(connection)
        client = session()
        # Yesterday and today are always read: ESPN can list a game nothing stored knows about yet
        # (a tournament's third-place game or final, set by the earlier rounds' results).
        recent = {day for day in (arizona_today() - timedelta(days=1), arizona_today())
                  if (not start or day >= start) and (not end or day <= end)}
        for target in sorted({game['date'] for game in games} | recent):
            if candidate_keys is not None and target not in recent and not any(key[0] == target for key in candidate_keys):
                continue
            # ESPN's date partition is UTC-based. Late-evening Arizona games
            # can appear in the previous calendar feed even though the stored
            # schedule date belongs to the current day.
            events_by_id = {}
            for source_date in (target - timedelta(days=1), target):
                response = client.get(SCOREBOARD_URL, params={'dates': source_date.strftime('%Y%m%d'),
                                      'groups': '50', 'limit': 1000}, timeout=30)
                response.raise_for_status()
                payload = response.json()
                if len(payload.get('events', [])) >= 1000:
                    raise ValueError(f'Possible truncated scoreboard on {source_date}; refusing partial import')
                for event in parse_events(payload, target):
                    events_by_id[event['source_event_id']] = event
            events = list(events_by_id.values())
            day_games = [g for g in games if g['date'] == target]
            if not args.dry_run:
                day_games, added = reconcile_day(connection, target, events, day_games, aliases,
                                                 division_one.get(get_season(target), set()))
                if candidate_keys is not None:
                    candidate_keys.update((target, tuple(sorted((name_key(g['away_team']), name_key(g['home_team']))))) for g in added)
            rows = []
            unmatched = []
            settled = 0  # matched, but already final everywhere (--recent-scores leaves those alone)
            market_rows, site_rows = [], []
            for event in events:
                if event.get('excluded_reason'):
                    continue
                game = match_event(event, day_games, aliases)
                if not game:
                    # The previous UTC day's feed is read for late games; its other games belong to that day's run.
                    if arizona_date(event.get('scheduled_at')) in (None, target):
                        unmatched.append(' / '.join(event['away_names'][:1]+event['home_names'][:1]))
                    continue
                if candidate_keys is not None:
                    key = (target, tuple(sorted((name_key(game['away_team']), name_key(game['home_team'])))))
                    if key not in candidate_keys:
                        settled += 1
                        continue
                line, site = espn_side_rows(event, game, aliases, captured_at)
                market_rows += [line] if line else []
                site_rows += [site] if site else []
                rows.append(('espn', event['source_event_id'], game['season'], target, game['away_team'],
                    game['home_team'], event['scheduled_at'], Json(event['broadcasts']), event['source_url'],
                    *matched_scores(event, game, aliases), event['status_state'], event['status_name'],
                    event['status_period'], event['status_display_clock'],
                    event['neutral_site'], event['venue_name'], event.get('play_by_play_available')))
            if rows and not args.dry_run:
                with connection.cursor() as cursor:
                    execute_values(cursor, '''INSERT INTO game_broadcasts
                        (source,source_event_id,season,game_date,away_team,home_team,scheduled_at,broadcasts,source_url,is_final,away_points,home_points,status_state,status_name,status_period,status_display_clock,neutral_site,venue_name,play_by_play_available)
                        VALUES %s
                        ON CONFLICT (source,source_event_id) DO UPDATE SET
                        season=EXCLUDED.season,game_date=EXCLUDED.game_date,away_team=EXCLUDED.away_team,
                        home_team=EXCLUDED.home_team,scheduled_at=EXCLUDED.scheduled_at,
                        broadcasts=EXCLUDED.broadcasts,source_url=EXCLUDED.source_url,is_final=EXCLUDED.is_final,
                        away_points=EXCLUDED.away_points,home_points=EXCLUDED.home_points,
                        status_state=EXCLUDED.status_state,status_name=EXCLUDED.status_name,
                        status_period=EXCLUDED.status_period,status_display_clock=EXCLUDED.status_display_clock,
                        neutral_site=COALESCE(EXCLUDED.neutral_site,game_broadcasts.neutral_site),
                        venue_name=COALESCE(EXCLUDED.venue_name,game_broadcasts.venue_name),
                        play_by_play_available=COALESCE(EXCLUDED.play_by_play_available,game_broadcasts.play_by_play_available),
                        fetched_at=CURRENT_TIMESTAMP''', rows, page_size=500)
                connection.commit()
                upsert_lines(connection, market_rows)
                upsert_game_sites(connection, site_rows)
            listed = sum(bool(row[7].adapted) for row in rows)
            totals['dates'] += 1
            totals['source_events'] += len(events)
            totals['matched'] += len(rows)
            totals['with_listings'] += listed
            totals['unmatched'] += len(unmatched)
            print(f'{target}: {len(rows)} games updated; {listed} with TV/stream listings' +
                  (f'; {settled} already final' if settled else '') +
                  (f'; {len(unmatched)} unmatched: {", ".join(unmatched[:8])}' if unmatched else ''), flush=True)
            time.sleep(0.2)
        print(json.dumps({'dry_run': args.dry_run, **totals}), flush=True)


if __name__ == '__main__':
    main()
