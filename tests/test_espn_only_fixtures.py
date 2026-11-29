from datetime import date
import unittest

from scraper.game_broadcasts_scraper import espn_only_fixtures
from utility.game_broadcasts import alias_index

DAY = date(2026, 11, 27)
TEAMS = {'Tennessee', 'Louisville', 'Creighton', 'Gonzaga', 'Duke', 'Kansas', 'Miami (FL)', 'Miami (OH)'}


def event(away, home, event_id='1', **extra):
    return dict(source_event_id=event_id, away_names=away, home_names=home, **extra)


def find(events, games=(), teams=TEAMS, aliases=None):
    return espn_only_fixtures(DAY, events, list(games), teams, aliases or alias_index([]), lambda e: e.get('day', DAY))


class EspnOnlyFixtureTests(unittest.TestCase):
    def test_a_bracket_game_nothing_stored_knows_about_is_added(self):
        fixtures = find([event(['Tennessee', 'Tennessee Volunteers'], ['Louisville'], '401920534')])
        self.assertEqual(fixtures, [dict(date=DAY, away_team='Tennessee', home_team='Louisville', espn_event_id='401920534')])

    def test_a_stored_game_or_a_busy_team_is_left_alone(self):
        stored = [dict(away_team='Duke', home_team='Kansas')]
        self.assertEqual(find([event(['Duke'], ['Kansas'])], stored), [])        # Already on the schedule.
        self.assertEqual(find([event(['Duke'], ['Gonzaga'])], stored), [])       # Duke already plays that day.

    def test_unknown_or_ambiguous_teams_other_days_and_exclusions_are_skipped(self):
        self.assertEqual(find([event(['Le Moyne'], ['Gonzaga'])]), [])                       # Not Division I.
        self.assertEqual(find([event(['Miami'], ['Gonzaga'])]), [])                          # Miami (FL) or (OH)?
        self.assertEqual(find([event(['Creighton'], ['Gonzaga'], day=date(2026, 11, 28))]), [])
        self.assertEqual(find([event(['Creighton'], ['Gonzaga'], excluded_reason='postponed')]), [])

    def test_a_team_is_not_added_twice_in_one_day(self):
        fixtures = find([event(['Creighton'], ['Gonzaga'], '1'), event(['Gonzaga'], ['Duke'], '2')])
        self.assertEqual([f['espn_event_id'] for f in fixtures], ['1'])


if __name__ == '__main__':
    unittest.main()
