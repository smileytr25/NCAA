"""Game sites, geocoding, home arenas, travel, time zones and rest."""
from datetime import date
from pathlib import Path
import tempfile
import unittest

from utility.sqlite_compat import Connection
from utility.venues import (SCHEMA_SQL, game_context, home_sites, miles, pick_place, place_key, rest, search_params,
                            team_context, upsert_game_sites)


class GeocodingTests(unittest.TestCase):
    RESULTS = [dict(name='Columbia', admin1='Missouri', country_code='US', latitude=38.95, longitude=-92.33, population=126000),
               dict(name='Columbia', admin1='South Carolina', country_code='US', latitude=34.0, longitude=-81.03, population=136000),
               dict(name='St Louis', admin1='Missouri', country_code='US', latitude=38.63, longitude=-90.2, population=279000)]

    def test_exact_city_in_the_right_state(self):
        self.assertEqual(pick_place(self.RESULTS, 'Columbia', 'MO')['latitude'], 38.95)
        self.assertEqual(pick_place(self.RESULTS, 'Columbia', 'SC')['latitude'], 34.0)
        self.assertIsNone(pick_place(self.RESULTS, 'Columbia', 'NY'))
        self.assertEqual(pick_place(self.RESULTS, 'St. Louis', 'MO')['population'], 279000)

    def test_place_names_and_search_parameters(self):
        self.assertEqual(place_key('St. Louis'), place_key('Saint Louis'))
        self.assertEqual(place_key('The Bronx'), 'bronx')
        self.assertEqual(search_params('Bronx', 'NY'), ('New York', 'US', 'New York'))
        self.assertEqual(search_params('Washington', 'DC'), ('Washington D.C.', 'US', 'District of Columbia'))
        self.assertEqual(search_params('Laval', 'PQ'), ('Laval', 'CA', 'Quebec'))
        self.assertEqual(search_params('Nassau', 'Bahamas'), ('Nassau', 'BS', None))
        self.assertEqual(search_params('Somewhere', 'Atlantis'), ('Somewhere', None, None))


class TravelTests(unittest.TestCase):
    def test_distance(self):
        durham, las_vegas = (35.99, -78.90), (36.17, -115.14)
        self.assertAlmostEqual(miles(durham, las_vegas), 2010, delta=25)
        self.assertEqual(miles(durham, durham), 0)

    def test_home_is_the_usual_non_neutral_home_site(self):
        rows = [dict(home_team='UConn', neutral_site=False, city='Storrs', state='CT')] * 3 + \
               [dict(home_team='UConn', neutral_site=False, city='Hartford', state='CT')] * 2 + \
               [dict(home_team='UConn', neutral_site=True, city='Las Vegas', state='NV')] * 5
        self.assertEqual(home_sites(rows), {'UConn': ('Storrs', 'CT')})
        tie = [dict(home_team='A', neutral_site=None, city='B', state='X'), dict(home_team='A', neutral_site=None, city='A', state='X')]
        self.assertEqual(home_sites(tie), {'A': ('A', 'X')})

    def test_rest_and_time_zones(self):
        day = date(2026, 11, 28)
        self.assertEqual(rest({date(2026, 11, 27), date(2026, 11, 26), date(2026, 11, 10), day}, day), (1, 2))
        self.assertEqual(rest(set(), day), (None, 0))
        places = {('Louisville', 'KY'): dict(latitude=38.25, longitude=-85.76, elevation_m=142, timezone='America/New_York'),
                  ('Las Vegas', 'NV'): dict(latitude=36.17, longitude=-115.14, elevation_m=610, timezone='America/Los_Angeles')}
        out = team_context('Louisville', ('Las Vegas', 'NV'), ('Louisville', 'KY'), places, day, {date(2026, 11, 27)})
        self.assertEqual((out['time_zones'], out['days_rest'], out['at_home']), (-3, 1, False))
        self.assertAlmostEqual(out['elevation_change_ft'], (610 - 142) * 3.28084, delta=1)
        back = team_context('UNLV', ('Louisville', 'KY'), ('Las Vegas', 'NV'), places, day, set())
        self.assertEqual(back['time_zones'], 3)  # Positive: travelling east.
        self.assertIsNone(team_context('X', ('A', 'B'), None, places, day, set())['miles'])


class StorageTests(unittest.TestCase):
    def test_espn_sites_win_and_context_reads_the_season(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Connection(Path(directory) / 'db.sqlite')
            with db.cursor() as cursor:
                cursor.execute(SCHEMA_SQL)
                cursor.execute('''CREATE TABLE game_broadcasts (source TEXT, source_event_id TEXT, season TEXT, game_date DATE,
                    away_team TEXT, home_team TEXT, neutral_site BOOLEAN)''')
                cursor.executemany('INSERT INTO game_broadcasts VALUES (%s,%s,%s,%s,%s,%s,%s)', [
                    ('espn', '1', '2026-27', '2026-11-10', 'Elon', 'Duke', False),
                    ('espn', '2', '2026-27', '2026-11-20', 'Duke', 'UNC', None),
                    ('espn', '3', '2026-27', '2026-11-21', 'Duke', 'Kansas', True)])
                cursor.executemany('INSERT INTO places VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)', [
                    ('Durham', 'NC', 35.99, -78.90, 120, 'America/New_York', 'test', True, 'now'),
                    ('Chapel Hill', 'NC', 35.91, -79.05, 150, 'America/New_York', 'test', True, 'now'),
                    ('Las Vegas', 'NV', 36.17, -115.14, 610, 'America/Los_Angeles', 'test', True, 'now')])
            db.commit()
            upsert_game_sites(db, [dict(espn_event_id='1', source='espn', city='Durham', state='NC', neutral_site=False),
                                   dict(espn_event_id='2', source='espn', city='Chapel Hill', state='NC'),
                                   dict(espn_event_id='3', source='cbbd', city='Paradise', state='NV', attendance=9000)])
            upsert_game_sites(db, [dict(espn_event_id='3', source='espn', city='Las Vegas', state='NV', venue_name='T-Mobile')])
            upsert_game_sites(db, [dict(espn_event_id='3', source='cbbd', city='Elsewhere', state='NV')])  # Never replaces ESPN.
            context = game_context(db, dict(date='2026-11-21', season='2026-27', away_team='Duke', home_team='Kansas'), '3')
            self.assertEqual((context['city'], context['venue'], context['attendance']), ('Las Vegas', 'T-Mobile', 9000))
            duke = context['teams']['Duke']
            self.assertEqual((duke['home_city'], duke['days_rest'], duke['time_zones']), ('Durham', 1, -3))
            self.assertAlmostEqual(duke['miles'], 2010, delta=25)
            self.assertIsNone(context['teams']['Kansas']['home_city'])
            self.assertIsNone(game_context(db, dict(date='2026-11-21', season='2026-27', away_team='A', home_team='B'), '99'))
            db.close()


if __name__ == '__main__':
    unittest.main()
