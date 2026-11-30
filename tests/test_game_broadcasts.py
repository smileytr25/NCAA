import ast
from datetime import date
from pathlib import Path
import unittest
from scraper.game_broadcasts_scraper import parse_events, match_event, matched_scores
from utility.game_broadcasts import alias_index, attach_broadcasts, safe_espn_url, merge_final_cards


class BroadcastTests(unittest.TestCase):
    def event(self, geo=None):
        return {'events': [{'id': '123', 'date': '2026-11-03T02:00Z',
            'links': [{'rel': ['summary'], 'href': 'https://www.espn.com/game/123'}],
            'competitions': [{'competitors': [
                {'homeAway': 'away', 'team': {'location': 'Miami', 'displayName': 'Miami Hurricanes'}},
                {'homeAway': 'home', 'team': {'location': 'Florida'}}],
                'geoBroadcasts': geo or [],
                'broadcasts': [{'names': ['ESPN2', 'ESPN2'], 'market': 'national'}]}]}]}

    def test_us_tv_streams_deduplicated_radio_and_overseas_excluded(self):
        geo = [{'type': {'shortName': kind}, 'media': {'shortName': name}, 'region': region}
               for kind, name, region in [('TV', 'ESPN2', 'us'), ('TV', 'ESPN2', 'us'),
                    ('Streaming', 'ESPN+', 'us'), ('Radio', 'Radio', 'us'), ('TV', 'TSN', 'ca')]]
        event = parse_events(self.event(geo), date(2026, 11, 2))[0]
        self.assertEqual([b['name'] for b in event['broadcasts']], ['ESPN2', 'ESPN+'])
        self.assertEqual(event['game_date'], date(2026, 11, 2), 'use scoreboard day rather than UTC day')

    def test_legacy_broadcast_fields_and_empty_listings(self):
        payload = self.event()
        self.assertEqual(len(parse_events(payload, date.today())[0]['broadcasts']), 1)
        payload['events'][0]['competitions'][0]['broadcasts'] = []
        self.assertEqual(parse_events(payload, date.today())[0]['broadcasts'], [])
        with self.assertRaises(ValueError):
            parse_events({'error': 'unavailable'}, date.today())

    def test_both_teams_required_and_neutral_orientation_supported(self):
        aliases = alias_index([dict(source_name='Miami', canonical_name='Miami (FL)')])
        event = parse_events(self.event(), date.today())[0]
        wrong = dict(away_team='Miami (OH)', home_team='Florida', season='2026-27')
        correct = dict(away_team='Florida', home_team='Miami (FL)', season='2026-27')
        self.assertIsNone(match_event(event, [wrong], aliases))
        self.assertEqual(match_event(event, [wrong, correct], aliases), correct)

    def test_attach_matches_date_pair_and_survives_gameid_change(self):
        game = dict(gameid='completed-boxscore-id', date='2026-11-02', away_team='Miami (FL)', home_team='Florida')
        listing = dict(source='espn', source_event_id='123', game_date='2026-11-02',
            away_team='Miami (FL)', home_team='Florida', broadcasts=[{'name': 'ESPN2'}],
            source_url='https://www.espn.com/game/123', fetched_at='2026-11-01')
        attach_broadcasts([game], [listing], [])
        self.assertEqual(game['watch']['broadcasts'][0]['name'], 'ESPN2')
        attach_broadcasts([game], [{**listing, 'game_date': '2026-11-03'}], [])
        self.assertEqual(game['watch']['status'], 'not_listed')
        attach_broadcasts([game], [listing, {**listing, 'source_event_id': '456'}], [])
        self.assertEqual(game['watch']['status'], 'not_listed', 'ambiguous doubleheaders must not guess')

    def test_only_confirmed_finals_are_parsed_and_scores_follow_orientation(self):
        payload = self.event()
        comp = payload['events'][0]['competitions'][0]
        comp['competitors'][0]['score'] = '74'
        comp['competitors'][1]['score'] = '72'
        for name, state, completed in [('STATUS_IN_PROGRESS', 'in', False),
                                     ('STATUS_CANCELED', 'post', True),
                                     ('STATUS_POSTPONED', 'pre', False)]:
            comp['status'] = {'type': dict(name=name, state=state, completed=completed)}
            self.assertFalse(parse_events(payload, date.today())[0]['is_final'])
        comp['status'] = {'type': dict(name='STATUS_FINAL', state='post', completed=True)}
        event = parse_events(payload, date.today())[0]
        self.assertTrue(event['is_final'])
        flipped = dict(away_team='Florida', home_team='Miami')
        self.assertEqual(matched_scores(event, flipped, {}), (True, 72, 74))
        comp['competitors'][0]['score'] = ''
        self.assertFalse(parse_events(payload, date.today())[0]['is_final'])

    def test_score_fallback_preserves_canonical_and_respects_date_lock(self):
        game = dict(gameid='schedule-id', date='2026-11-02', away_team='Duke', home_team='Florida')
        listing = dict(source='espn', game_date=game['date'], away_team='Florida', home_team='Duke',
                       is_final=True, away_points=70, home_points=80, broadcasts=[])
        attach_broadcasts([game], [listing], [], score_cutoff='2026-11-01')
        self.assertNotIn('home_points', game)
        attach_broadcasts([game], [listing], [], score_cutoff='2026-11-02')
        self.assertEqual((game['away_points'], game['home_points']), (80, 70))
        self.assertFalse(game['box_score_available'])
        self.assertEqual(game['score_source'], 'espn')
        canonical = dict(game, gameid='canonical-id', away_points=81, home_points=71,
                         score_source='sports_reference', box_score_available=True)
        attach_broadcasts([canonical], [listing], [], score_cutoff='2026-11-02')
        self.assertEqual(canonical['away_points'], 81)
        self.assertTrue(canonical['box_score_available'])
        merged = merge_final_cards([canonical], [game], [])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['gameid'], 'canonical-id')

    def test_source_urls_restricted(self):
        for url in ['javascript:alert(1)', 'https://www.espn.com.evil.com/game', 'http://www.espn.com/game']:
            self.assertIsNone(safe_espn_url(url))
        self.assertEqual(safe_espn_url('https://www.espn.com/game'), 'https://www.espn.com/game')

    def test_scheduled_zero_scores_and_canceled_games_never_become_live(self):
        for state, name in [('pre', 'STATUS_SCHEDULED'), ('pre', 'STATUS_POSTPONED'),
                            ('post', 'STATUS_CANCELED'), ('in', 'STATUS_DELAYED')]:
            game = dict(date='2026-11-02', away_team='Purdue', home_team='Gonzaga')
            listing = dict(source='espn', game_date=game['date'], away_team='Purdue',
                           home_team='Gonzaga', is_final=False, away_points=0, home_points=0,
                           status_state=state, status_name=name, status_period=0, broadcasts=[])
            attach_broadcasts([game], [listing], [], score_cutoff=game['date'])
            self.assertNotIn('score_status', game)
            self.assertNotIn('away_points', game)

    def test_active_zero_zero_and_halftime_are_live(self):
        for name in ['STATUS_IN_PROGRESS', 'STATUS_HALFTIME', 'STATUS_END_PERIOD']:
            game = dict(date='2026-11-02', away_team='A', home_team='B')
            listing = dict(source='espn', game_date=game['date'], away_team='B', home_team='A',
                           is_final=False, away_points=0, home_points=0, broadcasts=[],
                           status_state='in', status_name=name, status_period=1)
            attach_broadcasts([game], [listing], [], score_cutoff=game['date'])
            self.assertEqual(game['score_status'], 'in_progress')
            self.assertFalse(game['box_score_available'])

    def test_espn_neutral_site_survives_reversed_designation(self):
        payload = self.event()
        comp = payload['events'][0]['competitions'][0]
        comp.update(neutralSite=True, venue={'fullName': 'Benchmark International Arena'})
        event = parse_events(payload, date(2026, 11, 2))[0]
        self.assertTrue(event['neutral_site'])
        game = dict(date='2026-11-02', away_team='Florida', home_team='Miami')
        listing = dict(event, source='espn', away_team='Miami', home_team='Florida')
        attach_broadcasts([game], [listing], [])
        self.assertTrue(game['neutral_site'])
        self.assertEqual(game['venue_name'], 'Benchmark International Arena')
        self.assertEqual(game['away_team'], 'Florida')

    def test_finished_game_without_espn_play_by_play_hides_pivot(self):
        payload = self.event()
        payload['events'][0]['competitions'][0]['playByPlayAvailable'] = False
        event = parse_events(payload, date(2026, 11, 2))[0]
        self.assertIs(event['play_by_play_available'], False)
        listing = dict(event, source='espn', away_team='Miami', home_team='Florida')
        game = lambda: dict(date='2026-11-02', away_team='Miami', home_team='Florida')
        final = game()
        attach_broadcasts([final], [dict(listing, status_state='post')], [])
        self.assertIs(final['no_play_by_play'], True)
        stored = game()  # the SQLite view returns 0, not False
        attach_broadcasts([stored], [dict(listing, status_state='post', play_by_play_available=0)], [])
        self.assertIs(stored['no_play_by_play'], True)
        # ESPN says False before every tipoff, so only a finished game's False counts.
        for state, flag in (('pre', False), ('in', False), ('post', True), ('post', 1), ('post', None)):
            other = game()
            attach_broadcasts([other], [dict(listing, status_state=state, play_by_play_available=flag)], [])
            self.assertNotIn('no_play_by_play', other, (state, flag))

    def test_api_batches_dates_and_missing_migration_is_safe(self):
        tree = ast.parse(Path('api.py').read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_attach_watch_options']
        calls = []
        def query(sql, params=(), one=False):
            calls.append((sql, params))
            return {'broadcasts': None}
        ns = {'_query': query, '_as_of_arg': lambda: date(2026, 11, 2), 'arizona_today': lambda: date(2026, 11, 2)}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'api.py', 'exec'), ns)
        game = dict(date='2026-11-02', away_team='Duke', home_team='Florida')
        ns['_attach_watch_options']([game])
        self.assertEqual(game['watch']['status'], 'not_listed')
        self.assertEqual(len(calls), 1)
        calls.clear()
        def migrated_query(sql, params=(), one=False):
            calls.append((sql, params))
            return {'broadcasts': 'game_broadcasts'} if one else []
        ns['_query'] = migrated_query
        ns['_attach_watch_options']([game, {**game, 'date': '2026-11-03'}])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][1], (['2026-11-02', '2026-11-03'],))


if __name__ == '__main__':
    unittest.main()
