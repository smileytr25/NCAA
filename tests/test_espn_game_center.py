import unittest

from utility.espn_game_center import _scoring_run, game_center


def _payload():
    competitors = [
        dict(homeAway='home', score='45', team=dict(id='1', abbreviation='BAY', color='154734', logo='b.png'),
             linescores=[dict(displayValue='41'), dict(displayValue='4')]),
        dict(homeAway='away', score='53', team=dict(id='2', abbreviation='TCU', color='4d1979', logo='t.png'),
             linescores=[dict(displayValue='36'), dict(displayValue='17')]),
    ]
    keys = ['minutes', 'points', 'fieldGoalsMade-fieldGoalsAttempted', 'fouls']
    player = lambda pid, name, stats, starter=True: dict(athlete=dict(id=pid, displayName=name), starter=starter, stats=stats)
    return dict(
        header=dict(competitions=[dict(competitors=competitors, status=dict(
            period=2, displayClock='14:29', type=dict(state='in', name='STATUS_IN_PROGRESS', shortDetail='14:29 - 2nd')))]),
        boxscore=dict(
            teams=[dict(team=dict(id='2'), statistics=[dict(name='fieldGoalPct', displayValue='49'),
                                                      dict(name='totalTurnovers', displayValue='7')])],
            players=[dict(team=dict(id='2'), statistics=[dict(keys=keys, athletes=[
                player('9', 'DJ Thomas', ['20', '12', '5-8', '2']), player('8', 'Bench Guy', [], starter=False)])])]),
        plays=[dict(id=str(i), period=dict(number=2), clock=dict(displayValue=clock), awayScore=away, homeScore=home,
                    team=dict(id=team), type=dict(text='JumpShot'), text=f'play {i}', scoringPlay=scored,
                    scoreValue=value, shootingPlay=True, pointsAttempted=2)
               for i, (clock, home, away, team, scored, value) in enumerate([
                   ('16:00', 45, 45, '1', True, 2), ('15:30', 45, 47, '2', True, 2), ('15:00', 45, 51, '2', True, 2),
                   ('14:29', 45, 53, '2', True, 2)])],
    )


class GameCenterTest(unittest.TestCase):
    def test_game_center_reorients_espn_home_and_away_onto_ours(self):
        # Courtside lists Baylor as away at the neutral site; ESPN calls Baylor home.
        context = dict(payload=_payload(), live=True, event_id='401920542', listing={},
                       mapped=dict(ids={'1': 'Baylor', '2': 'TCU'}, homeaway={'Baylor': 'home', 'TCU': 'away'}))
        center = game_center(context, 'Baylor', 'TCU')
        assert center['teams']['away']['abbreviation'] == 'BAY'
        assert center['teams']['away']['linescores'] == [41, 4]
        assert center['teams']['home']['stats'] == {'fg_pct': '49', 'to': '7'}
        tcu = center['teams']['home']['players']
        assert tcu[0] == dict(id='9', name='DJ Thomas', short=None, jersey=None, position=None, headshot=None, starter=True,
                              played=True, ejected=False, min='20', pts='12', fg='5-8', pf='2')
        assert tcu[1]['played'] is False
        newest = center['plays'][0]
        assert (newest['away'], newest['home'], newest['side'], newest['scoring']) == (45, 53, 'home', True)
        assert center['run'] == dict(side='home', points=8, against=0)
        assert center['status']['clock'] == '14:29' and center['has_box'] is True
        assert center['espn_url'].endswith('/401920542')


    def test_scoring_run_resets_when_the_other_team_scores(self):
        plays = [dict(away=0, home=0), dict(away=2, home=0), dict(away=2, home=3), dict(away=2, home=5)]
        assert _scoring_run(plays) == dict(side='home', points=5, against=0)
        assert _scoring_run([dict(away=0, home=0)]) is None


if __name__ == '__main__':
    unittest.main()
