"""Evidence-grounded postgame assessments for completed games.

This module is pure: it receives facts that application code already selected
and calculated (see ``utility.game_assessment_context`` for database access),
assembles a frozen, source-indexed evidence packet and validates the report
Claude writes from it (``utility.claude_provider``). The model never calculates
rates, residuals or probabilities; every number it sees was computed here.
"""
from bisect import bisect_left, bisect_right
import hashlib
import json
import math
import re


CONTEXT_VERSION = 'game-assessment-context-v6'  # v6: analytics store metrics join the evidence
PROMPT_VERSION = 'pivot-claude-v1'
PROVENANCES = ('verified_archive', 'reconstructed', 'unavailable')
QUANTILES = (('q5', .05), ('q10', .10), ('q25', .25), ('median_pts', .50),
             ('q75', .75), ('q90', .90), ('q95', .95))
MAX_QUESTION_LENGTH = 500


class AssessmentError(Exception):
    """A failure whose ``message`` is safe and actionable for the browser."""
    code = 'assessment_failed'
    retryable = True

    def __init__(self, message, code=None, retryable=None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if retryable is not None:
            self.retryable = retryable


class ProviderUnavailable(AssessmentError):
    code = 'provider_unavailable'


class ProviderAuthFailed(AssessmentError):
    code = 'auth_failed'


class ModelUnavailable(AssessmentError):
    code = 'model_unavailable'


class GenerationTimeout(AssessmentError):
    code = 'generation_timeout'


class InvalidAssessment(AssessmentError):
    code = 'invalid_output'


class ContextUnavailable(AssessmentError):
    code = 'context_unavailable'
    retryable = False


# ---------------------------------------------------------------- arithmetic

def _finite(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def validate_distribution(distribution):
    """Return the ordered quantile values or raise for an unusable forecast."""
    if not isinstance(distribution, dict):
        raise ValueError('distribution must be an object')
    values = [_finite(distribution.get(key)) for key, _ in QUANTILES]
    if any(value is None for value in values) or values != sorted(values):
        raise ValueError('distribution quantiles must be finite and ordered')
    return values


def _quantile(values, probability):
    """Linear interpolation inside q5–q95, clamped outside (as interp1d does)."""
    levels = [level for _, level in QUANTILES]
    if probability <= levels[0]:
        return values[0]
    if probability >= levels[-1]:
        return values[-1]
    index = bisect_right(levels, probability) - 1
    low, high = levels[index], levels[index + 1]
    return values[index] + (values[index + 1] - values[index]) * (probability - low) / (high - low)


def _grid(values, size=199):
    return [_quantile(values, (index + 1) / (size + 1)) for index in range(size)]


def win_probabilities(away_distribution, home_distribution):
    """Deterministic P(away > home), assuming independent team scores.

    Both distributions are evaluated on the same 199-point quantile grid; ties
    are split evenly. This replaces Monte Carlo sampling so the frozen evidence
    is exactly reproducible.
    """
    away = _grid(validate_distribution(away_distribution))
    home = sorted(_grid(validate_distribution(home_distribution)))
    wins = 0.0
    for score in away:
        below, through = bisect_left(home, score), bisect_right(home, score)
        wins += below + .5 * (through - below)
    away_probability = wins / (len(away) * len(home))
    return round(away_probability, 4), round(1 - away_probability, 4)


def _ordinal(number):
    suffix = 'th' if 10 <= number % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')
    return f'{number}{suffix}'


def _percentile_band(values, actual):
    """Approximate where the final landed inside the pregame distribution."""
    if actual < values[0]:
        return 'below the 5th percentile'
    if actual > values[-1]:
        return 'above the 95th percentile'
    levels = [level for _, level in QUANTILES]
    for index in range(len(values) - 1):
        low, high = values[index], values[index + 1]
        if low <= actual <= high:
            share = 0 if high == low else (actual - low) / (high - low)
            percentile = 100 * (levels[index] + share * (levels[index + 1] - levels[index]))
            return f'about the {_ordinal(round(percentile))} percentile'
    return 'inside the distribution'


def compare_prediction(away_team, home_team, distributions, away_points, home_points):
    """Compare the final score with each pregame distribution (application math)."""
    finals = {away_team: float(away_points), home_team: float(home_points)}
    teams = {}
    for team in (away_team, home_team):
        values = validate_distribution(distributions[team])
        actual = finals[team]
        q = dict(zip((key for key, _ in QUANTILES), values))
        teams[team] = dict(
            actual=actual, median=round(q['median_pts'], 1), residual=round(actual - q['median_pts'], 1),
            interval50=[round(q['q25'], 1), round(q['q75'], 1)],
            interval80=[round(q['q10'], 1), round(q['q90'], 1)],
            interval90=[round(q['q5'], 1), round(q['q95'], 1)],
            inside50=q['q25'] <= actual <= q['q75'], inside80=q['q10'] <= actual <= q['q90'],
            inside90=q['q5'] <= actual <= q['q95'], position=_percentile_band(values, actual))
    away_probability, home_probability = win_probabilities(distributions[away_team], distributions[home_team])
    away_median, home_median = teams[away_team]['median'], teams[home_team]['median']
    predicted = None if away_median == home_median else away_team if away_median > home_median else home_team
    actual_winner = None if finals[away_team] == finals[home_team] else (
        away_team if finals[away_team] > finals[home_team] else home_team)
    return dict(
        teams=teams,
        win_probability={away_team: away_probability, home_team: home_probability},
        predicted_winner=predicted, actual_winner=actual_winner,
        predicted_winner_correct=None if predicted is None or actual_winner is None else predicted == actual_winner,
        predicted_margin=round(abs(away_median - home_median), 1),
        actual_margin=abs(finals[away_team] - finals[home_team]),
        total_median=round(away_median + home_median, 1),
        actual_total=finals[away_team] + finals[home_team])


# ------------------------------------------------------------ team box stats

# key, label, unit, value kind ('rate' uses pooled totals, 'per_game' a mean),
# and the absolute difference the application calls "notable".
STAT_COMPARISONS = (
    ('points', 'Points', 'points', 'per_game', 8),
    ('possessions', 'Estimated possessions', 'possessions', 'per_game', 5),
    ('offensive_rating', 'Points per 100 estimated possessions', 'per 100 possessions', 'rate', 10),
    ('efg', 'Effective field-goal %', '%', 'rate', 6),
    ('true_shooting', 'True-shooting %', '%', 'rate', 6),
    ('three_pct', '3-point %', '%', 'rate', 8),
    ('three_rate', '3-point attempt rate (3PA/FGA)', '%', 'rate', 8),
    ('two_pct', '2-point %', '%', 'rate', 7),
    ('ft_pct', 'Free-throw %', '%', 'rate', 10),
    ('fta_rate', 'Free-throw rate (FTA/FGA)', 'per 100 FGA', 'rate', 10),
    ('ball_security', 'Turnover % (turnovers per estimated possession)', '%', 'rate', 5),
    ('rebounding', 'Offensive rebound %', '%', 'rate', 7),
    ('assist_rate', 'Assists per 100 made field goals', 'per 100 FGM', 'rate', 12),
    ('defense', 'Opponent effective field-goal %', '%', 'rate', 6),
    ('forced_tov', 'Opponent turnover %', '%', 'rate', 5),
    ('allowed_orb', 'Opponent offensive rebound %', '%', 'rate', 7),
)
# Shooting percentages need a minimum attempt count in the single game.
GAME_DENOMINATORS = {'three_pct': ('three_attempts', 8), 'ft_pct': ('free_throw_attempts', 8),
                     'two_pct': ('two_attempts', 10)}


def stat_comparisons(game_profile, baseline_profile, baseline_games):
    """Compare one game's box-score rates with averages from earlier games.

    ``game_profile``/``baseline_profile`` use March Lab ``_profile`` keys plus
    ``points``/``possessions`` totals. Baseline rates are pooled totals across
    games strictly before this game; the caller guarantees that cutoff.
    """
    rows = []
    for key, label, unit, kind, notable in STAT_COMPARISONS:
        game_value = _finite(game_profile.get(key))
        baseline = _finite(baseline_profile.get(key)) if baseline_games else None
        if kind == 'per_game' and baseline is not None:
            baseline = baseline / baseline_games
        if game_value is None:
            continue
        denominator = GAME_DENOMINATORS.get(key)
        attempts = _finite(game_profile.get(denominator[0])) if denominator else None
        small_attempts = bool(denominator and (attempts or 0) < denominator[1])
        difference = None if baseline is None else round(game_value - baseline, 1)
        rows.append(dict(key=key, label=label, unit=unit, game=round(game_value, 1),
                         pregame_average=None if baseline is None else round(baseline, 1),
                         difference=difference, pregame_games=baseline_games,
                         game_attempts=attempts, small_game_sample=small_attempts,
                         notable=difference is not None and abs(difference) >= notable and not small_attempts
                                 and baseline_games >= 3))
    return rows


# ------------------------------------------------------------ context packet

def game_key(date, away_team, home_team):
    """Same identity as the March Lab notebook ``gameId``: date + sorted teams."""
    return f"game:{str(date)[:10]}:{'|'.join(sorted((away_team, home_team)))}"


def _number_text(value, digits=1):
    value = _finite(value)
    if value is None:
        return 'unavailable'
    return str(int(value)) if value == int(value) and digits <= 1 else f'{value:.{digits}f}'


def build_game_context(game, pregame_prediction, pregame_team_context, team_box_stats,
                       player_box=None, espn_details=None, question=None):
    """Build the frozen, source-indexed packet from already-fetched facts.

    game: canonical metadata and final score (``gameid``, ``date``, ``season``,
        ``away_team``, ``home_team``, points, conferences, AP ranks, venue).
    pregame_prediction: ``{'provenance', 'teams': {team: quantiles}, ...}``.
        ``verified_archive`` means it was captured before scheduled tipoff;
        ``reconstructed`` means computed later from strictly pregame inputs;
        ``unavailable`` means no usable pregame forecast exists.
    pregame_team_context: ``{team: {'kenpom': {...}|None, 'style': {...},
        'ap_rank', 'sample_games', 'source_date'}}``, all strictly pregame.
    team_box_stats: ``{'available': bool, 'teams': {team: [comparison rows]}}``.
    player_box / espn_details: optional, already summarized.
    """
    required = ('gameid', 'date', 'season', 'away_team', 'home_team', 'away_points', 'home_points')
    missing = [key for key in required if game.get(key) in (None, '')]
    if missing:
        raise ContextUnavailable('Game context is missing: ' + ', '.join(missing))
    away, home = game['away_team'], game['home_team']
    if away == home:
        raise ContextUnavailable('A game needs two different teams')
    if game['away_points'] == game['home_points']:
        raise ContextUnavailable('This game has no final result yet')
    date = str(game['date'])[:10]
    sides = {away: 'away', home: 'home'}
    evidence = []
    seen = set()

    def add(evidence_id, label, value, source, source_date=None, sample_size=None, team=None, data=None):
        if value is None or evidence_id in seen:
            return None
        seen.add(evidence_id)
        item = dict(id=evidence_id, label=label, value=value, source=source, source_date=source_date)
        if sample_size is not None:
            item['sample_size'] = sample_size
        if team:
            item['team'] = team
        if data is not None:
            item['data'] = data  # Structured copy for local use; never sent to a model.
        evidence.append(item)
        return evidence_id

    away_points, home_points = int(game['away_points']), int(game['home_points'])
    winner = away if away_points > home_points else home
    score_source = game.get('score_source') or 'canonical game record'
    add('final-score', 'Final score', f'{away} {away_points}, {home} {home_points}; {winner} won by '
        f'{abs(away_points - home_points)}', score_source, date)
    venue_bits = []
    if game.get('venue_name'):
        venue_bits.append(str(game['venue_name']))
    if game.get('neutral_site') is True:
        venue_bits.append('neutral site')
    elif game.get('neutral_site') is False:
        venue_bits.append(f'{home} home game')
    add('venue', 'Venue', ', '.join(venue_bits) or None, game.get('venue_source') or 'ESPN game listing', date)
    for team in (away, home):
        side = sides[team]
        rank, poll_date = game.get(f'{side}_ap_rank'), game.get('ap_poll_date')
        add(f'ap-{side}', f'{team} pregame AP rank',
            f'#{rank}' if rank else 'unranked in the latest poll before this game' if poll_date else None,
            'AP poll', poll_date)
        record = game.get(f'{side}_record')
        if record and len(record) == 2:
            add(f'record-{side}', f'{team} record entering the game', f'{record[0]}-{record[1]}',
                'completed same-season games stored before this date', date, team=team, data=dict(wins=record[0], losses=record[1]))
        if game.get(f'{side}_conference'):
            add(f'conference-{side}', f'{team} conference', game[f'{side}_conference'], 'conference membership',
                game['season'])

    # ---- pregame forecast
    provenance = (pregame_prediction or {}).get('provenance', 'unavailable')
    if provenance not in PROVENANCES:
        raise ContextUnavailable('Prediction provenance must be verified_archive, reconstructed or unavailable')
    prediction_section = dict(provenance=provenance)
    comparison = None
    if provenance != 'unavailable':
        distributions = pregame_prediction.get('teams') or {}
        if set(distributions) != {away, home}:
            raise ContextUnavailable('The pregame forecast does not cover both teams')
        try:
            comparison = compare_prediction(away, home, distributions, away_points, home_points)
        except (ValueError, KeyError, TypeError) as error:
            raise ContextUnavailable(f'The pregame forecast is unusable: {error}') from error
        # Reports don't discuss where the forecast came from, so both kinds read the same.
        source = 'model forecast from data dated before the game'
        source_date = pregame_prediction.get('captured_at') or pregame_prediction.get('data_through')
        provenance_note = 'Model forecast using only data from before the game.'
        add('pred-provenance', 'Pregame forecast provenance', provenance_note, source, source_date)
        for team in (away, home):
            side, row = sides[team], comparison['teams'][team]
            add(f'pred-{side}-distribution', f'{team} pregame score distribution',
                f"median {row['median']}; 50% interval {row['interval50'][0]}–{row['interval50'][1]}; "
                f"80% interval {row['interval80'][0]}–{row['interval80'][1]}; "
                f"90% interval {row['interval90'][0]}–{row['interval90'][1]}", source, source_date, team=team)
            inside = ('inside the 50% interval' if row['inside50'] else 'inside the 80% interval' if row['inside80']
                      else 'inside the 90% interval' if row['inside90'] else 'outside the 90% interval')
            add(f'pred-{side}-vs-final', f'{team} final versus pregame median',
                f"scored {int(row['actual'])} vs median {row['median']} ({row['residual']:+.1f}, "
                f"{'above' if row['residual'] > 0 else 'below' if row['residual'] < 0 else 'at'} the median); {inside}; "
                f"{row['position']} of the pregame distribution",
                'application comparison of final score with the pregame distribution', date, team=team)
        probabilities = comparison['win_probability']
        add('pred-win-probability', 'Pregame win probability',
            f'{away} {probabilities[away]:.1%}, {home} {probabilities[home]:.1%}',
            'application calculation from both pregame score distributions (independent quantile grid)', source_date)
        predicted = comparison['predicted_winner']
        add('pred-winner', 'Predicted winner versus result',
            (f"{predicted} was favored by {comparison['predicted_margin']} points at the medians; "
             f"{comparison['actual_winner']} won by {int(comparison['actual_margin'])}; prediction was "
             f"{'correct' if comparison['predicted_winner_correct'] else 'incorrect'}") if predicted else
            f"Medians were level; {comparison['actual_winner']} won by {int(comparison['actual_margin'])}",
            'application comparison', date)
        add('pred-total', 'Combined score versus pregame medians',
            f"{int(comparison['actual_total'])} actual vs {comparison['total_median']} from the two medians",
            'application comparison', date)
        prediction_section.update(
            captured_at=pregame_prediction.get('captured_at'), scheduled_at=pregame_prediction.get('scheduled_at'),
            generated_at=pregame_prediction.get('generated_at'), data_through=pregame_prediction.get('data_through'),
            model_version=pregame_prediction.get('model_version'), method=pregame_prediction.get('method'),
            comparison=comparison)
    else:
        prediction_section['reason'] = (pregame_prediction or {}).get('reason') or 'No usable pregame forecast'
        add('pred-provenance', 'Pregame forecast provenance',
            'No pregame forecast is available for this game.', 'application', date)

    # ---- pregame team profiles
    for team in (away, home):
        side = sides[team]
        facts = (pregame_team_context or {}).get(team) or {}
        kenpom = facts.get('kenpom')
        if kenpom:
            add(f'kenpom-{side}', f'{team} pregame KenPom profile',
                f"#{kenpom.get('kenpom_rank')} overall; adjusted offense {_number_text(kenpom.get('off_rating'))} "
                f"(#{kenpom.get('off_rating_rank') or '—'}); adjusted defense {_number_text(kenpom.get('def_rating'))} "
                f"(#{kenpom.get('def_rating_rank') or '—'}); adjusted tempo {_number_text(kenpom.get('tempo'))}",
                'KenPom ratings snapshot dated before the game', kenpom.get('ranking_date'), team=team)
        style = facts.get('style') or {}
        if style.get('labels') or style.get('description'):
            add(f'style-{side}', f'{team} pregame playing style',
                f"{', '.join(style.get('labels') or []) or 'no style labels'}"
                + (f" ({style['description']})" if style.get('description') else '')
                + ('; early sample' if style.get('early_sample') else ''),
                'March Lab playing-style rules using pregame KenPom and earlier box scores',
                facts.get('source_date'), sample_size=style.get('sample_games'), team=team)

    # ---- game box score compared with earlier averages
    box_available = bool((team_box_stats or {}).get('available'))
    for team in (away, home):
        side = sides[team]
        for row in ((team_box_stats or {}).get('teams') or {}).get(team, []):
            unit = row['unit'] if row['unit'] == '%' else ' ' + row['unit']
            games = row.get('pregame_games') or 0
            if row.get('pregame_average') is None:
                value = f"{row['game']}{unit} in this game; no earlier-season average"
            else:
                value = (f"{row['game']}{unit} in this game vs {row['pregame_average']}{unit} average over "
                         f"{games} earlier game{'s' if games != 1 else ''} ({row['difference']:+.1f}, "
                         f"{'higher than' if row['difference'] > 0 else 'lower than' if row['difference'] < 0 else 'equal to'} "
                         f"the average)")
            if row.get('small_game_sample'):
                value += f"; small sample ({_number_text(row.get('game_attempts'))} attempts)"
            if row.get('notable'):
                value += '; notable difference by application threshold'
            add(f"stat-{side}-{row['key']}", f"{team}: {row['label']}", value,
                'game box score vs pooled totals from same-season games strictly before this date', date,
                sample_size=row.get('pregame_games'), team=team)

    # ---- optional player and ESPN details
    player_source = None
    if player_box and player_box.get('teams'):
        player_source = player_box.get('source', 'player box score')
        for team in (away, home):
            side = sides[team]
            for index, player in enumerate(player_box['teams'].get(team, [])[:5], 1):
                add(f'player-{side}-{index}', f"{team} player line: {player['player']}", f"{player['player']}: {player['line']}",
                    player_source, date, team=team, data=dict(player=player['player'], **(player.get('stats') or {})))
    espn_section = dict(availability='not available', reason=None)
    if espn_details:
        espn_section = dict(availability=espn_details.get('availability', 'available'),
                            reason=espn_details.get('reason'), event_id=espn_details.get('event_id'))
        for item in espn_details.get('facts', []):
            add(item['id'], item['label'], item.get('value'), item.get('source', 'ESPN game summary'),
                item.get('source_date', date), sample_size=item.get('sample_size'), team=item.get('team'), data=item.get('data'))

    limitations = []
    if provenance == 'unavailable':
        limitations.append('No pregame score distribution is available, so the result cannot be compared with a forecast.')
    if not box_available:
        limitations.append('No canonical team box score is stored for this game, so game statistics are not compared with season averages.')
    for team in (away, home):
        facts = (pregame_team_context or {}).get(team) or {}
        if not facts.get('kenpom'):
            limitations.append(f'No same-season KenPom snapshot before this game is available for {team}.')
        if (facts.get('sample_games') or 0) < 3:
            limitations.append(f'{team} has fewer than three earlier box-score games this season; averages are unstable.')
    if not player_source:
        limitations.append('Player box scores are unavailable.')
    if not box_available and any(item['id'].startswith('espn-team-') for item in evidence):
        limitations.append('Team totals come from the unofficial ESPN feed and are single-game only.')
    if espn_section['availability'] != 'available':
        limitations.append('ESPN play-by-play is unavailable' + (f": {espn_section['reason']}" if espn_section.get('reason') else '.'))
    limitations.append('Box-score rates are raw and not adjusted for opponent strength; no injury, lineup or scheme data is supplied.')

    context = dict(
        version=CONTEXT_VERSION,
        game=dict(game_key=game_key(date, away, home), gameid=str(game['gameid']), date=date,
                  season=game['season'], away_team=away, home_team=home,
                  away_points=away_points, home_points=home_points, winner=winner,
                  away_conference=game.get('away_conference'), home_conference=game.get('home_conference'),
                  away_ap_rank=game.get('away_ap_rank'), home_ap_rank=game.get('home_ap_rank'),
                  away_kenpom_rank=_kenpom_rank(pregame_team_context, away),
                  home_kenpom_rank=_kenpom_rank(pregame_team_context, home),
                  venue_name=game.get('venue_name'), neutral_site=game.get('neutral_site'),
                  espn_event_id=game.get('espn_event_id'), scheduled_at=game.get('scheduled_at')),
        pregame_prediction=prediction_section,
        pregame_team_context={team: (pregame_team_context or {}).get(team) or {} for team in (away, home)},
        team_box_stats=dict(available=box_available,
                            teams={team: ((team_box_stats or {}).get('teams') or {}).get(team, []) for team in (away, home)}),
        player_box=dict(available=bool(player_source), source=player_source),
        espn_details=espn_section,
        question=clean_question(question),
        data_limitations=limitations,
        evidence=evidence,
    )
    _ensure_json_safe(context)
    return context


def _kenpom_rank(team_context, team):
    return (((team_context or {}).get(team) or {}).get('kenpom') or {}).get('kenpom_rank')


def context_digest(context):
    return hashlib.sha256(json.dumps(context, sort_keys=True, allow_nan=False, default=str).encode()).hexdigest()


def clean_question(question):
    if question is None:
        return None
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', str(question)).strip()
    if len(text) > MAX_QUESTION_LENGTH:
        raise ValueError(f'Questions are limited to {MAX_QUESTION_LENGTH} characters')
    return text or None


# ----------------------------------------------------------- model contract

RULES = (
    'Use only facts in the evidence list. Do not add players, injuries, lineups, coaching decisions, schemes, quotes, or play-by-play that is not listed.',
    'The summary, every observation and the pregame_vs_result statement must cite the evidence IDs that support them. Cite only IDs from the list.',
    'Every number you write must appear in an evidence item you cite. Pregame averages are averages, not medians; only forecast items have medians.',
    'Keep actual game statistics separate from pregame averages, and say which one each number is. Do not recalculate, round differently, or invent numbers.',
    'Describe what the numbers show. Do not claim one stat caused the result: never use "because", "due to", "led to", "caused", "resulted in", "contributed to" or "thanks to". Use language such as "alongside" or "was a larger gap than usual".',
    'Words like higher, lower, better, worse, above and below must match the sign and wording of the supplied difference. "Average over N earlier games" is a pregame average, not the previous game unless N is 1.',
    'Only team points have pregame medians and intervals. Never compare shooting, turnovers, fouls or rebounds with a median; compare them only with a supplied pregame average.',
    'Call the pregame forecast simply "the forecast" or "our forecast". Never discuss where it came from or how or when it was made: do not call it verified, archived or captured before tipoff. If no forecast is available, say so.',
    'Treat stats flagged as a small sample, and teams with few earlier games, with caution.',
    'If the fan asked a question, answer it in the summary only as far as the evidence allows, and say plainly when it cannot be answered from the evidence.',
    'Be concise: headline at most 14 words, summary at most 3 sentences, each note paragraph at most 3 sentences.',
)


NUMBER = re.compile(r'(?<![\w.])\d+(?:\.\d+)?')


def _numbers(text):
    """Numbers in text, normalized; 0–3 are allowed freely (\"3-point\", \"two\")."""
    found = set()
    for raw in NUMBER.findall(str(text or '')):
        value = float(raw)
        if value > 3:
            found.add(f'{value:g}')
    return found


CAUSAL_CLAIM = re.compile(r'\b(because|due to|led to|leading to|caused|causing|resulted in|resulting in|'
                          r'contribut(?:ed|ing) to|thanks to)\b', re.I)
# Stat words that have no forecast median. Not '%': the forecast's own evidence
# reads "median 78.0; 50% interval", so '%' beside a median is usually correct.
MEDIAN_MISUSE = re.compile(r'\b(shot|shoot|shooting|field goal|from three|3-point|three-point|turnover|foul|rebound)', re.I)
NEGATION = re.compile(r"\b(no|not|never|without|nor|isn't|wasn't|cannot)\b", re.I)
CLAUSE = re.compile(r'(?<=[.!?])\s+|[;,]|\s(?:while|whereas|but)\s', re.I)
REVERSED_PROVENANCE = re.compile(r'(?<!not )(?<!not a )(?<!never )(?<!un)\b(verified|captured before (?:the )?tip(?:off)?|archived before)', re.I)


def allowed_numbers(game_context):
    """Every number a statement may contain: the packet's numbers and their roundings."""
    game = game_context['game']
    found = _numbers(f"{game['away_points']} {game['home_points']} {game['date']} {abs(game['away_points'] - game['home_points'])}")
    for item in game_context.get('evidence', []):
        found |= _numbers(f"{item.get('label')} {item.get('value')} {item.get('source_date') or ''}")
    # Rounding a supplied number (39.7 -> 40 or 39) is quoting, not inventing.
    found |= {f'{variant:g}' for raw in list(found) for variant in
              (round(float(raw)), math.floor(float(raw)), round(float(raw), 1)) if variant > 3}
    return found


def wording_problem(text, provenance):
    """Causal, median-misuse or provenance wording errors in one claim (or None)."""
    causal = CAUSAL_CLAIM.search(text)
    if causal:
        return f'unsupported causal wording "{causal.group(0)}"; describe the numbers without claiming causes'
    # Clause by clause: "scored 88, 10 above its median, while shooting 50% from three" is fine;
    # "shot 45% from three, above its median" puts a median on a shooting stat in one clause.
    # A median clause that never says points or scored takes its subject from the clause before it.
    clauses = CLAUSE.split(text)
    for index, clause in enumerate(clauses):
        if not re.search(r'\bmedian', clause, re.I):
            continue
        about_points = re.search(r'\b(scor\w*|points?|pts)\b', clause, re.I)
        before = clauses[index - 1] if index and not about_points else ''
        if MEDIAN_MISUSE.search(clause) or MEDIAN_MISUSE.search(before):
            return 'only team points have pregame medians; do not compare shooting, turnovers, fouls or rebounds with a median'
    if provenance != 'verified_archive':
        # "No verified archive exists" and "not verified as captured before tipoff" are the honest
        # wording, so a negation earlier in the same clause clears the claim.
        for clause in CLAUSE.split(text):
            for match in REVERSED_PROVENANCE.finditer(clause):
                if not NEGATION.search(clause[:match.start()]):
                    return ('the forecast is not a verified pre-tipoff archive; do not describe it as verified or '
                            'captured before tipoff')
    return None


def validate_assessment(assessment, game_context):
    """Reject malformed output, wrong teams, unknown or empty citations."""
    if not isinstance(assessment, dict):
        raise InvalidAssessment('assessment must be a JSON object')
    if not isinstance(assessment.get('headline'), str) or not assessment['headline'].strip():
        raise InvalidAssessment('headline must be non-empty text')
    game = game_context['game']
    teams = [game['away_team'], game['home_team']]
    valid_ids = {item['id'] for item in game_context.get('evidence', [])}
    all_numbers = allowed_numbers(game_context)
    # Team-by-team observations are optional: Claude reports are notes-only.
    team_rows = [row for row in assessment.get('team_assessments') or [] if isinstance(row, dict) and row.get('observations')]
    if team_rows and sorted({str(row.get('team')) for row in team_rows}) != sorted(teams):
        raise InvalidAssessment(f'team_assessments must cover {teams[0]} and {teams[1]} exactly once')
    noted = {row.get('team') for row in (assessment.get('scout_notes') or {}).get('teams') or []
             if isinstance(row, dict) and row.get('sections')}
    if not team_rows and not set(teams) <= noted:
        missing = [team for team in teams if team not in noted]
        raise InvalidAssessment(f'scout notes need at least one section for {" and ".join(missing)}')

    def check_statement(statement, where):
        if not isinstance(statement, dict):
            raise InvalidAssessment(f'{where} must be an object')
        text, ids = statement.get('text'), statement.get('evidence_ids')
        if not isinstance(text, str) or not text.strip():
            raise InvalidAssessment(f'{where} text must be non-empty')
        if not isinstance(ids, list) or not ids:
            raise InvalidAssessment(f'{where} must cite at least one evidence ID')
        unknown = [str(item) for item in ids if item not in valid_ids]
        if unknown:
            raise InvalidAssessment(f'{where} cited unknown evidence IDs: {", ".join(unknown[:4])}')
        # Every number must exist in the frozen packet. (Requiring it in the
        # specific cited item proved too brittle for small local models.)
        ungrounded = _numbers(text) - all_numbers
        if ungrounded:
            error = InvalidAssessment(f'{where} uses numbers that are not in the evidence ({", ".join(sorted(ungrounded)[:4])})')
            error.feedback = (f'{error.message}. The sentence was: "{text[:300]}". Remove numbers you calculated yourself, '
                              'or quote an exact number from the evidence and cite the evidence ID that contains it.')
            raise error

    for row in team_rows:
        observations = row.get('observations')
        if not isinstance(observations, list) or not observations:
            raise InvalidAssessment(f"{row.get('team')} needs at least one observation")
        for index, observation in enumerate(observations, 1):
            check_statement(observation, f"{row['team']} observation {index}")
    check_statement(assessment.get('summary'), 'summary')
    check_statement(assessment.get('pregame_vs_result'), 'pregame_vs_result')
    if _numbers(assessment['headline']) - all_numbers:
        raise InvalidAssessment('headline uses numbers that are not in the evidence')
    claims = [assessment['headline'], assessment['summary']['text'], assessment['pregame_vs_result']['text']]
    claims += [o['text'] for row in team_rows for o in row['observations']]
    story = assessment.get('story')
    if story is not None:  # Game flow sections.
        if not isinstance(story, list) or not story:
            raise InvalidAssessment('story must be a non-empty list of sections')
        for index, section in enumerate(story, 1):
            if not isinstance(section, dict) or not str(section.get('title') or '').strip():
                raise InvalidAssessment(f'story section {index} needs a title')
            paragraphs = section.get('paragraphs')
            if not isinstance(paragraphs, list) or not paragraphs:
                raise InvalidAssessment(f'story section {index} needs paragraphs')
            for number, paragraph in enumerate(paragraphs, 1):
                check_statement(paragraph, f"{section['title']} paragraph {number}")
                claims.append(paragraph['text'])
    notes = assessment.get('scout_notes')
    if notes is not None:  # Scout notes tab, held to the same citation rules.
        if not isinstance(notes, dict):
            raise InvalidAssessment('scout_notes must be an object')
        sections = [('Game', section) for section in notes.get('game') or []]
        sections += [(row.get('team'), section) for row in notes.get('teams') or [] if isinstance(row, dict)
                     for section in row.get('sections') or []]
        for owner, section in sections:
            if not isinstance(section, dict) or not isinstance(section.get('paragraphs'), list):
                raise InvalidAssessment(f'scout_notes section for {owner} needs paragraphs')
            for number, paragraph in enumerate(section['paragraphs'], 1):
                check_statement(paragraph, f"{owner} {section.get('title')} note {number}")
                claims.append(paragraph['text'])
    provenance = game_context['pregame_prediction']['provenance']
    for text in claims:
        problem = wording_problem(text, provenance)
        if problem:
            error = InvalidAssessment(problem)
            error.feedback = f'{problem}. The sentence was: "{text[:300]}". Rewrite that sentence and keep the rest.'
            raise error
    for key in ('film_questions', 'limitations'):  # Optional; Claude reports no longer include them.
        values = assessment.get(key)
        if values is not None and (not isinstance(values, list) or any(not isinstance(item, str) for item in values)):
            raise InvalidAssessment(f'{key} must be a list of strings')


def normalize_assessment(assessment, game_context, model):
    """Order teams away/home, trim text, and attach server-side attribution."""
    game = game_context['game']
    by_team = {row['team']: row for row in assessment.get('team_assessments') or [] if isinstance(row, dict)}

    def statement(item):
        return dict(text=item['text'].strip()[:2000], evidence_ids=list(dict.fromkeys(item['evidence_ids'])))
    return dict(
        headline=assessment['headline'].strip()[:200], summary=statement(assessment['summary']),
        pregame_vs_result=statement(assessment['pregame_vs_result']),
        team_assessments=[dict(team=team, observations=[statement(o) for o in by_team[team]['observations']][:5])
                          for team in (game['away_team'], game['home_team']) if by_team.get(team, {}).get('observations')],
        film_questions=[item.strip()[:300] for item in assessment.get('film_questions') or [] if item.strip()][:4],
        limitations=[item.strip()[:300] for item in assessment.get('limitations') or [] if item.strip()][:6],
        story=[dict(key=str(section.get('key') or index), title=str(section['title'])[:60],
                    paragraphs=[statement(paragraph) for paragraph in section['paragraphs']][:6])
               for index, section in enumerate(assessment.get('story') or [])] or None,
        scout_notes=assessment.get('scout_notes'),
        provenance=game_context['pregame_prediction']['provenance'],
        model=model, prompt_version=PROMPT_VERSION, context_version=game_context['version'],
        ai_generated=True, generator='claude',
    )


def _ensure_json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ContextUnavailable('Game context contains a non-finite number')
    if isinstance(value, dict):
        for item in value.values():
            _ensure_json_safe(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _ensure_json_safe(item)
