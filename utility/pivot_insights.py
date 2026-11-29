"""Watch with Pivot: analytics in the stream, tied to the play they explain.

Each note is triggered by the kind of play it's about and always measures the game so far against a baseline
(the team's or player's season before tonight, or a typical Division I rate), so it says something a box score
can't:

* a three, made or missed: three-point shooting against season, in points above or below expectation;
* a free throw trip: the same at the line;
* a turnover: turnover rate against season, and the opponent's points off them;
* an offensive rebound: offensive rebound rate against season, and second-chance points;
* a shot at the rim: finishing at the rim against the typical rate;
* a player's basket: scoring efficiency (true shooting) against the player's season;
* a timeout after a run: what happened inside the run (the other team's shooting and turnovers during it);
* halftime: which of the four factors the half turned on.

The walk is incremental and only ever looks at plays already reached, so nothing leaks from later in the game.
Each kind has a cooldown per team (in game seconds) so the stream gets a note every minute or two, not every play.
"""
from utility.analytics.pbp import parse
from utility.analytics.possessions import split

TYPICAL_RIM = 0.60
COOLDOWN = dict(three=240, ft=300, tov=300, orb=300, rim=360, player=300, assists=420, ftr=420, run=0, half=0,
                lineup=240, share=360, pace=600, streak=0)
COOLDOWN.update(player=480, rim=480)
# One note per play, the most telling one. Higher priority wins; low-priority notes also need more room.
PRIORITY = dict(run=5, half=5, streak=4, lineup=3, share=3, pace=3, player=2, three=2, tov=2, orb=2, rim=1, ft=1, assists=0, ftr=0)
GAP = {5: 0, 4: 0, 3: 45, 2: 60, 1: 90, 0: 120}  # game seconds since the last note
RUN_WINDOW = 360


def _pct(value):
    return f'{round(100 * value)}%'


def _ordinal(n):
    suffix = 'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f'{n}{suffix}'


def _blank():
    return dict(pts=0, fgm=0, fga=0, tpm=0, tpa=0, ftm=0, fta=0, orb=0, drb=0, tov=0, rim_m=0, rim_a=0, poss=0, pot=0, sc=0, ast=0)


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

    def say(self, event, kind, who, text, team=None, value=None):
        """Offer a note for this play; ``flush`` keeps the best one."""
        self.pending.append(dict(event=event, kind=kind, who=who, text=text, team=team, value=value))

    def flush(self):
        if not self.pending:
            return
        best = max(self.pending, key=lambda note: PRIORITY[note['kind']])
        self.pending = []
        now, priority = best['event']['elapsed'], PRIORITY[best['kind']]
        if self.last_note is not None and now - self.last_note < GAP[priority]:
            return
        self.last_note = now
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
