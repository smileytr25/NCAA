"""Explainable scouting and replay selection from the site's own dated data."""
from collections import Counter, defaultdict
import math
from urllib.parse import urlencode

from utility.game_broadcasts import name_key
from utility.standings import team_resolver
from utility.team_analytics import ratio
from utility.scouting import VERSION, game_brief, game_selection, team_brief, team_selection, playing_style
from utility.team_analytics import four_factors

POWER_CONFERENCES = {'ACC', 'SEC', 'B10', 'B1G', 'B12', 'BE', 'Big Ten', 'Big 12', 'Big East'}


def _number(value):
    number = float(value) if value is not None else None
    return number if number is not None and math.isfinite(number) else None


def _rank(row):
    value = row.get('kenpom_rank')
    return int(value) if value is not None and int(value) > 0 else None


def _key(game):
    return (str(game['date'])[:10], tuple(sorted((name_key(game['away_team']), name_key(game['home_team'])))))


def _profile(rows):
    totals = {}
    stats = ('fgm', 'fg3m', 'fga', 'fta', 'ftm', 'tov', 'orb', 'drb', 'fg3a', 'ast', 'stl', 'blk', 'poss', 'pts')
    for side in ('team', 'opponent'):
        for stat in stats:
            key = f'{side}_{stat}'
            known = [r.get(key) for r in rows]
            totals[key] = sum(float(v) for v in known) if known and all(v is not None for v in known) else None
    def combine(left, right, sign=1):
        return left + sign*right if left is not None and right is not None else None
    offense, defense = four_factors(totals), four_factors(totals, 'opponent', 'team')
    two_attempts = combine(totals['team_fga'], totals['team_fg3a'], -1)
    opponent_two = combine(totals['opponent_fga'], totals['opponent_fg3a'], -1)
    ts_denom = combine(totals['team_fga'], .475*totals['team_fta'] if totals['team_fta'] is not None else None)
    return dict(games=len(rows), efg=offense['efg'], defense=defense['efg'],
        three_pct=ratio(totals['team_fg3m'], totals['team_fg3a']), three_attempts=totals['team_fg3a'],
        threes_made=totals['team_fg3m'], three_rate=ratio(totals['team_fg3a'], totals['team_fga']),
        two_pct=ratio(combine(totals['team_fgm'], totals['team_fg3m'], -1), two_attempts), two_attempts=two_attempts,
        field_goal_attempts=totals['team_fga'], field_goals_made=totals['team_fgm'],
        ft_pct=ratio(totals['team_ftm'], totals['team_fta']), free_throw_attempts=totals['team_fta'],
        free_throws_made=totals['team_ftm'], fta_rate=ratio(totals['team_fta'], totals['team_fga']),
        true_shooting=ratio(totals['team_pts'], 2*ts_denom if ts_denom is not None else None),
        turnovers=totals['team_tov'], ball_security=offense['tov'], forced_tov=defense['tov'],
        offensive_rebounds=totals['team_orb'], rebounding=offense['orb'], allowed_orb=defense['orb'],
        offensive_rebound_chances=combine(totals['team_orb'], totals['opponent_drb']),
        defensive_rebound_chances=combine(totals['opponent_orb'], totals['team_drb']),
        allowed_two_pct=ratio(combine(totals['opponent_fgm'], totals['opponent_fg3m'], -1), opponent_two),
        allowed_three_pct=ratio(totals['opponent_fg3m'], totals['opponent_fg3a']),
        allowed_three_rate=ratio(totals['opponent_fg3a'], totals['opponent_fga']),
        allowed_fta_rate=ratio(totals['opponent_fta'], totals['opponent_fga']),
        opponent_field_goal_attempts=totals['opponent_fga'], opponent_three_attempts=totals['opponent_fg3a'],
        opponent_two_attempts=opponent_two, possessions=totals['team_poss'],
        assist_rate=ratio(totals['team_ast'], totals['team_fgm']),
        steal_rate=ratio(totals['team_stl'], totals['team_poss']), block_rate=ratio(totals['team_blk'], opponent_two))


def build_march_lab(standings, games, finals, boxes, kenpom, ap, upcoming, mappings, season, cutoff, film_search="", film_team="", film_exclude=()):
    """Rank study opportunities, not tournament berths or calibrated upset odds."""
    cutoff = str(cutoff)[:10]
    resolve = team_resolver(standings, mappings)
    kp = {resolve(r['team']): dict(r, **{key: _number(r.get(key)) for key in ('tempo', 'off_rating', 'def_rating', 'net_rating')}) for r in kenpom
          if r.get('season') == season and str(r['ranking_date'])[:10] <= cutoff}
    poll = {resolve(r['team']): r for r in ap
            if r.get('season') == season and str(r['poll_date'])[:10] <= cutoff}
    members = {r['team']: r for r in standings}
    completed, seen = [], set()
    # Box-score finals supersede ESPN, including when the source uses aliases.
    for source, fallback in ((games, False), (finals, True)):
        for row in source:
            if (row.get('season') != season or str(row['date'])[:10] > cutoff
                    or row.get('away_points') is None or row.get('home_points') is None
                    or row['away_points'] == row['home_points']
                    or (fallback and row.get('is_final') is not True)):
                continue
            game = dict(row, away_team=resolve(row['away_team']), home_team=resolve(row['home_team']),
                        box_score_available=not fallback)
            if _key(game) in seen:
                continue
            seen.add(_key(game))
            completed.append(game)
    by_team, by_game = defaultdict(list), {}
    for row in boxes:
        if row.get('season') != season or str(row['date'])[:10] > cutoff:
            continue
        team = resolve(row['team'])
        if team not in members:
            continue
        key = (row['gameid'], team)
        if key in by_game:
            continue
        by_game[key] = row
        by_team[team].append(row)
    profiles = {team: _profile(rows) for team, rows in by_team.items()}
    pools = {key: [r[key] for r in profiles.values() if r['games'] >= 3 and r[key] is not None]
             for key in ('efg', 'ball_security', 'rebounding', 'defense', 'three_rate')}

    styles = {name: playing_style(rating, profiles.get(name, {}), kp) for name, rating in kp.items()}
    radar, teams = [], []
    for name, record in members.items():
        rating = kp.get(name, {})
        rank = _rank(rating)
        # Top-15 predictive teams are already obvious, even without an AP poll.
        eligible = rank is not None and 16 <= rank <= 100 and (poll.get(name, {}).get('rank') or 999) > 25
        profile = profiles.get(name, _profile([]))
        signals, toolkit = [], []
        for key, label, high in (('efg', 'Efficient shooting', True), ('ball_security', 'Ball security', False),
                                 ('rebounding', 'Second chances', True), ('defense', 'Shot defense', False),
                                 ('three_rate', 'Three-point volume', True)):
            value, pool = profile[key], pools[key]
            percentile = round(100 * (sum((v < value if high else v > value) for v in pool)
                                      + .5 * sum(v == value for v in pool)) / len(pool)) if pool and value is not None and profile['games'] >= 3 else None
            toolkit.append(dict(key=key, label=label, value=value, percentile=percentile, cohort_size=len(pool)))
            if percentile is not None and percentile >= 75:
                signals.append(dict(label=label, detail=f'{value:.1f}% · {percentile}th percentile in the stored D-I sample'))
        quality_wins, road_wins = 0, 0
        results = []
        for game in completed:
            if name not in (game['away_team'], game['home_team']):
                continue
            away = name == game['away_team']
            opponent = game['home_team'] if away else game['away_team']
            won = game['away_points'] > game['home_points'] if away else game['home_points'] > game['away_points']
            opponent_rank = _rank(kp.get(opponent, {}))
            quality_wins += int(won and opponent_rank is not None and opponent_rank <= 75)
            road_wins += int(won and away and game.get('neutral_site') is False)
            results.append(dict(gameid=game['gameid'], date=str(game['date'])[:10], opponent=opponent,
                opponent_rank=opponent_rank, won=won,
                margin=game['away_points']-game['home_points'] if away else game['home_points']-game['away_points']))
        box_strengths = [metric['label'] for metric in toolkit if metric['key'] != 'three_rate'
                         and metric['percentile'] is not None and metric['percentile'] >= 75
                         and metric['cohort_size'] >= 8]
        offense_rank, defense_rank = rating.get('off_rating_rank'), rating.get('def_rating_rank')
        if offense_rank is not None and offense_rank <= min(defense_rank or 999, 75):
            signals.append(dict(label='Offensive ceiling', detail=f'KenPom offense #{offense_rank}; a ratings lead to test on film'))
        elif defense_rank is not None and defense_rank <= 75:
            signals.append(dict(label='Defensive floor', detail=f'KenPom defense #{defense_rank}; a ratings lead to test on film'))
        signals.insert(0, dict(label='Predictive / poll gap', detail=f'KenPom #{rank} · ' +
                              ('outside the AP Top 25' if poll else 'AP poll unavailable at this date')))
        if quality_wins:
            signals.append(dict(label='Quality results', detail=f'{quality_wins} win{"s" if quality_wins != 1 else ""} over current KenPom Top 75 opponents'))
        future = []
        for row in upcoming:
            if row.get('season') != season or str(row['date'])[:10] <= cutoff:
                continue
            away, home = resolve(row['away_team']), resolve(row['home_team'])
            if name in (away, home):
                opponent = home if name == away else away
                future.append(dict(date=str(row['date'])[:10], opponent=opponent,
                                   opponent_rank=_rank(kp.get(opponent, {}))))
        future.sort(key=lambda r: (r['date'], r['opponent']))
        next_test = next((r for r in future if r['opponent_rank'] and r['opponent_rank'] <= 100), future[0] if future else None)
        row = dict(record, logo_url=record.get('logo_url') or rating.get('logo_url'), kenpom_rank=rank,
                   net_rating=_number(rating.get('net_rating')), off_rating=_number(rating.get('off_rating')),
                   def_rating=_number(rating.get('def_rating')), tempo=_number(rating.get('tempo')),
                   ap_rank=poll.get(name, {}).get('rank'),
                   style=styles.get(name) or playing_style({}, profile, kp),
                   sample_games=profile['games'], signals=signals[:3], toolkit=toolkit,
                   next_test=next_test, quality_wins=quality_wins)
        row['selection'] = (team_selection(row, quality_wins, road_wins, len(box_strengths),
            record['conference'] not in POWER_CONFERENCES, bool(poll)) if eligible else
            dict(total=0, components=[], eligibility='Available through team search; outside the curated radar criteria.', curation='Search includes every team in the selected season.'))
        row['radar_score'] = row['selection']['total']
        row['brief'] = team_brief(row, profile, rating, toolkit, results, next_test, cutoff,
                                 str(rating.get('ranking_date') or cutoff)[:10], profiles)
        row['question'] = row['brief']['observations'][0]['text'] if row['brief']['observations'] else row['brief']['summary']
        row['caution'] = row['brief']['coverage']
        teams.append(row)
        if eligible:
            radar.append(row)
    radar.sort(key=lambda r: (-r['radar_score'], r['kenpom_rank'], r['team']))
    # Keep the radar useful beyond the highest-ranked power-conference leftovers.
    selected, conference_counts = [], Counter()
    smaller = [row for row in radar if row['conference'] not in POWER_CONFERENCES]
    for pool, target in ((smaller, 9), (radar, 18)):
        for row in pool:
            if len(selected) >= target:
                break
            if row in selected or conference_counts[row['conference']] >= 3:
                continue
            selected.append(row)
            conference_counts[row['conference']] += 1
    selected.sort(key=lambda r: (r['conference'] in POWER_CONFERENCES, -r['radar_score'], r['team']))
    radar_lookup = {row['team']: row for row in selected}
    radar_names = set(radar_lookup)
    film, reserve_film, searched_film = [], [], []
    search_terms = [name_key(word) for word in film_search.split() if name_key(word)]
    search_team = resolve(film_team) if film_team else None
    for game in completed:
        away, home = game['away_team'], game['home_team']
        a, h = kp.get(away, {}), kp.get(home, {})
        ar, hr = _rank(a), _rank(h)
        if ar is None or hr is None or not (1 <= ar <= 150 and 1 <= hr <= 150):
            continue
        on_radar = [name for name in (away, home) if name in radar_names]
        both_good = ar is not None and hr is not None and max(ar, hr) <= 100
        curated_candidate = away in members and home in members
        searchable_text = name_key(f'{away} vs {home} {str(game["date"])[:10]}')
        search_match = bool(search_terms or search_team) and all(word in searchable_text for word in search_terms) and (not search_team or search_team in (away, home))
        if not curated_candidate and not search_match and not (away in members and home in members):
            continue
        margin = abs(game['away_points'] - game['home_points'])
        tempos = [_number(r.get('tempo')) for r in (a, h)]
        tempo_gap = abs(tempos[0]-tempos[1]) if all(v is not None for v in tempos) else None
        # One side's complete matchup row contains the opposing totals as well.
        box = by_game.get((game['gameid'], away)) or by_game.get((game['gameid'], home))
        actual, baselines = {}, {}
        if box:
            mirrored = {**box, **{key.replace('team_', 'opponent_', 1): value for key, value in box.items() if key.startswith('team_')},
                        **{key.replace('opponent_', 'team_', 1): value for key, value in box.items() if key.startswith('opponent_')}}
            box_team = resolve(box['team'])
            other = home if box_team == away else away
            actual = {box_team: _profile([box]), other: _profile([mirrored])}
        for name in (away, home):
            earlier = [row for row in by_team.get(name, []) if str(row['date'])[:10] < str(game['date'])[:10]]
            baselines[name] = _profile(earlier)
        selection = game_selection(game, on_radar, (ar, hr), tempo_gap, actual, baselines)
        if not curated_candidate:
            selection['eligibility'] = 'Additional completed season game; outside the curated film criteria.'
        brief = game_brief(game, (a, h), actual, baselines, on_radar, selection, cutoff,
                           str(a.get('ranking_date') or h.get('ranking_date') or 'unavailable')[:10], profiles)
        tags = []
        if on_radar:
            tags.append('Radar test')
        if next(p['points'] for p in selection['components'] if p['id'] == 'upset'):
            tags.append('Upset anatomy')
        if margin <= 6:
            tags.append('Late-game decisions')
        if tempo_gap is not None and tempo_gap >= 5:
            tags.append('Style clash')
        if game.get('neutral_site') is True:
            tags.append('Neutral-floor test')
        if next(p['points'] for p in selection['components'] if p['id'] == 'mechanisms'):
            tags.append('Box-score contrast')
        if not tags:
            tags.append('Quality opposition')
        evidence = brief['observations'][0]['text'] if brief['observations'] else brief['summary']
        query = f"{away} vs {home} {str(game['date'])[:10]} college basketball full game replay"
        card = dict(game, date=str(game['date'])[:10], tags=tags, brief=brief, selection=selection,
                         team_profiles={name: dict(kp.get(name, {}), style=styles.get(name)) for name in (away, home)},
                         away_kenpom_rank=ar, home_kenpom_rank=hr, radar_teams=on_radar,
                         away_logo=members.get(away, {}).get('logo_url') or a.get('logo_url'),
                         home_logo=members.get(home, {}).get('logo_url') or h.get('logo_url'),
                         study_score=selection['total'], evidence=evidence,
                         replay_search_url='https://www.youtube.com/results?' + urlencode({'search_query': query}))
        if curated_candidate:
            film.append(card)
        elif away in members and home in members:
            reserve_film.append(card)
        if search_match:
            searched_film.append(card)
    film.sort(key=lambda r: (-r['study_score'], r['date'], r['gameid']))
    reserve_film.sort(key=lambda r: (-r['study_score'], r['date'], r['gameid']))
    queue, appearances = [], Counter()
    excluded = set(film_exclude)
    for row in film:
        notebook_id = f"game:{row['date']}:{'|'.join(sorted((row['away_team'], row['home_team'])))}"
        if notebook_id in excluded:
            continue
        if any(appearances[name] >= 4 for name in (row['away_team'], row['home_team'])):
            continue
        queue.append(row)
        appearances.update((row['away_team'], row['home_team']))
        if len(queue) == 36:
            break
    trapezoid_points = []
    for name, rating in kp.items():
        if name not in members:
            continue
        tempo = _number(rating.get('tempo'))
        offense, defense = _number(rating.get('off_rating')), _number(rating.get('def_rating'))
        # KenPom's adjusted margin, never NCAA NET rank or raw scoring margin.
        net = offense - defense if offense is not None and defense is not None else _number(rating.get('net_rating'))
        if tempo is None or net is None or not math.isfinite(tempo) or not math.isfinite(net) or tempo <= 0:
            continue
        trapezoid_points.append(dict(team=name, conference=members[name]['conference'],
            logo_url=members[name].get('logo_url') or rating.get('logo_url'),
            kenpom_rank=_rank(rating), ap_rank=poll.get(name, {}).get('rank'),
            tempo=tempo, net_rating=round(net, 3), off_rating=offense, def_rating=defense,
            wins=members[name]['wins'], losses=members[name]['losses'], on_radar=name in radar_names,
            sample_games=profiles.get(name, {}).get('games', 0),
            off_rating_rank=rating.get('off_rating_rank'), def_rating_rank=rating.get('def_rating_rank'), style=styles.get(name)))
    trapezoid_points.sort(key=lambda r: (r['kenpom_rank'] or 999, r['team']))
    return dict(season=season, as_of=cutoff, radar=selected, teams=sorted(teams, key=lambda r: r["team"]), games=queue,
                queue_version=3,
                radar_candidate_names=[row['team'] for row in radar],
                # Shared profiles avoid repeating large KenPom/style objects for every reserve.
                film_profiles={name: dict(rating, style=styles.get(name)) for name, rating in kp.items()},
                film_candidates=[{key: value for key, value in row.items() if key != 'team_profiles'} for row in film + reserve_film],
                film_search_results=sorted(searched_film, key=lambda r: (r["date"], str(r["gameid"])), reverse=True), explanation_version=VERSION,
                trapezoid=dict(points=trapezoid_points, version='hammer-2025-reconstruction-v1'),
                game_watch=[dict(date=str(g["date"])[:10], away_team=g["away_team"], home_team=g["home_team"],
                                 watch=g.get("watch"), espn_scheduled_at=g.get("espn_scheduled_at")) for g in completed],
                completed_games=len(completed), eligible_radar_teams=len(radar),
                kenpom_date=max((str(r['ranking_date'])[:10] for r in kp.values()), default=None),
                poll_date=max((str(r['poll_date'])[:10] for r in poll.values()), default=None),
                box_score_teams=sum(r['games'] >= 3 for r in profiles.values()))
