"""Free, reproducible discovery of notable numbers from dated site data."""
from statistics import mean

VERSION = 'standout-stats-v2'

# key, neutral sentence, denominator, minimum attempts, internal deduplication family
METRICS = (
    ('efg', '{name} has a {value}% effective field-goal percentage.', 'field_goal_attempts', 30, 'shooting'),
    ('two_pct', '{name} shoots {value}% on two-point attempts.', 'two_attempts', 20, 'shooting'),
    ('three_pct', '{name} shoots {value}% from three ({made:.0f}/{attempts:.0f}).', 'three_attempts', 15, 'shooting'),
    ('three_rate', '{value}% of {name}’s field-goal attempts are threes.', 'field_goal_attempts', 30, 'shot_mix'),
    ('ft_pct', '{name} shoots {value}% at the line ({made:.0f}/{attempts:.0f}).', 'free_throw_attempts', 15, 'fouls'),
    ('fta_rate', '{name} takes {value} free throws per 100 field-goal attempts.', 'field_goal_attempts', 30, 'fouls'),
    ('ball_security', '{name} turns it over on {value}% of estimated offensive possessions.', 'field_goal_attempts', 30, 'possessions'),
    ('rebounding', '{name} collects {value}% of available offensive rebounds.', 'offensive_rebound_chances', 20, 'rebounding'),
    ('allowed_orb', 'Opponents collect {value}% of available offensive rebounds against {name}.', 'defensive_rebound_chances', 20, 'rebounding'),
    ('defense', 'Opponents have a {value}% effective field-goal percentage against {name}.', 'opponent_field_goal_attempts', 30, 'defense'),
    ('allowed_two_pct', 'Opponents shoot {value}% on twos against {name}.', 'opponent_two_attempts', 20, 'defense'),
    ('allowed_three_pct', 'Opponents shoot {value}% from three against {name}.', 'opponent_three_attempts', 15, 'defense'),
    ('allowed_three_rate', '{value}% of opponents’ shots against {name} are threes.', 'opponent_field_goal_attempts', 30, 'shot_mix'),
    ('forced_tov', 'Opponents turn it over on {value}% of estimated possessions against {name}.', 'opponent_field_goal_attempts', 30, 'possessions'),
    ('allowed_fta_rate', 'Opponents take {value} free throws per 100 field-goal attempts against {name}.', 'opponent_field_goal_attempts', 30, 'fouls'),
    ('assist_rate', '{name} records {value} assists per 100 made field goals.', 'field_goals_made', 15, 'creation'),
    ('steal_rate', '{name} records {value} steals per 100 estimated possessions.', 'possessions', 40, 'possessions'),
    ('block_rate', '{name} records {value} blocks per 100 opponent two-point attempts.', 'opponent_two_attempts', 20, 'defense'),
    ('true_shooting', '{name} has a {value}% true-shooting percentage.', 'field_goal_attempts', 30, 'shooting'),
)


def _percentile(value, pool):
    return 100 * (sum(item < value for item in pool) + .5 * sum(item == value for item in pool)) / len(pool) if pool else 50


def _sample(profile):
    count = profile.get('games', 0)
    return f'{count} box-score game' + ('s' if count != 1 else '')


def _ranked(notes, limit=10):
    chosen, counts = [], {}
    for note in sorted(notes, key=lambda item: (-item['salience'], item['id'])):
        family = note.get('family', note['id'])
        if counts.get(family, 0) >= 2:
            continue
        counts[family] = counts.get(family, 0) + 1
        chosen.append(note)
        if len(chosen) >= limit:
            break
    return chosen


def standout_stats(name, profile, comparisons, cutoff):
    notes = []
    for key, template, denominator, minimum, family in METRICS:
        value, attempts = profile.get(key), profile.get(denominator) or 0
        if value is None or attempts < minimum:
            continue
        eligible = [p[key] for p in comparisons.values() if p.get('games', 0) >= 3
                    and p.get(key) is not None and (p.get(denominator) or 0) >= minimum]
        established = profile.get('games', 0) >= 3 and len(eligible) >= 8
        pool = eligible if len(eligible) >= 8 else [p[key] for p in comparisons.values()
            if p.get(key) is not None and (p.get(denominator) or 0) >= minimum]
        percentile = _percentile(value, pool)
        # Both tails are interesting. Shrink short samples, not the displayed facts.
        reliability = profile.get('games', 0) / (profile.get('games', 0) + 3)
        salience = abs(percentile-50)/50 * reliability * min(1, attempts/(2*minimum))
        made = profile.get('threes_made' if key == 'three_pct' else 'free_throws_made') or 0
        text = template.format(name=name, value=f'{value:.1f}', made=made, attempts=attempts)
        if established:
            text += f' {percentile:.0f}th percentile among {len(eligible)} sampled D-I teams.'
        notes.append(dict(id=key, text=text, value=round(value, 2),
            percentile=round(percentile, 1) if established else None, comparison_teams=len(eligible) if established else 0,
            sample_games=profile.get('games', 0), salience=round(salience, 5), family=family,
            source=f'{_sample(profile)} through {cutoff}; raw box-score rates', result_sensitive=False))
    return _ranked(notes)


def playing_style(rating, profile, ratings):
    labels, details = [], []
    tempo = rating.get('tempo')
    tempos = [r['tempo'] for r in ratings.values() if r.get('tempo') is not None]
    if tempo is not None:
        pct = _percentile(tempo, tempos)
        labels.append('Fast pace' if pct >= 75 else 'Deliberate pace' if pct <= 25 else 'Mid-tempo')
        details.append(f'{tempo:.1f} possessions / 40 minutes')
    shot_mix = profile.get('three_rate')
    if shot_mix is not None and (profile.get('field_goal_attempts') or 0) >= 30:
        if shot_mix >= 40:
            labels.append('Three-point heavy')
        elif shot_mix <= 25:
            labels.append('Two-point heavy')
        details.append(f'{shot_mix:.1f}% of shots from three')
    if (profile.get('games') or 0) >= 3:
        if profile.get('assist_rate') is not None and profile['assist_rate'] >= 60:
            labels.append('Assisted scoring')
        if profile.get('rebounding') is not None and profile['rebounding'] >= 35:
            labels.append('Second-chance offense')
        if profile.get('forced_tov') is not None and profile['forced_tov'] >= 22:
            labels.append('Turnover creation')
        if profile.get('fta_rate') is not None and profile['fta_rate'] >= 40:
            labels.append('Gets to the line')
    off, defense = rating.get('off_rating_rank'), rating.get('def_rating_rank')
    if off is not None and defense is not None:
        labels.append('Offense-led ratings' if defense-off >= 35 else 'Defense-led ratings' if off-defense >= 35 else 'Balanced ratings')
    return dict(labels=labels[:4], description=' · '.join(details),
                sample_games=profile.get('games', 0), early_sample=profile.get('games', 0) < 3)


def team_selection(team, quality_wins, road_wins, strengths, small_conference, poll_available):
    rank = team['kenpom_rank']
    parts = [dict(id='rating', label='Predictive strength', points=101-rank,
                  detail=f'101 − KenPom rank {rank}'),
             dict(id='quality', label='Top-75 wins', points=8*quality_wins,
                  detail=f'{quality_wins} wins × 8; opponents use current-at-cutoff KenPom ranks'),
             dict(id='road', label='Confirmed road wins', points=2*min(road_wins, 5),
                  detail=f'{road_wins} wins at confirmed non-neutral away venues; 2 each, capped at 10'),
             dict(id='traits', label='Strong box-score traits', points=3*strengths,
                  detail=f'{strengths} four-factor traits at or above the favorable 75th percentile across 8+ comparison teams × 3'),
             dict(id='discovery', label='Smaller-conference discovery', points=16 if small_conference else 0,
                  detail='16 discovery points outside the five major conferences')]
    return dict(total=round(sum(p['points'] for p in parts), 1), components=parts,
                eligibility=f'KenPom #{rank} is in the 16–100 radar range. ' +
                    ('The team is outside the same-season AP Top 25.' if poll_available else 'No same-season AP poll is available, so poll visibility is unknown.'),
                curation='Nine places are reserved outside the major conferences when available; at most three teams per league. Smaller-conference leads appear first.')


def game_selection(game, radar_names, ranks, tempo_gap, actual=None, baselines=None):
    ar, hr = ranks
    margin = abs(game['away_points']-game['home_points'])
    winner_rank, loser_rank = (ar, hr) if game['away_points'] > game['home_points'] else (hr, ar)
    upset = winner_rank is not None and loser_rank is not None and winner_rank-loser_rank >= 25
    both = ar is not None and hr is not None and max(ar, hr) <= 100
    best = min(ar or 999, hr or 999)
    parts = [dict(id='radar', label='Radar team involved', points=30 if radar_names else 0,
                  detail=', '.join(radar_names) if radar_names else 'Neither team is in the current radar file'),
             dict(id='opposition', label='Two Top-100 teams', points=20 if both else 0,
                  detail=f'Current-at-cutoff KenPom: {game["away_team"]} #{ar or "unavailable"}, {game["home_team"]} #{hr or "unavailable"}'),
             dict(id='upset', label='Ranking-gap result', points=18 if upset else 0,
                  detail=f'Winner #{winner_rank}, opponent #{loser_rank}; 25+ places needed', result_sensitive=True),
             dict(id='finish', label='Close-finish evidence', points=max(0, 12-margin),
                  detail=f'12 − {margin}-point final margin, floored at zero', result_sensitive=True),
             dict(id='tempo', label='Tempo contrast', points=10 if tempo_gap is not None and tempo_gap >= 5 else 0,
                  detail=f'{tempo_gap:.1f} possessions / 40 minutes between adjusted tempos' if tempo_gap is not None else 'Adjusted tempo coverage is incomplete'),
             dict(id='venue', label='Neutral-floor evidence', points=5 if game.get('neutral_site') is True else 0,
                  detail='Confirmed neutral venue' if game.get('neutral_site') is True else 'No confirmed neutral-floor signal'),
             dict(id='strength', label='Strongest opponent', points=max(0, 100-best)/10,
                  detail=f'(100 − strongest KenPom rank {best}) / 10, floored at zero')]
    actual, baselines = actual or {}, baselines or {}
    away, home = actual.get(game['away_team'], {}), actual.get(game['home_team'], {})
    measured = []
    for key, minimum, label in (('efg', 5, 'eFG contrast'), ('turnovers', 4, 'turnover contrast'),
                                ('offensive_rebounds', 5, 'rebound contrast'), ('free_throws_made', 7, 'free-throw contrast')):
        av, hv = away.get(key), home.get(key)
        if av is not None and hv is not None and abs(av-hv) >= minimum:
            measured.append(f'{label}: {abs(av-hv):.1f}')
    for name, profile in actual.items():
        accuracy = profile.get('three_pct')
        if profile.get('three_attempts', 0) and profile['three_attempts'] >= 15 and accuracy is not None and (accuracy >= 42 or accuracy <= 22):
            measured.append(f'{name} three-point extreme: {accuracy:.1f}%')
    baseline_count = sum(profile.get('games', 0) >= 3 and any(profile.get(key) is not None for key in ('efg', 'three_pct', 'ball_security', 'rebounding')) for profile in baselines.values())
    parts.extend([
        dict(id='mechanisms', label='Measured learning opportunities', points=min(15, len(measured)*3),
             detail='; '.join(measured) if measured else 'No measured game-factor contrast available', result_sensitive=True),
        dict(id='baseline', label='Earlier comparison samples', points=baseline_count*2,
             detail=f'{baseline_count} teams have at least three box scores strictly before this game; 2 each'),
    ])
    return dict(total=round(sum(p['points'] for p in parts), 1), components=parts,
                eligibility='A radar team is involved or both teams are in the current KenPom Top 100.',
                curation='Games are ordered by study priority, with no team appearing more than four times. Result-based signals are retrospective, not pregame upset probabilities.')


def team_brief(team, profile, rating, toolkit, results, next_test, cutoff, ranking_date, comparisons=None):
    name = team['team']
    notes = standout_stats(name, profile, comparisons or {}, cutoff)
    quality = [r for r in results if r.get('opponent_rank') and r['opponent_rank'] <= 75]
    wins = [r for r in quality if r['won']]
    summary = (f'{name} is KenPom #{team["kenpom_rank"]}' if team.get('kenpom_rank')
               else f'{name} has no same-season KenPom rating at this date')
    if quality:
        best = min(wins or quality, key=lambda r: r['opponent_rank'])
        summary += f' and {len(wins)}–{len(quality)-len(wins)} against current Top-75 opponents.'
        text = f'{name} {"beat" if best["won"] else "faced"} {best["opponent"]} (current KP #{best["opponent_rank"]}) on {best["date"]}.'
        notes.append(dict(id='opposition', text=text, salience=.7, family='results',
            source=f'Finals through {cutoff}; retrospective KenPom {ranking_date}', result_sensitive=False))
    else:
        summary += f'; it has not yet faced a current Top-75 opponent through {cutoff}.'
    off, defense = rating.get('off_rating_rank'), rating.get('def_rating_rank')
    if off is not None and defense is not None:
        notes.append(dict(id='unit-ranks', text=f'KenPom ranks {name} #{off} on offense and #{defense} on defense.',
            salience=min(.55, abs(off-defense)/200), family='ratings', source=f'KenPom {ranking_date}', result_sensitive=False))
    close = [r for r in results if abs(r['margin']) <= 5]
    if len(results) >= 4 and len(close) >= 3:
        close_wins = sum(r['won'] for r in close)
        notes.append(dict(id='close-results', text=f'{len(close)} of {len(results)} {name} games finished within five points; it went {close_wins}–{len(close)-close_wins} in those games.',
            salience=.6*len(close)/len(results), family='results', source=f'Finals through {cutoff}', result_sensitive=False))
    if len(results) >= 6:
        ordered = sorted(results, key=lambda r: (r['date'], r['gameid']))
        recent, earlier = mean(r['margin'] for r in ordered[-3:]), mean(r['margin'] for r in ordered[:-3])
        notes.append(dict(id='recent-margin', text=f'{name}’s last-three average margin is {recent:+.1f}, compared with {earlier:+.1f} in its earlier games.',
            salience=min(.8, abs(recent-earlier)/25), family='results', source=f'Finals through {cutoff}; unadjusted for opposition', result_sensitive=False))
    return dict(version=VERSION, as_of=cutoff, summary=summary, observations=_ranked(notes),
        coverage=f'{_sample(profile)} through {cutoff}. ' + ('Early sample.' if profile.get('games', 0) < 3 else 'Raw rates are not opponent adjusted.'),
        selection=team['selection'])


def game_brief(game, ratings, actual, baselines, radar_names, selection, cutoff, ranking_date, comparisons=None):
    away, home = game['away_team'], game['home_team']
    a, h = ratings
    source = f'KenPom {ranking_date}; current at cutoff {cutoff}'
    summary = f'{away} (KP #{a.get("kenpom_rank") or "unavailable"}) vs {home} (#{h.get("kenpom_rank") or "unavailable"}).'
    if radar_names:
        summary += f' {", ".join(radar_names)} {"is" if len(radar_names) == 1 else "are"} on the radar.'
    notes = []
    ta, th = a.get('tempo'), h.get('tempo')
    if ta is not None and th is not None:
        notes.append(dict(id='tempo', text=f'{away} plays at {ta:.1f} adjusted tempo; {home} at {th:.1f} — a {abs(ta-th):.1f}-possession difference per 40 minutes.',
            salience=min(.9, abs(ta-th)/12), family='ratings', source=source, result_sensitive=False))
    for name, rating in ((away, a), (home, h)):
        off, defense = rating.get('off_rating_rank'), rating.get('def_rating_rank')
        if off is not None and defense is not None:
            notes.append(dict(id=f'ratings-{name}', text=f'{name} is KenPom #{off} on offense and #{defense} on defense.',
                salience=min(.5, abs(off-defense)/200), family='ratings', source=source, result_sensitive=False))
    ap, hp = actual.get(away, {}), actual.get(home, {})
    for key, template, denominator, minimum, family in METRICS:
        # Opponent rates mirror the other team's offense in this same matchup.
        if key in {'defense', 'allowed_two_pct', 'allowed_three_pct', 'allowed_three_rate', 'forced_tov', 'allowed_fta_rate', 'allowed_orb'}:
            continue
        av, hv = ap.get(key), hp.get(key)
        if av is None or hv is None or (ap.get(denominator) or 0) < minimum or (hp.get(denominator) or 0) < minimum:
            continue
        pool = [p[key] for p in (comparisons or {}).values() if p.get(key) is not None and (p.get(denominator) or 0) >= minimum]
        pa, ph = _percentile(av, pool), _percentile(hv, pool)
        salience = abs(pa-ph)/100 + max(abs(pa-50), abs(ph-50))/100 if len(pool) >= 8 else abs(av-hv)/100
        text = template.format(name=away, value=f'{av:.1f}', made=ap.get('threes_made' if key == 'three_pct' else 'free_throws_made') or 0, attempts=ap.get(denominator) or 0)
        text += ' ' + template.format(name=home, value=f'{hv:.1f}', made=hp.get('threes_made' if key == 'three_pct' else 'free_throws_made') or 0, attempts=hp.get(denominator) or 0)
        baseline_facts = []
        for name, value in ((away, av), (home, hv)):
            baseline = baselines.get(name, {})
            if baseline.get('games', 0) >= 3 and baseline.get(key) is not None:
                baseline_facts.append(f'{name}: {baseline[key]:.1f} across {_sample(baseline)} strictly before {game["date"]}')
        notes.append(dict(id=f'game-{key}', text=text, salience=round(salience, 5), family=family,
            values={away: round(av, 2), home: round(hv, 2)}, baseline=baseline_facts,
            source=f'Game box score {game["date"]}; raw rates', result_sensitive=True))
    if game.get('neutral_site') is True:
        notes.append(dict(id='neutral', text='Played on a confirmed neutral floor.', salience=.3,
            family='venue', source='Stored ESPN venue listing', result_sensitive=False))
    observed = sum(any(p.get(key) is not None for key in ('efg', 'ball_security', 'rebounding')) for p in actual.values())
    return dict(version=VERSION, as_of=cutoff, summary=summary, observations=_ranked(notes, 24), selection=selection,
        coverage=f'KenPom {ranking_date}. ' + (f'Game box-score rates available for {observed} teams.' if observed else 'Game box-score rates are pending.'))
