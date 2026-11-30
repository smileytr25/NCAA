import json
import unittest
from pathlib import Path

from utility.pivot_insights import Insights, live_insights

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'espn'
NAMES = dict(away='Away U', home='Home St')
SEASON = dict(teams=dict(away=dict(games=6, offense=dict(three_pct=0.30, tov=0.15, orb=0.28, ft_pct=0.70, ast_rate=0.55, ftr=0.30)),
                         home=dict(games=6, offense=dict(three_pct=0.35, tov=0.15, orb=0.28, ft_pct=0.70, ast_rate=0.55, ftr=0.30))))


def shot(i, t, team, value=2, made=True, player=None, **extra):
    return dict(id=str(i), index=i, period=1, elapsed=t, kind='shot', team=team, value=value, made=made,
                points=value if made else 0, zone='three' if value == 3 else 'short_mid', shot_type='jumper', player=player, **extra)


class InsightsTest(unittest.TestCase):
    def test_three_point_shooting_against_season(self):
        # Away hits 7 of 9 threes against a 30% season rate.
        events = [shot(i, 30 * i, 'Away U', value=3, made=i not in (2, 5)) for i in range(9)]
        notes = Insights('Away U', 'Home St', NAMES, SEASON).run(events, [], {})
        self.assertEqual(len(notes), 1)
        # It speaks once there are 8 attempts, then waits out its cooldown.
        self.assertEqual(notes[0]['text'], 'Away U is 6 of 8 from three (75%) against 30% this season: '
                                           'about 11 points above its usual shooting.')
        self.assertEqual(notes[0]['play'], '7')

    def test_run_anatomy_at_the_timeout(self):
        events = [shot(i, 20 * i, 'Away U', made=True) for i in range(6)]  # 12-0
        events += [shot(10 + i, 20 * i + 10, 'Home St', made=False) for i in range(5)]
        events.sort(key=lambda e: e['elapsed'])
        events.append(dict(id='to', index=99, period=1, elapsed=130, kind='timeout', team='Home St'))
        notes = Insights('Away U', 'Home St', NAMES, SEASON).run(events, [], {})
        self.assertIn("Inside Away U's 12-0 run: Home St went 0 of 5 from the field.", [n['text'] for n in notes])

    def test_no_note_without_a_season_baseline(self):
        events = [shot(i, 30 * i, 'Away U', value=3, made=True) for i in range(10)]
        self.assertEqual(Insights('Away U', 'Home St', NAMES, {}).run(events, [], {}), [])


class StoryNotesTest(unittest.TestCase):
    def test_cross_game_three_point_slump_and_scoring_share(self):
        season = dict(SEASON, players={'p1': dict(games=4, three_cold=7, three_cold_games=2, threes_made=3, threes_tried=20,
                                                  ts=0.5, ppg=8)})
        roster = {'p1': dict(name='Brant Byers'), 'p2': dict(name='Other Guy')}
        events = [shot(0, 10, 'Away U', value=3, made=False, player='p1'),
                  shot(1, 40, 'Away U', value=3, made=True, player='p1')]
        notes = Insights('Away U', 'Home St', NAMES, season).run(events, [], roster)
        self.assertEqual(notes[0]['text'], 'Brant Byers hits a three after 8 straight misses, a streak going back 3 games.')
        # A scorer carrying the team: 14 of 20 points.
        events = [shot(i, 60 * i, 'Away U', player='p2' if i < 3 else 'p1') for i in range(10)]  # teammate 6, then 14 straight
        texts = [n['text'] for n in Insights('Away U', 'Home St', NAMES, season).run(events, [], roster)]
        self.assertIn("That's 14 of Away U's 20 points for Brant Byers (70%).", texts)

    def test_pace_on_one_teams_terms(self):
        season = dict(teams=dict(away=dict(games=5, offense={}, kenpom=dict(tempo=74.0)), home=dict(games=5, offense={}, kenpom=dict(tempo=66.0))))
        insights = Insights('Away U', 'Home St', NAMES, season)
        insights.line['Away U']['poss'] = insights.line['Home St']['poss'] = 27  # 27 possessions in 15 minutes: 72 per 40
        event = dict(id='to', index=1, period=1, elapsed=900, kind='timeout', team=None)
        insights.pace(event)
        insights.flush()
        self.assertEqual(insights.out[0]['text'], "The pace is on Away U's terms: 72 possessions per 40 minutes, right at "
                                                  "Away U's 74, above Home St's 66 (KenPom tempo).")

    def test_one_note_per_play_the_most_telling_one(self):
        insights = Insights('Away U', 'Home St', NAMES, SEASON)
        event = dict(id='x', elapsed=600)
        insights.say(event, 'assists', 'Away U', 'plain stat', 'Away U')
        insights.say(event, 'streak', 'p1', 'the story', 'Away U')
        insights.flush()
        self.assertEqual([n['text'] for n in insights.out], ['the story'])


class RealGameTest(unittest.TestCase):
    def test_notes_never_use_later_plays(self):
        event = '401909771'
        payload = json.loads((FIXTURES / f'{event}.json').read_text())
        sides = json.loads((FIXTURES / f'{event}.inputs.json').read_text())['espn_sides']
        names = {c['homeAway']: sides[str(c['team']['id'])] for c in payload['header']['competitions'][0]['competitors']}
        season = dict(teams={side: dict(games=5, offense=dict(three_pct=0.30, tov=0.12, orb=0.25, ft_pct=0.80, ast_rate=0.70, ftr=0.20))
                             for side in ('away', 'home')})
        full = live_insights(payload, sides, names['away'], names['home'], {}, season, names)
        self.assertGreater(len(full), 3)
        middle = full[len(full) // 2]
        cut = next(i for i, play in enumerate(payload['plays']) if str(play.get('id')) == middle['play'])
        partial = live_insights(dict(payload, plays=payload['plays'][:cut + 1]), sides, names['away'], names['home'], {}, season, names)
        self.assertEqual(partial, full[:len(partial)])
        self.assertIn(middle, partial)


if __name__ == '__main__':
    unittest.main()


BACKGROUND = dict(
    teams=dict(away=dict(team='Away U', conference='Big East', teams=360, now=dict(games=8, three_pct=0.39, threes_pg=8.1, spg=9.0, ppg=80.0),
                         last=dict(games=33, three_pct=0.31, ppg=70.0), ranks=dict(three_pct=[12, 2, 11]),
                         kenpom=dict(defense=5, def_conf=1, conf_teams=11, off=80)),
               home=dict(team='Home St', conference='Big Ten', teams=360, now=dict(games=8), ranks={}, kenpom=dict(defense=150, off=150))),
    players={
        'a1': dict(name='Ray One', team='Away U', class_year='JR', transfer_from='Rhode Island', conference='Big East',
                   last=dict(games=30, ppg=12.4, rpg=3.0, apg=1.0, three_pct=0.27, threes_made=20, threes_tried=74),
                   now=dict(games=8, mpg=30, ppg=16.0, rpg=4.0, apg=1.0, three_pct=0.41, threes_made=18, threes_tried=44),
                   ranks=dict(ppg=[40, 2, 11])),
        'h1': dict(name='Hal One', team='Home St', class_year='FR', recruit=dict(stars=4, rank=32, year=2026),
                   now=dict(games=8, mpg=20, ppg=6.0, rpg=2.0, apg=1.0)),
    })


class BackgroundNotesTest(unittest.TestCase):
    def notes(self, events):
        season = dict(SEASON, background=BACKGROUND)
        return [n['text'] for n in Insights('Away U', 'Home St', NAMES, season).run(events, [], {'a1': dict(name='Ray One'), 'h1': dict(name='Hal One')})]

    def test_who_they_are_what_changed_and_where_they_rank(self):
        # Spaced out so the pacing lets each through: one play a minute.
        events = [shot(1, 60, 'Away U', player='a1'), shot(2, 120, 'Home St', player='h1'),
                  dict(id='3', index=3, period=1, elapsed=180, kind='steal', team='Away U', player=None),
                  shot(4, 240, 'Away U', value=3, player='a1'), shot(5, 300, 'Away U', value=3, player='a1'),
                  shot(6, 360, 'Away U', player='a1'), shot(7, 420, 'Away U', value=3, player='a1')]
        texts = self.notes(events)
        self.assertIn('Ray One is a junior transfer from Rhode Island (12.4 points a game there last season).', texts)
        self.assertIn('Hal One is a freshman, a 4-star recruit, No. 32 in the 2026 class.', texts)
        self.assertIn("Away U's defense is the 5th best in the country by KenPom's adjusted efficiency and the best in the Big East.", texts)
        self.assertIn('Ray One shot 27% from three last season at Rhode Island (20 of 74). This season: 41% (18 of 44).', texts)
        self.assertTrue(any(t.startswith('Away U makes 39% of its threes this season, 2nd in the Big East and 12th nationally') for t in texts))
        self.assertEqual(len(texts), len(set(texts)))  # each fact once

    def test_notes_wait_for_three_plays(self):
        # Two players' first baskets on back-to-back plays: one note; three plays later, the next.
        events = [shot(1, 100, 'Away U', player='a1'), shot(2, 106, 'Home St', player='h1')]
        self.assertEqual(len(self.notes(events)), 1)
        events += [shot(3, 112, 'Away U'), shot(4, 118, 'Away U'), shot(5, 124, 'Home St', player='h1')]
        self.assertEqual(len(self.notes(events)), 2)
