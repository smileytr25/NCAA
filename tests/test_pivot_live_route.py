import unittest
from unittest.mock import MagicMock, patch

import api
import utility.game_win_probability as win_probability
import utility.pivot_live as pivot_live

GAMEID = '2026-11-10-Memphis-vs-Vanderbilt-m'
GAME = dict(gameid=GAMEID, away_team='Memphis', home_team='Vanderbilt', date='2026-11-10', espn_status_state='post')


class PivotLiveRouteTests(unittest.TestCase):
    def feed(self, events, live=False, state='post'):
        context = dict(payload={}, mapped={}, live=live, event_id='401918987')
        with patch.object(api, '_espn_game_row', return_value=dict(GAME, espn_status_state=state)), \
             patch.object(api, 'get_db_connection', return_value=MagicMock()), \
             patch.object(win_probability, 'stored_prediction', return_value={'Memphis': {}, 'Vanderbilt': {}}), \
             patch.object(win_probability, 'espn_game', return_value=(context, None)), \
             patch('utility.espn_game_center._teams', side_effect=KeyError), patch.object(api.app.logger, 'exception'), \
             patch.object(pivot_live, 'watch_feed', return_value=dict(events=events, live=live)):
            return api.app.test_client().get(f'/api/games/{GAMEID}/pivot-live').get_json()

    def test_finished_game_without_plays_says_so_instead_of_an_empty_replay(self):
        body = self.feed([])
        self.assertIsNone(body['feed'])
        self.assertEqual(body['reason'], 'ESPN has no play-by-play for this game')

    def test_games_with_plays_or_still_going_keep_their_feed(self):
        self.assertIsNotNone(self.feed([{'w': 1}])['feed'])
        self.assertIsNotNone(self.feed([], live=True, state='in')['feed'])

    def test_before_tipoff_the_keys_come_without_a_feed(self):
        import utility.pivot_analytics as analytics
        season = dict(teams={}, players={}, roster_side={}, names={})
        keys = {'away': ['Push the pace: Memphis plays fast.'], 'home': []}
        with patch.object(api, '_espn_game_row', return_value=dict(GAME, espn_status_state='pre', espn_scheduled_at='2026-11-10T23:30:00Z')), \
             patch.object(api, 'get_db_connection', return_value=MagicMock()), \
             patch.object(win_probability, 'espn_game', return_value=(None, 'not listed yet')), \
             patch.object(analytics, 'season_context', return_value=season), \
             patch.object(analytics, 'keys_to_game', return_value=keys):
            body = api.app.test_client().get(f'/api/games/{GAMEID}/pivot-live').get_json()
        self.assertIsNone(body['feed'])
        self.assertEqual(body['reason'], 'the game has not started')
        self.assertEqual([(k['side'], k['text'], k['pregame']) for k in body['keys']], [('away', 'Keys for Memphis', True)])


if __name__ == '__main__':
    unittest.main()
