"""Deterministic, rule-based postgame assessments from the frozen evidence packet.

This is the no-API path: it reads the same context a model would receive
(scores, pregame forecast comparison, pregame KenPom/style, box-score deltas,
player lines, ESPN play-by-play digest) and writes a report with the same shape
and citations as a model assessment. It must pass the same validator.

Determinism: every phrasing choice is a pure function of the game key, the
fan's question and a slot name, hashed with SHA-256. The same game always reads
the same way; different games pick different phrasings, openings and orderings.
No clock, randomness or network is involved.

Rules of the road (shared with the model contract):
* Quote only numbers that appear in the evidence (rounding allowed).
* Describe; never assert causes ("because", "led to", ...).
* Only points are compared with forecast medians.
* A reconstructed forecast is always called a reconstruction.
"""
from dataclasses import dataclass, field
import hashlib
import re

from utility.game_assessment import (STAT_COMPARISONS, InvalidAssessment, _numbers, allowed_numbers, normalize_assessment,
                                     validate_assessment, wording_problem)

ENGINE_VERSION = 'courtside-rules-v1'
# Bump when scout notes change; saved reports rebuild their notes from the frozen packet.
NOTES_VERSION = 'scout-notes-v2'
MAX_OBSERVATIONS = 4


# ------------------------------------------------------------------ voice

class Voice:
    """Deterministic phrase selection seeded by the game and question."""

    def __init__(self, seed):
        self.seed = seed

    def _hash(self, slot):
        return int(hashlib.sha256(f'{self.seed}|{slot}'.encode()).hexdigest()[:12], 16)

    def pick(self, slot, options):
        options = [option for option in options if option]
        return options[self._hash(slot) % len(options)] if options else ''

    def chance(self, slot, probability):
        return (self._hash(slot) % 1000) / 1000 < probability

    def order(self, slot, items):
        return sorted(items, key=lambda item: self._hash(f'{slot}:{item}'))


# ---------------------------------------------------------------- helpers

def num(value, digits=1):
    """Format like the evidence ledger so quoted numbers always match it."""
    value = float(value)
    if value == int(value):
        return str(int(value))
    return f'{value:.{digits}f}'


COMMON_OPENERS = {'The', 'A', 'An', 'Over', 'For', 'Opponents', 'Second', 'Both', 'Neither', 'In', 'On', 'As'}


def lower_first(text):
    """Lowercase an opening common word for mid-sentence use; keep proper names."""
    first = text.split(' ', 1)[0]
    return text[0].lower() + text[1:] if first in COMMON_OPENERS else text


def article(number):
    """'an' before numbers read aloud with a vowel sound: 8, 11, 18, 80-89, 800..."""
    text = str(number).lstrip()
    whole = re.match(r'\d+', text)
    if not whole:
        return 'an' if text[:1].lower() in 'aeiou' else 'a'
    digits = whole.group(0)
    if digits.startswith('8'):
        return 'an'
    if digits in ('11', '18') or (len(digits) in (5, 6) and digits[:2] in ('11', '18')):
        return 'an'
    return 'a'


def plural(count, word, many=None):
    return f'{num(count)} {word if count == 1 else many or word + "s"}'


def possessive(name):
    return f"{name}'" if name.endswith('s') else f"{name}'s"


def sentence(text):
    text = re.sub(r'\s+', ' ', text).strip()
    if not text:
        return ''
    text = text[0].upper() + text[1:]
    return text if text[-1] in '.!?' else text + '.'


def half_name(when, until=None):
    """'H1 15:40' -> 'the first half'; spans across halftime read 'around halftime'."""
    if not when:
        return 'the game'
    start = when.split()[0]
    if until and until.split()[0] != start:
        return 'around halftime' if (start, until.split()[0]) == ('H1', 'H2') else 'late in regulation and into overtime'
    return {'H1': 'the first half', 'H2': 'the second half'}.get(start, 'overtime')


def share_words(part, whole):
    if not whole:
        return None
    share = part / whole
    if share > .5:
        return 'more than half'
    if share >= .45:
        return 'nearly half'
    if share >= 1 / 3:
        return 'more than a third'
    if share >= .27:
        return 'over a quarter'
    return None


@dataclass
class Observation:
    salience: float
    family: str
    text: str
    ids: list
    topics: set = field(default_factory=set)
    subject: str = ''  # e.g. the player an observation is about

    def statement(self):
        return dict(text=sentence(self.text), evidence_ids=list(dict.fromkeys(self.ids)))


# Direction semantics for box-score deltas: True if higher is better for the team.
BETTER_HIGHER = {
    'points': True, 'offensive_rating': True, 'efg': True, 'true_shooting': True, 'three_pct': True,
    'two_pct': True, 'ft_pct': True, 'fta_rate': True, 'rebounding': True, 'assist_rate': True,
    'forced_tov': True, 'ball_security': False, 'defense': False, 'allowed_orb': False,
    'three_rate': None, 'possessions': None,
}
STAT_NAMES = {
    'efg': 'effective field-goal rate', 'true_shooting': 'true-shooting rate', 'two_pct': 'two-point shooting',
    'three_pct': 'three-point shooting', 'ft_pct': 'free-throw shooting', 'possessions': 'pace (possessions)',
    'offensive_rating': 'points per 100 possessions', 'three_rate': 'three-point attempt rate',
    'fta_rate': 'free-throw rate', 'ball_security': 'turnover rate', 'rebounding': 'offensive rebound rate',
    'assist_rate': 'assist rate', 'defense': 'opponent effective field-goal rate', 'forced_tov': 'forced turnover rate',
    'allowed_orb': 'opponent offensive rebound rate',
}
FAMILY = {
    'efg': 'shooting', 'true_shooting': 'shooting', 'two_pct': 'shooting', 'points': 'scoring',
    'offensive_rating': 'scoring', 'three_pct': 'perimeter', 'three_rate': 'perimeter', 'ft_pct': 'line',
    'fta_rate': 'line', 'ball_security': 'ball', 'forced_tov': 'pressure', 'rebounding': 'glass',
    'allowed_orb': 'glass', 'defense': 'defense', 'assist_rate': 'passing', 'possessions': 'tempo',
}
TOPICS = {
    'shooting': {'shooting', 'shoot', 'efficiency', 'efficient', 'offense'},
    'scoring': {'score', 'scoring', 'offense', 'points'},
    'perimeter': {'three', 'threes', '3', '3pt', 'perimeter', 'outside', 'deep', 'arc'},
    'line': {'free', 'throw', 'throws', 'line', 'foul', 'fouls'},
    'ball': {'turnover', 'turnovers', 'ball', 'security', 'giveaways'},
    'pressure': {'turnover', 'turnovers', 'pressure', 'steal', 'steals', 'defense'},
    'glass': {'rebound', 'rebounds', 'rebounding', 'boards', 'glass', 'second'},
    'defense': {'defense', 'defend', 'defensive', 'stops'},
    'passing': {'assist', 'assists', 'passing', 'ball movement'},
    'tempo': {'pace', 'tempo', 'possessions', 'speed', 'transition'},
    'run': {'run', 'runs', 'momentum', 'stretch', 'pull', 'away', 'surge', 'comeback'},
    'late': {'late', 'end', 'final', 'clutch', 'close', 'closing', 'minutes'},
    'player': {'player', 'star', 'scorer', 'who'},
    'forecast': {'forecast', 'predict', 'prediction', 'predicted', 'expected', 'upset', 'surprise', 'favorite', 'odds'},
    'style': {'style', 'identity', 'profile'},
    'paint': {'paint', 'inside', 'post', 'rim'},
}
UNKNOWABLE = {'injury', 'injured', 'injuries', 'hurt', 'lineup', 'lineups', 'starter', 'starters', 'coach', 'coaching',
              'timeout', 'scheme', 'zone', 'press', 'why', 'motivation', 'rotation', 'minutes', 'bench'}
TOPIC_LABELS = {
    'shooting': 'shooting efficiency', 'scoring': 'scoring', 'perimeter': 'three-point shooting',
    'line': 'free throws', 'ball': 'turnovers', 'pressure': 'forced turnovers', 'glass': 'rebounding',
    'defense': 'defense', 'passing': 'ball movement', 'tempo': 'pace', 'run': 'scoring runs',
    'late': 'the finish', 'player': 'individual performances', 'forecast': 'the forecast',
    'style': 'playing style', 'paint': 'interior scoring',
}


class Engine:
    def __init__(self, context, question=None):
        self.ctx = context
        self.game = context['game']
        self.away, self.home = self.game['away_team'], self.game['home_team']
        self.side = {self.away: 'away', self.home: 'home'}
        self.opponent = {self.away: self.home, self.home: self.away}
        self.points = {self.away: self.game['away_points'], self.home: self.game['home_points']}
        self.winner = self.away if self.points[self.away] > self.points[self.home] else self.home
        self.loser = self.opponent[self.winner]
        self.margin = abs(self.points[self.away] - self.points[self.home])
        self.evidence = {item['id']: item for item in context['evidence']}
        self.prediction = context['pregame_prediction']
        self.provenance = self.prediction['provenance']
        self.comparison = self.prediction.get('comparison')
        self.question = (question if question is not None else context.get('question')) or ''
        self.voice = Voice(f"{self.game['game_key']}|{' '.join(self.question.lower().split())}")
        self.allowed = allowed_numbers(context)
        self.topics = self._question_topics()

    # ------------------------------------------------------------ lookups
    def has(self, evidence_id):
        return evidence_id in self.evidence

    def data(self, evidence_id):
        return (self.evidence.get(evidence_id) or {}).get('data') or {}

    def stat_rows(self, team):
        return {row['key']: row for row in (self.ctx['team_box_stats']['teams'].get(team) or [])}

    def team_context(self, team):
        return self.ctx['pregame_team_context'].get(team) or {}

    def kenpom(self, team):
        return self.team_context(team).get('kenpom') or {}

    def players(self, team):
        side = self.side[team]
        rows = []
        for index in range(1, 6):
            item = self.evidence.get(f'player-{side}-{index}')
            if item and item.get('data', {}).get('points') is not None:
                rows.append((f'player-{side}-{index}', item['data']))
        return rows

    def runs(self):
        return [(f'pbp-run-{index}', self.evidence[f'pbp-run-{index}']) for index in range(1, 4)
                if f'pbp-run-{index}' in self.evidence and self.evidence[f'pbp-run-{index}'].get('data')]

    def ok(self, text):
        """Screen one claim with the validator's own rules before using it."""
        return not (_numbers(text) - self.allowed) and not wording_problem(text, self.provenance)

    def _question_topics(self):
        words = set(re.findall(r"[a-z0-9]+", self.question.lower()))
        topics = {topic for topic, keys in TOPICS.items() if words & keys}
        for team in (self.away, self.home):
            for _, player in self.players(team):
                surname = player['player'].split()[-1].lower()
                if surname in words:
                    topics.add('player')
        return topics

    # ------------------------------------------------------------ game shape
    def shape(self):
        shape = dict(overtime=self.has('pbp-overtime'), upset=False, big_upset=False, comeback=None,
                     wire_to_wire=False, late=None, band=None)
        margin = self.margin
        shape['band'] = ('nailbiter' if margin <= 3 else 'close' if margin <= 6 else 'solid' if margin <= 12
                         else 'comfortable' if margin <= 19 else 'rout')
        if self.comparison:
            probability = self.comparison['win_probability'][self.winner]
            shape['upset'], shape['big_upset'] = probability < .35, probability < .2
        else:
            ranks = [self.kenpom(team).get('kenpom_rank') for team in (self.winner, self.loser)]
            if all(ranks) and ranks[0] - ranks[1] >= 40:
                shape['upset'] = True
        loser_lead = self.data(f'pbp-largest-lead-{self.side[self.loser]}').get('points')
        if loser_lead is not None and loser_lead >= 8:
            shape['comeback'] = loser_lead
        changes = self.data('pbp-lead-changes').get('lead_changes')
        if loser_lead == 0 and changes == 0:
            shape['wire_to_wire'] = True
        late = self.data('pbp-late-game')
        if late.get('entering'):
            entering = late['entering']
            shape['late'] = dict(entering_margin=entering[self.winner] - entering[self.loser],
                                 window=late['points'], entering=entering)
        return shape

    # ------------------------------------------------------------ headline
    def headline(self, shape):
        w, l, ws, ls, m = self.winner, self.loser, self.points[self.winner], self.points[self.loser], self.margin
        score = f'{ws}-{ls}'
        late = shape['late']
        if shape['overtime']:
            options = [f'{w} outlasts {l} in overtime, {score}', f'{w} survives {l} in overtime',
                       f'Overtime goes to {w} over {l}, {score}']
        elif shape['big_upset']:
            options = [f'{w} stuns {l}, {score}', f'{w} upends favored {l} {score}', f'Long-shot {w} takes down {l}']
        elif shape['upset']:
            options = [f'{w} upsets {l}, {score}', f'{w} flips the forecast against {l}', f'{w} beats favored {l} by {m}']
        elif shape['comeback'] and (m <= 14 or shape['comeback'] >= 12):
            options = [f'{w} rallies past {l}, {score}', f'{w} recovers from an early hole to beat {l}',
                       f'{w} comes back on {l}, {score}']
        elif shape['band'] == 'nailbiter':
            options = [f'{w} edges {l}, {score}', f'{w} holds off {l} by {m}', f'{w} escapes {l}, {score}']
        elif late and late['entering_margin'] <= 3 and m >= 7:
            options = [f'{w} pulls away late from {l}, {score}', f'{w} closes strong to beat {l}',
                       f'{w} finishes strong against {l}, {score}']
        elif shape['band'] == 'close':
            options = [f'{w} gets past {l}, {score}', f'{w} wins a tight one over {l}', f'{w} outlasts {l} by {m}']
        elif shape['band'] == 'rout':
            options = [f'{w} routs {l}, {score}', f'{w} rolls past {l} by {m}', f'{w} runs away from {l}, {score}',
                       f'{w} cruises past {l}, {score}', f'{w} overwhelms {l} by {m}', f'{w} wins going away over {l}, {score}']
        elif shape['wire_to_wire']:
            options = [f'{w} leads wire to wire over {l}', f'{w} never trails against {l}, {score}']
        else:
            options = [f'{w} handles {l}, {score}', f'{w} beats {l} by {m}', f'{w} takes care of {l}, {score}',
                       f'{w} controls {l}, {score}']
        return self.voice.pick('headline', [option for option in options if self.ok(option)]) or f'{w} beats {l}, {score}'

    # ------------------------------------------------------------ summary
    def summary(self, shape, observations):
        w, l, ws, ls = self.winner, self.loser, self.points[self.winner], self.points[self.loser]
        ids = ['final-score']
        venue = ''
        if self.game.get('neutral_site') is True:
            venue = self.voice.pick('venue-n', [' on a neutral floor', ' at a neutral site'])
        elif self.game.get('neutral_site') is False:
            venue = self.voice.pick('venue-h', [' at home', ' on its home floor']) if w == self.home else \
                self.voice.pick('venue-a', [' on the road', ' away from home'])
        if venue and self.has('venue'):
            ids.append('venue')
        verb = {'nailbiter': ['edged', 'held off', 'slipped past'], 'close': ['beat', 'got past', 'outlasted'],
                'solid': ['beat', 'handled', 'defeated'], 'comfortable': ['beat', 'handled', 'pulled away from'],
                'rout': ['routed', 'overwhelmed', 'rolled past']}[shape['band']]
        parts = [f'{w} {self.voice.pick("summary-verb", verb)} {l} {ws}-{ls}{venue}']
        if shape['overtime']:
            parts[0] += ' in overtime'
            ids.append('pbp-overtime')
        if self.comparison:
            probability = self.comparison['win_probability'][w]
            label = 'reconstructed forecast' if self.provenance == 'reconstructed' else 'pregame forecast'
            if shape['upset']:
                parts.append(self.voice.pick('summary-upset', [
                    f'The {label} gave {w} only {article(f"{probability:.1%}")} {probability:.1%} chance to win',
                    f'{w} won despite {article(f"{probability:.1%}")} {probability:.1%} win probability in the {label}']))
            elif .45 <= probability < .5:
                parts.append(self.voice.pick('summary-dog', [
                    f'The {label} had this close to a coin flip, with {w} a slight underdog at {probability:.1%}',
                    f'{w} won as a narrow underdog in the {label} ({probability:.1%})']))
            elif probability < .5:
                parts.append(self.voice.pick('summary-dog2', [
                    f'{w} was the underdog in the {label}, at {probability:.1%} to win',
                    f'The {label} leaned toward {l}, giving {w} {article(f"{probability:.1%}")} {probability:.1%} chance']))
            else:
                parts.append(self.voice.pick('summary-fav', [
                    f'That matched the {label}, which made {w} {article(f"{probability:.1%}")} {probability:.1%} favorite',
                    f'The {label} had {w} at {probability:.1%} to win',
                    f'{w} entered as the {label} favorite at {probability:.1%}']))
            ids.append('pred-win-probability')
        if shape['comeback']:
            parts.append(f'{l} led by as many as {shape["comeback"]} before {w} took over')
            ids.append(f'pbp-largest-lead-{self.side[l]}')
        elif shape['wire_to_wire']:
            parts.append(f'{l} never led')
            ids += [f'pbp-largest-lead-{self.side[l]}', 'pbp-lead-changes']
        elif self.has('pbp-lead-changes') and shape['band'] in ('nailbiter', 'close'):
            changes = self.data('pbp-lead-changes')
            if changes.get('lead_changes'):
                parts.append(f"The lead changed hands {plural(changes['lead_changes'], 'time')}")
                ids.append('pbp-lead-changes')
        focus = self._focus(observations)
        if focus:
            parts.append(focus.text)
            ids += focus.ids
        text = ' '.join(sentence(part) for part in parts if self.ok(part))
        return dict(text=text, evidence_ids=list(dict.fromkeys(i for i in ids if self.has(i))))

    def _focus(self, observations):
        """Summary closer: answer the fan's question, else the strongest observation."""
        pool = [obs for team in observations.values() for obs in team]
        if self.question and not self.topics:
            words = set(re.findall(r'[a-z]+', self.question.lower()))
            if words & UNKNOWABLE:
                text = ('Your question touches on injuries, lineups or coaching decisions, which are not in the stored '
                        'data; check it on film or in game reports')
            else:
                text = ('The stored numbers do not speak directly to your question, so treat it as one to check on film')
            return Observation(0, 'question', text, ['final-score'])
        if self.topics:
            answers, used = [], set()
            for topic in sorted(self.topics):
                matches = [obs for obs in pool if topic in obs.topics and obs.text not in used]
                if matches:
                    best = max(matches, key=lambda obs: (obs.salience, obs.text))
                    used.add(best.text)
                    answers.append((topic, best))
            if answers:
                texts, ids = [], []
                for index, (topic, best) in enumerate(answers[:2]):
                    lead = self.voice.pick(f'q-lead:{index}', [f'On {TOPIC_LABELS[topic]}', f'As for {TOPIC_LABELS[topic]}']
                                           if index else [f'On {TOPIC_LABELS[topic]}', f'On your question about {TOPIC_LABELS[topic]}'])
                    texts.append(sentence(f'{lead}: {lower_first(best.text)}'))
                    ids += best.ids
                missing = [TOPIC_LABELS[t] for t in sorted(self.topics) if t not in {topic for topic, _ in answers}]
                if missing and len(answers) < 2:
                    texts.append(sentence(f'The stored numbers do not speak directly to {missing[0]}'))
                return Observation(answers[0][1].salience, 'question', ' '.join(texts), ids)
            label = TOPIC_LABELS[sorted(self.topics)[0]]
            return Observation(0, 'question', f'The stored numbers do not speak directly to {label}, so that part of '
                                              'your question is one to check on film', ['final-score'])
        if not pool:
            return None
        best = max(pool, key=lambda obs: (obs.salience, obs.text))
        if best.salience < 1:
            return None
        lead = self.voice.pick('focus-lead', ['The clearest single note', 'What stands out most', 'The number to start with',
                                              'The biggest swing in the box score'])
        if ':' in best.text:  # Avoid "Lead: Player paced Team: 30 points".
            lead = self.voice.pick('focus-alt', ['Beyond the scoreline,', 'Of note,', 'Worth flagging for film,'])
            return Observation(best.salience, best.family, f'{lead} {lower_first(best.text)}', best.ids)
        return Observation(best.salience, best.family, f'{lead}: {lower_first(best.text)}', best.ids)

    # ------------------------------------------------------------ forecast vs result
    def pregame_vs_result(self, shape):
        if not self.comparison:
            text = self.voice.pick('pvr-none', [
                'There is no pregame score distribution for this game: no pre-tipoff archive, and no reconstruction from '
                'pregame data was possible, so the result cannot be compared with a forecast',
                'This game has no usable pregame forecast (neither an archive from before tipoff nor a pregame-data '
                'reconstruction), so there is nothing to compare the result against'])
            return dict(text=sentence(text), evidence_ids=['pred-provenance'])
        comp, w, l = self.comparison, self.winner, self.loser
        parts, ids = [], ['pred-provenance']
        if self.provenance == 'verified_archive':
            parts.append(self.voice.pick('pvr-prov', ['This forecast was archived before tipoff',
                                                      'The forecast here was captured before tipoff']))
        else:
            parts.append(self.voice.pick('pvr-prov', [
                'This is a reconstructed forecast, rebuilt after the game from pregame data rather than archived at tipoff',
                'No pre-tipoff archive exists, so this is a reconstructed forecast built from data dated before the game']))
        favored = comp['predicted_winner']
        if favored:
            outcome = 'won' if comp['predicted_winner_correct'] else 'lost'
            gap = comp['actual_margin'] - comp['predicted_margin'] if comp['predicted_winner_correct'] else None
            if comp['predicted_winner_correct'] and abs(gap) <= 3:
                tail = self.voice.pick('pvr-gap', [f'almost exactly the {num(comp["predicted_margin"])}-point gap between the medians',
                                                   f'close to the {num(comp["predicted_margin"])} points the medians implied'])
                parts.append(f'The medians favored {favored}, and it won by {num(comp["actual_margin"])}, {tail}')
            elif comp['predicted_winner_correct']:
                direction = 'wider' if gap > 0 else 'narrower'
                parts.append(f'The medians favored {favored} by {num(comp["predicted_margin"])}; the actual '
                             f'{num(comp["actual_margin"])}-point margin was {direction} than that')
            else:
                parts.append(f'The medians favored {favored} by {num(comp["predicted_margin"])}, but {favored} {outcome} '
                             f'by {num(comp["actual_margin"])}')
            ids.append('pred-winner')
        rows = comp['teams']
        team_bits = []
        for team in self.voice.order('pvr-teams', [self.away, self.home]):
            row = rows[team]
            direction = 'above' if row['residual'] > 0 else 'below' if row['residual'] < 0 else 'right at'
            amount = f"{num(abs(row['residual']))} points {direction}" if row['residual'] else 'right at'
            team_bits.append(f"{team} scored {num(row['actual'])}, {amount} its median of {num(row['median'])}")
            ids.append(f'pred-{self.side[team]}-vs-final')
        parts.append('; '.join(team_bits))
        inside = [team for team in (self.away, self.home) if rows[team]['inside80']]
        if len(inside) == 2:
            parts.append(self.voice.pick('pvr-in', ['Both finals landed inside their 80% intervals',
                                                    'Both scores fell within the forecast 80% intervals']))
        elif not inside:
            parts.append('Neither final landed inside its 80% interval')
        else:
            outside = self.opponent[inside[0]]
            parts.append(f"{possessive(outside)} total fell outside its 80% interval of "
                         f"{num(rows[outside]['interval80'][0])}–{num(rows[outside]['interval80'][1])}")
        total_gap = comp['actual_total'] - comp['total_median']
        if abs(total_gap) >= 6 and self.has('pred-total'):
            direction = 'under' if total_gap < 0 else 'over'
            parts.append(f"The combined {num(comp['actual_total'])} points came in {direction} the {num(comp['total_median'])} "
                         'the two medians implied')
            ids.append('pred-total')
        return dict(text=' '.join(sentence(part) for part in parts if self.ok(part)),
                    evidence_ids=list(dict.fromkeys(i for i in ids if self.has(i))))

    # ------------------------------------------------------------ observations
    def observations(self):
        result = {}
        for team in (self.away, self.home):
            candidates = []
            for generator in (self._box_deltas, self._style_checks, self._rating_checks, self._forecast_team,
                              self._player_notes, self._play_by_play, self._espn_totals, self._profile_note):
                candidates.extend(obs for obs in generator(team) if self.ok(obs.text))
            for obs in candidates:
                if obs.topics & self.topics:
                    obs.salience += 1.5  # The fan asked about this.
            result[team] = self._choose(team, candidates)
        return result

    def _choose(self, team, candidates):
        chosen, families = [], set()
        for obs in sorted(candidates, key=lambda o: (-round(o.salience, 3), self.voice.pick(f'tie:{o.text}', ['a', 'b']), o.text)):
            if obs.family in families:
                continue
            chosen.append(obs)
            families.add(obs.family)
            if len(chosen) == MAX_OBSERVATIONS:
                break
        if not chosen:
            chosen.append(Observation(0, 'result', f'{team} finished with {self.points[team]} points', ['final-score']))
        # Lead with the strongest note; vary the order of the rest.
        head, rest = chosen[0], chosen[1:]
        return [head] + self.voice.order(f'obs-order:{team}', rest) if len(rest) > 1 else chosen

    def _delta_text(self, team, row, compact=False):
        key, g, avg, diff, n = row['key'], row['game'], row['pregame_average'], row['difference'], row['pregame_games']
        unit = row['unit']
        pct = unit == '%'
        val = (lambda v: f'{num(v)}%') if pct else (lambda v: num(v))
        more = diff > 0
        sample = 'its only earlier game' if n == 1 else f'{plural(n, "earlier game")}'
        avg_phrase = f'its {val(avg)} in {sample}' if n == 1 else f'its {val(avg)} average over {sample}'
        better = BETTER_HIGHER.get(key)
        tone = '' if better is None else ((' an improvement on' if more == better else ' a step back from'))
        label = STAT_NAMES.get(key) or row['label'][0].lower() + row['label'][1:]
        updown = 'up' if more else 'down'
        gap = f'{num(abs(diff))} points {"above" if more else "below"}'
        templates = {
            'efg': [f'{team} posted {article(num(g))} {val(g)} effective field-goal rate, {gap} {avg_phrase}',
                    f"{possessive(team)} effective field-goal rate was {val(g)},{tone} {avg_phrase}"],
            'true_shooting': [f"{possessive(team)} true-shooting rate came in at {val(g)}, {updown} from {avg_phrase}",
                              f'{team} posted {article(num(g))} {val(g)} true-shooting rate, {gap} {avg_phrase}'],
            'two_pct': [f'{team} shot {val(g)} on twos, {updown} from {avg_phrase}',
                        f"{possessive(team)} two-point shooting was {val(g)},{tone} {avg_phrase}"],
            'three_pct': [f'{team} shot {val(g)} from three, {updown} from {avg_phrase}',
                          f'{team} made {val(g)} of its threes,{tone} {avg_phrase}'],
            'ft_pct': [f'{team} shot {val(g)} at the line, {updown} from {avg_phrase}',
                       f"{possessive(team)} free-throw shooting was {val(g)},{tone} {avg_phrase}"],
            'points': [f'{team} scored {num(g)}, {num(abs(diff))} {"more" if more else "fewer"} than {avg_phrase}',
                       f'{possessive(team)} {num(g)} points were {num(abs(diff))} {"above" if more else "below"} {avg_phrase}'],
            'offensive_rating': [f'{team} produced {num(g)} points per 100 possessions, {"up" if more else "down"} from {avg_phrase}'],
            'possessions': [f'{team} played about {num(g)} possessions, {"more" if more else "fewer"} than {avg_phrase}',
                            f'The game ran {"faster" if more else "slower"} than {team} usually plays: about {num(g)} possessions against {avg_phrase}'],
            'three_rate': [f'{team} took {val(g)} of its shots from three, {"up" if more else "down"} from {avg_phrase}',
                           f'{possessive(team)} shot diet {"leaned harder on" if more else "moved away from"} the three: {val(g)} of attempts, against {avg_phrase}'],
            'ball_security': [f'{team} turned it over on {val(g)} of possessions,{tone} {avg_phrase}',
                              f'{possessive(team)} turnover rate was {val(g)}, {"higher" if more else "lower"} than {avg_phrase}'],
            'forced_tov': [f'{team} forced turnovers on {val(g)} of opponent possessions, {"above" if more else "below"} {avg_phrase}'],
            'defense': [f'Opponents posted {article(num(g))} {val(g)} effective field-goal rate against {team},{tone} {avg_phrase}',
                        f'{team} allowed {article(num(g))} {val(g)} eFG, {"higher" if more else "lower"} than {avg_phrase}'],
            'allowed_orb': [f'{team} gave up offensive rebounds on {val(g)} of chances,{tone} {avg_phrase}'],
            'rebounding': [f'{team} grabbed {val(g)} of its own misses,{tone} {avg_phrase}',
                           f'{possessive(team)} offensive rebound rate was {val(g)}, {"up" if more else "down"} from {avg_phrase}'],
            'assist_rate': [f'{team} assisted on {num(g)} of every 100 made shots, {"more" if more else "fewer"} than {avg_phrase}'],
            'fta_rate': [f'{team} drew {num(g)} free throws per 100 field-goal attempts, {"up" if more else "down"} from {avg_phrase}'],
        }
        options = templates.get(key) or [
            f'{possessive(team)} {label} was {val(g)},{tone} {avg_phrase}' if tone else
            f'{possessive(team)} {label} was {val(g)}, {"above" if more else "below"} {avg_phrase}',
            f'{team} posted {article(num(g))} {val(g)} {label}, {num(abs(diff))} {"above" if more else "below"} {avg_phrase}']
        return self.voice.pick(f'delta:{team}:{key}', options)

    def _box_deltas(self, team):
        rows = self.stat_rows(team)
        thresholds = {key: notable for key, _, _, _, notable in STAT_COMPARISONS}
        side = self.side[team]
        scored = []
        for key, row in rows.items():
            if row.get('pregame_average') is None or row.get('difference') is None:
                continue
            weight = abs(row['difference']) / thresholds.get(key, 8)
            if row.get('small_game_sample'):
                weight *= .4
            n = row.get('pregame_games') or 0
            weight *= 1 if n >= 5 else .8 if n >= 3 else .6 if n == 2 else .45
            scored.append((weight, key, row))
        observations = []
        by_family = {}
        for weight, key, row in sorted(scored, key=lambda item: -item[0]):
            by_family.setdefault(FAMILY.get(key, key), []).append((weight, key, row))
        for family, items in by_family.items():
            weight, key, row = items[0]
            text = self._delta_text(team, row)
            ids = [f'stat-{side}-{key}']
            if len(items) > 1 and items[1][0] >= .8 and family in ('shooting', 'perimeter', 'glass', 'line'):
                _, key2, row2 = items[1]
                second = self._delta_text(team, row2)
                joiner = self.voice.pick(f'join:{team}:{family}', ['; ', ', and ', '. Meanwhile, '])
                text = text + joiner + (lower_first(second) if joiner != '. Meanwhile, ' else second)
                ids.append(f'stat-{side}-{key2}')
                weight += .3
            topics = {family} | ({'scoring'} if family == 'shooting' else set())
            observations.append(Observation(weight, family, text, ids, topics))
        return observations

    def _style_checks(self, team):
        style = self.team_context(team).get('style') or {}
        labels, rows, side = set(style.get('labels') or []), self.stat_rows(team), self.side[team]
        checks = [
            ('Three-point heavy', 'three_rate', lambda d: d <= -8,
             'For a team whose pregame profile was three-point heavy, {team} took only {g}% of its shots from deep'),
            ('Two-point heavy', 'three_rate', lambda d: d >= 8,
             '{team}, usually a two-point-heavy team, took {g}% of its shots from three'),
            ('Fast pace', 'possessions', lambda d: d <= -5,
             '{team} came in with a fast-pace profile but played about {g} possessions, slower than usual'),
            ('Deliberate pace', 'possessions', lambda d: d >= 5,
             '{team}, a deliberate-pace team before this game, played about {g} possessions, faster than usual'),
            ('Turnover creation', 'forced_tov', lambda d: d <= -5,
             "{team}'s turnover creation, a pregame strength, dipped to {g}% of opponent possessions"),
            ('Gets to the line', 'fta_rate', lambda d: d <= -10,
             '{team}, which usually gets to the line, drew only {g} free throws per 100 field-goal attempts'),
            ('Second-chance offense', 'rebounding', lambda d: d <= -7,
             'Second chances, a pregame strength for {team}, were scarcer: an offensive rebound rate of {g}%'),
            ('Assisted scoring', 'assist_rate', lambda d: d <= -12,
             '{team}, normally an assisted-scoring team, assisted on {g} of every 100 made shots'),
        ]
        found = []
        for label, key, test, template in checks:
            row = rows.get(key)
            if label in labels and row and row.get('difference') is not None and test(row['difference']):
                text = template.format(team=team, g=num(row['game']))
                found.append(Observation(1.6 + abs(row['difference']) / 20, 'style:' + FAMILY[key], text,
                                         [f'style-{side}', f'stat-{side}-{key}'], {'style', FAMILY[key]}))
        return found

    def _rating_checks(self, team):
        kenpom, rows, side = self.kenpom(team), self.stat_rows(team), self.side[team]
        found = []
        defense_rank, offense_rank = kenpom.get('def_rating_rank'), kenpom.get('off_rating_rank')
        row = rows.get('defense')
        if defense_rank and defense_rank <= 75 and row and (row.get('difference') or 0) >= 6:
            found.append(Observation(1.4, 'defense', f'A defense KenPom ranked #{defense_rank} entering the game allowed a '
                                     f"{num(row['game'])}% effective field-goal rate, above its {num(row['pregame_average'])}% norm",
                                     [f'kenpom-{side}', f'stat-{side}-defense'], {'defense'}))
        row = rows.get('offensive_rating')
        if offense_rank and offense_rank <= 75 and row and (row.get('difference') or 0) <= -10:
            found.append(Observation(1.4, 'scoring', f"KenPom's #{offense_rank} offense coming in, {team} managed {num(row['game'])} "
                                     'points per 100 possessions in this one', [f'kenpom-{side}', f'stat-{side}-offensive_rating'],
                                     {'scoring', 'shooting'}))
        return found

    def _forecast_team(self, team):
        if not self.comparison:
            return []
        row, side = self.comparison['teams'][team], self.side[team]
        if row['inside80'] or abs(row['residual']) < 8:
            return []
        low, high = row['interval80']
        direction = 'above' if row['residual'] > 0 else 'below'
        text = self.voice.pick(f'fc:{team}', [
            f"{possessive(team)} {num(row['actual'])} points landed {direction} its 80% forecast interval of {num(low)}–{num(high)}",
            f"{team} scored {num(row['actual'])}, outside the {num(low)}–{num(high)} range the forecast gave it 80% odds of hitting"])
        return [Observation(1.2 + abs(row['residual']) / 15, 'forecast', text, [f'pred-{side}-vs-final', f'pred-{side}-distribution'],
                            {'forecast', 'scoring'})]

    def _player_notes(self, team):
        players = self.players(team)
        if not players:
            return []
        found = []
        evidence_id, top = players[0]
        points, fg, three = top.get('points'), top.get('fg') or [None, None], top.get('three') or [None, None]
        share = share_words(points or 0, self.points[team])
        shooting = f' on {fg[0]}-{fg[1]} shooting' if fg[1] else ''
        if three[1] and three[0] and three[0] >= 3:
            shooting += f', {three[0]}-{three[1]} from three'
        if points and points >= 15:
            lead = self.voice.pick(f'top:{team}', [f"{top['player']} led {team} with {points} points{shooting}",
                                                   f"{top['player']} paced {team}: {points} points{shooting}",
                                                   f"{possessive(team)} top scorer was {top['player']} with {points}{shooting}"])
            if share:
                lead += f', {share} of the team total'
            found.append(Observation(1.1 + (points - 15) / 15 + (.4 if share in ('more than half', 'nearly half', 'more than a third') else 0),
                                     'player', lead, [evidence_id, 'final-score'], {'player', 'scoring'}, top['player']))
        for evidence_id, player in players:
            fg = player.get('fg') or [None, None]
            if fg[1] and fg[1] >= 14 and fg[0] / fg[1] < .35:
                found.append(Observation(1.0, 'player-volume', f"{player['player']} needed {fg[1]} shots for {player['points']} points "
                                         f'({fg[0]}-{fg[1]})', [evidence_id], {'player', 'shooting'}))
                break
        for evidence_id, player in players:
            if (player.get('points') or 0) >= 10 and (player.get('rebounds') or 0) >= 10:
                found.append(Observation(.95, 'player-double', f"{player['player']} posted a double-double for {team}: "
                                         f"{player['points']} points and {player['rebounds']} rebounds", [evidence_id], {'player', 'glass'}))
                break
        for evidence_id, player in players:
            if (player.get('assists') or 0) >= 7:
                found.append(Observation(.8, 'player-creator', f"{player['player']} handed out {player['assists']} assists for {team}",
                                         [evidence_id], {'player', 'passing'}))
                break
        for evidence_id, player in players:
            if (player.get('turnovers') or 0) >= 5:
                found.append(Observation(.75, 'player-turnovers', f"{player['player']} committed {player['turnovers']} turnovers",
                                         [evidence_id], {'player', 'ball'}))
                break
        return found

    def _play_by_play(self, team):
        found, side, opponent = [], self.side[team], self.opponent[team]
        for evidence_id, item in self.runs():
            if item.get('team') != team:
                continue
            run = item['data']
            span = f"{run['start']}–{run['end']}"
            where = half_name(run['start'], run['end'])
            text = self.voice.pick(f'run:{evidence_id}', [
                f"{team} put together {article(run['points'])} {run['points']}-0 run {where if where.startswith('around') else 'in ' + where} ({span})",
                f"{article(run['points']).capitalize()} {run['points']}-0 {team} run {where if where.startswith('around') else 'in ' + where}, from {run['start']} to {run['end']}, was one of the game's biggest swings",
                f"{team} scored {run['points']} straight points {where if where.startswith('around') else 'in ' + where} ({span})"])
            found.append(Observation(.9 + run['points'] / 12, 'run', text, [evidence_id], {'run'}))
            break
        lead = self.data(f'pbp-largest-lead-{side}')
        if lead.get('points') and lead['points'] >= 10 and team == self.winner:
            text = self.voice.pick(f'lead:{team}', [f"{team} built its lead to as many as {lead['points']} ({lead['when']})",
                                                     f"{possessive(team)} biggest lead was {lead['points']}, reached at {lead['when']}",
                                                     f"{team} stretched the margin to {lead['points']} by {lead['when']}"])
            found.append(Observation(.85 + lead['points'] / 30, 'lead', text, [f'pbp-largest-lead-{side}'], {'run'}))
        elif lead.get('points') and lead['points'] >= 6 and team == self.loser:
            where = half_name(lead['when'])
            text = self.voice.pick(f'lead:{team}', [f"{team} led by as many as {lead['points']} in {where} but did not hold it",
                                                     f"{team} was up by {lead['points']} at one point in {where}",
                                                     f"{team} held a lead as large as {lead['points']} in {where} before giving it back"])
            found.append(Observation(1.0 + lead['points'] / 20, 'lead', text, [f'pbp-largest-lead-{side}'], {'run', 'late'}))
        late = self.data('pbp-late-game')
        if late.get('points'):
            mine, theirs = late['points'][team], late['points'][opponent]
            entering = late['entering']
            window = 'the final five minutes' + (' and overtime' if late.get('overtime') else '')
            if mine > theirs:
                text = self.voice.pick(f'late:{team}', [
                    f'{team} outscored {opponent} {mine}-{theirs} over {window}',
                    f'Over {window}, {team} won the scoring {mine}-{theirs}',
                    f'From the five-minute mark on, {team} outscored {opponent} {mine}-{theirs}' if not late.get('overtime') else '',
                    f'{team} finished on {article(mine)} {mine}-{theirs} edge across {window}'])
                closeness = abs(entering[team] - entering[opponent])
                found.append(Observation(.8 + (1 if closeness <= 6 else 0) + (mine - theirs) / 10, 'late', text,
                                         ['pbp-late-game'], {'late'}))
            elif mine < theirs and team == self.winner:
                found.append(Observation(.7, 'late', f'{team} entered {window} up {entering[team]}-{entering[opponent]} and was '
                                         f'outscored {theirs}-{mine} from there', ['pbp-late-game'], {'late'}))
        if not self.ctx['team_box_stats'].get('available'):
            counts = self.data('pbp-turnovers-fouls')
            if counts.get('turnovers'):
                found.append(Observation(.6 + max(0, counts['turnovers'][team] - counts['turnovers'][opponent]) / 6, 'ball',
                                         f"{team} had {plural(counts['turnovers'][team], 'turnover')} and "
                                         f"{plural(counts['fouls'][team], 'foul')} in ESPN's play log",
                                         ['pbp-turnovers-fouls'], {'ball', 'line'}))
        return found

    def _espn_totals(self, team):
        side, other = self.side[team], self.side[self.opponent[team]]
        mine, theirs = self.data(f'espn-team-{side}'), self.data(f'espn-team-{other}')
        if not mine or not theirs or self.ctx['team_box_stats'].get('available'):
            return []
        ids, opponent, found = [f'espn-team-{side}', f'espn-team-{other}'], self.opponent[team], []
        fg, opp_fg = mine.get('FG') or {}, theirs.get('FG') or {}
        if fg.get('pct') is not None and opp_fg.get('pct') is not None:
            found.append(Observation(.8 + abs(fg['pct'] - opp_fg['pct']) / 10, 'shooting',
                                     f"{team} shot {fg['made']}-{fg['attempts']} from the field ({num(fg['pct'])}%), against "
                                     f"{num(opp_fg['pct'])}% for {opponent}", ids, {'shooting', 'scoring'}))
        three = mine.get('3PT') or {}
        if three.get('attempts'):
            found.append(Observation(.6 + abs((three.get('pct') or 0) - 33) / 20, 'perimeter',
                                     f"{team} went {three['made']}-{three['attempts']} from three ({num(three['pct'])}%)",
                                     [f'espn-team-{side}'], {'perimeter'}))
        for key, noun, family, topics in (('totalRebounds', 'rebounds', 'glass', {'glass'}),
                                          ('pointsInPaint', 'points in the paint', 'paint', {'paint', 'scoring'}),
                                          ('turnoverPoints', 'points off turnovers', 'pressure', {'pressure', 'ball'}),
                                          ('fastBreakPoints', 'fast-break points', 'tempo', {'tempo'})):
            a, b = mine.get(key), theirs.get(key)
            if a is None or b is None or a <= b:
                continue
            gap = a - b
            options = [f'{team} had {a} {noun} to {possessive(opponent)} {b}', f'{team} held {article(a)} {a}-{b} edge in {noun}',
                       f'In {noun}, {team} came out ahead {a}-{b}']
            if key == 'totalRebounds':
                options += [f'{team} won the glass {a}-{b}', f'{team} outrebounded {opponent} {a}-{b}']
            elif key == 'pointsInPaint':
                options += [f'{team} outscored {opponent} {a}-{b} in the paint']
            elif key == 'fastBreakPoints':
                options += [f'{team} got out in transition for {a} fast-break points; {opponent} managed {b}']
            elif key == 'turnoverPoints':
                options += [f'{team} turned {possessive(opponent)} mistakes into {a} points, against {b} the other way']
            text = self.voice.pick(f'espn:{team}:{key}', options)
            found.append(Observation(.55 + gap / (8 if key == 'totalRebounds' else 10), family, text, ids, topics))
        return found

    def _profile_note(self, team):
        kenpom, side = self.kenpom(team), self.side[team]
        if not kenpom.get('kenpom_rank'):
            return []
        style = self.team_context(team).get('style') or {}
        labels = [label.lower() for label in style.get('labels') or [] if 'ratings' not in label.lower()]
        units = ''
        if kenpom.get('off_rating_rank') and kenpom.get('def_rating_rank'):
            units = f" (offense #{kenpom['off_rating_rank']}, defense #{kenpom['def_rating_rank']})"
        text = f"{team} entered at KenPom #{kenpom['kenpom_rank']}{units}"
        ids = [f'kenpom-{side}']
        if labels and self.has(f'style-{side}'):
            text += f", with a {' and '.join(labels[:2])} profile"
            ids.append(f'style-{side}')
        return [Observation(.35, 'profile', text, ids, {'style', 'forecast'})]

    def _note_candidates(self, team):
        candidates = []
        for generator in (self._box_deltas, self._style_checks, self._rating_checks, self._forecast_team,
                          self._player_notes, self._play_by_play, self._espn_totals, self._profile_note):
            candidates.extend(obs for obs in generator(team) if self.ok(obs.text))
        return sorted(candidates, key=lambda obs: (-round(obs.salience, 3), obs.text))

    @staticmethod
    def _statements(items, limit=3):
        seen = set()
        result = []
        for item in items:
            statement = item.statement()
            key = statement['text']
            if key in seen:
                continue
            seen.add(key)
            result.append(statement)
            if len(result) == limit:
                break
        return result

    # ------------------------------------------------------------ March takeaways
    # Stats that tend to decide single-elimination games, weighted for the March list.
    MARCH_WEIGHTS = {'three_pct': 1.3, 'ft_pct': 1.2, 'ball_security': 1.3, 'rebounding': 1.1, 'allowed_orb': 1.1,
                     'defense': 1.3, 'forced_tov': 1.0, 'efg': 1.0, 'offensive_rating': .9}

    def _march_resume(self, team):
        """Who the result came against and where: the résumé line."""
        opponent, opp_side = self.opponent[team], self.side[self.opponent[team]]
        opp_rank = self.kenpom(opponent).get('kenpom_rank')
        won = team == self.winner
        where = ''
        if self.game.get('neutral_site') is True:
            where = ' on a neutral floor'
        elif self.game.get('neutral_site') is False:
            where = ' at home' if team == self.home else ' on the road'
        result = f"{'win over' if won else 'loss to'} {opponent}"
        ids = ['final-score'] + (['venue'] if where and self.has('venue') else [])
        if opp_rank:
            ids.append(f'kenpom-{opp_side}')
            tier = ('a high-end' if opp_rank <= 40 else 'a solid' if opp_rank <= 100 else 'a lower-tier')
            note = ''
            if won and opp_rank <= 40:
                note = ', the kind of win that holds up on a tournament résumé'
            elif not won and opp_rank > 100:
                note = ', the kind of loss that can stick on a résumé'
            text = f"Résumé: a {self.margin}-point {result}{where}, {tier} opponent at KenPom #{opp_rank} entering the game{note}"
        else:
            text = f"Résumé: a {self.margin}-point {result}{where}"
        salience = 2.2 if (opp_rank and ((won and opp_rank <= 40) or (not won and opp_rank > 100))) else 1.5
        return [Observation(salience, 'march-resume', text, ids, {'forecast'})]

    def _march_trends(self, team):
        """Biggest tournament-relevant swing in each direction: a strength to bank and an item to watch."""
        side, kenpom = self.side[team], self.kenpom(team)
        thresholds = {key: notable for key, _, _, _, notable in STAT_COMPARISONS}
        best = worst = None
        for key, row in self.stat_rows(team).items():
            better = BETTER_HIGHER.get(key)
            if key not in self.MARCH_WEIGHTS or better is None or row.get('difference') is None:
                continue
            if row.get('small_game_sample') or (row.get('pregame_games') or 0) < 3:
                continue
            score = abs(row['difference']) / thresholds.get(key, 8) * self.MARCH_WEIGHTS[key]
            if score < .8:
                continue
            good = (row['difference'] > 0) == better
            if good and (not best or score > best[0]):
                best = (score, key, row)
            if not good and (not worst or score > worst[0]):
                worst = (score, key, row)
        found = []
        unit_rank = lambda key: kenpom.get('def_rating_rank') if key in ('defense', 'forced_tov', 'allowed_orb') else kenpom.get('off_rating_rank')
        for pick, label, salience in ((best, 'Strength to bank', 1.8), (worst, 'Watch item', 1.9)):
            if not pick:
                continue
            score, key, row = pick
            text = f'{label}: {self._delta_text(team, row)}'
            ids = [f'stat-{side}-{key}']
            rank = unit_rank(key)
            if rank and self.has(f'kenpom-{side}'):
                unit = 'defense' if key in ('defense', 'forced_tov', 'allowed_orb') else 'offense'
                text += f" (KenPom #{rank} {unit} coming in)"
                ids.append(f'kenpom-{side}')
            found.append(Observation(salience + score / 10, f'march-{key}', text, ids, {FAMILY.get(key, key)}))
        return found

    def _march_close_game(self, team):
        if self.margin > 6:
            return []
        won, opponent = team == self.winner, self.opponent[team]
        late = self.data('pbp-late-game')
        entering = late.get('entering') or {}
        ids = ['final-score']
        if entering.get(team) is not None:
            mine, theirs = entering[team], entering[opponent]
            state = 'led' if mine > theirs else 'trailed' if mine < theirs else 'was tied'
            score = f' {mine}-{theirs}' if mine != theirs else f' at {mine}'
            finish = ('held on' if mine > theirs else 'came back') if won else ('let it slip' if mine > theirs else 'could not close the gap')
            text = f"Close-game rep: {team} {state}{score} entering the final five minutes and {finish}, {'winning' if won else 'losing'} by {self.margin}"
            ids.append('pbp-late-game')
        else:
            text = f"Close-game rep: {team} {'won' if won else 'lost'} by {self.margin}"
        return [Observation(1.7, 'march-close', text, ids, {'late'})]

    def _march_vs_profile(self, team):
        """Raw game efficiency on each end against the opponent's KenPom ratings: who beat the matchup."""
        side, opp_side, opponent = self.side[team], self.side[self.opponent[team]], self.opponent[team]
        theirs_kp = self.kenpom(opponent)
        mine = self.stat_rows(team).get('offensive_rating')
        theirs = self.stat_rows(opponent).get('offensive_rating')
        if not theirs_kp or not self.has(f'kenpom-{opp_side}'):
            return []
        found = []
        opp_def, opp_def_rank = theirs_kp.get('def_rating'), theirs_kp.get('def_rating_rank')
        if mine and opp_def and opp_def_rank:
            gap = mine['game'] - opp_def
            verdict = ('far above what that defense usually allows' if gap >= 10 else 'above what that defense usually allows' if gap >= 4
                       else 'well below what that defense usually allows' if gap <= -10 else 'below what that defense usually allows' if gap <= -4
                       else 'about what that defense usually allows')
            found.append(Observation(1.75 + abs(gap) / 40, 'march-offense',
                f"Offense vs the matchup: {team} scored {num(mine['game'])} points per 100 possessions against {possessive(opponent)} "
                f"KenPom #{opp_def_rank} defense ({num(opp_def)} adjusted), {verdict}",
                [f'stat-{side}-offensive_rating', f'kenpom-{opp_side}'], {'scoring'}))
        opp_off, opp_off_rank = theirs_kp.get('off_rating'), theirs_kp.get('off_rating_rank')
        if theirs and opp_off and opp_off_rank:
            gap = theirs['game'] - opp_off
            verdict = ('well below its usual level' if gap <= -10 else 'below its usual level' if gap <= -4
                       else 'far above its usual level' if gap >= 10 else 'above its usual level' if gap >= 4 else 'close to its usual level')
            found.append(Observation(1.75 + abs(gap) / 40, 'march-defense',
                f"Defense vs the matchup: {team} held {possessive(opponent)} KenPom #{opp_off_rank} offense ({num(opp_off)} adjusted) "
                f"to {num(theirs['game'])} points per 100 possessions, {verdict}" if gap < 4 else
                f"Defense vs the matchup: {possessive(opponent)} KenPom #{opp_off_rank} offense ({num(opp_off)} adjusted) scored "
                f"{num(theirs['game'])} points per 100 possessions against {team}, {verdict}",
                [f'stat-{opp_side}-offensive_rating', f'kenpom-{opp_side}'], {'defense'}))
        return found

    def _march_identity(self, team):
        """Did the game look like the team's pregame style?"""
        side = self.side[team]
        style = self.team_context(team).get('style') or {}
        labels = set(style.get('labels') or [])
        pace = self.stat_rows(team).get('possessions')
        tempo = self.kenpom(team).get('tempo')
        if not pace or not tempo or not self.has(f'style-{side}'):
            return []
        gap = pace['game'] - tempo
        label = next((item for item in labels if 'pace' in item.lower() or 'tempo' in item.lower()), None)
        if abs(gap) < 3 or not label:
            return []
        text = (f"Identity check: a {label.lower()} team by profile ({num(tempo)} adjusted tempo), {team} played at about "
                f"{num(pace['game'])} possessions, {'faster' if gap > 0 else 'slower'} than its usual speed")
        return [Observation(1.6, 'march-identity', text, [f'stat-{side}-possessions', f'style-{side}', f'kenpom-{side}'], {'tempo'})]

    def march_notes(self, team):
        """'Keep in mind for March' paragraphs for one team, all cited."""
        return self._statements(self.march_items(team), 5)

    def march_items(self, team):
        items = []
        for generator in (self._march_resume, self._march_vs_profile, self._march_trends, self._march_identity,
                          self._march_close_game, self._forecast_team):
            items.extend(obs for obs in generator(team) if self.ok(obs.text))
        def priority(obs):
            if obs.family == 'march-resume':
                return 0
            if obs.family in ('march-offense', 'march-defense'):
                return 1
            if obs.family == 'march-close':
                return 2
            return 3 if obs.family.startswith('march-') else 4  # trends and identity, then forecast
        items.sort(key=lambda obs: (priority(obs), -round(obs.salience, 3), obs.text))
        return items

    # ------------------------------------------------------------ scout notes: game level
    FACTORS = (  # key, label, higher is better, "even" threshold
        ('efg', 'shooting (eFG)', True, 1.5), ('ball_security', 'turnovers', False, 1.5),
        ('rebounding', 'offensive rebounding', True, 2.0), ('fta_rate', 'free-throw rate', True, 4.0),
    )

    def _four_factors(self):
        away_rows, home_rows = self.stat_rows(self.away), self.stat_rows(self.home)
        won, even, ids = {self.away: [], self.home: []}, [], []
        for key, label, higher, threshold in self.FACTORS:
            a, h = away_rows.get(key), home_rows.get(key)
            if not a or not h:
                continue
            ids += [f'stat-away-{key}', f'stat-home-{key}']
            unit = '%' if a['unit'] == '%' else ''
            pair = lambda first, second: f"{num(first['game'])}{unit} to {num(second['game'])}{unit}"
            if abs(a['game'] - h['game']) < threshold:
                even.append(label)
                continue
            better = self.away if (a['game'] > h['game']) == higher else self.home
            first, second = (a, h) if better == self.away else (h, a)
            won[better].append(f'{label} {pair(first, second)}')
        if not ids:
            return []
        parts = []
        for team in (self.winner, self.loser):
            if won[team]:
                parts.append(f"{team} won {' and '.join(won[team])}")
        if even:
            parts.append(f"{' and '.join(even)} {'was' if len(even) == 1 else 'were'} close to even")
        verdict = ''
        if len(won[self.loser]) > len(won[self.winner]):
            verdict = f' — {self.winner} won the game despite losing more of the four factors'
        return [Observation(3.0, 'factors', f"Four factors: {'; '.join(parts)}{verdict}", ids, {'shooting'})]

    def _shot_profile_edges(self):
        """Where the points came from: threes, free throws, paint, turnovers, transition, fouls."""
        away, home = self.data('espn-team-away'), self.data('espn-team-home')
        found = []
        if away and home:
            ids = ['espn-team-away', 'espn-team-home']
            def line(team_data, key):
                part = team_data.get(key) or {}
                return part.get('made'), part.get('attempts')
            for key, noun, weight in (('3PT', 'from three', 1.0), ('FT', 'at the line', .8)):
                (am, aa), (hm, ha) = line(away, key), line(home, key)
                if None in (am, aa, hm, ha) or abs(am - hm) < (3 if key == '3PT' else 5):
                    continue
                more = self.away if am > hm else self.home
                fewer = self.opponent[more]
                mine, theirs = ((am, aa), (hm, ha)) if more == self.away else ((hm, ha), (am, aa))
                ratio = mine[0] / max(theirs[0], 1)
                makes = 'threes' if key == '3PT' else 'free throws'
                compare = (f'more than twice as many {makes} as' if ratio > 2 else
                           f'far more {makes} than' if mine[0] - theirs[0] >= 5 else f'more {makes} than')
                found.append(Observation(weight + (mine[0] - theirs[0]) / 4, 'edge-' + key,
                    f"{more} made {compare} {fewer}: {mine[0]}-{mine[1]} {noun} against {theirs[0]}-{theirs[1]}", ids, {'perimeter'}))
            for key, noun, weight in (('pointsInPaint', 'points in the paint', .9), ('turnoverPoints', 'points off turnovers', .8),
                                      ('fastBreakPoints', 'fast-break points', .7)):
                a, h = away.get(key), home.get(key)
                if a is None or h is None or abs(a - h) < 6:
                    continue
                more = self.away if a > h else self.home
                hi, lo = max(a, h), min(a, h)
                found.append(Observation(weight + (hi - lo) / 8, 'edge-' + key,
                    f"{more} owned the {noun} column, {hi}-{lo}", ids, {'paint'}))
            af, hf = away.get('fouls'), home.get('fouls')
            if af is not None and hf is not None and abs(af - hf) >= 6:
                more = self.away if af > hf else self.home
                found.append(Observation(.9 + abs(af - hf) / 10, 'edge-fouls',
                    f"{more} was called for {max(af, hf)} fouls to {possessive(self.opponent[more])} {min(af, hf)}", ids, {'line'}))
        # Contrast: the winner lost an edge that usually matters.
        paint = [item for item in found if item.family == 'edge-pointsInPaint']
        three = [item for item in found if item.family == 'edge-3PT']
        if paint and three and paint[0].text.startswith(self.loser) and three[0].text.startswith(self.winner):
            three[0].text += f', enough to offset {possessive(self.loser)} edge inside'
            found.remove(paint[0])
            three[0].text += f' ({paint[0].text.split(", ")[-1]} in the paint)'
            three[0].ids = list(dict.fromkeys(three[0].ids + paint[0].ids))
        return sorted(found, key=lambda obs: -obs.salience)

    def _segments(self):
        return [self.evidence[f'pbp-segment-{index}'] for index in range(1, 5)
                if f'pbp-segment-{index}' in self.evidence and self.evidence[f'pbp-segment-{index}'].get('data')]

    def _half_notes(self):
        segments = self._segments()
        found = []
        for index, item in enumerate(segments):
            seg = item['data']
            label = seg.get('label') or f'Period {index + 1}'
            points = seg.get('points') or {}
            if not points:
                continue
            leader = max(points, key=points.get)
            bits = [f"{label}: {leader} {points[leader]}-{points[self.opponent[leader]]}" if points[leader] != points[self.opponent[leader]]
                    else f"{label}: even at {points[leader]}"]
            ids = [item['id']]
            for team in (self.away, self.home):
                shots = (seg.get('shots') or {}).get(team) or {}
                three = shots.get('three') or {}
                prev = ((segments[index - 1]['data'].get('shots') or {}).get(team) or {}).get('three') if index else None
                mine = []
                if index and prev and three.get('attempts', 0) >= 5 and prev.get('attempts', 0) >= 5 and \
                        abs((three.get('pct') or 0) - (prev.get('pct') or 0)) >= 25:
                    mine.append(f"{three['made']}-{three['attempts']} from three after {prev['made']}-{prev['attempts']} before the break")
                    ids.append(segments[index - 1]['id'])
                elif three.get('attempts', 0) >= 8 and (three.get('pct') or 0) <= 15:
                    mine.append(f"{three['made']}-{three['attempts']} from three")
                orb = (seg.get('offensive_rebounds') or {}).get(team)
                if orb is not None and orb >= 8:
                    mine.append(f"{orb} offensive rebounds")
                tov = (seg.get('turnovers') or {}).get(team)
                if tov is not None and tov >= 8:
                    mine.append(f"{tov} turnovers")
                if mine:
                    bits.append(f"{team} {', '.join(mine)}")
            found.append(Observation(2.0 - index / 10, 'half', '; '.join(bits), list(dict.fromkeys(ids)), {'run'}))
        late = self.data('pbp-late-game')
        if late.get('points') and late.get('entering'):
            entering, window = late['entering'], late['points']
            ahead = max(entering, key=entering.get)
            closer = max(window, key=window.get)
            if entering[ahead] != entering[self.opponent[ahead]]:
                text = (f"Final five minutes: {ahead} entered up {entering[ahead]}-{entering[self.opponent[ahead]]}; "
                        + (f"{closer} won the stretch {window[closer]}-{window[self.opponent[closer]]}" if window[closer] != window[self.opponent[closer]]
                           else f"the stretch was even at {window[closer]}"))
                found.append(Observation(1.5, 'late', text, ['pbp-late-game'], {'late'}))
        changes = self.data('pbp-lead-changes')
        if changes.get('lead_changes'):
            found.append(Observation(1.2, 'swings', f"{changes['lead_changes']} lead changes and {changes.get('ties', 0)} ties after the opening score",
                                     ['pbp-lead-changes'], {'run'}))
        for evidence_id, item in self.runs()[:2]:
            run = item['data']
            found.append(Observation(1.0 + run['points'] / 20, 'run', f"{item.get('team')} ran off {run['points']} straight from {run['start']} to {run['end']}",
                                     [evidence_id], {'run'}))
        return found

    # ------------------------------------------------------------ scout notes: players
    def _player_reads(self, team):
        """One line per player, chosen by what stood out; never the same player twice."""
        found = []
        for evidence_id, p in self.players(team):
            name, pts = p['player'], p.get('points') or 0
            fg, three, ft = p.get('fg') or [0, 0], p.get('three') or [0, 0], p.get('ft') or [0, 0]
            minutes, reb, ast, tov = p.get('minutes'), p.get('rebounds') or 0, p.get('assists') or 0, p.get('turnovers') or 0
            extra = []
            if three[1] >= 5:
                extra.append(f'{three[0]}-{three[1]} from three')
            if ft[1] >= 6:
                extra.append(f'{ft[0]}-{ft[1]} at the line')
            detail = (', ' + ', '.join(extra)) if extra else ''
            if fg[1] >= 4 and fg[0] <= 1 and ft[0] >= 6:
                text, salience = f"{name} went {fg[0]}-{fg[1]} from the field but scored {pts} by going {ft[0]}-{ft[1]} at the line", 1.3
            elif minutes and minutes <= 16 and pts >= 10:
                text, salience = f"{name} gave {team} {pts} points in only {minutes} minutes on {fg[0]}-{fg[1]} shooting", 1.5
            elif pts >= 12 and fg[1] and pts / fg[1] >= 1.6:
                text, salience = f"{name} scored {pts} on just {fg[1]} shots ({fg[0]}-{fg[1]}{detail}): efficient volume", 1.6 + pts / 40
            elif fg[1] >= 10 and fg[0] / fg[1] < .36:
                text, salience = f"{name} struggled to {fg[0]}-{fg[1]} shooting{detail} for {pts} points", 1.3
            elif tov >= 4 and tov > ast:
                text, salience = f"{name} had {tov} turnovers against {ast} assists" + (f' in {minutes} minutes' if minutes else ''), 1.2
            elif pts >= 10 and reb >= 10:
                text, salience = f"{name} posted a double-double: {pts} points and {reb} rebounds", 1.3
            elif ast >= 5:
                text, salience = f"{name} ran the offense with {ast} assists" + (f' to {tov} turnovers' if tov else ' and no turnovers'), 1.1
            elif pts >= 12:
                boards = f' and {reb} rebounds' if reb >= 7 else ''
                text, salience = f"{name} added {pts} points{boards} on {fg[0]}-{fg[1]} shooting{detail}", 1.0
            elif reb >= 8:
                text, salience = f"{name} pulled down {reb} rebounds", .9
            else:
                continue
            found.append(Observation(salience, 'player', text, [evidence_id], {'player'}, name))
        return sorted(found, key=lambda obs: -obs.salience)

    def _season_swings(self, team):
        """Uncharacteristic highs and lows against earlier games; empty when there is no earlier sample."""
        items = []
        for generator in (self._box_deltas, self._style_checks, self._rating_checks):
            items.extend(obs for obs in generator(team) if self.ok(obs.text))
        return sorted(items, key=lambda obs: (-round(obs.salience, 3), obs.text))

    def scout_notes(self, shape):
        """Detailed notes for the companion's Scout notes tab. Every line is distinct and cited."""
        used, cited_stats = set(), set()

        def take(items, limit, fresh_stats=False):
            picked = []
            for item in items:
                if not self.ok(item.text):
                    continue
                statement = item.statement()
                stats = {i for i in statement['evidence_ids'] if i.startswith('stat-')}
                if statement['text'] in used or (fresh_stats and stats and stats <= cited_stats):
                    continue
                used.add(statement['text'])
                cited_stats.update(stats)
                picked.append(statement)
                if len(picked) == limit:
                    break
            return picked

        game = []
        decided = take(self._four_factors() + self._shot_profile_edges(), 5)
        if decided:
            game.append(dict(key='decided', title='Where it was decided', paragraphs=decided))
        halves = take(self._half_notes(), 6)
        if halves:
            game.append(dict(key='halves', title='Half by half', paragraphs=halves))
        teams = []
        for team in (self.away, self.home):
            sections = []
            march = take([obs for obs in self.march_items(team)], 5)
            if march:
                sections.append(dict(key='march', title='Keep in mind for March', paragraphs=march))
            players = take(self._player_reads(team), 5)
            if players:
                sections.append(dict(key='players', title='Player by player', paragraphs=players))
            swings = take(self._season_swings(team), 4, fresh_stats=True)
            if swings:
                sections.append(dict(key='highs-lows', title='Uncharacteristic highs and lows', paragraphs=swings))
            teams.append(dict(team=team, sections=sections))
        return dict(version=NOTES_VERSION, game=game, teams=teams)

    # ------------------------------------------------------------ film questions
    def film_questions(self, observations):
        prompts = {
            'perimeter': '{team}: where did the three-point attempts come from — early offense, kick-outs, or late in the clock?',
            'shooting': '{team}: were the misses (or makes) about shot quality or shot making?',
            'ball': '{team}: were the turnovers live-ball steals or dead-ball mistakes?',
            'pressure': '{team}: what did the defense do to force (or fail to force) turnovers?',
            'glass': 'On missed shots, who was crashing for {team}, and who was getting back?',
            'defense': 'How were {opponent} shooters getting their looks against {team}?',
            'tempo': 'Which team set the pace, and when did the tempo change?',
            'run': 'What changed on both ends during the {team} run?',
            'lead': 'What happened on both ends while the {team} lead was building or slipping?',
            'late': 'How did each team manage its possessions in the final five minutes?',
            'player': 'How did {team} get {player} into scoring spots?',
            'line': 'How was {team} getting to (or kept off) the free-throw line?',
            'passing': 'How did {team} create its baskets: ball movement or one-on-one play?',
            'paint': 'How did {team} get into the paint, and how did {opponent} defend it?',
            'forecast': 'What separated {team} from its forecast range on film?',
        }
        questions = []
        ranked = sorted(((obs, team) for team, items in observations.items() for obs in items),
                        key=lambda pair: (-pair[0].salience, pair[0].text))
        used = set()
        for obs, team in ranked:
            family = obs.family.split(':')[-1].split('-')[0]
            template = prompts.get(family)
            if not template or family in used:
                continue
            if family == 'player' and not obs.subject:
                continue
            questions.append(template.format(team=team, opponent=self.opponent[team], player=obs.subject))
            used.add(family)
            if len(questions) == 4:
                break
        if len(questions) < 2:
            questions.append('Which possessions decided the margin, and what did each team run on them?')
        return questions

    # ------------------------------------------------------------ build
    def build(self):
        shape = self.shape()
        observations = self.observations()
        limitations = ["Written by Courtside's rule-based engine from the cited evidence; it describes numbers and has not watched the game."]
        limitations += [item for item in self.ctx.get('data_limitations', []) if item not in limitations]
        story = StoryWriter(self).build(observations)
        raw = dict(
            story=story,
            scout_notes=self.scout_notes(shape),
            headline=self.headline(shape),
            summary=self.summary(shape, observations),
            pregame_vs_result=self.pregame_vs_result(shape),
            team_assessments=[dict(team=team, observations=[obs.statement() for obs in observations[team]])
                              for team in (self.away, self.home)],
            film_questions=self.film_questions(observations),
            limitations=limitations[:6],
        )
        validate_assessment(raw, self.ctx)
        result = normalize_assessment(raw, self.ctx, ENGINE_VERSION)
        result.update(ai_generated=False, generator='rules', engine_version=ENGINE_VERSION)
        return result


def rule_assessment(game_context, question=None, reason=None):
    """Write a validated, deterministic assessment from a frozen context."""
    try:
        result = Engine(game_context, question).build()
    except InvalidAssessment as error:  # pragma: no cover - indicates an engine bug
        raise InvalidAssessment(f'The rule engine produced an invalid report ({error.message}).', retryable=False) from error
    if reason:
        result['fallback_reason'] = reason
    return result


# ====================================================================== story

from datetime import date as _date  # noqa: E402

from utility.story_templates import eligible  # noqa: E402

SEGMENT_NAMES = {1: 'first half', 2: 'second half', 3: 'overtime'}


STYLE_ADJECTIVES = {
    'Fast pace': 'fast-paced', 'Deliberate pace': 'deliberate', 'Mid-tempo': 'mid-tempo',
    'Three-point heavy': 'three-point-heavy', 'Two-point heavy': 'two-point-heavy', 'Assisted scoring': 'ball-movement',
    'Second-chance offense': 'offensive-rebounding', 'Turnover creation': 'turnover-forcing', 'Gets to the line': 'foul-drawing',
}


def start_led(segment, team):
    other = [name for name in segment['start'] if name != team][0]
    return segment['start'][team] >= segment['start'][other]


class Paragraph:
    def __init__(self, writer):
        self.writer, self.sentences, self.ids = writer, [], []

    def add(self, slot, values, ids=(), salt=''):
        text = self.writer.render(slot, values, salt)
        if text:
            self.sentences.append(text)
            self.ids += [i for i in ids if self.writer.engine.has(i)]
        return bool(text)

    def statement(self):
        if not self.sentences:
            return None
        return dict(text=' '.join(self.sentences), evidence_ids=list(dict.fromkeys(self.ids)) or ['final-score'])


class StoryWriter:
    """Chronological narrative: coming in, each half, postgame reflection."""

    def __init__(self, engine):
        self.engine = engine
        self.e = engine
        self.segments = {}
        for key in (1, 2, 3):
            data = engine.data(f'pbp-segment-{key}')
            if data:
                self.segments[key] = data

    # ---------------------------------------------------------------- utils
    def render(self, slot, values, salt=''):
        values = {key: value for key, value in values.items() if value is not None}
        for template in self.e.voice.order(f'story:{slot}:{salt}', eligible(slot, values)):
            text = sentence(template.format(**values))
            if self.e.ok(text):
                return text
        return None

    @staticmethod
    def pct(p):
        return f'{p:.1%}'

    @staticmethod
    def split(shot):
        if not shot or not shot.get('attempts'):
            return None
        return f"{shot['made']}-{shot['attempts']} ({shot['pct']}%)"

    def date_words(self):
        day = _date.fromisoformat(self.e.game['date'])
        return f'{day:%B} {day.day}'

    def sample(self, games):
        return 'its only earlier game' if games == 1 else f'{num(games)} earlier games'

    # ---------------------------------------------------------------- coming in
    def coming_in(self):
        e, g = self.e, self.e.game
        away, home = e.away, e.home
        matchup = Paragraph(self)
        venue = f" at {g['venue_name']}" if g.get('venue_name') else ''
        matchup.add('intro_neutral' if g.get('neutral_site') is True else 'intro',
                    dict(away=away, home=home, venue=venue, date=self.date_words()), ['venue', 'final-score'])
        records = {team: e.data(f'record-{e.side[team]}') for team in (away, home)}
        if all(records.values()):
            text = {team: f"{records[team]['wins']}-{records[team]['losses']}" for team in records}
            unbeaten = [t for t in (away, home) if records[t]['losses'] == 0 and records[t]['wins'] >= 2]
            ids = ['record-away', 'record-home']
            if len(unbeaten) == 1:
                other = e.opponent[unbeaten[0]]
                matchup.add('records_unbeaten', dict(team=unbeaten[0], record=text[unbeaten[0]], other=other,
                                                     other_record=text[other]), ids)
            else:
                matchup.add('records', dict(away=away, home=home, away_record=text[away], home_record=text[home]), ids)
        for team in (away, home):
            rank = e.ctx['game'].get(f'{e.side[team]}_ap_rank')
            if rank:
                matchup.add('ranks_ap', dict(team=team, ap=f'No. {rank}'), [f'ap-{e.side[team]}'], salt=team)
        ranks = {team: e.kenpom(team).get('kenpom_rank') for team in (away, home)}
        if all(ranks.values()):
            better, worse = sorted((away, home), key=lambda t: ranks[t])
            values = dict(better=better, worse=worse, better_rank=ranks[better], worse_rank=ranks[worse],
                          rank_gap=ranks[worse] - ranks[better])
            matchup.add('kenpom_close' if ranks[worse] - ranks[better] <= 15 else 'kenpom_pair', values,
                        ['kenpom-away', 'kenpom-home'])
            lopsided = []
            for team in (away, home):
                kp = e.kenpom(team)
                if kp.get('off_rating_rank') and kp.get('def_rating_rank'):
                    gap = kp['def_rating_rank'] - kp['off_rating_rank']
                    if abs(gap) >= 60:
                        lopsided.append((abs(gap), team, gap))
            if lopsided:
                _, team, gap = max(lopsided)
                kp = e.kenpom(team)
                offense = gap > 0
                matchup.add('kenpom_units', dict(team=team, strength='offense' if offense else 'defense',
                                                 weakness='defense' if offense else 'offense',
                                                 strength_rank=kp['off_rating_rank'] if offense else kp['def_rating_rank'],
                                                 weakness_rank=kp['def_rating_rank'] if offense else kp['off_rating_rank']),
                            [f'kenpom-{e.side[team]}'])
        styles = {}
        for team in (away, home):
            labels = [STYLE_ADJECTIVES.get(label, label.lower()) for label in (e.team_context(team).get('style') or {}).get('labels') or []
                      if 'ratings' not in label.lower()]
            if labels and e.has(f'style-{e.side[team]}'):
                styles[team] = ', '.join(labels[:2])
        if len(styles) == 2 and styles[away] == styles[home]:
            matchup.add('style_same', dict(away=away, home=home, style=styles[away]), ['style-away', 'style-home'])
        elif len(styles) == 2:
            matchup.add('style_pair', dict(away=away, home=home, away_style=styles[away], home_style=styles[home]),
                        ['style-away', 'style-home'])
        else:
            for team, style in styles.items():
                matchup.add('style', dict(team=team, style=style), [f'style-{e.side[team]}'], salt=team)

        forecast = Paragraph(self)
        comp = e.comparison
        if comp:
            probabilities = comp['win_probability']
            fav = max((away, home), key=lambda t: (probabilities[t], t == comp.get('predicted_winner')))
            dog = e.opponent[fav]
            p = probabilities[fav]
            values = dict(forecast='reconstructed forecast' if e.provenance == 'reconstructed' else 'pregame forecast',
                          fav=fav, dog=dog, fav_pct=self.pct(p), dog_pct=self.pct(1 - p),
                          fav_article=article(self.pct(p)), dog_article=article(self.pct(1 - p)),
                          fav_median=num(comp['teams'][fav]['median']), dog_median=num(comp['teams'][dog]['median']),
                          spread=num(comp['predicted_margin']), total=num(comp['total_median']))
            slot = 'forecast_heavy' if p >= .8 else 'forecast_tossup' if p <= .56 else 'forecast_favorite'
            forecast.add(slot, values, ['pred-win-probability'])
            forecast.add('forecast_medians', values, ['pred-away-distribution', 'pred-home-distribution', 'pred-winner'])
            forecast.add('forecast_total', values, ['pred-total'])
            forecast.add('provenance_verified' if e.provenance == 'verified_archive' else 'provenance_reconstructed',
                         {'_': 'x'}, ['pred-provenance'])
        else:
            forecast.add('forecast_none', {'_': 'x'}, ['pred-provenance'])
        return [p for p in (matchup.statement(), forecast.statement()) if p]

    # ---------------------------------------------------------------- halves
    def separators(self, seg, half):
        e, away, home = self.e, self.e.away, self.e.home
        shots, found = seg['shots'], []

        def ordered(metric, higher=True):
            a, b = (away, home) if (metric(away) >= metric(home)) == higher else (home, away)
            return a, b
        fg = {t: shots[t]['fg'] for t in (away, home)}
        if all(fg[t].get('attempts') for t in fg):
            a, b = ordered(lambda t: fg[t]['pct'] or 0)
            gap = (fg[a]['pct'] or 0) - (fg[b]['pct'] or 0)
            found.append((gap / 8, 'sep_fg', dict(a_team=a, b_team=b, a_fg=self.split(fg[a]), b_fg=self.split(fg[b]))))
        three = {t: shots[t]['three'] for t in (away, home)}
        if all(three[t].get('attempts') is not None for t in three):
            a, b = ordered(lambda t: three[t]['made'])
            gap = three[a]['made'] - three[b]['made']
            found.append((gap / 2.5, 'sep_three', dict(a_team=a, b_team=b, a_three=self.split(three[a]) or '0-0',
                                                       b_three=self.split(three[b]) or '0-0',
                                                       a_threes=three[a]['made'], b_threes=three[b]['made'])))
        tov = seg['turnovers']
        a, b = ordered(lambda t: tov[t], higher=False)
        found.append(((tov[b] - tov[a]) / 3, 'sep_turnovers', dict(a_team=a, b_team=b, a_tov=tov[a], b_tov=tov[b])))
        oreb, reb = seg['offensive_rebounds'], seg['rebounds']
        a, b = ordered(lambda t: oreb[t])
        found.append(((oreb[a] - oreb[b]) / 3.5, 'sep_glass', dict(a_team=a, b_team=b, a_oreb=oreb[a], b_oreb=oreb[b],
                                                                    a_reb=reb[a], b_reb=reb[b])))
        ft = {t: shots[t]['ft'] for t in (away, home)}
        a, b = ordered(lambda t: ft[t]['attempts'] or 0)
        if (ft[a]['attempts'] or 0) - (ft[b]['attempts'] or 0) >= 5:
            found.append((((ft[a]['attempts'] or 0) - (ft[b]['attempts'] or 0)) / 6, 'sep_line',
                          dict(a_team=a, b_team=b, a_ft=self.split(ft[a]), b_ft=self.split(ft[b]) or '0-0')))
        fouls = seg['fouls']
        a, b = ordered(lambda t: fouls[t], higher=False)
        found.append(((fouls[b] - fouls[a]) / 5, 'sep_fouls', dict(a_team=a, b_team=b, a_fouls=fouls[a], b_fouls=fouls[b])))
        found.sort(key=lambda item: -item[0])
        chosen = [item for item in found if item[0] >= .8][:2] or [item for item in found[:1] if item[0] >= .5]
        for _, slot, values in chosen:
            values['half'] = half
        return chosen

    def half_story(self, key):
        e, seg = self.e, self.segments[key]
        half = SEGMENT_NAMES[key]
        segment_id = f'pbp-segment-{key}'
        away, home = e.away, e.home
        para = Paragraph(self)
        end, points = seg['end'], seg['points']
        final = e.points
        if key == 1:
            if end[away] == end[home]:
                para.add('half_tied', dict(tie_score=f'{end[away]}-{end[home]}'), [segment_id])
            else:
                leader = away if end[away] > end[home] else home
                trailer = e.opponent[leader]
                para.add('half_lead', dict(leader=leader, lead_score=f'{end[leader]}-{end[trailer]}',
                                           lead_margin=end[leader] - end[trailer]), [segment_id, 'pbp-halftime'])
        else:
            seg_winner = away if points[away] > points[home] else home if points[home] > points[away] else None
            if key == 2 and seg_winner and abs(points[away] - points[home]) <= 2 and start_led(seg, e.winner):
                seg_winner = None  # A one- or two-point half is "split", not "belonged to".
            overtime_next = key == 2 and 3 in self.segments
            final_score = None if overtime_next else f'{final[e.winner]}-{final[e.loser]}'
            start = seg['start']
            values = dict(final_score=final_score, final_article=article(final_score) if final_score else None,
                          game_winner=e.winner, game_loser=e.loser)
            if key == 3:
                if seg_winner:
                    values.update(seg_winner=seg_winner, seg_loser=e.opponent[seg_winner],
                                  seg_score=f'{points[seg_winner]}-{points[e.opponent[seg_winner]]}')
                para.add('overtime', values, [segment_id, 'pbp-overtime'])
            elif seg_winner is None:
                para.add('second_even', dict(values, seg_score=f'{points[away]}-{points[home]}'), [segment_id])
            else:
                values.update(seg_winner=seg_winner, seg_loser=e.opponent[seg_winner],
                              seg_score=f'{points[seg_winner]}-{points[e.opponent[seg_winner]]}')
                trailed = start[e.winner] < start[e.loser]
                slot = ('second_flip' if trailed and seg_winner == e.winner and not overtime_next else
                        'second_won_by_winner' if seg_winner == e.winner else 'second_won_by_loser')
                if overtime_next:  # Regulation ended level; no flip language before overtime.
                    slot = 'second_won_by_loser' if seg_winner != e.winner else 'second_won_by_winner'
                para.add(slot, values, [segment_id])
        runs = seg.get('runs') or []
        if runs:
            run = runs[0]
            para.add('run', dict(run_team=run['team'], run_points=run['points'], run_start=run['start'], run_end=run['end'],
                                 run_article=article(run['points']), run_article_cap=article(run['points']).capitalize(),
                                 half=half), [segment_id], salt=key)
            answer = next((r for r in runs[1:] if r['team'] != run['team']), None)
            if answer:
                para.add('run_answer', dict(run_team=answer['team'], run_points=answer['points'], run_start=answer['start'],
                                            run_end=answer['end'], run_article=article(answer['points'])), [segment_id], salt=key)
        if seg.get('lead_changes', 0) >= 3:
            para.add('lead_changes_many', dict(changes=seg['lead_changes'], half=half), [segment_id], salt=key)
        else:
            big = max(((seg['largest'][t]['points'], t) for t in (away, home)), default=(0, None))
            if big[0] >= 9 and not (runs and runs[0]['team'] == big[1] and runs[0]['points'] >= big[0]):
                para.add('largest_lead', dict(big_team=big[1], big_points=big[0], big_when=seg['largest'][big[1]]['when'],
                                              half=half), [segment_id], salt=key)
        stats = Paragraph(self)
        for _, slot, values in self.separators(seg, half):
            stats.add(slot, values, [segment_id], salt=key)
        scorers = seg.get('scorers') or []
        if scorers:
            top = scorers[0]
            stats.add('scorer', dict(player=top['player'], team=top['team'], points=top['points'], half=half),
                      [segment_id], salt=key)
            other = next((s for s in scorers[1:] if s['team'] != top['team'] and s['points'] >= 5), None)
            if other:
                stats.add('scorer_other', dict(player=other['player'], team=other['team'], points=other['points']),
                          [segment_id], salt=key)
        if key == 2 or (key == 3):
            late = e.data('pbp-late-game')
            if late.get('points') and key == max(self.segments):
                window, entering = late['points'], late['entering']
                leader = max((away, home), key=lambda t: entering[t])
                lead_text = (f'tied at {entering[away]}' if entering[away] == entering[home] else
                             f'{leader} {entering[leader]}-{entering[e.opponent[leader]]}')
                if window[away] == window[home]:
                    stats.add('late_even', dict(late_score=f'{window[away]}-{window[home]}', late_lead=lead_text), ['pbp-late-game'])
                else:
                    late_team = away if window[away] > window[home] else home
                    stats.add('late', dict(late_team=late_team, late_other=e.opponent[late_team], late_lead=lead_text,
                                           late_score=f'{window[late_team]}-{window[e.opponent[late_team]]}'), ['pbp-late-game'])
        return [p for p in (para.statement(), stats.statement()) if p]

    def flow_without_plays(self, observations):
        para = Paragraph(self)
        para.add('flow_unknown', {'_': 'x'}, ['final-score'])
        half = self.e.data('pbp-halftime').get('scores')
        if half:
            para.add('halftime_only', dict(away=self.e.away, home=self.e.home, away_half=half[self.e.away],
                                           home_half=half[self.e.home]), ['pbp-halftime'])
        picks = sorted((obs for team in observations.values() for obs in team if obs.family not in ('profile', 'player')),
                       key=lambda obs: (-obs.salience, obs.text))[:3]
        for obs in picks:
            para.sentences.append(sentence(obs.text))
            para.ids += obs.ids
        statement = para.statement()
        return [statement] if statement else []

    # ---------------------------------------------------------------- reflection
    def reflection(self):
        e, comp = self.e, self.e.comparison
        w, l = e.winner, e.loser
        verdict, forecast, numbers, people = Paragraph(self), Paragraph(self), Paragraph(self), Paragraph(self)
        if comp:
            p = comp['win_probability'][w]
            values = dict(winner=w, loser=l, w_pct=self.pct(p), w_article=article(self.pct(p)))
            slot = 'upset_big' if p < .35 else 'upset_mild' if p < .5 else 'no_upset'
            verdict.add(slot, values, ['pred-win-probability', 'final-score'])
            margin_values = dict(winner=w, fav=comp.get('predicted_winner'), spread=num(comp['predicted_margin']),
                                 actual_margin=num(comp['actual_margin']))
            if comp.get('predicted_winner') and not comp['predicted_winner_correct']:
                verdict.add('margin_wrong', margin_values, ['pred-winner'])
            elif comp.get('predicted_winner'):
                gap = comp['actual_margin'] - comp['predicted_margin']
                verdict.add('margin_close' if abs(gap) <= 3 else 'margin_wide' if gap > 0 else 'margin_narrow',
                            margin_values, ['pred-winner'])
            for team in e.voice.order('reflect-teams', [e.away, e.home]):
                row = comp['teams'][team]
                if row['residual']:
                    forecast.add('team_vs_median', dict(team=team, actual=num(row['actual']), median=num(row['median']),
                                                        gap=num(abs(row['residual'])),
                                                        direction='above' if row['residual'] > 0 else 'below'),
                                 [f'pred-{e.side[team]}-vs-final'], salt=team)
            outside = [team for team in (e.away, e.home) if not comp['teams'][team]['inside80']]
            if not outside:
                forecast.add('intervals_inside', {'_': 'x'}, ['pred-away-vs-final', 'pred-home-vs-final'])
            for team in outside:
                row = comp['teams'][team]
                forecast.add('interval_outside', dict(team=team, actual=num(row['actual']), low=num(row['interval80'][0]),
                                                      high=num(row['interval80'][1])),
                             [f'pred-{e.side[team]}-vs-final', f'pred-{e.side[team]}-distribution'], salt=team)
            total_gap = comp['actual_total'] - comp['total_median']
            if abs(total_gap) >= 6:
                forecast.add('total_vs_median', dict(actual_total=num(comp['actual_total']), total=num(comp['total_median']),
                                                     over_under='over' if total_gap > 0 else 'under'), ['pred-total'])
        else:
            ranks = [e.kenpom(team).get('kenpom_rank') for team in (w, l)]
            if all(ranks) and ranks[0] - ranks[1] >= 40:
                verdict.add('upset_rank', dict(winner=w, loser=l, w_kp=ranks[0], l_kp=ranks[1]),
                            [f'kenpom-{e.side[w]}', f'kenpom-{e.side[l]}'])
        deltas = []
        for team in (e.away, e.home):
            for row in e.stat_rows(team).values():
                if row.get('pregame_average') is None or row.get('difference') is None or row['key'] == 'points':
                    continue
                threshold = {k: n for k, _, _, _, n in STAT_COMPARISONS}.get(row['key'], 8)
                weight = abs(row['difference']) / threshold * (.5 if row.get('small_game_sample') else 1)
                deltas.append((weight, team, row))
        for weight, team, row in sorted(deltas, key=lambda item: (-item[0], item[1], item[2]['key']))[:3]:
            if weight < 1:
                break
            unit = '%' if row['unit'] == '%' else ''
            numbers.add('stat_above' if row['difference'] > 0 else 'stat_below',
                        dict(team=team, stat=STAT_NAMES.get(row['key']) or row['label'][0].lower() + row['label'][1:],
                             game=f"{num(row['game'])}{unit}", average=f"{num(row['pregame_average'])}{unit}",
                             sample=self.sample(row['pregame_games'])),
                        [f"stat-{e.side[team]}-{row['key']}"], salt=f"{team}{row['key']}")
        if not numbers.sentences:
            mine, theirs = e.data(f'espn-team-{e.side[w]}'), e.data(f'espn-team-{e.side[l]}')
            if mine and theirs:
                numbers.add('stat_espn', dict(team=w, other=l, a_fg=self.split(mine.get('FG')), b_fg=self.split(theirs.get('FG')),
                                              a_three=self.split(mine.get('3PT')) or '0-0', b_three=self.split(theirs.get('3PT')) or '0-0'),
                            [f'espn-team-{e.side[w]}', f'espn-team-{e.side[l]}'])
        players = sorted(((data.get('points') or 0, evidence_id, team, data) for team in (e.away, e.home)
                          for evidence_id, data in e.players(team)), key=lambda item: (-item[0], item[1]))

        def extras(data):
            bits = []
            if (data.get('rebounds') or 0) >= 8:
                bits.append(f"{data['rebounds']} rebounds")
            if (data.get('assists') or 0) >= 6:
                bits.append(f"{data['assists']} assists")
            three = data.get('three') or [0, 0]
            if three[0] and three[0] >= 4:
                bits.append(f'{three[0]}-{three[1]} from three')
            return (', with ' + ' and '.join(bits)) if bits else ''

        def fg(data):
            shot = data.get('fg') or [None, None]
            return f'{shot[0]}-{shot[1]}' if shot[1] else None
        if players:
            points, evidence_id, team, data = players[0]
            people.add('performer', dict(player=data['player'], points=points, fg=fg(data), team=team, extras=extras(data)),
                       [evidence_id])
            second = next((item for item in players[1:] if item[0] >= 10), None)
            if second:
                people.add('performer_second', dict(player=second[3]['player'], points=second[0], team=second[2],
                                                    extras=extras(second[3])), [second[1]])
            shown = {team, second[2] if second else None}
            if l not in shown:
                loser_best = next((item for item in players if item[2] == l and item[0] >= 10), None)
                if loser_best:
                    people.add('performer_loser', dict(player=loser_best[3]['player'], points=loser_best[0], team=l,
                                                       extras=extras(loser_best[3])), [loser_best[1]])
        focus = self.focus_segment()
        if focus:
            people.add('closing', dict(half_focus=focus), ['final-score'])
        return [p for p in (verdict.statement(), forecast.statement(), numbers.statement(), people.statement()) if p]

    def focus_segment(self):
        """The stretch worth rewatching: the half the winner gained the most in, or the late window."""
        if not self.segments:
            return None
        e = self.e
        gains = {key: seg['points'][e.winner] - seg['points'][e.loser] for key, seg in self.segments.items()}
        key = max(gains, key=lambda k: (gains[k], -k))
        late = e.data('pbp-late-game')
        if late.get('entering') and abs(late['entering'][e.winner] - late['entering'][e.loser]) <= 4:
            return 'final five minutes'
        return SEGMENT_NAMES[key]

    # ---------------------------------------------------------------- build
    def build(self, observations):
        sections = [dict(key='coming_in', title='Coming in', paragraphs=self.coming_in())]
        if self.segments:
            for key in sorted(self.segments):
                sections.append(dict(key=SEGMENT_NAMES[key].replace(' ', '_'), title=SEGMENT_NAMES[key].capitalize(),
                                     paragraphs=self.half_story(key)))
        else:
            sections.append(dict(key='game_flow', title='How it played out', paragraphs=self.flow_without_plays(observations)))
        sections.append(dict(key='reflection', title='Postgame reflection', paragraphs=self.reflection()))
        return [section for section in sections if section['paragraphs']]
