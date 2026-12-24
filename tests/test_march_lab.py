import ast
from pathlib import Path
import sqlite3
import unittest
from urllib.parse import parse_qs, urlparse

from utility.march_lab import build_march_lab

SEASON = '2026-27'
CUTOFF = '2026-11-07'


def member(team, conference='OVC'):
    return dict(team=team, conference=conference, wins=2, losses=0, logo_url=f'{team}.svg')


def ranking(team, rank, **kwargs):
    return dict(team=team, season=SEASON, ranking_date='2026-11-06', kenpom_rank=rank,
                off_rating=110, def_rating=100, tempo=kwargs.pop('tempo', 68), **kwargs)


def team_row(result, name='Sleeper'):
    return next(row for row in result['teams'] if row['team'] == name)


def game(away='Sleeper', home='Elite', **kwargs):
    row = dict(gameid='one', season=SEASON, date='2026-11-04', away_team=away,
               home_team=home, away_points=76, home_points=73)
    return dict(row, **kwargs)


class MarchLabTests(unittest.TestCase):
    def build(self, **overrides):
        args = dict(standings=[member('Sleeper'), member('Elite', 'ACC')], games=[game()],
                    finals=[], boxes=[], kenpom=[ranking('Sleeper', 40), ranking('Elite', 3, tempo=76)],
                    ap=[], upcoming=[], mappings=[], season=SEASON, cutoff=CUTOFF)
        return build_march_lab(**dict(args, **overrides))

    def test_surfaces_useful_film_without_a_radar_list(self):
        result = self.build()
        self.assertNotIn('radar', result)
        self.assertNotIn('Radar test', result['games'][0]['tags'])
        self.assertNotIn('radar', {part['id'] for part in result['games'][0]['selection']['components']})
        film = result['games'][0]
        self.assertIn('Upset anatomy', film['tags'])
        self.assertIn('Style clash', film['tags'])
        self.assertIn('Late-game decisions', film['tags'])
        query = parse_qs(urlparse(film['replay_search_url']).query)['search_query'][0]
        self.assertIn('Sleeper vs Elite 2026-11-04', query)
        self.assertIn('full game replay', query)
        self.assertIn('0 box-score games', team_row(result)['caution'])
        self.assertIn('AP poll unavailable', team_row(result)['signals'][0]['detail'])

    def test_early_season_ratings_supply_observations_without_box_claims(self):
        result = self.build(kenpom=[ranking('Sleeper', 40, off_rating_rank=18, def_rating_rank=100), ranking('Elite', 3)])
        row = team_row(result)
        self.assertTrue(any('#18 on offense' in n['text'] for n in row['brief']['observations']))
        self.assertIn('Sleeper (KP #40)', result['games'][0]['brief']['summary'])
        self.assertEqual(row['sample_games'], 0)
        self.assertTrue(all(metric['percentile'] is None for metric in row['toolkit']))

    def test_search_catalog_contains_favorites_low_ranked_and_unrated_teams(self):
        result = self.build(standings=[member('Sleeper'), member('Elite'), member('Longshot'), member('Unrated')],
            kenpom=[ranking('Sleeper', 40), ranking('Elite', 3), ranking('Longshot', 250)],
            ap=[dict(team='Elite', rank=1, season=SEASON, poll_date='2026-11-02')])
        teams = {r['team']: r for r in result['teams']}
        self.assertEqual(set(teams), {'Sleeper', 'Elite', 'Longshot', 'Unrated'})
        self.assertEqual(teams['Elite']['kenpom_rank'], 3)
        self.assertEqual(teams['Longshot']['kenpom_rank'], 250)
        self.assertIsNone(teams['Unrated']['kenpom_rank'])
        self.assertIn('no same-season KenPom', teams['Unrated']['brief']['summary'])
        self.assertTrue(all('brief' in row and 'style' in row for row in teams.values()))

    def test_film_search_includes_games_outside_curated_criteria_and_caps(self):
        games = [game('Longshot', 'Unrated', gameid=str(i), date=f'2026-11-0{i+1}') for i in range(6)]
        games += [game('Longshot', 'Unrated', gameid='future', date='2026-11-08'),
                  game('Longshot', 'Unrated', gameid='old', season='2025-26')]
        args = dict(standings=[member('Longshot'), member('Unrated')], games=games,
                    kenpom=[ranking('Longshot', 250)])
        self.assertEqual(self.build(**args)['games'], [])
        self.assertEqual(self.build(**args)['film_search_results'], [])
        result = self.build(**args, film_search='LONGSHOT vs unrated')
        self.assertEqual(len(result['film_search_results']), 6)
        self.assertEqual(result['games'], [])
        self.assertEqual(result['film_search_results'][0]['date'], '2026-11-06')
        self.assertTrue(all('brief' in row and 'team_profiles' in row for row in result['film_search_results']))
        self.assertEqual(len(self.build(**args, film_team='Longshot')['film_search_results']), 6)
        self.assertEqual(len(self.build(**args, film_search='2026-11-03')['film_search_results']), 1)
        self.assertEqual(self.build(**args, film_search='Elite')['film_search_results'], [])

    def test_search_only_keeps_full_study_cards_without_rebuilding_the_queue(self):
        args = dict(games=[game(), game('Sleeper', 'Unrated', gameid='unrated'),
                           game('Sleeper', 'Unrated', gameid='next', date='2026-11-08')],
                    film_team='Sleeper')
        combined = self.build(**args)
        search = self.build(**args, search_only=True)
        self.assertEqual(set(search), {'season', 'as_of', 'film_search_results'})
        self.assertEqual(search['film_search_results'], combined['film_search_results'])
        self.assertEqual({card['gameid'] for card in search['film_search_results']}, {'one', 'unrated'})

    def test_search_preserves_final_deduplication_and_default_film_order(self):
        base = self.build()
        result = self.build(film_search='Sleeper', finals=[dict(game(gameid='espn'), is_final=True)])
        self.assertEqual(result['games'], base['games'])
        self.assertEqual(len(result['film_search_results']), 1)
        self.assertEqual(result['film_search_results'][0]['gameid'], 'one')

    def test_broadcast_metadata_survives_curated_and_search_cards_and_catalog(self):
        watch = dict(status='listed', broadcasts=[dict(name='ESPN+', type='Streaming', market='National')],
                     source_url='https://www.espn.com/mens-college-basketball/game/_/gameId/123')
        result = self.build(games=[game(watch=watch)], film_search='Sleeper')
        for row in (result['games'][0], result['film_search_results'][0], result['game_watch'][0]):
            self.assertEqual(row['watch'], watch)
        uncurated = self.build(standings=[member('A'), member('B')], kenpom=[], games=[game('A', 'B', watch=watch)])
        self.assertEqual(uncurated['games'], [])
        self.assertEqual(uncurated['game_watch'][0]['watch'], watch)

    def test_future_and_prior_season_results_ratings_and_polls_do_not_leak(self):
        future_poll = dict(team='Sleeper', rank=10, season=SEASON, poll_date='2026-11-09')
        old_poll = dict(future_poll, season='2025-26', poll_date='2026-03-01')
        result = self.build(games=[game(date='2026-11-08'), game(season='2025-26')],
                            ap=[future_poll, old_poll],
                            kenpom=[ranking('Sleeper', 40), ranking('Elite', 3)])
        self.assertEqual(result['completed_games'], 0)
        self.assertEqual(result['poll_date'], None)
        self.assertEqual(team_row(result)['kenpom_rank'], 40)
        old = dict(ranking('Sleeper', 40), season='2025-26')
        future = dict(ranking('Sleeper', 40), ranking_date='2026-11-08')
        self.assertIsNone(team_row(self.build(kenpom=[old, future]))['kenpom_rank'])

    def test_espn_finals_fill_gaps_without_duplicate_or_live_games(self):
        mappings = [dict(source_name='S', canonical_name='Sleeper')]
        duplicate = game('Elite', 'S', is_final=True, away_points=90, home_points=60)
        new = game('Sleeper', 'Elite', gameid='two', date='2026-11-05', is_final=True)
        live = game(gameid='live', date='2026-11-06', is_final=False)
        result = self.build(finals=[duplicate, new, live], mappings=mappings)
        self.assertEqual(result['completed_games'], 2)
        canonical = next(g for g in result['games'] if g['gameid'] == 'one')
        self.assertEqual(canonical['away_points'], 76)
        self.assertTrue(canonical['box_score_available'])
        self.assertFalse(next(g for g in result['games'] if g['gameid'] == 'two')['box_score_available'])

    def test_early_profiles_do_not_claim_percentiles(self):
        box = dict(gameid='one', team='Sleeper', season=SEASON, date='2026-11-04',
                   team_fgm=25, team_fg3m=10, team_fga=60, team_fg3a=30, team_fta=20,
                   team_ftm=15, team_tov=8, team_orb=10, team_drb=20,
                   opponent_fgm=20, opponent_fg3m=5, opponent_fga=60, opponent_fg3a=20,
                   opponent_fta=15, opponent_ftm=10, opponent_tov=12, opponent_orb=8, opponent_drb=20)
        sparse = team_row(self.build(boxes=[box]))
        self.assertTrue(all(r['percentile'] is None for r in sparse['toolkit']))
        self.assertIn('1 box-score game', sparse['caution'])
        full = team_row(self.build(boxes=[dict(box, gameid=str(i)) for i in range(3)]))
        shooting = next(r for r in full['toolkit'] if r['key'] == 'efg')
        self.assertEqual(shooting['value'], 50)
        self.assertEqual(shooting['percentile'], 50)

    def test_film_caps_team_repeats(self):
        members = [member('Elite', 'ACC')] + [member(f'Sleeper{i}', f'Conf{i // 5}') for i in range(20)]
        kp = [ranking('Elite', 3)] + [ranking(f'Sleeper{i}', 20+i) for i in range(20)]
        games = [game(f'Sleeper{i}', 'Elite', gameid=str(i)) for i in range(20)]
        result = self.build(standings=members, kenpom=kp, games=games)
        self.assertLessEqual(sum('Elite' in (g['away_team'], g['home_team']) for g in result['games']), 4)

    def test_season_reserves_include_games_outside_curated_ratings(self):
        result = self.build(standings=[member('Longshot'), member('Unrated')],
            kenpom=[ranking('Longshot', 250)], games=[game('Longshot', 'Unrated')])
        self.assertEqual(result['games'], [])
        self.assertEqual(len(result['film_candidates']), 1)
        self.assertEqual(result['film_candidates'][0]['away_team'], 'Longshot')
        self.assertIn('Additional completed season game', result['film_candidates'][0]['selection']['eligibility'])

    def test_saved_films_are_excluded_before_the_36_game_limit(self):
        teams = [f'Team{i:02}' for i in range(90)]
        args = dict(standings=[member(name) for name in teams],
                    kenpom=[ranking(name, i + 1) for i, name in enumerate(teams)],
                    games=[game(teams[i], teams[i + 1], gameid=str(i)) for i in range(0, 90, 2)])
        first = self.build(**args)['games']
        self.assertEqual(len(first), 36)
        snapshot = self.build(**args)
        self.assertEqual(len(snapshot['film_candidates']), 45)
        self.assertTrue(all('team_profiles' not in row for row in snapshot['film_candidates']))
        self.assertEqual(len(snapshot['film_profiles']), 90)
        self.assertEqual(snapshot['queue_version'], 4)
        def notebook_id(row):
            return f"game:{row['date']}:{'|'.join(sorted((row['away_team'], row['home_team'])))}"
        saved = [notebook_id(row) for row in first[:6]]
        result = self.build(**args, film_exclude=saved)
        self.assertEqual(len(result['games']), 36)
        self.assertTrue(set(saved).isdisjoint(notebook_id(row) for row in result['games']))
        self.assertEqual(len({row['gameid'] for row in result['games']} - {row['gameid'] for row in first}), 6)
        # Continue saving replacements; only stop when the eligible season is exhausted.
        saved.extend(notebook_id(row) for row in result['games'][:6])
        remaining = self.build(**args, film_exclude=saved)['games']
        self.assertEqual(len(remaining), 33)
        self.assertTrue(set(saved).isdisjoint(notebook_id(row) for row in remaining))
        self.assertEqual(len(result['game_watch']), 45)

    def test_saved_films_do_not_use_team_appearance_slots(self):
        games = [game(f'Sleeper{i}', 'Elite', gameid=str(i)) for i in range(6)]
        result = self.build(standings=[member('Elite')] + [member(f'Sleeper{i}') for i in range(6)],
            kenpom=[ranking('Elite', 3)] + [ranking(f'Sleeper{i}', 40 + i) for i in range(6)],
            games=games, film_exclude=['game:2026-11-04:Elite|Sleeper0', 'game:2026-11-04:Elite|Sleeper1'])
        self.assertEqual(len(result['games']), 4)
        self.assertEqual({row['gameid'] for row in result['games']}, {'2', '3', '4', '5'})

    def test_trapezoid_covers_the_nation_and_uses_adjusted_efficiency_units(self):
        result = self.build(kenpom=[ranking('Sleeper', 40, net_rating=999), ranking('Elite', 3)])
        points = {point['team']: point for point in result['trapezoid']['points']}
        self.assertEqual(set(points), {'Sleeper', 'Elite'})
        self.assertEqual(points['Sleeper']['net_rating'], 10)
        self.assertNotIn('on_radar', points['Sleeper'])
        self.assertEqual(points['Sleeper']['tempo'], 68)

    def test_trapezoid_rejects_missing_nonfinite_and_wrong_season_metrics(self):
        ratings = [ranking('Sleeper', 40, tempo=None), ranking('Elite', 3, tempo=float('inf'))]
        self.assertEqual(self.build(kenpom=ratings)['trapezoid']['points'], [])
        old = dict(ranking('Sleeper', 40), season='2025-26')
        future = dict(ranking('Elite', 3), ranking_date='2026-11-08')
        self.assertEqual(self.build(kenpom=[old, future])['trapezoid']['points'], [])

    def test_empty_season_is_an_honest_empty_state(self):
        result = self.build(standings=[], games=[], kenpom=[])
        self.assertEqual(result['teams'], [])
        self.assertEqual(result['games'], [])
        self.assertEqual(result['kenpom_date'], None)


class LogoPunctuationTests(unittest.TestCase):
    def test_games_logo_lookup_handles_siu_spaces_and_hyphens(self):
        tree = ast.parse(Path('api.py').read_text())
        helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_logo_sql')
        ns = {}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), 'api.py', 'exec'), ns)
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.create_function('REGEXP_REPLACE', 4, lambda value, pattern, replacement, flags: ''.join(c for c in value if c.isalnum()))
        db.executescript('''CREATE TABLE logo_images (name TEXT, season TEXT, logo_url TEXT);
            CREATE TABLE name_mappings (mapping_type TEXT, source TEXT, source_name TEXT, canonical_name TEXT);
            INSERT INTO logo_images VALUES ('SIU-Edwardsville','2026-27','siue.svg'),
                ('Southern Illinois','2026-27','salukis.svg'), ('Miami (OH)','2026-27','oh.svg'),
                ('Miami (FL)','2026-27','fl.svg');
            INSERT INTO name_mappings VALUES ('team','logo','SIUE','SIU-Edwardsville');''')
        for name in ('SIU Edwardsville', 'SIU-Edwardsville', 'SIUE'):
            sql = ns['_logo_sql']("'" + name + "'")
            self.assertEqual(db.execute('SELECT ' + sql).fetchone()[0], 'siue.svg')
        self.assertEqual(db.execute('SELECT ' + ns['_logo_sql']("'Miami FL'")).fetchone()[0], 'fl.svg')
