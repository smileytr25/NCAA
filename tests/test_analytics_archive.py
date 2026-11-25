"""The Analytics booklet archive: saving pages, one chapter per game, team summaries."""
import json
from pathlib import Path
import tempfile
import unittest

from utility.analytics import archive

STORE = json.loads(Path('tests/fixtures/analytics/401909771.store.json').read_text())


def game(gameid, date, away, home, away_points, home_points, neutral=False):
    return dict(gameid=gameid, season='2026-27', date=date, away_team=away, home_team=home,
                away_points=away_points, home_points=home_points, neutral_site=neutral)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'analytics.sqlite'
        self.db = archive.connect(self.path)

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def test_each_game_lives_in_one_chapter_and_the_other_links_to_it(self):
        archive.save(self.db, game('g1', '2026-11-02', 'Memphis', 'Iowa State', 80, 76, neutral=True), STORE)
        archive.save(self.db, game('g2', '2026-11-09', 'Iowa State', 'Memphis', 70, 75), STORE)
        booklet = archive.index(self.db, '2026-27')
        self.assertEqual(booklet['pages'], 2)
        chapters = {chapter['team']: chapter for chapter in booklet['chapters']}
        owned = [g['gameid'] for chapter in chapters.values() for g in chapter['games'] if g['here']]
        self.assertEqual(sorted(owned), ['g1', 'g2'])  # Every page appears exactly once.
        memphis = chapters['Memphis']
        self.assertEqual([g['date'] for g in memphis['games']], ['2026-11-02', '2026-11-09'])  # Chronological.
        self.assertEqual([(g['gameid'], g['here'], g['owner']) for g in memphis['games']],
                         [('g1', False, 'Iowa State'), ('g2', True, 'Memphis')])
        self.assertEqual((memphis['wins'], memphis['losses']), (2, 0))
        self.assertEqual(memphis['games'][0]['venue'], 'neutral')

    def test_only_division_one_teams_get_chapters_and_no_page_is_orphaned(self):
        archive.save(self.db, game('g1', '2026-11-02', 'Memphis', 'Paine', 90, 50), STORE)  # D-I team at a non-D-I school.
        archive.save(self.db, game('g2', '2026-11-03', 'Paine', 'Iowa State', 40, 99), STORE)
        booklet = archive.index(self.db, '2026-27', division_one={'Memphis', 'Iowa State'})
        chapters = {chapter['team']: chapter for chapter in booklet['chapters']}
        self.assertEqual(sorted(chapters), ['Iowa State', 'Memphis'])  # No Paine chapter.
        self.assertTrue(chapters['Memphis']['games'][0]['here'])  # Its game at Paine lives in its own chapter.
        self.assertEqual(chapters['Memphis']['games'][0]['opponent'], 'Paine')

    def test_spellings_match_and_one_game_is_never_saved_twice(self):
        self.assertEqual(archive.team_key('Sacramento St.'), archive.team_key('Sacramento State'))
        self.assertEqual(archive.team_key('UT–Martin'), archive.team_key('UT Martin'))
        self.assertEqual(archive.team_key('Cal St. Bakersfield'), archive.team_key('Cal State Bakersfield'))
        self.assertEqual(archive.team_key('Kansas St.'), archive.team_key('Kansas State'))
        self.assertNotEqual(archive.team_key('Kansas State'), archive.team_key('Kansas'))  # Never merge two schools.
        self.assertEqual(archive.team_key("St. John's (NY)"), "st johns ny")  # A leading St. stays St.
        archive.save(self.db, game('401', '2026-11-02', 'Memphis', 'Iowa State', 80, 76), STORE)  # ESPN-only page first...
        archive.save(self.db, game('canonical', '2026-11-02', 'Iowa State', 'Memphis', 76, 80), STORE)  # ...then the box score's.
        self.assertEqual(archive.index(self.db, '2026-27')['pages'], 1)
        self.assertIsNone(archive.page(self.db, '401'))

    def test_saving_again_replaces_the_page(self):
        archive.save(self.db, game('g1', '2026-11-02', 'Memphis', 'Iowa State', 80, 76), STORE)
        archive.save(self.db, game('g1', '2026-11-02', 'Memphis', 'Iowa State', 80, 76), dict(STORE, analytics_version='v2'))
        self.assertEqual(archive.index(self.db, '2026-27')['pages'], 1)
        self.assertEqual(archive.page(self.db, 'g1')['analytics_version'], 'v2')
        self.assertEqual(archive.page(self.db, 'g1')['store']['teams'], STORE['teams'])

    def test_team_summary_uses_every_game_the_team_played(self):
        archive.save(self.db, game('g1', '2026-11-02', 'Memphis', 'Iowa State', 80, 76), STORE)
        summary = archive.team_summary(self.db, '2026-27', 'Memphis')
        self.assertEqual(summary['games'], 1)
        self.assertEqual(summary['factors']['efg'], STORE['tables']['teams']['Memphis']['efg'])
        self.assertEqual(summary['leaders'][0]['player'], 'Jayden Reid')
        opponent = next(m for m in STORE['metrics'] if m['group'] == 'resume.opponent' and m['team'] == 'Memphis')['value']
        self.assertEqual(summary['opponent_rank'], dict(average=opponent['opponent_rank'], games=1))

    def test_reports_save_their_page_and_never_fail_over_it(self):
        context = dict(game=game('g9', '2026-11-02', 'Memphis', 'Iowa State', 80, 76), analytics=STORE)
        self.assertTrue(archive.save_from_context(context, self.path))
        self.assertIsNotNone(archive.page(self.db, 'g9'))
        self.assertFalse(archive.save_from_context(dict(context, analytics=None), self.path))
        self.assertFalse(archive.save_from_context(context, Path(self.directory.name) / 'missing' / 'x' / '\0bad'))



class CommandLineTests(unittest.TestCase):
    """`python -m utility.analytics.archive build/status` must exist and run (it once silently did nothing)."""

    def test_build_and_status_commands_exist(self):
        import subprocess
        import sys
        self.assertTrue(callable(archive.build) and callable(archive.main))
        result = subprocess.run([sys.executable, '-m', 'utility.analytics.archive', '--help'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn('build', result.stdout)
        self.assertIn('status', result.stdout)


class AutoAssessTests(unittest.TestCase):
    """Automatic reports only fill free queue slots and stop at the budget."""

    def test_fills_free_slots_only_and_stops_at_budget(self):
        from datetime import date
        from unittest.mock import patch
        from utility import assessment_jobs as jobs
        from utility.claude_provider import BudgetExceeded
        games = [dict(gameid=f'g{n}') for n in range(10)]
        made = []

        def create(connection, gameid):
            made.append(gameid)
            return {}, True
        with patch.object(jobs, 'missing_reports', return_value=games), patch.object(jobs, 'active_count', return_value=4), \
                patch.object(jobs, 'create_or_reuse', side_effect=create), patch.object(jobs, 'wake'):
            self.assertEqual(jobs.auto_assess_tick(None, today=date(2026, 11, 23)), jobs.MAX_ACTIVE - 4)
        self.assertEqual(made, ['g0', 'g1'][:jobs.MAX_ACTIVE - 4])

        def broke(connection, gameid):
            raise BudgetExceeded('over budget')
        with patch.object(jobs, 'missing_reports', return_value=games), patch.object(jobs, 'active_count', return_value=0), \
                patch.object(jobs, 'create_or_reuse', side_effect=broke), patch.object(jobs, 'wake'):
            self.assertEqual(jobs.auto_assess_tick(None, today=date(2026, 11, 23)), 0)

    def test_off_unless_turned_on(self):
        from utility import assessment_jobs as jobs
        import os
        self.assertEqual(jobs.AUTO_ASSESS, os.getenv('PIVOT_AUTO_ASSESS', '0').lower() in {'1', 'true', 'yes'})


if __name__ == '__main__':
    unittest.main()
