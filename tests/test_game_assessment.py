"""Postgame assessment: provenance, evidence validation, jobs, model client."""
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from utility import assessment_jobs as jobs
from utility.espn_game_summary import summarize_plays
from utility.game_assessment import (ContextUnavailable, InvalidAssessment, ProviderAuthFailed, build_game_context,
                                     compare_prediction, generate_assessment, stat_comparisons, validate_assessment,
                                     win_probabilities)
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


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.db = Connection(Path(self.directory.name) / 'db.sqlite')
        Path('migrations/20261105_model_evaluation.sql')
        with self.db.cursor() as cursor:
            cursor.execute(Path('migrations/20261105_model_evaluation.sql').read_text())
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

    def test_reconstructed_context_is_labeled(self):
        packet = context('reconstructed')
        provenance = next(item for item in packet['evidence'] if item['id'] == 'pred-provenance')
        self.assertIn('not captured before tipoff', provenance['value'])
        self.assertTrue(any('reconstruction' in item for item in packet['data_limitations']))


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
        with self.assertRaises(InvalidAssessment):
            validate_assessment(assessment(), packet)  # pregame_vs_result never says "reconstructed"
        claimed = assessment(pregame_vs_result=dict(text='The reconstructed, verified forecast favored Home State.',
                                                     evidence_ids=['pred-winner']))
        with self.assertRaises(InvalidAssessment):
            validate_assessment(claimed, packet)
        honest = assessment(pregame_vs_result=dict(text='The reconstructed forecast, not a verified archive, favored Home State.',
                                                   evidence_ids=['pred-winner']))
        validate_assessment(honest, packet)

    def test_context_requires_final(self):
        with self.assertRaises(ContextUnavailable):
            build_game_context(dict(GAME, home_points=None), dict(provenance='unavailable'), {}, {})


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self.payload = status, payload

    def json(self):
        return self.payload


def clean_env(**values):
    """Isolate provider settings from any .env loaded by other test modules."""
    import os
    keys = [key for key in os.environ if key.startswith('GAME_ASSESSMENT_') or key in ('HF_TOKEN', 'HUGGINGFACE_API_TOKEN')]
    env = {key: value for key, value in os.environ.items() if key not in keys}
    env.update(values)
    return patch.dict('os.environ', env, clear=True)


class ModelClientTests(unittest.TestCase):
    def test_retries_invalid_output_then_succeeds_and_sends_schema(self):
        replies = [FakeResponse(200, {'choices': [{'message': {'content': 'not json'}}]}),
                   FakeResponse(200, {'choices': [{'message': {'content': '```json\n' + json.dumps(assessment()) + '\n```'}}]})]
        calls = []
        def post(url, json=None, headers=None, timeout=None):
            calls.append((url, json, headers))
            return replies.pop(0)
        with clean_env(HF_TOKEN='hf_test'):
            result = generate_assessment(context(), post=post)
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0][0].startswith('https://router.huggingface.co/v1/chat/completions'))
        self.assertEqual(calls[0][1]['response_format']['type'], 'json_schema')
        self.assertIn('rejected', calls[1][1]['messages'][-1]['content'])
        self.assertTrue(result['ai_generated'])
        self.assertEqual([row['team'] for row in result['team_assessments']], ['Away U', 'Home State'])

    def test_missing_token_and_auth_failures_are_actionable(self):
        with clean_env():
            with self.assertRaises(Exception) as missing:
                generate_assessment(context(), post=lambda *a, **k: self.fail('should not call'))
        self.assertEqual(missing.exception.code, 'missing_token')
        with clean_env(HF_TOKEN='hf_bad'), self.assertRaises(ProviderAuthFailed):
            generate_assessment(context(), post=lambda *a, **k: FakeResponse(401, {'error': 'bad'}))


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
        from utility.game_assessment import RULES, SYSTEM_PROMPT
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
