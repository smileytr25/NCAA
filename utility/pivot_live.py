"""Watch with Pivot: a game's play-by-play as a timeline in real time, with comments to show along the way.

Every ESPN play carries a ``wallclock`` (when it happened, UTC). The companion panel maps your playback position
to a wall-clock moment (live: now minus your stream's delay; replay: synced from the game clock you see) and
shows only what happened before it, so nothing here may look ahead: each comment is written from the state of the
game at the play it is anchored to, never from later plays.

The comments are templates over numbers computed here (runs, droughts, win-probability lows, scoring milestones,
foul trouble, break summaries). They are released at the play that triggers them; break summaries land on
timeouts and period ends, which is when a viewer has time to read them.
"""
from bisect import bisect_right
from datetime import datetime

from modeling.late_game import possession_after
from modeling.win_probability import HALF, OVERTIME, away_win_probability, elapsed_seconds
from utility.espn_game_center import _players, _status, _teams
from utility.espn_game_summary import _plays

MILESTONES = (10, 15, 20, 25, 30, 35, 40, 45, 50)
RUN_FIRST, RUN_STEP = 8, 4  # Unanswered runs are called at 8 points, then every 4 more.
DROUGHT_SECONDS = 240  # No field goal for four minutes of game clock is worth saying at a break.
RUN_WINDOW = 360  # A break looks back up to six minutes of game clock for an x-y run.
SWING_MIN = 0.10  # A single play must move win probability ten points to be called a swing.
CLUTCH_SECONDS = 2 * HALF - 300  # The last five minutes of regulation (and all of overtime).
MAX_PACE_MS = 30_000  # The most a play's time is pushed back to keep pace with the game clock (see _pace_wallclocks).


def epoch_ms(value):
    try:
        return int(datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def clock_text(seconds):
    seconds = max(0, int(seconds))
    return f'{seconds // 60}:{seconds % 60:02d}'


def period_name(period):
    if period == 1:
        return '1st half'
    if period == 2:
        return '2nd half'
    return 'OT' if period == 3 else f'{period - 2}OT'


def _pct(p):
    if p > 0.995:
        return '>99%'
    if p < 0.005:
        return '<1%'
    return f'{round(p * 100)}%'


def possessive(name):
    return f"{name}'" if name.endswith('s') else f"{name}'s"


def _other(side):
    return 'home' if side == 'away' else 'away'


def _kind(play):
    kind = play['type'].lower()
    if 'substitution' in kind:
        return 'sub'
    if 'timeout' in kind:
        return 'timeout'
    if kind in ('end period', 'end game'):
        return 'period_end'
    if 'foul' in kind:
        return 'foul'
    if 'rebound' in kind and 'dead ball' not in kind:
        return 'reb'
    if 'turnover' in kind:
        return 'to'
    if 'steal' in kind:
        return 'stl'
    if 'block' in kind:
        return 'blk'
    if play['shooting']:
        return 'ft' if 'freethrow' in kind.replace(' ', '') else 'shot'
    return 'other'


def _participants(raw):
    people = raw.get('participants') if isinstance(raw, dict) else None
    if not isinstance(people, list):
        return []
    return [str(((person or {}).get('athlete') or {}).get('id') or '') for person in people if isinstance(person, dict)]


def clock_runs_after(event, play_type):
    """Whether the game clock keeps running after this play (a live ball) rather than stopping (a whistle).

    ESPN logs whistles (fouls, timeouts, substitutions, free throws) but not every out-of-bounds stop, so this
    tells the companion's clock which way to lean between two plays: run on from a live-ball play, or hold until
    as late as the next one allows after a whistle.
    """
    kind = event['kind']
    if kind in ('reb', 'stl', 'blk'):
        return True
    if kind == 'shot':
        # A made basket stops the clock only in the last minute of the 2nd half and overtime.
        last_minute = event['period'] >= 2 and (2 * HALF if event['period'] <= 2 else 2 * HALF + (event['period'] - 2) * OVERTIME) - event['t'] < 60
        return not (event['made'] and last_minute)
    return play_type.lower() == 'jumpball'


def timeline(payload, espn_away, side_of):
    """Plays in feed order, on our sides, with wall-clock milliseconds (filled forward where missing) and game seconds."""
    raw_by_id = {}
    for index, raw in enumerate(payload.get('plays') or []):
        if isinstance(raw, dict):
            raw_by_id[str(raw.get('id') or f'index-{index}')] = raw
    events, last_t, ball, period = [], 0, None, None
    for play in _plays(payload):
        if play['period'] < 1:
            continue
        if play['period'] != period:
            period, ball = play['period'], None
        raw = raw_by_id.get(play['id'], {})
        w = epoch_ms(raw.get('wallclock'))
        seconds = play['seconds']
        t = last_t if seconds is None else elapsed_seconds(play['period'], min(seconds, HALF if play['period'] <= 2 else OVERTIME))
        t = max(t, last_t)  # The feed's own order wins over a stray clock value.
        people = _participants(raw)
        events.append(dict(
            id=play['id'], w=w, t=t, period=play['period'], clock=play['clock'], text=play['text'], kind=_kind(play),
            side=side_of.get(play['team']), a=play['away'] if espn_away else play['home'],
            h=play['home'] if espn_away else play['away'], made=play['made'], value=play['value'],
            by=people[0] if people else '', ast=people[1] if len(people) > 1 and play['made'] else '',
            three=play['attempted'] == 3 or (play['made'] and play['value'] == 3)))
        events[-1]['run'] = clock_runs_after(events[-1], play['type'])
        # Who has the ball after this play (None while it's loose): the late-game win probability counts it.
        ball = events[-1]['ball'] = possession_after(ball, play['type'], play['text'], play['made'], events[-1]['side'])
        kind_text = play['type'].lower()
        events[-1]['oreb'] = events[-1]['kind'] == 'reb' and 'offensive' in kind_text
        events[-1]['rim'] = events[-1]['kind'] == 'shot' and any(word in kind_text for word in ('layup', 'dunk', 'tip'))
        last_t = t
    _settle_wallclocks(events)
    _pace_wallclocks(events)
    annotate(events)
    return [event for event in events if event['w'] is not None]


BONUS, DOUBLE_BONUS = 7, 10  # Men's college: one-and-one from the 7th team foul of a half, two shots from the 10th.


def annotate(events):
    """Tag each play with what it meant for possessions, so every stat is a plain sum over the plays so far.

    ``pot``: points scored off a turnover (the possession began with the other team's turnover or a steal).
    ``sc``: second-chance points (the possession was extended by an offensive rebound).
    ``tf``: on a foul, the fouling team's count for this half (overtime carries the 2nd half's count).
    A possession's chance lasts through the free throws after a score and ends at the other team's rebound,
    turnover or score.
    """
    chance = {'away': None, 'home': None}
    closing = {'away': False, 'home': False}  # scored: only this team's free throws still count
    fouls = {'away': 0, 'home': 0}
    half = 1
    for event in events:
        side, kind = event['side'], event['kind']
        period_half = 1 if event['period'] == 1 else 2
        if period_half != half:
            half, fouls = period_half, {'away': 0, 'home': 0}
            chance = {'away': None, 'home': None}
        for team in ('away', 'home'):
            if closing[team] and not (kind == 'ft' and side == team) and kind not in ('foul', 'other', 'sub', 'timeout'):
                chance[team], closing[team] = None, False
        if not side:
            continue
        other = _other(side)
        if kind == 'foul':
            fouls[side] += 1
            event['tf'] = fouls[side]
        elif kind == 'to':
            chance[side], chance[other], closing[side] = None, 'to', False
        elif kind == 'stl':
            chance[side], chance[other], closing[other] = 'to', None, False
        elif kind == 'reb':
            if event['oreb']:
                chance[side] = chance[side] or 'sc'
            else:
                chance[side], chance[other], closing[other] = None, None, False
        elif event['made'] and event['value'] > 0:
            flag = chance[side]
            if flag == 'to':
                event['pot'] = event['value']
            elif flag == 'sc':
                event['sc'] = event['value']
            closing[side] = True
            chance[other], closing[other] = None, False


def _settle_wallclocks(events):
    """Make wall-clock times run forward: keep the longest non-decreasing run of them and fill the rest.

    Scorers sometimes log a play long after it happened (a substitution at 2:05 stamped 17 minutes later), and one
    such outlier must not drag every later play with it. Times outside the longest run are treated as missing; a
    missing time takes the previous kept one (or the first, before any).
    """
    indexed = [(i, event['w']) for i, event in enumerate(events) if event['w'] is not None]
    tails, tail_index, parent = [], [], {}
    for i, w in indexed:
        position = bisect_right(tails, w)
        parent[i] = tail_index[position - 1] if position else None
        if position == len(tails):
            tails.append(w)
            tail_index.append(i)
        else:
            tails[position], tail_index[position] = w, i
    keep, i = set(), tail_index[-1] if tail_index else None
    while i is not None:
        keep.add(i)
        i = parent[i]
    first = next((events[i]['w'] for i in sorted(keep)), None)
    last = first
    for i, event in enumerate(events):
        if i in keep:
            last = event['w']
        else:
            event['w'] = last


def _pace_wallclocks(events):
    """No play lands sooner after the one before than the game clock between them allows.

    The clock never runs faster than real time, so 19:32, 19:30 and 19:29 can't happen within one second. When ESPN
    pushes a batch of plays at once (or a missing time was filled from the play before), each is moved back to keep
    pace with the clock, so they reach your screen as they happen rather than all together. Only later, never
    earlier (a play is never shown before ESPN logged it), and by at most ``MAX_PACE_MS``, so a stray clock value
    can't hold up the plays after it.
    """
    for before, event in zip(events, events[1:]):
        if before['w'] is None or event['w'] is None:
            continue
        paced = before['w'] + (event['t'] - before['t']) * 1000
        event['w'] = max(event['w'], min(paced, event['w'] + MAX_PACE_MS))


class Narrator:
    """Walks the timeline once and writes each comment from the game state at that play only."""

    def __init__(self, teams, roster, priors, season_players=None):
        self.teams, self.roster, self.priors = teams, roster, priors
        self.season_players = season_players or {}
        self.a = self.h = 0
        self.p = self.p0 = self._win(0, 0, 0, 1)
        self.players = {}
        self.team = {side: dict(fgm=0, fga=0, tpm=0, tpa=0, last_fg=0, misses=0, last_score=0) for side in ('away', 'home')}
        self.scores = []  # (t, side, points)
        self.low = {'away': self._side_p('away'), 'home': self._side_p('home')}
        self.low_said = dict(self.low)
        self.run = dict(side=None, points=0, start_t=0, start_p=None, called=0)
        self.lead, self.lead_changes = None, 0
        self.biggest_swing = 0.0
        self.milestones, self.double_doubles = set(), set()
        self.last_break = dict(t=0, a=0, h=0)
        self.last_run = None  # (side, start seconds) of the run the last break mentioned
        self.summarized = set()  # periods with an end-of-period comment
        self.extra = {side: dict(pot=0, sc=0, rim=0, oreb=0, to=0) for side in ('away', 'home')}
        self.three_streak = {'away': 0, 'home': 0}
        self.hot = {}  # player id -> made shots in a row
        self.largest = {'away': 0, 'home': 0}
        self.largest_said = {'away': 0, 'home': 0}
        self.started = False
        self.comments = []

    # --- numbers -----------------------------------------------------------------------------------------------
    def _win(self, a, h, t, period, ball=None):
        if not all(self.priors):
            return None
        try:
            return away_win_probability(self.priors[0], self.priors[1], a, h, t, period, ball=ball)
        except (ValueError, KeyError, TypeError, ZeroDivisionError):
            return None

    def _side_p(self, side, p=None):
        p = self.p if p is None else p
        return None if p is None else (p if side == 'away' else 1 - p)

    def name(self, side):
        return self.teams.get(side, {}).get('name') or side

    def names(self, side):
        return possessive(self.name(side))

    def person(self, pid):
        return self.players.setdefault(pid, dict(pts=0, fgm=0, fga=0, tpm=0, tpa=0, ftm=0, fta=0, reb=0, ast=0, pf=0, stl=0, blk=0))

    def player_name(self, pid):
        return (self.roster.get(pid) or {}).get('name')

    def top_scorer(self, side=None):
        rows = [(stats['pts'], pid) for pid, stats in self.players.items()
                if self.player_name(pid) and (side is None or (self.roster.get(pid) or {}).get('side') == side)]
        return max(rows, default=(0, None))

    def score_line(self):
        if self.a == self.h:
            return f'tied at {self.a}'
        side = 'away' if self.a > self.h else 'home'
        return f"{self.name(side)} {max(self.a, self.h)}-{min(self.a, self.h)}"

    def say(self, event, kind, text, side=None, **extra):
        self.comments.append(dict(id=f"{event['id']}-{kind}", play=event['id'], w=event['w'], t=event['t'], period=event['period'],
                                  clock=event['clock'], kind=kind, side=side, text=text, a=self.a, h=self.h,
                                  p=None if self.p is None else round(self.p, 4), **extra))

    def best_run(self, now):
        """The most lopsided recent stretch: ``(side, for, against, seconds)`` with 10+ points and a margin of 8+."""
        best, tally = None, {'away': 0, 'home': 0}
        for t, side, points in reversed(self.scores):
            if now - t > RUN_WINDOW:
                break
            tally[side] += points
            for runner in ('away', 'home'):
                got, gave = tally[runner], tally[_other(runner)]
                if got >= 10 and got - gave >= 8 and gave * 4 <= got and (best is None or got - gave >= best[1] - best[2]):
                    best = (runner, got, gave, now - t)
        return best

    # --- the walk ----------------------------------------------------------------------------------------------
    def play(self, event):
        if not self.started:
            self.started = True
            if self.p0 is not None:
                favorite = 'away' if self.p0 >= 0.5 else 'home'
                # The priors start from the betting line when one is stored (``market_anchor``); say whose number it is.
                source = ("The pregame betting line" if any((prior or {}).get('market_anchored') for prior in self.priors)
                          else "Courtside's pregame forecast")
                self.say(event, 'tipoff', f"Tipoff. {source} had {self.name(favorite)} at "
                                          f"{_pct(self._side_p(favorite, self.p0))} to win.", side=favorite)
            else:
                self.say(event, 'tipoff', f"Tipoff: {self.name('away')} at {self.name('home')}.")
        kind = event['kind']
        stats = self.person(event['by']) if event['by'] else None
        side = event['side'] or (self.roster.get(event['by']) or {}).get('side')
        if side:
            extra = self.extra[side]
            extra['pot'] += event.get('pot', 0)
            extra['sc'] += event.get('sc', 0)
            extra['rim'] += event['value'] if event.get('rim') and event['made'] else 0
            extra['oreb'] += 1 if event.get('oreb') else 0
            extra['to'] += 1 if kind == 'to' else 0
        if kind == 'foul' and side and event.get('tf') in (BONUS, DOUBLE_BONUS):
            self._bonus(event, side)
        if kind == 'shot' and side:
            self._shot(event, side, stats)
        elif kind == 'ft' and stats:
            stats['fta'] += 1
            stats['ftm'] += 1 if event['made'] else 0
        elif kind == 'reb' and stats:
            stats['reb'] += 1
            self._double_double(event, event['by'])
        elif kind in ('stl', 'blk') and stats:
            stats[kind] += 1
        elif kind == 'foul' and stats:
            self._foul(event, event['by'], stats)
        if event['ast'] and event['made']:
            self.person(event['ast'])['ast'] += 1
        if (event['a'], event['h']) != (self.a, self.h):
            self._score(event, side)
        if kind == 'timeout':
            self._break(event, caller=event['side'] if event['side'] else None)
        elif kind == 'period_end':
            self._period_end(event)

    def _shot(self, event, side, stats):
        team = self.team[side]
        team['fga'] += 1
        team['tpa'] += 1 if event['three'] else 0
        if stats is not None:
            stats['fga'] += 1
            stats['tpa'] += 1 if event['three'] else 0
        pid = event['by']
        if event['three']:
            self.three_streak[side] = self.three_streak[side] + 1 if event['made'] else 0
        if pid:
            self.hot[pid] = self.hot.get(pid, 0) + 1 if event['made'] else 0
        if event['made']:
            gap = event['t'] - team['last_fg']
            if gap >= DROUGHT_SECONDS and team['fga'] > 1 and self.started:
                misses = f" after {team['misses']} straight misses" if team['misses'] >= 4 else ''
                self.say(event, 'drought', f"{self.name(side)} ends a {clock_text(gap)} field-goal drought{misses}.", side=side)
            team['fgm'] += 1
            team['tpm'] += 1 if event['three'] else 0
            team['last_fg'], team['misses'] = event['t'], 0
            if event['three'] and self.three_streak[side] in (3, 5, 7):
                self.say(event, 'threes', f"That's {self.three_streak[side]} straight made threes for {self.name(side)}.", side=side)
            name = self.player_name(pid) if pid else None
            if name and self.hot[pid] in (4, 6, 8):
                self.say(event, 'hot', f"{name} has made {self.hot[pid]} straight shots.", side=side, player=pid)
            if stats is not None:
                stats['fgm'] += 1
                stats['tpm'] += 1 if event['three'] else 0
        else:
            team['misses'] += 1

    def _score(self, event, side):
        da, dh = event['a'] - self.a, event['h'] - self.h
        before = self.p
        self.a, self.h = event['a'], event['h']
        self.p = self._win(self.a, self.h, event['t'], event['period'], event.get('ball') or 'loose')
        if da < 0 or dh < 0:
            return  # A score correction: take the new numbers without comment.
        scorer = 'away' if da > dh else 'home'
        points = da if scorer == 'away' else dh
        self.scores.append((event['t'], scorer, points))
        self.team[scorer]['last_score'] = event['t']
        for s in ('away', 'home'):
            value = self._side_p(s)
            if value is not None and (self.low[s] is None or value < self.low[s]):
                self.low[s] = value
        if event['by'] and event['made'] and (self.roster.get(event['by']) or {}).get('side') == scorer:
            stats = self.person(event['by'])
            stats['pts'] += points
            self._milestone(event, event['by'], stats, points, scorer)
        self._run(event, scorer, points, before)
        self._swing(event, scorer, points, before)
        self._lead(event)
        self._largest_lead(event)

    def _milestone(self, event, pid, stats, points, side):
        name = self.player_name(pid)
        crossed = [m for m in MILESTONES if stats['pts'] - points < m <= stats['pts']]
        if not name or not crossed or (pid, crossed[-1]) in self.milestones:
            return
        if crossed[-1] == MILESTONES[0] and self.top_scorer(side)[1] != pid:
            return  # Ten points is only news for the team's leading scorer.
        self.milestones.add((pid, crossed[-1]))
        shooting = f"{stats['fgm']}-{stats['fga']} from the field" + (f", {stats['tpm']} of {stats['tpa']} from three" if stats['tpm'] else '')
        what = {1: 'That free throw', 2: 'That bucket', 3: 'That three'}.get(points, 'That')
        text = f"{what} makes it {stats['pts']} for {name} ({shooting})." if points == 1 else \
            f"That's {points} of {possessive(name)} {stats['pts']} points so far ({shooting})."
        top_pts, top_id = self.top_scorer()
        if top_id == pid and stats['pts'] >= 15:
            text += ' Nobody in the game has more.'
        text += self._season_note(pid, stats['pts'])
        self.say(event, 'milestone', text, side=side, player=pid)
        self._double_double(event, pid)

    def _season_note(self, pid, points):
        """How tonight compares with the player's season (games before this one only)."""
        season = self.season_players.get(pid)
        if not season or season.get('games', 0) < 2:
            return ''
        if points > season['high']:
            return f" That's a new season high (previous best {season['high']})."
        if points == season['high']:
            return " That ties the season high."
        if points >= season['high'] - 3:
            return f" Season high: {season['high']}."
        if points >= season['ppg'] + 4:
            return f" Season average: {season['ppg']}."
        return ''

    def _double_double(self, event, pid):
        stats = self.players.get(pid)
        name = self.player_name(pid)
        if not stats or not name or pid in self.double_doubles:
            return
        tens = [label for label, key in (('points', 'pts'), ('rebounds', 'reb'), ('assists', 'ast')) if stats[key] >= 10]
        if len(tens) >= 2:
            self.double_doubles.add(pid)
            detail = ', '.join(f"{stats[key]} {label}" for label, key in (('points', 'pts'), ('rebounds', 'reb'), ('assists', 'ast'))
                               if stats[key] >= 10)
            self.say(event, 'double_double', f"Double-double for {name}: {detail}.",
                     side=(self.roster.get(pid) or {}).get('side'), player=pid)

    def _run(self, event, scorer, points, before):
        run = self.run
        if run['side'] == scorer:
            run['points'] += points
        else:
            run.update(side=scorer, points=points, start_t=event['t'] - 1, start_p=self._side_p(scorer, before), called=0)
        due = RUN_FIRST if not run['called'] else run['called'] + RUN_STEP
        if run['points'] < due:
            return
        run['called'] = run['points']
        other = _other(scorer)
        quiet = event['t'] - self.team[other]['last_score'] if self.team[other]['last_score'] or event['t'] > 60 else 0
        text = f"{run['points']}-0 run for {self.name(scorer)}"
        text += f", and {self.name(other)} hasn't scored in {clock_text(quiet)}." if quiet >= 90 else '.'
        now_p = self._side_p(scorer)
        if now_p is not None and run['start_p'] is not None and abs(now_p - run['start_p']) >= 0.05:
            text += f" {self.names(scorer)} win probability has gone from {_pct(run['start_p'])} to {_pct(now_p)} during it."
        self.say(event, 'run', text, side=scorer)

    def _swing(self, event, scorer, points, before):
        if before is None or self.p is None or event['t'] < 300:
            return
        old, new = self._side_p(scorer, before), self._side_p(scorer)
        move = new - old
        if move < SWING_MIN or move <= self.biggest_swing:
            return
        self.biggest_swing = move
        what = {1: 'That free throw', 2: 'That basket', 3: 'That three'}.get(points, 'That play')
        self.say(event, 'swing', f"{what} moved {self.names(scorer)} win probability from {_pct(old)} to {_pct(new)}, "
                                 f"the biggest single-play swing of the game so far.", side=scorer)

    def _lead(self, event):
        lead = None if self.a == self.h else ('away' if self.a > self.h else 'home')
        late = event['t'] >= CLUTCH_SECONDS and event['period'] >= 2
        if lead and self.lead and lead != self.lead:
            self.lead_changes += 1
            if late:
                p = self._side_p(lead)
                tail = f" Courtside now has them at {_pct(p)}." if p is not None else ''
                self.say(event, 'lead', f"{self.name(lead)} takes the lead, {max(self.a, self.h)}-{min(self.a, self.h)}, with "
                                        f"{event['clock']} left in the {period_name(event['period'])}. That's lead change "
                                        f"No. {self.lead_changes}.{tail}", side=lead)
        elif lead is None and self.lead and late:
            self.say(event, 'tie', f"Tied at {self.a} with {event['clock']} left in the {period_name(event['period'])}.")
        if lead or self.lead is None:
            self.lead = lead or self.lead

    def _largest_lead(self, event):
        if self.a == self.h:
            return
        side = 'away' if self.a > self.h else 'home'
        margin = abs(self.a - self.h)
        if margin <= self.largest[side]:
            return
        self.largest[side] = margin
        step = next((m for m in (25, 20, 15, 10) if margin >= m), None)
        if step and step > self.largest_said[side]:
            self.largest_said[side] = step
            self.say(event, 'lead_size', f"{self.names(side)} lead is up to {margin}, its largest of the game.", side=side)

    def _bonus(self, event, side):
        other = _other(side)
        fouls = event['tf']
        left = HALF - (event['t'] % HALF) if event['period'] <= 2 and event['t'] % HALF else None
        when = f" with {clock_text(left)} left in the {period_name(event['period'])}" if left else ''
        if fouls == BONUS:
            text = f"That's {self.names(side)} 7th team foul{when}: {self.name(other)} is in the bonus (one-and-one)."
        else:
            text = f"{self.names(side)} 10th team foul{when} puts {self.name(other)} in the double bonus: two shots on every foul."
        self.say(event, 'bonus', text, side=other)

    def recap(self):
        """Possession stats both teams so far: points off turnovers, second-chance and at-the-rim points."""
        a, h = self.extra['away'], self.extra['home']
        parts = []
        for label, key in (('Points off turnovers', 'pot'), ('Second-chance points', 'sc'), ('Points at the rim', 'rim')):
            if a[key] or h[key]:
                parts.append(f"{label}: {self.name('away')} {a[key]}, {self.name('home')} {h[key]}.")
        return parts

    def _foul(self, event, pid, stats):
        stats['pf'] += 1
        name, fouls = self.player_name(pid), stats['pf']
        if not name:
            return
        seconds_left = HALF - (event['t'] % HALF) if event['period'] <= 2 else None
        early = event['period'] == 1 and seconds_left is not None and seconds_left > 600
        side = (self.roster.get(pid) or {}).get('side')
        if fouls >= 5:
            self.say(event, 'fouls', f"{name} has fouled out, finishing with {stats['pts']} points.", side=side, player=pid)
        elif fouls == 4 or (fouls == 3 and event['period'] == 1) or (fouls == 2 and early):
            self.say(event, 'fouls', f"Foul No. {fouls} on {name} with {event['clock']} left in the "
                                     f"{period_name(event['period'])}.", side=side, player=pid)

    def _drought(self, now):
        lines = []
        for side in ('away', 'home'):
            team = self.team[side]
            gap = now - team['last_fg']
            if gap >= DROUGHT_SECONDS and team['fga']:
                misses = f" ({team['misses']} straight misses)" if team['misses'] >= 4 else ''
                lines.append(f"{self.name(side)} hasn't made a field goal in {clock_text(gap)}{misses}.")
        return lines

    def _win_line(self):
        if self.p is None:
            return None
        trailing = 'away' if self.p < 0.5 else 'home'
        value = self._side_p(trailing)
        low = self.low[trailing]
        if low is not None and value <= low + 1e-9 and value < 0.35 and (self.low_said[trailing] is None or value < self.low_said[trailing] - 0.03):
            self.low_said[trailing] = value
            return f"{self.names(trailing)} win probability is at {_pct(value)}, its lowest of the game."
        leader = _other(trailing)
        return f"Courtside has {self.name(leader)} at {_pct(self._side_p(leader))} to win."

    def _projection(self, event):
        """Current score plus each team's expected remaining points, from the same model as win probability."""
        if not all(self.priors) or event['t'] < 300 or event['period'] > 2:
            return None
        from modeling.win_probability import _remaining
        played, left = event['t'] / (2 * HALF), max(0, 2 * HALF - event['t']) / (2 * HALF)
        try:
            a = self.a + _remaining(self.priors[0], self.a, played, left)[0]
            h = self.h + _remaining(self.priors[1], self.h, played, left)[0]
        except (ValueError, KeyError, TypeError, ZeroDivisionError):
            return None
        a, h = round(a), round(h)
        if a == h:
            return f"Projected final: tied at {a}."
        return f"Projected final: {self.name('away')} {a}, {self.name('home')} {h}."

    def _break(self, event, caller):
        if self.comments and self.comments[-1]['kind'] == 'break' and self.comments[-1]['t'] == event['t'] \
                and (self.comments[-1]['a'], self.comments[-1]['h']) == (self.a, self.h):
            return  # A team timeout and a media timeout at the same stoppage: one comment.
        who = f"{self.name(caller)} calls timeout" if caller else 'Media timeout'
        parts = [f"{who}, {self.score_line()}."]
        run = self.best_run(event['t'])
        if run:
            runner, got, gave, seconds = run
            start = event['t'] - seconds
            continuing = self.last_run and self.last_run[0] == runner and start <= self.last_run[1] + 30
            parts.append(f"{self.names(runner)} run is up to {got}-{gave} over {clock_text(seconds)}." if continuing else
                         f"That's a {got}-{gave} run by {self.name(runner)} over the last {clock_text(seconds)}.")
            self.last_run = (runner, start)
        else:
            da, dh = self.a - self.last_break['a'], self.h - self.last_break['h']
            if da != dh and event['t'] - self.last_break['t'] >= 120:
                side = 'away' if da > dh else 'home'
                parts.append(f"{self.name(side)} won the stretch since the last break {max(da, dh)}-{min(da, dh)}.")
        parts += self._drought(event['t'])[:1]
        projection = self._projection(event)
        if projection:
            parts.append(projection)
        line = self._win_line()
        if line:
            parts.append(line)
        self.say(event, 'break', ' '.join(parts), side=caller)
        self.last_break = dict(t=event['t'], a=self.a, h=self.h)

    def _period_end(self, event):
        period = event['period']
        if period in self.summarized:
            return  # ESPN logs "End of 2nd half" and then "End of Game".
        self.summarized.add(period)
        final = self.a != self.h and period >= 2
        if period == 1:
            head = f"Halftime: {self.score_line()}."
        elif final:
            winner = 'away' if self.a > self.h else 'home'
            head = f"Final: {self.name(winner)} wins {max(self.a, self.h)}-{min(self.a, self.h)}."
            low = self.low[winner]
            if low is not None and low < 0.3:
                head += f" {self.names(winner)} win probability bottomed out at {_pct(low)}."
        else:
            head = f"End of the {period_name(period)}: {self.score_line()}. We're going to overtime."
        parts = [head]
        for side in ('away', 'home'):
            pts, pid = self.top_scorer(side)
            if pid and pts:
                stats = self.players[pid]
                parts.append(f"{self.player_name(pid)} leads {self.name(side)} with {pts} ({stats['fgm']}-{stats['fga']} FG).")
        parts += self.recap()[:2]
        if not final:
            shooting = [f"{self.name(side)} {round(100 * t['fgm'] / t['fga'])}%" for side, t in self.team.items() if t['fga']]
            if shooting:
                parts.append('From the field: ' + ', '.join(shooting) + '.')
            if self.p is not None and self.p0 is not None:
                leader = 'away' if self.p >= 0.5 else 'home'
                parts.append(f"Courtside has {self.name(leader)} at {_pct(self._side_p(leader))} to win "
                             f"({_pct(self._side_p(leader, self.p0))} at tipoff).")
        self.say(event, 'final' if final else 'period', ' '.join(parts))
        self.last_break = dict(t=event['t'], a=self.a, h=self.h)


def watch_feed(context, away_team, home_team, prediction=None, season=None, setting=None):
    """The companion panel's JSON: teams, roster, the timeline (oldest first) and Pivot's comments.

    ``setting`` (``utility.game_context.setting_items``) adds "The setting" beside the keys: the line, the trip, the
    whistle.
    """
    payload, mapped = context['payload'], context['mapped']
    teams, side_of = _teams(payload, mapped, away_team, home_team)
    _players(payload, teams, side_of)
    roster = {player['id']: dict(name=player['name'], short=player.get('short') or player['name'], side=side,
                                 jersey=player.get('jersey'), headshot=player.get('headshot'))
              for side, team in teams.items() for player in team.get('players') or [] if player.get('id')}
    espn_away = mapped['homeaway'].get(away_team) == 'away'
    events = timeline(payload, espn_away, side_of)
    priors = (prediction.get(away_team), prediction.get(home_team)) if prediction else (None, None)
    narrator = Narrator({side: dict(name=team['name']) for side, team in teams.items()}, roster, priors,
                        (season or {}).get('players'))
    win = []
    for event in events:
        narrator.play(event)
        win.append(None if narrator.p is None else round(narrator.p, 4))
    for event, p in zip(events, win):
        event['p'] = p
    names = {side: (teams.get(side) or {}).get('name') or side for side in ('away', 'home')}
    snaps = _snapshots(payload, mapped, away_team, home_team, roster)
    keys = _keys(season, names)
    comments = (narrator.comments + _insight_comments(payload, mapped, away_team, home_team, roster, events, win, season or {}, names)
                + _key_comments(keys, events, win, names) + _setting_comment(setting, events, win))
    comments.sort(key=lambda comment: comment['w'])
    slim_teams = {side: {key: team.get(key) for key in ('name', 'abbreviation', 'color', 'alternate_color', 'logo', 'record')}
                  for side, team in teams.items()}
    return dict(
        status=_status(payload, context['live']), live=context['live'], espn_event_id=context['event_id'],
        teams=slim_teams, roster=roster, events=events, comments=comments, snapshots=snaps, season=season, keys=keys,
        pregame=None if narrator.p0 is None else round(narrator.p0, 4),
        tipoff=events[0]['w'] if events else None, latest=events[-1]['w'] if events else None)


def _snapshots(payload, mapped, away_team, home_team, roster):
    """Booklet-style analytics at each checkpoint (see ``utility.pivot_analytics``); empty if the engine can't parse."""
    from utility.pivot_analytics import snapshots
    try:
        return snapshots(payload, {str(k): v for k, v in (mapped.get('ids') or {}).items()}, away_team, home_team, roster)
    except Exception:  # noqa: BLE001 - analytics are extra; the feed must still load
        import logging
        logging.getLogger(__name__).exception('Pivot analytics snapshots failed')
        return []


def _insight_comments(payload, mapped, away_team, home_team, roster, events, win, season, names):
    """Analytics notes tied to the play they explain (``utility.pivot_insights``), placed at that play."""
    from utility.pivot_insights import live_insights
    try:
        notes = live_insights(payload, {str(k): v for k, v in (mapped.get('ids') or {}).items()}, away_team, home_team,
                              roster, season, names)
    except Exception:  # noqa: BLE001 - analytics are extra; the feed must still load
        import logging
        logging.getLogger(__name__).exception('Pivot insights failed')
        return []
    by_id = {event['id']: (event, p) for event, p in zip(events, win)}
    out = []
    for number, note in enumerate(notes):
        if note['play'] not in by_id:
            continue
        event, p = by_id[note['play']]
        out.append(dict(id=f"{event['id']}-insight-{number}", play=event['id'], w=event['w'], t=event['t'], period=event['period'],
                        clock=event['clock'], kind='insight', topic=note['kind'], side=note['side'], text=note['text'],
                        a=event['a'], h=event['h'], p=p))
    return out


def _keys(season, names):
    from utility.pivot_analytics import keys_to_game
    try:
        return keys_to_game(season, names) if season else {}
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return {}


def _key_comments(keys, events, win, names):
    """Keys to the game for each team. They come from season numbers before the game, so they're ``pregame``: shown
    from the moment Pivot opens, before tipoff and wherever your playhead is, at the start of the feed."""
    if not events:
        return []
    first = events[0]
    return pregame_keys(keys, names, play=first['id'], w=first['w'], t=first['t'], period=first['period'],
                        clock=first['clock'], a=first['a'], h=first['h'], p=win[0] if win else None)


def _setting_comment(items, events, win):
    if not items or not events:
        return []
    first = events[0]
    return [setting_comment(items, play=first['id'], w=first['w'], t=first['t'], period=first['period'],
                            clock=first['clock'], a=first['a'], h=first['h'], p=win[0] if win else None)]


def setting_comment(items, play='pregame', **at):
    """"The setting" (``kind='setting'``, ``pregame``): game-level context, anchored like the keys."""
    at = dict(dict(w=None, t=0, period=1, clock='20:00', a=0, h=0, p=None), **at)
    return dict(id=f'{play}-setting', play=play, kind='setting', side=None, text='The setting', items=list(items),
                pregame=True, **at)


def pregame_keys(keys, names, play='pregame', **at):
    """The keys as Pivot comments (``kind='keys'``, ``pregame``), anchored at ``play`` (the tip, once there is one)."""
    at = dict(dict(w=None, t=0, period=1, clock='20:00', a=0, h=0, p=None), **at)
    return [dict(id=f"{play}-keys-{side}", play=play, kind='keys', side=side, text=f"Keys for {names[side]}",
                 items=keys[side], pregame=True, **at)
            for side in ('away', 'home') if keys.get(side)]


def pregame_context(context, away_team, home_team):
    """Before tipoff: the team names Pivot will use, ESPN's team ids and whatever roster ESPN lists yet."""
    names, espn_sides, roster = {'away': away_team, 'home': home_team}, {}, {}
    if context:
        teams, side_of = _teams(context['payload'], context['mapped'], away_team, home_team)
        _players(context['payload'], teams, side_of)
        names = {side: (teams.get(side) or {}).get('name') or names[side] for side in ('away', 'home')}
        espn_sides = context['mapped'].get('ids') or {}
        roster = {player['id']: dict(name=player['name'], side=side) for side, team in teams.items()
                  for player in team.get('players') or [] if player.get('id')}
    return names, espn_sides, roster
