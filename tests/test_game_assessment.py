"""Postgame assessment: provenance, evidence validation and jobs (the Claude client is in test_claude_provider)."""
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from utility import assessment_jobs as jobs
from utility.espn_game_summary import summarize_plays
from utility.game_assessment import (ContextUnavailable, InvalidAssessment, build_game_context, compare_prediction,
                                     stat_comparisons, validate_assessment, win_probabilities)
from utility.game_assessment_context import pregame_prediction, verified_archive
from utility.sqlite_compat import Connection

DIST_A = dict(q5=50, q10=55, q25=62, median_pts=70, q75=78, q90=85, q95=90)
DIST_B = dict(q5=55, q10=60, q25=67, median_pts=75, q75=83, q90=90, q95=95)
GAME = dict(gameid='g1', date='2026-11-10', season='2026-27', away_team='Away U', home_team='Home State',
            away_points=72, home_points=80, neutral_site=False)


def context(provenance='verified_archive'):
    prediction = dict(provenance=provenance, teams={'Away U': DIST_A, 'Home State': DIST_B},
                      captured_at='2026-11-09T12:00:00+00:00', scheduled_at='2026-11-10T19:00:00+00:00',
                      generated_at='2026-11-12T00:00:00+00:00', data_through='2026-11-09')
    if provenance == 'unavailable':
        prediction = dict(provenance='unavailable')
    stats = {team: stat_comparisons(dict(points=72, efg=55.0, three_pct=40.0, three_attempts=20),
                                    dict(points=210, efg=50.0, three_pct=33.0), 3) for team in ('Away U', 'Home State')}
    team_context = {team: dict(kenpom=dict(kenpom_rank=40, off_rating=110, def_rating=100, ranking_date='2026-11-09'),
                               style=dict(labels=['Fast pace']), sample_games=3) for team in ('Away U', 'Home State')}
    return build_game_context(GAME, prediction, team_context, dict(available=True, teams=stats))


def assessment(**changes):
    value = dict(
        headline='Home State won by 8',
        summary=dict(text='Home State won 80-72.', evidence_ids=['final-score']),
        pregame_vs_result=dict(text='Home State was favored and won; it scored 80 against a median of 75.',
                               evidence_ids=['pred-home-vs-final', 'pred-winner']),
        team_assessments=[
            dict(team='Away U', observations=[dict(text='Away U shot 55 eFG% versus a 50 average.', evidence_ids=['stat-away-efg'])]),
            dict(team='Home State', observations=[dict(text='Home State made 40% of threes.', evidence_ids=['stat-home-three_pct'])]),
        ],
        film_questions=['How did Home State create threes?'], limitations=['Small samples.'])
    value.update(changes)
    return value


class MathTests(unittest.TestCase):
    def test_win_probability_is_deterministic_and_symmetric(self):
        first = win_probabilities(DIST_A, DIST_B)
        self.assertEqual(first, win_probabilities(DIST_A, DIST_B))
        self.assertAlmostEqual(sum(first), 1)
        self.assertLess(first[0], .5)
        self.assertEqual(win_probabilities(DIST_A, DIST_A), (.5, .5))

    def test_result_comparison_intervals(self):
        result = compare_prediction('Away U', 'Home State', {'Away U': DIST_A, 'Home State': DIST_B}, 72, 96)
        self.assertTrue(result['teams']['Away U']['inside50'])
        self.assertFalse(result['teams']['Home State']['inside90'])
        self.assertEqual(result['predicted_winner'], 'Home State')
        self.assertTrue(result['predicted_winner_correct'])

    def test_per_game_baselines_divide_by_sample(self):
        rows = {row['key']: row for row in stat_comparisons(dict(points=72), dict(points=210), 3)}
        self.assertEqual(rows['points']['pregame_average'], 70)
        self.assertEqual(rows['points']['difference'], 2)


# Mirrors model_prediction_archive in the committed snapshot.
ARCHIVE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS model_prediction_archive (
    game_date DATE NOT NULL,
    pair_key TEXT NOT NULL,
    gameid TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    model_version TEXT NOT NULL,
    scheduled_at TIMESTAMPTZ NOT NULL,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    prediction_json JSONB NOT NULL,
    PRIMARY KEY (game_date, pair_key)
);
'''


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.db = Connection(Path(self.directory.name) / 'db.sqlite')
        with self.db.cursor() as cursor:
            cursor.execute(ARCHIVE_SCHEMA)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def archive(self, captured, scheduled, through='2026-11-09'):
        payload = {'Away U': DIST_A, 'Home State': DIST_B, 'method': 'adjusted', 'data_through': through}
        with self.db.cursor() as cursor:
            cursor.execute('''INSERT INTO model_prediction_archive (game_date,pair_key,gameid,away_team,home_team,
                model_version,scheduled_at,captured_at,prediction_json) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                ('2026-11-10', 'awayu|homestate', 'g1', 'Away U', 'Home State', 'v', scheduled, captured, json.dumps(payload)))
        self.db.commit()

    def test_pre_tipoff_archive_is_verified(self):
        self.archive('2026-11-09T12:00:00+00:00', '2026-11-10T19:00:00+00:00')
        result = verified_archive(self.db, dict(GAME), {})
        self.assertEqual(result['provenance'], 'verified_archive')

    def test_post_tipoff_capture_falls_back_to_labeled_reconstruction(self):
        self.archive('2026-11-10T20:00:00+00:00', '2026-11-10T19:00:00+00:00')
        rebuilt = lambda connection, game: {'Away U': DIST_A, 'Home State': DIST_B, 'data_through': '2026-11-09'}
        result = pregame_prediction(self.db, dict(GAME), {}, rebuilt)
        self.assertEqual(result['provenance'], 'reconstructed')
        self.assertIsNone(result.get('captured_at'))

    def test_lookahead_or_live_forecasts_are_never_pregame(self):
        for forecast in ({'Away U': DIST_A, 'Home State': DIST_B, 'data_through': '2026-11-10'},
                         {'Away U': DIST_A, 'Home State': DIST_B, 'method': 'gamma_poisson_live'}):
            result = pregame_prediction(self.db, dict(GAME), {}, lambda connection, game, value=forecast: value)
            self.assertEqual(result['provenance'], 'unavailable')

    def test_reconstructed_context_reads_as_plain_forecast(self):
        # Reports call it "the forecast": nothing Claude reads mentions reconstruction.
        packet = context('reconstructed')
        text = json.dumps([item['value'] for item in packet['evidence']] + packet['data_limitations']).lower()
        self.assertNotIn('reconstruct', text)
        provenance = next(item for item in packet['evidence'] if item['id'] == 'pred-provenance')
        self.assertIn('Model forecast', provenance['value'])

class ValidationTests(unittest.TestCase):
    def test_valid_assessment_passes(self):
        validate_assessment(assessment(), context())

    def test_rejections(self):
        packet = context()
        cases = [
            assessment(team_assessments=assessment()['team_assessments'][:1]),
            assessment(team_assessments=[dict(team='Away U', observations=[]), assessment()['team_assessments'][1]]),
            assessment(summary=dict(text='Home State won.', evidence_ids=[])),
            assessment(summary=dict(text='Home State won.', evidence_ids=['made-up'])),
            assessment(summary=dict(text='Home State shot 61% overall.', evidence_ids=['final-score'])),
            assessment(summary=dict(text='Home State won because of threes.', evidence_ids=['final-score'])),
            assessment(summary=dict(text='Away U shot below its median.', evidence_ids=['stat-away-efg'])),
            'not an object',
        ]
        for case in cases:
            with self.subTest(case=str(case)[:80]), self.assertRaises(InvalidAssessment):
                validate_assessment(case, packet)

    def test_reconstructed_forecast_must_not_be_called_verified(self):
        packet = context('reconstructed')
        validate_assessment(assessment(), packet)  # Plain "the forecast" wording passes.
        claimed = assessment(pregame_vs_result=dict(text='The verified forecast favored Home State.',
                                                    evidence_ids=['pred-winner']))
        with self.assertRaises(InvalidAssessment):
            validate_assessment(claimed, packet)

    def test_context_requires_final(self):
        with self.assertRaises(ContextUnavailable):
            build_game_context(dict(GAME, home_points=None), dict(provenance='unavailable'), {}, {})


class JobTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.db = Connection(Path(self.directory.name) / 'db.sqlite')
        jobs.install(self.db)
        self.resolve = lambda connection, gameid: dict(GAME, game_key='game:2026-11-10:Away U|Home State')

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def test_rapid_requests_reuse_one_active_job(self):
        first, created = jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        second, again = jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        self.assertTrue(created)
        self.assertFalse(again)
        self.assertEqual(first['job_id'], second['job_id'])
        other, created = jobs.create_or_reuse(self.db, 'g1', 'What about threes?', resolve=self.resolve)
        self.assertTrue(created)
        self.assertNotEqual(other['job_id'], first['job_id'])

    def test_partial_unique_index_blocks_duplicate_active_inserts(self):
        jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        with self.assertRaises(Exception):
            with self.db.cursor() as cursor:
                cursor.execute('''INSERT INTO game_assessment_jobs (job_id,dedupe_key,game_key,gameid,season,game_date,
                    away_team,home_team,model_name,context_version,prompt_version,status,stage)
                    SELECT 'dup',dedupe_key,game_key,gameid,season,game_date,away_team,home_team,model_name,
                    context_version,prompt_version,'queued','queued' FROM game_assessment_jobs''')
        self.db.rollback()

    def test_only_one_worker_claims_a_job(self):
        jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        path = Path(self.directory.name) / 'db.sqlite'
        results = []
        barrier = threading.Barrier(2)
        def claim(name):
            connection = Connection(path)
            barrier.wait()
            results.append(jobs.claim_next(connection, name))
            connection.close()
        threads = [threading.Thread(target=claim, args=(name,)) for name in ('a', 'b')]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(sum(result is not None for result in results), 1)

    def test_frozen_context_and_failure_recovery(self):
        job, _ = jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        claimed = jobs.claim_next(self.db, 'w1')
        built = []
        def build(connection, gameid, question):
            built.append(gameid)
            return context()
        def crash(*args, **kwargs):
            raise RuntimeError('secret prompt and stack')
        jobs.process(self.db, claimed, 'w1', build_context=build, generate=crash)
        failed = jobs.public_job(jobs.get_job(self.db, job['job_id']))
        self.assertEqual(failed['status'], 'failed')
        self.assertNotIn('secret', failed['error']['message'])
        self.assertIsNotNone(failed['evidence'])
        from utility.claude_provider import SYSTEM_PROMPT
        from utility.game_assessment import RULES
        for prompt_text in (SYSTEM_PROMPT, *RULES):  # No prompt text reaches the browser.
            self.assertNotIn(prompt_text[:40], json.dumps(failed))

        # A restart while running requeues once, keeps the frozen packet, then fails.
        retry, _ = jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        jobs.claim_next(self.db, 'w2')
        jobs.freeze_context(self.db, retry['job_id'], 'w2', context())
        self.assertEqual(jobs.recover_stale(self.db, all_running=True), [retry['job_id']])
        again = jobs.claim_next(self.db, 'w3')
        self.assertEqual(again['stage'], 'generating')
        jobs.process(self.db, again, 'w3', build_context=build,
                     generate=lambda ctx, **kwargs: dict(assessment(), ai_generated=True))
        self.assertEqual(len(built), 1)  # Second run used the frozen context.
        self.assertEqual(jobs.get_job(self.db, retry['job_id'])['status'], 'complete')

    def test_interrupted_twice_fails_and_queue_is_bounded(self):
        job, _ = jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        for worker in ('a', 'b'):
            jobs.claim_next(self.db, worker)
            jobs.recover_stale(self.db, all_running=True)
        self.assertEqual(jobs.get_job(self.db, job['job_id'])['status'], 'failed')
        self.assertFalse(jobs.recover_stale(self.db, stale_after=timedelta(seconds=1)))
        with patch.object(jobs, 'MAX_ACTIVE', 1):
            jobs.create_or_reuse(self.db, 'g1', 'q1', resolve=self.resolve)
            with self.assertRaises(jobs.QueueFull):
                jobs.create_or_reuse(self.db, 'g1', 'q2', resolve=self.resolve)

    def test_cancel_only_queued(self):
        job, _ = jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        self.assertTrue(jobs.cancel(self.db, job['job_id']))
        self.assertFalse(jobs.cancel(self.db, job['job_id']))


class PlayByPlayTests(unittest.TestCase):
    def test_runs_lead_changes_and_late_events(self):
        plays, away, home = [], 0, 0
        script = [('a', 2)] * 5 + [('h', 3)] * 6 + [('a', 2)] * 10
        for index, (side, points) in enumerate(script):
            if side == 'a': away += points
            else: home += points
            period = 1 if index < 10 else 2
            plays.append(dict(id=f'p{index}', order=index, period=period, clock='4:00' if index > 17 else '15:00',
                              seconds=240 if index > 17 else 900, away=away, home=home, team='1' if side == 'a' else '2',
                              type='JumpShot', text='make'))
        facts = {fact['id']: fact['value'] for fact in summarize_plays(
            plays, {'1': 'Away U', '2': 'Home State'}, {'Away U': 'away', 'Home State': 'home'}, 'Away U', 'Home State')}
        self.assertIn('2 lead changes', facts['pbp-lead-changes'])
        self.assertTrue(facts['pbp-run-1'].startswith('20-0'))
        self.assertIn('pbp-late-game', facts)


if __name__ == '__main__':
    unittest.main()


class WordingRuleTests(unittest.TestCase):
    """The wording rules must reject real misstatements but never the honest
    wording our own evidence uses (a report that quotes evidence must pass)."""

    def test_median_rule_allows_forecast_wording_and_catches_misuse(self):
        from utility.game_assessment import wording_problem
        honest = ('VCU scored 88, above its median of 78.0 and inside the 50% interval.',
                  'Our reconstructed forecast had VCU at a median of 78.0; it scored 88, inside the 80% range.',
                  'VCU scored 88 vs a median of 78.0, while shooting 50% from three.',
                  'VCU shot 50% from three, and scored 88 against a median of 78.0.',
                  'Memphis was favored by 1.5 points at the medians; Memphis won by 1.')
        misuse = ('VCU shot 45% from three, above its median.', 'VCU turnovers were above the median.',
                  'Rebounding came in below the median for Memphis.')
        for text in honest:
            self.assertIsNone(wording_problem(text, 'reconstructed'), text)
        for text in misuse:
            self.assertIsNotNone(wording_problem(text, 'reconstructed'), text)

    def test_provenance_rule_allows_negated_wording(self):
        from utility.game_assessment import wording_problem
        for text in ('No verified pregame archive exists for this game.',
                     'Draft Kings line read from the postgame feed; not verified as captured before tipoff.',
                     'Our reconstructed forecast was not captured before tipoff.'):
            self.assertIsNone(wording_problem(text, 'reconstructed'), text)
        for text in ('The verified forecast had VCU at 78.', 'The forecast was captured before tipoff.'):
            self.assertIsNotNone(wording_problem(text, 'reconstructed'), text)
        self.assertIsNone(wording_problem('The forecast was captured before tipoff.', 'verified_archive'))

    def test_no_saved_analytics_fact_trips_a_wording_rule(self):
        # Claude quotes these facts; if quoting one could fail validation, no model could pass.
        from utility.analytics import store_evidence
        from utility.game_assessment import wording_problem
        for path in sorted(Path('tests/fixtures/analytics').glob('*.store.json')):
            store = json.loads(path.read_text())
            flags = store.get('flags') or []
            provenance = ('reconstructed' if 'reconstructed_forecast' in flags else
                          'unavailable' if 'no_forecast' in flags else 'verified_archive')
            for item in store_evidence(store, full=True):
                self.assertIsNone(wording_problem(str(item['value']), provenance), f"{path.name} {item['id']}: {item['value']}")
