"""Watch with Pivot: analytics in the stream, tied to the play they explain.

Each note is triggered by the kind of play it's about and always measures the game so far against a baseline
(the team's or player's season before tonight, or a typical Division I rate), so it says something a box score
can't:

* a three, made or missed: three-point shooting against season, in points above or below expectation;
* a corner three: corner shooting, or how many threes come from the corner, against Division I (from ESPN's shot
  locations, when this game's check out);
* a free throw trip: the same at the line;
* a turnover: turnover rate against season, and the opponent's points off them;
* an offensive rebound: offensive rebound rate against season, and second-chance points;
* a shot at the rim: finishing at the rim against the typical rate;
* a player's basket: scoring efficiency (true shooting) against the player's season;
* a timeout after a run: what happened inside the run (the other team's shooting and turnovers during it);
* halftime: which of the four factors the half turned on;
* background (``utility.pivot_background``), each fact said once: who a player is the first time they do something
  (a transfer and from where, a freshman's recruiting rank, last season's line); what changed since last season (a
  player's three-point shooting or scoring, a team's); and national and conference ranks when the play shows them
  off (a steal by a top defense, a three by a top shooting team, a basket by a conference scoring leader).

Notes come about one every three plays or every minute of game time, whichever is sooner, when there's something
worth saying; runs, streaks and halftime don't wait.

The walk is incremental and only ever looks at plays already reached, so nothing leaks from later in the game.
Each kind has a cooldown per team (in game seconds) so the stream gets a note every minute or two, not every play.
"""
from utility.analytics.pbp import parse
from utility.analytics.possessions import split

TYPICAL_RIM = 0.60
# Division I, from ESPN's shot locations (1,685 games, 2025-27): corner threes go in 34.7% of the time, above the
# break 32.1%; 20.5% of threes come from the corner.
TYPICAL_CORNER, TYPICAL_ABOVE_BREAK, TYPICAL_CORNER_SHARE = 0.347, 0.321, 0.205
CORNER_NOTES = 2  # per team per game: after that the corner has been covered
COOLDOWN = dict(average=0, bio=0, trend=60, rank=60, corner=200, three=150, ft=180, tov=180, orb=180, rim=240, player=300, assists=240,
                ftr=240, run=0, half=0, lineup=150, share=240, pace=600, streak=0)
# One note per play, the most telling one. Higher priority wins; low-priority notes also need more room.
PRIORITY = dict(average=1, bio=1, trend=2, rank=2, corner=2, run=5, half=5, streak=4, lineup=3, share=3, pace=3, player=2, three=2, tov=2, orb=2, rim=1, ft=1, assists=0, ftr=0)
# Pacing: a note waits for three plays and 5 game seconds since the last one, or a full minute; runs, streaks and
# halftime (priority 4+) don't wait.
PLAYS_BETWEEN, MIN_SECONDS, MAX_SECONDS = 3, 5, 60
CLASS = {'FR': 'freshman', 'SO': 'sophomore', 'JR': 'junior', 'SR': 'senior', 'GR': 'graduate student'}
RUN_WINDOW = 360


def _pct(value):
    return f'{round(100 * value)}%'


def _possessive(name):
    return f"{name}'" if name.endswith('s') else f"{name}'s"


possessive = _possessive
MIN_TEAM_GAMES = 3


def _also(line):
    """', 7.1 rebounds' or ', 5.2 assists' when that's the player's other big number."""
    if (line.get('rpg') or 0) >= 6:
        return f" and {line['rpg']} rebounds"
    if (line.get('apg') or 0) >= 4:
        return f" and {line['apg']} assists"
    return ''


def _best(rank):
    return 'the best' if rank == 1 else f'the {_ordinal(rank)} best'


def _in_conference(rank, conference):
    if not rank or not conference:
        return ''
    return f" and {_best(rank)} in the {conference}"


def _where(national, conference, name, peers):
    """'2nd in the Big East and 31st nationally' (the conference rank leads when it's the better story)."""
    parts = []
    if conference and name and peers >= 2:
        parts.append(f"{_ordinal(conference)} in the {name}")
    if national <= 100 or not parts:
        parts.append(f"{_ordinal(national)} nationally")
    return ' and '.join(parts)


def _ordinal(n):
    suffix = 'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f'{n}{suffix}'


def _blank():
    return dict(pts=0, fgm=0, fga=0, tpm=0, tpa=0, ftm=0, fta=0, orb=0, drb=0, tov=0, rim_m=0, rim_a=0, poss=0, pot=0, sc=0, ast=0,
                corner_m=0, corner_a=0, above_m=0, above_a=0)


class Insights:
    def __init__(self, away, home, names, season):
        self.teams = {away: 'away', home: 'home'}
        self.other = {away: home, home: away}
        self.names = names  # side -> display name
        self.season = season or {}
        self.line = {away: _blank(), home: _blank()}
        self.players = {}
        self.last = {}  # (kind, team or player) -> game seconds last said
        self.said_value = {}  # (kind, team) -> the number last said, so a note needs news to repeat
        self.out = []
        self.pending = []
        self.last_note = None
        self.plays, self.last_note_play = 0, None
        self.once = set()  # background facts already said
        self.box = {}  # player id -> points, rebounds and assists tonight (for passing season averages)
        self.units = {}  # (team, five ids) -> {pf, pa, seconds}
        self.on_floor = {}  # team -> five ids now on the floor
        self.pace_side = None

    # --- helpers ----------------------------------------------------------------------------------------------
    def side(self, team):
        return self.teams.get(team)

    def name(self, team):
        return self.names[self.side(team)]

    def base(self, team, key):
        teams = self.season.get('teams') or {}
        row = teams.get(self.side(team)) or {}
        return (row.get('offense') or {}).get(key) if row.get('games', 0) >= 2 else None

    def ready(self, kind, who, now):
        last = self.last.get((kind, who))
        return last is None or now - last >= COOLDOWN[kind]

    def news(self, kind, who, value, step):
        """A rate note repeats only once the rate has moved by ``step`` since it was last said."""
        last = self.said_value.get((kind, who))
        return last is None or abs(value - last) >= step

    def say(self, event, kind, who, text, team=None, value=None, fact=None):
        """Offer a note for this play; ``flush`` keeps the best one. A ``fact`` is said once a game."""
        if fact is not None and fact in self.once:
            return
        self.pending.append(dict(event=event, kind=kind, who=who, text=text, team=team, value=value, fact=fact))

    def flush(self):
        if not self.pending:
            return
        best = max(self.pending, key=lambda note: PRIORITY[note['kind']])
        self.pending = []
        now, priority = best['event']['elapsed'], PRIORITY[best['kind']]
        if self.last_note is not None and priority < 4:
            seconds, plays = now - self.last_note, self.plays - self.last_note_play
            if not ((plays >= PLAYS_BETWEEN and seconds >= MIN_SECONDS) or seconds >= MAX_SECONDS):
                return
        if best.get('fact'):
            self.once.add(best['fact'])
        self.last_note, self.last_note_play = now, self.plays
        self.last[(best['kind'], best['who'])] = now
        if best['value'] is not None:
            self.said_value[(best['kind'], best['who'])] = best['value']
        team = best['team']
        self.out.append(dict(play=best['event']['id'], key=f"{best['kind']}:{best['who']}", kind=best['kind'],
                             side=self.side(team) if team else None, text=best['text']))

    # --- the walk ---------------------------------------------------------------------------------------------
    def run(self, events, possessions, roster, stints=None, unreliable=()):
        self.roster, self.stints, self.unreliable = roster, stints or [], set(unreliable)
        current, previous_t = None, 0.0
        ends = {}
        for possession in possessions:
            if possession.get('end_index') is not None:
                ends.setdefault(possession['end_index'], []).append(possession)
        history = []  # (elapsed, team, points, event)
        for index, event in enumerate(events):
            # Time on the floor goes to whichever units were out there since the last play.
            if current is not None:
                for team_name, five in self.on_floor.items():
                    self.unit(team_name, five)['seconds'] += max(0, event['elapsed'] - previous_t)
            previous_t = event['elapsed']
            if event.get('stint') is not None and event['stint'] != current:
                current = event['stint']
                self.check_in(event, current)
            if not str(event['kind']).startswith('sub'):
                self.plays += 1
            team = event.get('team')
            mine = self.line.get(team)
            if mine is not None:
                self.count(event, team, mine, history)
                if event['kind'] in ('shot', 'ft') and event.get('points'):
                    self.unit_score(team, event['points'])
            for possession in ends.get(index, []):
                line = self.line.get(possession['offense'])
                if line is not None:
                    line['poss'] += 1
                    line['sc'] += possession.get('second_chance_points') or 0
                    if possession.get('start_kind') in ('live_turnover', 'dead_turnover'):
                        line['pot'] += possession['points']
            if mine is not None:
                self.react(event, team, roster)
            if not self.pending and team in self.line:
                self.filler(event, team, roster)
            if event['kind'] == 'timeout':
                self.run_anatomy(event, events, index, history)
                self.pace(event)
            elif event['kind'] == 'period_end' and event['period'] == 1:
                self.halftime(event)
            self.flush()
        return self.out

    def player(self, pid):
        return self.players.setdefault(pid, dict(pts=0, fga=0, fta=0, said=0, ast_pts=0, three_misses=0, three_made=False))

    def count(self, event, team, line, history):
        kind = event['kind']
        player = self.player(event.get('player')) if event.get('player') else None
        if kind == 'shot':
            line['fga'] += 1
            line['tpa'] += event['value'] == 3
            rim = event.get('zone') == 'rim' or (event.get('zone') in (None, 'two_unknown') and event.get('shot_type') in ('dunk', 'layup', 'tip'))
            line['rim_a'] += rim
            spot = {'corner_three': 'corner', 'above_break_three': 'above'}.get(event.get('zone'))
            if spot:
                line[f'{spot}_a'] += 1
                line[f'{spot}_m'] += 1 if event['made'] else 0
            if player:
                player['fga'] += 1
            if event['made']:
                line['fgm'] += 1
                line['tpm'] += event['value'] == 3
                line['rim_m'] += rim
                line['ast'] += 1 if event.get('assist') else 0
                if event.get('assist'):
                    self.player(event['assist'])['ast_pts'] += event['value']
        elif kind == 'ft':
            line['fta'] += 1
            line['ftm'] += 1 if event['made'] else 0
            if player:
                player['fta'] += 1
        elif kind == 'rebound' and event.get('offensive') is not None:
            line['orb' if event['offensive'] else 'drb'] += 1
        elif kind == 'turnover':
            line['tov'] += 1
        if kind in ('shot', 'ft') and event.get('points'):
            line['pts'] += event['points']
            if player:
                player['pts'] += event['points']
            history.append((event['elapsed'], team, event['points'], event))

    def react(self, event, team, roster):
        kind, now, line = event['kind'], event['elapsed'], self.line[team]
        opponent = self.line[self.other[team]]
        if kind == 'shot' and event['value'] == 3:
            self.three(event, team, line, now)
        if kind == 'shot' and event.get('zone') == 'corner_three':
            self.corner(event, team, line, now)
        if kind == 'ft':
            trip = event.get('trip') or (1, 1)
            if trip[0] == trip[1]:
                self.free_throws(event, team, line, now)
            if trip[0] == 1:
                self.free_throw_rate(event, team, line, opponent, now)
        if kind == 'turnover':
            self.turnovers(event, team, line, opponent, now)
        if kind == 'rebound' and event.get('offensive'):
            self.offensive_rebounds(event, team, line, opponent, now)
        if kind == 'shot' and line['rim_a'] and (event.get('zone') == 'rim' or event.get('shot_type') in ('dunk', 'layup', 'tip')):
            self.rim(event, team, line, now)
        if kind == 'shot' and event['value'] == 3 and event.get('player'):
            self.streak(event, team, roster)
        if kind in ('shot', 'ft') and event['made'] and event.get('player'):
            self.share(event, team, roster, now)
        if kind in ('shot', 'ft') and event.get('points') and team in self.on_floor:
            self.lineup_now(event, team, now)
        if kind == 'shot' and event['made'] and event.get('player'):
            self.scorer(event, team, roster, now)
        if kind == 'shot' and event['made'] and event.get('assist'):
            self.assists(event, team, line, now)
        self.background(event, team, roster, now)

    # --- triggers ---------------------------------------------------------------------------------------------
    def three(self, event, team, line, now):
        usual = self.base(team, 'three_pct')
        if usual is None or line['tpa'] < 8 or not self.ready('three', team, now):
            return
        points = 3 * (line['tpm'] - line['tpa'] * usual)
        if abs(points) < 6 or not self.news('three', team, points, 3):
            return
        direction = 'above' if points > 0 else 'below'
        self.say(event, 'three', team, f"{self.name(team)} is {line['tpm']} of {line['tpa']} from three ({_pct(line['tpm'] / line['tpa'])}) "
                                       f"against {_pct(usual)} this season: about {abs(round(points))} points {direction} its usual shooting.",
                 team, points)

    def corner(self, event, team, line, now):
        """Corner threes: hot or cold from there against Division I, or a share of threes far from the usual fifth
        (which says as much about the other team's defense)."""
        made, tries = line['corner_m'], line['corner_a']
        said = sum(1 for note in self.out if note['key'] == f'corner:{team}')
        if tries < 4 or said >= CORNER_NOTES or not self.ready('corner', team, now):
            return
        points = 3 * (made - tries * TYPICAL_CORNER)
        located = tries + line['above_a']
        share = tries / located if located else 0
        above = f"; {line['above_m']} of {line['above_a']} above the break" if line['above_a'] else ''
        if abs(points) >= 4.5 and self.news('corner', team, points, 3):
            self.say(event, 'corner', team, f"{self.name(team)} is {made} of {tries} on corner threes ({_pct(made / tries)}){above}. "
                                            f"Division I teams make {_pct(TYPICAL_CORNER)} from the corner.", team, points)
        elif located >= 10 and share >= 2 * TYPICAL_CORNER_SHARE and self.news('corner', team, 10 * share, 1):
            defense = self.names[self.side(self.other[team])]
            self.say(event, 'corner', team, f"{tries} of {_possessive(self.name(team))} {located} threes have come from the corner "
                                            f"({_pct(share)}, where most teams take about {_pct(TYPICAL_CORNER_SHARE)}). "
                                            f"{defense} hasn't taken the corners away.", team, 10 * share)

    # --- background: who they are, what changed since last season, where they rank ---------------------------
    def bg(self):
        return self.season.get('background') or {}

    def background(self, event, team, roster, now):
        kind, made = event['kind'], event.get('made')
        side = self.side(team)
        mine = (self.bg().get('teams') or {}).get(side) or {}
        theirs = (self.bg().get('teams') or {}).get(self.side(self.other[team])) or {}
        players = self.bg().get('players') or {}
        doer = event.get('player')
        acted = (kind in ('shot', 'ft') and made) or kind in ('rebound', 'steal', 'block')
        for pid in ([doer] if acted else []) + ([event['assist']] if kind == 'shot' and made and event.get('assist') else []):
            if pid in players:
                self.bio(event, team, pid, players[pid], roster)
        if kind == 'shot' and made and doer in players:
            self.player_trend(event, team, doer, players[doer], roster, three=event['value'] == 3)
            self.player_rank(event, team, doer, players[doer], roster, 'three_pct' if event['value'] == 3 else 'ppg')
        if kind == 'rebound' and doer in players:
            self.player_rank(event, team, doer, players[doer], roster, 'rpg')
        if kind == 'shot' and made and event.get('assist') in players:
            self.player_rank(event, team, event['assist'], players[event['assist']], roster, 'apg')
        if kind == 'shot' and event['value'] == 3 and made:
            self.team_three(event, team, mine, theirs, now)
        if kind == 'shot' and made:
            self.team_trend(event, team, mine, now)
        if kind == 'steal':
            self.team_defense(event, team, mine, now)
        self.averages(event, team, mine, players, roster)

    def averages(self, event, team, mine, players, roster):
        """The play that takes a player past a season average (points, rebounds, assists), or a team past its usual
        threes, said once each."""
        kind, made, pid = event['kind'], event.get('made'), event.get('player')
        tonight = self.box.setdefault(pid, dict(pts=0, reb=0, ast=0)) if pid else None
        if kind in ('shot', 'ft') and made and tonight is not None:
            tonight['pts'] += event.get('points') or 0
            self._past(event, team, pid, players, roster, 'pts', 'ppg', 'points', 6)
        if kind == 'rebound' and tonight is not None:
            tonight['reb'] += 1
            self._past(event, team, pid, players, roster, 'reb', 'rpg', 'rebounds', 4)
        if kind == 'shot' and made and event.get('assist'):
            helper = self.box.setdefault(event['assist'], dict(pts=0, reb=0, ast=0))
            helper['ast'] += 1
            self._past(event, team, event['assist'], players, roster, 'ast', 'apg', 'assists', 3)
        line, usual = self.line[team], (mine.get('now') or {}).get('threes_pg')
        if kind == 'shot' and made and event['value'] == 3 and usual and (mine.get('now') or {}).get('games', 0) >= MIN_TEAM_GAMES \
                and line['tpm'] > usual and line['tpm'] >= 6:
            self.say(event, 'average', team, f"That's {line['tpm']} threes for {self.name(team)}, more than its {usual} a game this "
                                             f"season.", team, fact=('average-threes', team))

    def _past(self, event, team, pid, players, roster, stat, key, label, minimum):
        record = players.get(pid) or {}
        usual, count = (record.get('now') or {}).get(key), self.box[pid][stat]
        if not usual or usual < minimum or (record.get('now') or {}).get('games', 0) < MIN_TEAM_GAMES or count <= usual:
            return
        name = self._name(pid, record, roster)
        self.say(event, 'average', pid, f"That's {count} {label} for {name}, past a season average of {usual}.", team,
                 fact=('average', stat, pid))

    def filler(self, event, team, roster):
        """A quiet stretch (a minute, or six plays, with nothing said): an unused background fact, a player on the
        floor first, then either team's ranks and changes since last season."""
        if self.last_note is None:
            quiet = event['elapsed'] >= 60
        else:
            quiet = event['elapsed'] - self.last_note >= MAX_SECONDS or self.plays - self.last_note_play >= PLAYS_BETWEEN + 2
        if not quiet:
            return
        players, teams = self.bg().get('players') or {}, self.bg().get('teams') or {}
        for side_team in (team, self.other[team]):
            floor = [pid for pid in self.on_floor.get(side_team) or [] if pid in players]
            for pid in floor + [pid for pid, record in players.items() if record.get('team') == side_team and pid not in floor]:
                self.bio(event, side_team, pid, players[pid], roster)
                if self.pending:
                    return
        for side_team in (team, self.other[team]):
            mine = teams.get(self.side(side_team)) or {}
            self.team_defense(event, side_team, mine, event['elapsed'])
            self.team_trend(event, side_team, mine, event['elapsed'])
            if self.pending:
                return

    def _name(self, pid, record, roster):
        return (roster.get(pid) or {}).get('name') or record.get('name')

    def bio(self, event, team, pid, record, roster):
        """Who a player is, said once each: first who they are (a transfer and from where, a freshman's recruiting
        rank, or a returning player's line last season), then, the next time they do something, the season so far."""
        name, grade = self._name(pid, record, roster), CLASS.get(record.get('class_year'))
        last, recruit, now = record.get('last'), record.get('recruit'), record.get('now') or {}
        text = None
        if record.get('transfer_from'):
            text = f"{name} is a {grade + ' ' if grade else ''}transfer from {record['transfer_from']}"
            if last:
                text += f" ({last['ppg']} points{_also(last)} a game there last season)"
        elif recruit:
            rank = f", No. {recruit['rank']} in the {recruit['year']} class" if recruit.get('rank') else ''
            text = f"{name} is a freshman, a {recruit['stars']}-star recruit{rank}"
        elif record.get('returning') and last and last['ppg'] >= 4:
            text = f"{name}, a {grade or 'returning player'}, averaged {last['ppg']} points{_also(last)} for {record['team']} last season"
        if text and ('bio', pid) not in self.once:
            self.say(event, 'bio', pid, text + '.', team, fact=('bio', pid))
            return
        if now.get('games', 0) >= 1 and now.get('mpg', 0) >= 10:
            games = f"{now['games']} game{'s' if now['games'] != 1 else ''}"
            who = f"{name}, a {grade}," if grade and not text else name
            self.say(event, 'bio', pid, f"{who} came in averaging {now['ppg']} points{_also(now)} through {games} this season.",
                     team, fact=('season', pid))

    def player_trend(self, event, team, pid, record, roster, three):
        last, now = record.get('last') or {}, record.get('now') or {}
        name = self._name(pid, record, roster)
        where = f" at {record['transfer_from']}" if record.get('transfer_from') else ''
        if three and (last.get('threes_tried') or 0) >= 30 and (now.get('threes_tried') or 0) >= 12:
            before, after = last['three_pct'], now['three_pct']
            if abs(after - before) >= 0.08:
                self.say(event, 'trend', pid, f"{name} shot {_pct(before)} from three last season{where} ({last['threes_made']} of "
                                              f"{last['threes_tried']}). This season: {_pct(after)} ({now['threes_made']} of "
                                              f"{now['threes_tried']}).", team, fact=('trend-three', pid))
        elif not three and now.get('games', 0) >= 3 and last.get('ppg') is not None and now['ppg'] - last['ppg'] >= 5:
            self.say(event, 'trend', pid, f"{name} is averaging {now['ppg']} points this season, up from {last['ppg']} last "
                                          f"season{where}.", team, fact=('trend-points', pid))

    def player_rank(self, event, team, pid, record, roster, key):
        rank = (record.get('ranks') or {}).get(key)
        now = record.get('now') or {}
        if not rank or now.get(key) is None:
            return
        national, conference, peers = rank
        if not ((conference and conference <= (3 if key != 'ppg' else 5) and peers >= 50) or national <= 50):
            return
        if key == 'three_pct':
            stat = f"is shooting {_pct(now['three_pct'])} from three ({now['threes_made']} of {now['threes_tried']})"
        else:
            stat = f"averages {now[key]} {dict(ppg='points', rpg='rebounds', apg='assists')[key]}"
        where = _where(national, conference, record.get('conference'), peers)
        self.say(event, 'rank', pid, f"{self._name(pid, record, roster)} {stat}, {where}.", team, fact=('rank', key, pid))

    def team_three(self, event, team, mine, theirs, now):
        rank, line = (mine.get('ranks') or {}).get('three_pct'), mine.get('now') or {}
        name = self.name(team)
        if rank and line.get('three_pct') is not None and (rank[0] <= 40 or (rank[1] and rank[1] <= 2)):
            self.say(event, 'rank', team, f"{name} makes {_pct(line['three_pct'])} of its threes this season, "
                                          f"{_where(rank[0], rank[1], mine.get('conference'), rank[2])}.", team, fact=('rank-three', team))
            return
        defense, against = (theirs.get('ranks') or {}).get('opp_three_pct'), theirs.get('now') or {}
        if defense and against.get('opp_three_pct') is not None:
            total = theirs.get('teams') or 0
            if defense[0] <= 25 or (total and defense[0] >= total - 25):
                self.say(event, 'rank', self.other[team], f"{self.name(self.other[team])} allows {_pct(against['opp_three_pct'])} "
                                                          f"from three this season, {_ordinal(defense[0])} of {total} teams.",
                         team, fact=('rank-three-defense', self.other[team]))
                return
        last = mine.get('last') or {}
        if line.get('games', 0) >= MIN_TEAM_GAMES and last.get('three_pct') is not None and line.get('three_pct') is not None \
                and abs(line['three_pct'] - last['three_pct']) >= 0.04:
            direction = 'up' if line['three_pct'] > last['three_pct'] else 'down'
            self.say(event, 'trend', team, f"{name} is shooting {_pct(line['three_pct'])} from three this season, {direction} from "
                                           f"{_pct(last['three_pct'])} last season.", team, fact=('trend-three', team))

    def team_trend(self, event, team, mine, now):
        kenpom = mine.get('kenpom') or {}
        if kenpom.get('off') and (kenpom['off'] <= 25 or (kenpom.get('off_conf') == 1 and kenpom.get('conf_teams', 0) >= 8)):
            self.say(event, 'rank', team, f"{possessive(self.name(team))} offense is {_best(kenpom['off'])} in the country by KenPom's "
                                          f"adjusted efficiency{_in_conference(kenpom.get('off_conf'), mine.get('conference'))}.",
                     team, fact=('rank-offense', team))
            return
        line, last = mine.get('now') or {}, mine.get('last') or {}
        if line.get('games', 0) >= MIN_TEAM_GAMES and line.get('ppg') and last.get('ppg') and abs(line['ppg'] - last['ppg']) >= 7:
            direction = 'up' if line['ppg'] > last['ppg'] else 'down'
            self.say(event, 'trend', team, f"{self.name(team)} is scoring {line['ppg']} points a game this season, {direction} from "
                                           f"{last['ppg']} last season.", team, fact=('trend-points', team))

    def team_defense(self, event, team, mine, now):
        kenpom, rank = mine.get('kenpom') or {}, (mine.get('ranks') or {}).get('spg')
        if kenpom.get('defense') and (kenpom['defense'] <= 30 or (kenpom.get('def_conf') == 1 and kenpom.get('conf_teams', 0) >= 8)):
            self.say(event, 'rank', team, f"{possessive(self.name(team))} defense is {_best(kenpom['defense'])} in the country by "
                                          f"KenPom's adjusted efficiency{_in_conference(kenpom.get('def_conf'), mine.get('conference'))}.",
                     team, fact=('rank-defense', team))
        elif rank and rank[0] <= 30 and (mine.get('now') or {}).get('spg'):
            self.say(event, 'rank', team, f"{self.name(team)} averages {mine['now']['spg']} steals a game, "
                                          f"{_where(rank[0], rank[1], mine.get('conference'), rank[2])}.", team, fact=('rank-steals', team))

    def free_throws(self, event, team, line, now):
        usual = self.base(team, 'ft_pct')
        if usual is None or line['fta'] < 8 or not self.ready('ft', team, now):
            return
        points = line['ftm'] - line['fta'] * usual
        if abs(points) < 3 or not self.news('ft', team, points, 2):
            return
        tail = f"{abs(round(points))} points left at the line" if points < 0 else f"{round(points)} more than its usual"
        self.say(event, 'ft', team, f"{self.name(team)} is {line['ftm']} of {line['fta']} at the line ({_pct(line['ftm'] / line['fta'])}) "
                                    f"against {_pct(usual)} this season: {tail}.", team, points)

    def turnovers(self, event, team, line, opponent, now):
        usual = self.base(team, 'tov')
        poss = max(line['poss'], 1)
        if usual is None or line['tov'] < 5 or line['poss'] < 15 or not self.ready('tov', team, now):
            return
        rate = line['tov'] / poss
        if rate - usual < 0.05 or not self.news('tov', team, rate, 0.03):
            return
        other = self.other[team]
        self.say(event, 'tov', team, f"That's {self.name(team)}'s {_ordinal(line['tov'])} turnover: {_pct(rate)} of its possessions against "
                                     f"{_pct(usual)} this season. {self.name(other)} has {opponent['pot']} points off them.", team, rate)

    def offensive_rebounds(self, event, team, line, opponent, now):
        usual = self.base(team, 'orb')
        chances = line['orb'] + opponent['drb']
        if usual is None or line['orb'] < 4 or chances < 10 or not self.ready('orb', team, now):
            return
        rate = line['orb'] / chances
        if rate - usual < 0.10 or not self.news('orb', team, rate, 0.06):
            return
        self.say(event, 'orb', team, f"{self.name(team)} has rebounded {line['orb']} of its {chances} misses ({_pct(rate)}, "
                                     f"{_pct(usual)} this season), worth {line['sc']} second-chance points so far.", team, rate)

    def rim(self, event, team, line, now):
        if line['rim_a'] < 8 or not self.ready('rim', team, now):
            return
        rate = line['rim_m'] / line['rim_a']
        if (event['made'] and rate >= TYPICAL_RIM + 0.12) or (not event['made'] and rate <= TYPICAL_RIM - 0.15):
            if not self.news('rim', team, rate, 0.08):
                return
        if event['made'] and rate >= TYPICAL_RIM + 0.12:
            text = f"{self.name(team)} is {line['rim_m']} of {line['rim_a']} at the rim ({_pct(rate)}); Division I teams finish about 60% there."
        elif not event['made'] and rate <= TYPICAL_RIM - 0.15:
            text = f"{self.name(team)} is {line['rim_m']} of {line['rim_a']} at the rim ({_pct(rate)}), well under the usual 60% finish."
        else:
            return
        self.say(event, 'rim', team, text, team, rate)

    def assists(self, event, team, line, now):
        usual = self.base(team, 'ast_rate')
        if usual is None or line['fgm'] < 10 or not self.ready('assists', team, now):
            return
        rate = line['ast'] / line['fgm']
        if abs(rate - usual) < 0.15 or not self.news('assists', team, rate, 0.10):
            return
        word = 'more' if rate > usual else 'less'
        self.say(event, 'assists', team, f"{line['ast']} of {self.name(team)}'s {line['fgm']} baskets have been assisted ({_pct(rate)}), "
                                         f"{word} ball movement than its {_pct(usual)} this season.", team, rate)

    def free_throw_rate(self, event, team, line, opponent, now):
        usual = self.base(team, 'ftr')
        if usual is None or line['fga'] < 15 or line['fta'] < 6 or not self.ready('ftr', team, now):
            return
        rate = line['fta'] / line['fga']
        if rate - usual < 0.15 or not self.news('ftr', team, rate, 0.12):
            return
        other = self.other[team]
        self.say(event, 'ftr', team, f"{self.name(team)} has {line['fta']} free-throw attempts to {self.name(other)}'s {opponent['fta']}: "
                                     f"{rate:.2f} per shot against {usual:.2f} this season.", team, rate)

    # --- lineups -----------------------------------------------------------------------------------------------
    def unit(self, team, five):
        return self.units.setdefault((team, five), dict(pf=0, pa=0, seconds=0.0))

    def unit_score(self, team, points):
        if team in self.on_floor:
            self.unit(team, self.on_floor[team])['pf'] += points
        other = self.other[team]
        if other in self.on_floor:
            self.unit(other, self.on_floor[other])['pa'] += points

    def names_of(self, five):
        return ', '.join(((self.roster.get(pid) or {}).get('short') or (self.roster.get(pid) or {}).get('name') or '?') for pid in five)

    def check_in(self, event, stint_index):
        """A new set of players: update who's on the floor; note a unit coming back with a strong record tonight."""
        stint = self.stints[stint_index] if stint_index < len(self.stints) else None
        if not stint:
            return
        for team, five in stint['lineup'].items():
            if team not in self.teams or team in self.unreliable or len(five) != 5:
                self.on_floor.pop(team, None)
                continue
            five = tuple(five)
            changed = self.on_floor.get(team) != five
            self.on_floor[team] = five
            record = self.units.get((team, five))
            if changed and record and record['seconds'] >= 240 and abs(record['pf'] - record['pa']) >= 6 \
                    and self.ready('lineup', team, event['elapsed']):
                pm = record['pf'] - record['pa']
                self.say(event, 'lineup', team, f"{self.name(team)} goes back to a five that's {pm:+d} together in "
                                                f"{record['seconds'] / 60:.0f} minutes tonight: {self.names_of(five)}.", team, pm)

    def lineup_now(self, event, scorer, now):
        """After a score, the scoring team's unit (or the one getting scored on) when its night together stands out."""
        for team in (scorer, self.other[scorer]):
            five = self.on_floor.get(team)
            record = self.units.get((team, five)) if five else None
            if not record or record['seconds'] < 180 or not self.ready('lineup', team, now):
                continue
            pm = record['pf'] - record['pa']
            if abs(pm) < 6 or not self.news('lineup', team, pm, 4):
                continue
            minutes = record['seconds'] / 60
            self.say(event, 'lineup', team, f"{self.name(team)}'s five on the floor is now {pm:+d} together in {minutes:.0f} minutes "
                                            f"tonight ({record['pf']}-{record['pa']}): {self.names_of(five)}.", team, pm)
            return

    # --- players -----------------------------------------------------------------------------------------------
    def share(self, event, team, roster, now):
        """A player carrying the scoring: points (or points scored plus assisted) as a share of the team's."""
        pid, total = event['player'], self.line[team]['pts']
        player, name = self.players[pid], (roster.get(pid) or {}).get('name')
        if not name or total < 20 or player['pts'] < 12 or not self.ready('share', pid, now):
            return
        created = player['pts'] + player['ast_pts']
        if player['ast_pts'] >= 6 and created / total >= 0.5 and self.news('share', pid, created / total, 0.08):
            self.say(event, 'share', pid, f"{name} has scored or assisted on {created} of {self.name(team)}'s {total} points "
                                          f"({_pct(created / total)}).", team, created / total)
        elif player['pts'] / total >= 0.4 and self.news('share', pid, player['pts'] / total, 0.08):
            self.say(event, 'share', pid, f"That's {player['pts']} of {self.name(team)}'s {total} points for {name} "
                                          f"({_pct(player['pts'] / total)}).", team, player['pts'] / total)

    def streak(self, event, team, roster):
        """Three-point streaks that run across games: a make after a long cold spell, or a first three of the season."""
        pid = event['player']
        player, season = self.player(pid), (self.season.get('players') or {}).get(pid) or {}
        name = (roster.get(pid) or {}).get('name')
        carried = 0 if player['three_made'] else (season.get('three_cold') or 0)
        missed = player['three_misses'] + carried
        games = season.get('three_cold_games') or 0
        if event['made']:
            if name and not player['three_made'] and season.get('games', 0) >= 2 and season.get('threes_made') == 0 \
                    and (season.get('threes_tried') or 0) >= 4:
                self.say(event, 'streak', pid, f"{name}'s first three of the season, after going 0 for {season['threes_tried']} "
                                               f"in {season['games']} games.", team)
            elif name and missed >= 6:
                across = f", a streak going back {games + 1} games" if carried and games else ''
                self.say(event, 'streak', pid, f"{name} hits a three after {missed} straight misses{across}.", team)
            player['three_misses'], player['three_made'] = 0, True
        else:
            player['three_misses'] += 1
            missed += 1
            if name and carried and missed >= 10 and missed % 5 == 0:
                self.say(event, 'streak', pid, f"{name} has now missed {missed} straight threes, going back {games + 1} games.", team)

    # --- pace --------------------------------------------------------------------------------------------------
    def pace(self, event):
        """At a timeout: whose preferred tempo the game is being played at (KenPom adjusted tempo)."""
        now = event['elapsed']
        if now < 480 or not self.ready('pace', 'game', now):
            return
        teams = self.season.get('teams') or {}
        tempo = {team: ((teams.get(self.side(team)) or {}).get('kenpom') or {}).get('tempo') for team in self.teams}
        if not all(tempo.values()):
            return
        fast, slow = sorted(self.teams, key=lambda team: -tempo[team])
        if tempo[fast] - tempo[slow] < 3:
            return
        poss = sum(self.line[team]['poss'] for team in self.teams) / 2
        pace = poss / now * 2400
        favored = fast if abs(pace - tempo[fast]) < abs(pace - tempo[slow]) else slow
        if favored == self.pace_side and now - (self.last.get(('pace', 'game')) or 0) < 1200:
            return
        other = self.other[favored]
        if abs(abs(pace - tempo[favored]) - abs(pace - tempo[other])) < 2:
            return  # Right between the two: nobody's terms.
        self.pace_side = favored
        if abs(pace - tempo[favored]) <= 2.5:
            where = f"right at {self.name(favored)}'s {tempo[favored]:.0f}, {'above' if pace > tempo[other] else 'below'} {self.name(other)}'s {tempo[other]:.0f}"
        else:
            where = f"closer to {self.name(favored)}'s {tempo[favored]:.0f} than {self.name(other)}'s {tempo[other]:.0f}"
        self.say(event, 'pace', 'game', f"The pace is on {self.name(favored)}'s terms: {pace:.0f} possessions per 40 minutes, "
                                        f"{where} (KenPom tempo).", favored)

    def scorer(self, event, team, roster, now):
        pid = event['player']
        player = self.players[pid]
        season = (self.season.get('players') or {}).get(pid)
        if not season or season.get('games', 0) < 2 or not season.get('ts') or player['pts'] < 12:
            return
        if player['pts'] < player['said'] + 5 or not self.ready('player', pid, now):
            return
        ts = player['pts'] / (2 * (player['fga'] + 0.44 * player['fta']))
        if abs(ts - season['ts']) < 0.12 and player['pts'] < season['ppg'] + 8:
            return
        name = (roster.get(pid) or {}).get('name')
        if not name:
            return
        word = 'well above' if ts > season['ts'] else 'below'
        free = f" and {player['fta']} free throws" if player['fta'] else ''
        self.say(event, 'player', pid, f"{name}: {player['pts']} points on {player['fga']} shots{free}, a {_pct(ts)} true shooting mark, "
                                       f"{word} {_pct(season['ts'])} this season.", team)
        player['said'] = player['pts']

    def run_anatomy(self, event, events, index, history):
        now = event['elapsed']
        tally, start = {}, now
        best = None
        for elapsed, team, points, _ in reversed(history):
            if now - elapsed > RUN_WINDOW:
                break
            tally[team] = tally.get(team, 0) + points
            start = elapsed
            for runner in self.teams:
                got, gave = tally.get(runner, 0), tally.get(self.other[runner], 0)
                if got >= 10 and got - gave >= 8 and gave * 4 <= got and (best is None or got - gave >= best[1] - best[2]):
                    best = (runner, got, gave, elapsed)
        if not best:
            return
        runner, got, gave, began = best
        if self.last.get(('run', runner)) is not None and began <= self.last[('run', runner)]:
            return  # This run was already explained.
        victim = self.other[runner]
        fgm = fga = tov = threes = 0
        for later in events[:index + 1]:
            if later['elapsed'] < began:
                continue
            if later.get('team') == victim and later['kind'] == 'shot':
                fga += 1
                fgm += 1 if later['made'] else 0
            elif later.get('team') == victim and later['kind'] == 'turnover':
                tov += 1
            elif later.get('team') == runner and later['kind'] == 'shot' and later['made'] and later['value'] == 3:
                threes += 1
        parts = [f"{self.name(victim)} went {fgm} of {fga} from the field"]
        if tov:
            parts.append(f"with {tov} turnover{'s' if tov > 1 else ''}")
        text = f"Inside {self.name(runner)}'s {got}-{gave} run: " + ' '.join(parts)
        text += f", while {self.name(runner)} hit {threes} three{'s' if threes > 1 else ''}." if threes else '.'
        self.say(event, 'run', runner, text, runner)

    def halftime(self, event):
        away, home = list(self.teams)
        lines = {team: self.line[team] for team in (away, home)}

        def factors(team):
            line, opp = lines[team], lines[self.other[team]]
            poss = max(line['poss'], 1)
            return dict(efg=(line['fgm'] + 0.5 * line['tpm']) / line['fga'] if line['fga'] else None, tov=line['tov'] / poss,
                        orb=line['orb'] / (line['orb'] + opp['drb']) if line['orb'] + opp['drb'] else None,
                        ftr=line['fta'] / line['fga'] if line['fga'] else None)
        a, h = factors(away), factors(home)
        # Dean Oliver's weights, scaled by a typical spread so the factors compare.
        weights = dict(efg=(0.40, 0.05), tov=(0.25, 0.04), orb=(0.20, 0.08), ftr=(0.15, 0.10))
        gaps = []
        for key, (weight, spread) in weights.items():
            if a[key] is None or h[key] is None:
                continue
            gap = (a[key] - h[key]) * (-1 if key == 'tov' else 1)
            gaps.append((weight * abs(gap) / spread, key, gap))
        if not gaps:
            return
        _, key, gap = max(gaps)
        leader = away if gap > 0 else home
        trailer = self.other[leader]
        label = dict(efg='shooting (effective FG%)', tov='ball security (turnover rate)', orb='the offensive glass', ftr='getting to the line')[key]
        value = lambda team: f"{factors(team)[key]:.2f}" if key == 'ftr' else _pct(factors(team)[key])
        self.say(event, 'half', 'half', f"The half turned on {label}: {self.name(leader)} {value(leader)}, {self.name(trailer)} {value(trailer)}.", leader)


def live_insights(payload, sides, away, home, roster, season, names):
    """``[{play, key, kind, side, text}]`` in game order (see the module docstring)."""
    import copy
    parsed = parse(copy.deepcopy(payload), sides)
    events = parsed['events']
    if not events:
        return []
    possessions = split(events, (away, home))['possessions']
    try:
        from utility.analytics.lineups import track
        tracked = track(parsed, possessions)
        stints, unreliable = tracked['stints'], tracked['unreliable']
    except (KeyError, IndexError, TypeError, ValueError):
        stints, unreliable = [], [away, home]
    return Insights(away, home, names, season).run(events, possessions, roster, stints, unreliable)
