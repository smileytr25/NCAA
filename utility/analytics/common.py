"""Shared game model, metric collector and formatting for the metric modules."""
from dataclasses import dataclass, field
import math
import re
import statistics

from utility.analytics.catalog import BY_KEY, SOURCE_LABELS
from utility.analytics.pbp import period_length, period_start, when_elapsed

REGULATION = 2400
LATE_SECONDS = 300
COMPUTE = []


def computes(*keys, needs=()):
    """Register a compute function for catalog groups. ``needs`` names the
    inputs it requires: pbp, lineups, history, box, kenpom, prediction, espn."""
    for key in keys:
        assert key in BY_KEY, key

    def wrap(function):
        COMPUTE.append((keys, tuple(needs), function))
        return function
    return wrap


# ------------------------------------------------------------------ numbers

def num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def ratio(numerator, denominator, scale=100.0):
    if numerator is None or not denominator:
        return None
    return scale * numerator / denominator


def r1(value):
    return None if value is None else round(value, 1)


def r2(value):
    return None if value is None else round(value, 2)


def f1(value):
    return '—' if value is None else f'{value:.1f}'


def signed(value, digits=0):
    if value is None:
        return '—'
    return f'{value:+.{digits}f}' if digits else f'{int(round(value)):+d}'


def pct_text(made, attempts):
    return f'{made}-{attempts}' + (f' ({100 * made / attempts:.1f}%)' if attempts else '')


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def scaled(value, scale):
    """Salience from a magnitude: 0 at 0, 1 at ``scale`` or more."""
    return 0.0 if value is None else clamp(abs(value) / scale)


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def stdev(values):
    values = [v for v in values if v is not None]
    return statistics.stdev(values) if len(values) >= 2 else None


def gini(values):
    values = sorted(v for v in values if v is not None and v >= 0)
    total = sum(values)
    if len(values) < 2 or not total:
        return None
    weighted = sum((index + 1) * value for index, value in enumerate(values))
    return (2 * weighted) / (len(values) * total) - (len(values) + 1) / len(values)


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-')


def label_at(elapsed, final_period):
    return when_elapsed(elapsed, final_period)


# ------------------------------------------------------------------ collector

class Collector:
    def __init__(self):
        self.metrics = []
        self.ids = set()

    def add(self, key, parts, label, text, value, team=None, player=None, sample=None, compare=None, salience=0.0):
        group = BY_KEY[key]
        metric_id = '-'.join(slug(part) for part in parts if part not in (None, ''))
        base, n = metric_id, 2
        while metric_id in self.ids:
            metric_id, n = f'{base}-{n}', n + 1
        self.ids.add(metric_id)
        sample = {k: v for k, v in (sample or {}).items() if v is not None}
        below = [k for k, minimum in group.min_sample.items() if k in sample and sample[k] < minimum]
        metric = dict(id=metric_id, group=key, section=group.section, label=label, team=team, player=player,
                      value=value, text=text, sample=sample, compare=compare or {}, sources=list(group.sources),
                      salience=round(clamp(salience), 3))
        if below:
            metric['below_min_sample'] = True
        self.metrics.append(metric)
        return metric


def source_text(sources):
    return '; '.join(SOURCE_LABELS[s] for s in sources if s in SOURCE_LABELS)


# ------------------------------------------------------------------ game model

@dataclass
class Game:
    gameid: str
    date: str
    season: str
    away: str
    home: str
    final: dict
    neutral: bool = None
    parsed: dict = None
    events: list = field(default_factory=list)
    possessions: list = field(default_factory=list)
    unattached: dict = field(default_factory=dict)
    stints: list = field(default_factory=list)
    lineups_ok: dict = field(default_factory=dict)
    lineup_problems: dict = field(default_factory=dict)
    poss_ok: bool = False
    box: dict = field(default_factory=dict)          # team -> [player rows, this game]
    team_box: dict = field(default_factory=dict)     # team -> matchups-style totals, this game
    history: dict = field(default_factory=dict)      # team -> [matchups rows strictly before]
    player_history: dict = field(default_factory=dict)  # team -> {player: [rows strictly before]}
    kenpom: dict = field(default_factory=dict)
    styles: dict = field(default_factory=dict)
    prediction: dict = None
    payload: dict = None
    flags: list = field(default_factory=list)
    box_source: str = None
    possession_estimate: dict = None
    estimate_source: str = None

    @property
    def teams(self):
        return (self.away, self.home)

    def opp(self, team):
        return self.home if team == self.away else self.away

    def side(self, team):
        return 'away' if team == self.away else 'home'

    @property
    def winner(self):
        return self.away if self.final[self.away] > self.final[self.home] else self.home

    @property
    def loser(self):
        return self.opp(self.winner)

    @property
    def margin(self):
        return abs(self.final[self.away] - self.final[self.home])

    @property
    def has_pbp(self):
        return bool(self.parsed) and 'pbp_unavailable' not in self.flags

    @property
    def final_period(self):
        return (self.parsed or {}).get('final_period', 2)

    @property
    def game_seconds(self):
        return period_start(self.final_period) + period_length(self.final_period)

    def at(self, elapsed):
        return label_at(elapsed, self.final_period)

    def name(self, pid):
        return ((self.parsed or {}).get('players') or {}).get(pid, {}).get('name') or str(pid)

    def player_team(self, pid):
        return ((self.parsed or {}).get('players') or {}).get(pid, {}).get('team')

    def late(self, event):
        """Final five minutes of regulation, plus overtime."""
        return event['elapsed'] > REGULATION - LATE_SECONDS

    def possession_count(self, team):
        """Play-by-play possessions when they pass the 4% check, else the
        box-score estimate."""
        if self.poss_ok:
            return sum(1 for p in self.possessions if p['offense'] == team)
        if (self.possession_estimate or {}).get(team):
            return self.possession_estimate[team]
        row = self.team_box.get(team) or {}
        values = [num(row.get(f'team_{k}')) for k in ('fga', 'orb', 'tov', 'fta')]
        return None if None in values else values[0] - values[1] + values[2] + 0.475 * values[3]

    def scoring(self):
        """Scoring events in order with the running score after each."""
        score = {team: 0 for team in self.teams}
        rows = []
        for event in self.events:
            if event['kind'] in ('shot', 'ft') and event.get('points') and event['team'] in score:
                score[event['team']] += event['points']
                rows.append(dict(elapsed=event['elapsed'], team=event['team'], points=event['points'], event=event,
                                 score=dict(score)))
        return rows

    def season_rows(self, team):
        return self.history.get(team, [])

    def player_history_games(self, team):
        """Earlier games as lists of player rows, oldest first."""
        games = {}
        for rows in self.player_history.get(team, {}).values():
            for row in rows:
                games.setdefault((row.get('date'), row.get('gameid')), []).append(row)
        return [games[key] for key in sorted(games)]

    def espn_team_stat(self, team, name):
        groups = ((self.payload or {}).get('boxscore') or {}).get('teams') or []
        sides = (self.parsed or {}).get('sides') or {}
        for group in groups:
            if sides.get(str(((group or {}).get('team') or {}).get('id'))) != team:
                continue
            for item in group.get('statistics') or []:
                if isinstance(item, dict) and item.get('name') == name:
                    value = num(item.get('displayValue'))
                    return None if value is None else int(value)
        return None


def plural(count, word, many=None):
    count_text = f'{count:g}' if isinstance(count, float) else str(count)
    return f'{count_text} {word if count == 1 else many or word + "s"}'
