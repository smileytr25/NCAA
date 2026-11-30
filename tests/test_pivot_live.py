import unittest
from datetime import datetime, timedelta, timezone

from utility.pivot_live import annotate, epoch_ms, possessive, pregame_keys, timeline, watch_feed

T0 = datetime(2025, 11, 4, 1, 0, tzinfo=timezone.utc)
PRIOR = {'Away U': dict(median_pts=72, q10=59, q90=85), 'Home St': dict(median_pts=72, q10=59, q90=85)}


def _play(i, period, clock, away, home, team, kind='JumpShot', text='', scored=False, value=0, who=None, assist=None,
          wall=None, attempted=2, shooting=True):
    people = [dict(athlete=dict(id=pid)) for pid in (who, assist) if pid]
    play = dict(id=str(i), sequenceNumber=str(i), period=dict(number=period), clock=dict(displayValue=clock),
                awayScore=away, homeScore=home, team=dict(id=team) if team else None, type=dict(text=kind),
                text=text or f'play {i}', scoringPlay=scored, scoreValue=value, shootingPlay=shooting,
                pointsAttempted=attempted, participants=people)
    if wall is not None:
        play['wallclock'] = (T0 + timedelta(seconds=wall)).strftime('%Y-%m-%dT%H:%M:%SZ')
    return play


def _payload(plays):
    competitors = [dict(homeAway='away', score='0', team=dict(id='10', abbreviation='AWY')),
                   dict(homeAway='home', score='0', team=dict(id='20', abbreviation='HOM'))]
    keys = ['points']
    roster = lambda team, rows: dict(team=dict(id=team), statistics=[dict(keys=keys, athletes=[
        dict(athlete=dict(id=pid, displayName=name, shortName=name), starter=True, stats=['0']) for pid, name in rows])])
    return dict(
        header=dict(competitions=[dict(competitors=competitors, status=dict(period=2, displayClock='5:00', type=dict(state='in')))]),
        boxscore=dict(players=[roster('10', [('a1', 'Jayden Reed'), ('a2', 'Sam Diaz')]), roster('20', [('h1', 'Chris Moss')])]),
        plays=plays)


def _context(plays):
    mapped = dict(ids={'10': 'Away U', '20': 'Home St'}, homeaway={'Away U': 'away', 'Home St': 'home'})
    return dict(payload=_payload(plays), mapped=mapped, live=True, event_id='401')


def _game():
    """A 12-0 Away U run (Reed to 15), a Home St timeout, a missing timestamp, then halftime logged twice."""
    plays, wall, a, h = [], 0, 0, 0
    plays.append(_play(0, 1, '20:00', 0, 0, None, kind='Jumpball', shooting=False, wall=wall))
    for i, (clock, who, value) in enumerate([('19:30', 'a1', 3), ('19:00', 'a1', 3), ('18:20', 'a2', 2),
                                              ('17:50', 'a1', 3), ('17:10', 'a1', 3), ('16:40', 'a1', 3)], start=1):
        wall += 40
        a += value
        plays.append(_play(i, 1, clock, a, h, '10', text='made shot', scored=True, value=value, who=who,
                           attempted=value, wall=wall, assist='a2' if who == 'a1' else None))
    wall += 10
    plays.append(_play(20, 1, '16:40', a, h, '20', kind='ShortTimeOut', text='Home St Timeout', shooting=False, wall=wall))
    plays.append(_play(21, 1, '16:00', a, h + 2, '20', text='made layup', scored=True, value=2, who='h1', shooting=True))
    wall += 900
    plays.append(_play(22, 1, '0:00', a, h + 2, None, kind='End Period', text='End of 1st half', shooting=False, wall=wall))
    plays.append(_play(23, 1, '0:00', a, h + 2, None, kind='End Period', text='End of 1st half', shooting=False, wall=wall + 1))
    return plays


class TimelineTest(unittest.TestCase):
    def test_wallclock_is_read_and_missing_ones_are_carried_forward(self):
        events = timeline(_payload(_game()), True, {'10': 'away', '20': 'home'})
        self.assertEqual(events[0]['w'], epoch_ms('2025-11-04T01:00:00Z'))
        layup = next(e for e in events if e['id'] == '21')
        timeout = next(e for e in events if e['id'] == '20')
        self.assertEqual(layup['w'], timeout['w'] + 30_000)  # the timeout's time, kept to clock pace (capped)
        self.assertEqual(layup['t'], 240)
        self.assertEqual([e['kind'] for e in events[-2:]], ['period_end', 'period_end'])
        self.assertTrue(all(b['w'] >= a['w'] and b['t'] >= a['t'] for a, b in zip(events, events[1:])))

    def test_a_late_logged_play_does_not_drag_the_rest(self):
        plays = _game()
        plays[3]['wallclock'] = (T0 + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M:%SZ')
        events = timeline(_payload(plays), True, {'10': 'away', '20': 'home'})
        by_id = {e['id']: e for e in events}
        self.assertEqual(by_id['3']['w'], by_id['2']['w'] + 30_000)  # its neighbour's time, kept to clock pace
        self.assertEqual(by_id['4']['w'], epoch_ms((T0 + timedelta(seconds=160)).strftime('%Y-%m-%dT%H:%M:%SZ')))

    def test_plays_espn_pushes_at_once_keep_pace_with_the_clock(self):
        # Tip at 0s; a miss, rebound and layup (19:32, 19:30, 19:29) all logged in the same second at 30s.
        plays = [_play(0, 1, '20:00', 0, 0, None, kind='Jumpball', shooting=False, wall=0),
                 _play(1, 1, '19:32', 0, 0, '10', text='miss', wall=30),
                 _play(2, 1, '19:30', 0, 0, '10', kind='Offensive Rebound', text='reb', shooting=False, wall=30),
                 _play(3, 1, '19:29', 2, 0, '10', text='layup', scored=True, value=2, wall=30),
                 _play(4, 1, '19:10', 2, 0, '20', text='later', wall=60)]
        events = timeline(_payload(plays), True, {'10': 'away', '20': 'home'})
        start = events[0]['w']
        self.assertEqual([(e['w'] - start) // 1000 for e in events], [0, 30, 32, 33, 60])  # spread out, never sooner

    def test_keys_are_pregame_with_or_without_a_tip(self):
        names = dict(away='Away U', home='Home St')
        before = pregame_keys({'away': ['a key'], 'home': []}, names)
        self.assertEqual([(k['id'], k['pregame'], k['w']) for k in before], [('pregame-keys-away', True, None)])
        at_tip = pregame_keys({'away': [], 'home': ['b key']}, names, play='0', w=5, a=0, h=0)
        self.assertEqual((at_tip[0]['play'], at_tip[0]['w'], at_tip[0]['items']), ('0', 5, ['b key']))

    def test_marks_which_plays_leave_the_clock_running(self):
        events = timeline(_payload(_game()), True, {'10': 'away', '20': 'home'})
        by_id = {e['id']: e for e in events}
        self.assertTrue(by_id['0']['run'])   # the tip
        self.assertTrue(by_id['1']['run'])   # a made basket early in the game
        self.assertFalse(by_id['20']['run'])  # a timeout
        self.assertFalse(by_id['22']['run'])  # the end of the half

    def test_scores_follow_our_sides_when_espn_flips_them(self):
        events = timeline(_payload(_game()), False, {'10': 'away', '20': 'home'})
        self.assertEqual((events[1]['a'], events[1]['h']), (0, 3))


class CommentsTest(unittest.TestCase):
    def setUp(self):
        self.feed = watch_feed(_context(_game()), 'Away U', 'Home St', PRIOR)
        self.texts = [c['text'] for c in self.feed['comments']]
        self.kinds = [c['kind'] for c in self.feed['comments']]

    def test_calls_the_run_milestone_and_the_timeout(self):
        self.assertTrue(any(t.startswith("8-0 run for Away U, and Home St hasn't scored in 1:40.") for t in self.texts))
        self.assertTrue(any(t.startswith('14-0 run for Away U') for t in self.texts))  # then every 4 more points
        self.assertIn("That's 3 of Jayden Reed's 15 points so far (5-5 from the field, 5 of 5 from three). "
                      "Nobody in the game has more.", self.texts)
        timeout = next(t for t in self.texts if t.startswith('Home St calls timeout'))
        self.assertIn('Away U 17-0', timeout)
        self.assertIn('17-0 run by Away U', timeout)

    def test_one_halftime_summary_with_the_leaders(self):
        self.assertEqual(self.kinds.count('period'), 1)
        half = next(t for t in self.texts if t.startswith('Halftime'))
        self.assertIn('Jayden Reed leads Away U with 15 (5-5 FG).', half)
        self.assertIn('Chris Moss leads Home St with 2', half)

    def test_comments_never_look_ahead(self):
        """Every comment is the same whether or not later plays exist yet."""
        plays = _game()
        full = {c['id']: c for c in self.feed['comments']}
        for cut in range(1, len(plays) + 1):
            partial = watch_feed(_context(plays[:cut]), 'Away U', 'Home St', PRIOR)['comments']
            for comment in partial:
                self.assertEqual(comment, full[comment['id']])

    def test_win_probability_rides_along_and_is_optional(self):
        self.assertIsNotNone(self.feed['pregame'])
        self.assertGreater(self.feed['events'][-1]['p'], 0.5)
        bare = watch_feed(_context(_game()), 'Away U', 'Home St', None)
        self.assertIsNone(bare['pregame'])
        self.assertTrue(all(e['p'] is None for e in bare['events']))
        self.assertFalse(any('win probability' in c['text'] for c in bare['comments']))

    def test_possessives(self):
        self.assertEqual(possessive('Texas'), "Texas'")
        self.assertEqual(possessive('Duke'), "Duke's")


def _event(kind, side, made=False, value=0, oreb=False, period=1):
    return dict(kind=kind, side=side, made=made, value=value, oreb=oreb, period=period)


class AnnotateTest(unittest.TestCase):
    def test_points_off_turnovers_and_second_chances(self):
        events = [
            _event('to', 'home'),                       # home turns it over
            _event('shot', 'away', made=True, value=3),  # away scores off it
            _event('shot', 'home'),                      # home misses
            _event('reb', 'home', oreb=True),            # and gets it back
            _event('foul', 'away'),
            _event('ft', 'home', made=True, value=1),    # second-chance free throws
            _event('ft', 'home', made=True, value=1),
            _event('reb', 'away'),                       # away's defensive board ends home's chance
            _event('shot', 'away', made=True, value=2),  # a plain basket
        ]
        annotate(events)
        self.assertEqual(events[1].get('pot'), 3)
        self.assertEqual([events[5].get('sc'), events[6].get('sc')], [1, 1])
        self.assertEqual(events[4]['tf'], 1)
        self.assertIsNone(events[8].get('pot'))
        self.assertIsNone(events[8].get('sc'))

    def test_team_fouls_reset_at_the_half_and_carry_into_overtime(self):
        events = [_event('foul', 'away') for _ in range(3)] + [_event('foul', 'away', period=2) for _ in range(2)] \
            + [_event('foul', 'away', period=3)]
        annotate(events)
        self.assertEqual([e['tf'] for e in events], [1, 2, 3, 1, 2, 3])


class MoreCommentsTest(unittest.TestCase):
    def test_threes_streak_hot_hand_and_bonus(self):
        plays = _game()
        fouls = [_play(30 + i, 1, '16:30', 17, 0, '20', kind='PersonalFoul', text='Foul on Chris Moss.', shooting=False,
                       who='h1') for i in range(7)]
        plays = plays[:7] + fouls + plays[7:]
        texts = [c['text'] for c in watch_feed(_context(plays), 'Away U', 'Home St', PRIOR)['comments']]
        self.assertIn("That's 3 straight made threes for Away U.", texts)
        self.assertIn("That's 5 straight made threes for Away U.", texts)
        self.assertFalse(any('4 straight made threes' in t for t in texts))
        self.assertIn('Jayden Reed has made 4 straight shots.', texts)
        self.assertTrue(any(t.startswith("That's Home St's 7th team foul") and 'Away U is in the bonus' in t for t in texts))


if __name__ == '__main__':
    unittest.main()
