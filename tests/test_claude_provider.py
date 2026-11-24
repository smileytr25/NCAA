"""Claude provider (build plan, Stage 3) with a mocked Anthropic client.

Covers success, refusal, max_tokens, a validation failure then a corrected
retry, rate limiting, an auth error, deep dives on Sonnet with the server-side
fallback, cost tracking and the monthly budget guard. No network calls.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import anthropic
import httpx2

from tests.test_game_assessment import GAME, context
from utility import assessment_jobs as jobs
from utility import claude_provider as provider
from utility.game_assessment import InvalidAssessment, ProviderAuthFailed, ProviderUnavailable
from utility.sqlite_compat import Connection


def statement(text, *ids):
    return dict(text=text, evidence_ids=list(ids))


def paragraph(section, team, text, *ids):
    return dict(section=section, team=team, text=text, evidence_ids=list(ids))


def raw_report(**changes):
    value = dict(
        headline='Home State won by 8',
        summary=statement('Home State won 80-72.', 'final-score'),
        pregame_vs_result=statement('Home State was favored and won; it scored 80 against a median of 75.',
                                    'pred-home-vs-final', 'pred-winner'),
        paragraphs=[
            paragraph('decided', 'game', 'Home State won by 8.', 'final-score'),
            paragraph('march', 'away', 'Away U shot 55 eFG% versus a 50 average.', 'stat-away-efg'),
            paragraph('strengths', 'home', 'Home State made 40% of threes.', 'stat-home-three_pct')],
        film_questions=['How did Home State create threes?'], limitations=['Small samples.'])
    value.update(changes)
    return value


def reply(payload=None, stop_reason='end_turn', model='claude-haiku-5-5', input_tokens=8000, output_tokens=3000,
          category=None):
    text = payload if isinstance(payload, str) else json.dumps(payload if payload is not None else raw_report())
    return SimpleNamespace(
        content=[SimpleNamespace(type='thinking', thinking='', signature='sig'), SimpleNamespace(type='text', text=text)],
        stop_reason=stop_reason, model=model,
        stop_details=SimpleNamespace(type='refusal', category=category, explanation=None) if stop_reason == 'refusal' else None,
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens, cache_read_input_tokens=0,
                              cache_creation_input_tokens=0))


def api_error(kind, status):
    request = httpx2.Request('POST', 'https://api.anthropic.com/v1/messages')
    return kind('error', response=httpx2.Response(status, request=request), body=None)


class FakeClient:
    """Records requests and plays back replies (or raises errors) in order."""

    def __init__(self, *replies):
        self.replies, self.requests, self.beta_requests = list(replies), [], []
        self.messages = SimpleNamespace(create=self._create)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._beta_create))

    def _next(self):
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def _create(self, **request):
        self.requests.append(request)
        return self._next()

    def _beta_create(self, **request):
        self.beta_requests.append(request)
        return self._next()


def keyed(**values):
    return patch.dict('os.environ', dict({'ANTHROPIC_API_KEY': 'sk-ant-test'}, **values))


class ProviderTests(unittest.TestCase):
    def test_success_sends_cached_system_schema_and_effort(self):
        client = FakeClient(reply())
        with keyed():
            result = provider.generate_report(context(), client=client)
        request = client.requests[0]
        self.assertEqual(request['model'], 'claude-haiku-5-5')
        self.assertEqual(request['system'][0]['cache_control'], {'type': 'ephemeral'})
        self.assertEqual(request['thinking'], {'type': 'adaptive'})
        self.assertEqual(request['output_config']['effort'], 'medium')
        self.assertEqual(request['output_config']['format']['type'], 'json_schema')
        self.assertNotIn('fallbacks', request)  # Haiku has no server-side fallback.
        self.assertEqual(result['generator'], 'claude')
        self.assertIsNone(result['story'])  # Notes only: no Game flow.
        self.assertEqual(result['team_assessments'], [])
        self.assertEqual([s['key'] for s in result['scout_notes']['game']], ['decided'])
        self.assertEqual(result['scout_notes']['teams'][1]['sections'][0]['title'], 'Strengths and weaknesses')
        self.assertEqual(result['usage']['calls'], 1)
        self.assertAlmostEqual(result['usage']['cost_usd'], (8000 * .10 + 3000 * .50) / 1e6)

    def test_a_team_without_notes_is_sent_back_for_correction(self):
        bad = raw_report(paragraphs=[paragraph('march', 'away', 'Away U shot 55 eFG% versus a 50 average.', 'stat-away-efg')])
        client = FakeClient(reply(bad), reply())
        with keyed():
            provider.generate_report(context(), client=client)
        self.assertIn('Home State', client.requests[1]['messages'][2]['content'])

    def test_schema_is_flat_and_identical_across_games(self):
        # The API compiles the schema into a size-limited grammar; one shared,
        # flat schema stays small and is compiled once, then cached.
        client = FakeClient(reply())
        with keyed():
            provider.generate_report(context(), client=client)
        sent = client.requests[0]['output_config']['format']['schema']
        self.assertEqual(sent, provider.report_schema())
        self.assertNotIn('Away U', json.dumps(sent))
        self.assertLess(len(json.dumps(sent)), 2000)

    def test_system_prompt_is_identical_across_games(self):
        clients = [FakeClient(reply()), FakeClient(reply())]
        with keyed():
            provider.generate_report(context(), client=clients[0])
            provider.generate_report(dict(context(), question='How about threes?'), client=clients[1])
        first, second = (client.requests[0] for client in clients)
        self.assertEqual(first['system'], second['system'])  # Identical bytes, so the prefix caches.
        self.assertNotEqual(first['messages'], second['messages'])
        self.assertNotIn('Away U', provider.SYSTEM_PROMPT)

    def test_refusal_fails_with_clear_message(self):
        with keyed(), self.assertRaises(provider.Refused) as caught:
            provider.generate_report(context(), client=FakeClient(reply(stop_reason='refusal', category='general_harms')))
        self.assertIn('declined', caught.exception.message)
        self.assertFalse(caught.exception.retryable)
        self.assertEqual(caught.exception.usage['calls'], 1)

    def test_max_tokens_retries_once_with_shorter_instruction(self):
        client = FakeClient(reply('{"headline": "cut', stop_reason='max_tokens'), reply())
        with keyed():
            provider.generate_report(context(), client=client)
        self.assertEqual(len(client.requests), 2)
        self.assertIn('ran out of output space', client.requests[1]['messages'][0]['content'])
        with keyed(), self.assertRaises(InvalidAssessment):
            provider.generate_report(context(), client=FakeClient(reply('x', stop_reason='max_tokens'),
                                                                  reply('x', stop_reason='max_tokens')))

    def test_validation_failure_then_corrected_retry(self):
        bad = raw_report(summary=statement('Home State shot 61% overall.', 'final-score'))
        client = FakeClient(reply(bad), reply())
        with keyed():
            result = provider.generate_report(context(), client=client)
        second = client.requests[1]['messages']
        self.assertEqual([m['role'] for m in second], ['user', 'assistant', 'user'])
        self.assertEqual(second[1]['content'][0].type, 'thinking')  # Reply passed back unchanged.
        self.assertIn('61', second[2]['content'])
        self.assertEqual(result['usage']['calls'], 2)

    def test_second_validation_failure_fails_and_keeps_usage(self):
        bad = raw_report(summary=statement('Home State won because of threes.', 'final-score'))
        with keyed(), self.assertRaises(InvalidAssessment) as caught:
            provider.generate_report(context(), client=FakeClient(reply(bad), reply(bad)))
        self.assertIn('twice', caught.exception.message)
        self.assertEqual(caught.exception.usage['calls'], 2)

    def test_rate_limit_and_auth_errors(self):
        with keyed(), self.assertRaises(ProviderUnavailable) as limited:
            provider.generate_report(context(), client=FakeClient(api_error(anthropic.RateLimitError, 429)))
        self.assertEqual(limited.exception.code, 'rate_limited')
        self.assertTrue(limited.exception.retryable)
        with keyed(), self.assertRaises(ProviderAuthFailed) as denied:
            provider.generate_report(context(), client=FakeClient(api_error(anthropic.AuthenticationError, 401)))
        self.assertFalse(denied.exception.retryable)
        self.assertIn('ANTHROPIC_API_KEY', denied.exception.message)

    def test_missing_key_never_calls_the_api(self):
        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': ''}), self.assertRaises(ProviderUnavailable) as missing:
            provider.generate_report(context(), client=FakeClient())
        self.assertEqual(missing.exception.code, 'missing_token')
        with patch.dict('os.environ', {'ANTHROPIC_API_KEY': ''}):
            status = provider.provider_status()
        self.assertFalse(status['configured'])
        self.assertIn('ANTHROPIC_API_KEY', status['message'])

    def test_deep_dive_uses_sonnet_with_fallback_and_full_evidence(self):
        packet = context()
        packet['evidence'].append(dict(id='onoff-away-x', label='X on/off', value='+9 in 29.1 minutes', tier='extra'))
        client = FakeClient(reply(model='claude-sonnet-5-5'))
        with keyed():
            result = provider.generate_report(packet, deep=True, client=client)
        request = client.beta_requests[0]
        self.assertEqual(request['model'], 'claude-sonnet-5-5')
        self.assertEqual((request['fallbacks'], request['betas']), ('default', [provider.FALLBACK_BETA]))
        self.assertIn('onoff-away-x', request['messages'][0]['content'])
        self.assertEqual(result['mode'], 'deep')
        self.assertAlmostEqual(result['usage']['cost_usd'], (8000 * 2 + 3000 * 10) / 1e6)
        with keyed():
            provider.generate_report(packet, client=(standard := FakeClient(reply())))
        self.assertNotIn('onoff-away-x', standard.requests[0]['messages'][0]['content'])

    def test_haiku_long_prompt_rate_card(self):
        usage = dict(input_tokens=150_000, output_tokens=1000, cache_read_input_tokens=0, cache_creation_input_tokens=0)
        self.assertAlmostEqual(provider.usage_cost('claude-haiku-5-5', usage), (150_000 * .50 + 1000 * 2.50) / 1e6)


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.db = Connection(Path(self.directory.name) / 'db.sqlite')
        jobs.install(self.db)
        self.resolve = lambda connection, gameid: dict(GAME, game_key='game:2026-11-10:Away U|Home State')

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def run_job(self, generate, question=None, deep=False):
        job, _ = jobs.create_or_reuse(self.db, 'g1', question, resolve=self.resolve, deep=deep)
        claimed = jobs.claim_next(self.db, 'w')
        jobs.process(self.db, claimed, 'w', build_context=lambda *a: context(), generate=generate)
        return jobs.get_job(self.db, job['job_id'])

    def test_cost_is_stored_and_failed_reports_count(self):
        with keyed():
            done = self.run_job(lambda ctx, **kw: provider.generate_report(ctx, client=FakeClient(reply()), **kw))
            bad = raw_report(summary=statement('Home State won because of threes.', 'final-score'))
            failed = self.run_job(lambda ctx, **kw: provider.generate_report(ctx, client=FakeClient(reply(bad), reply(bad)), **kw),
                                  question='Why?')
        self.assertEqual(done['status'], 'complete')
        self.assertGreater(done['cost_usd'], 0)
        self.assertEqual(failed['status'], 'failed')
        self.assertAlmostEqual(failed['cost_usd'], 2 * done['cost_usd'])
        spend = jobs.month_spend(self.db)
        self.assertAlmostEqual(spend['spent_usd'], round(3 * done['cost_usd'], 4))
        self.assertEqual(spend['reports'], 1)
        public = jobs.public_job(done)
        self.assertNotIn('usage', public['assessment'])
        self.assertEqual(public['cost']['usd'], done['cost_usd'])

    def test_deep_mode_is_stored_and_passed_to_the_provider(self):
        seen = {}
        def generate(ctx, **kwargs):
            seen.update(kwargs)
            return dict(provider.normalize_assessment(provider.to_report(raw_report(), ctx), ctx, 'claude-sonnet-5-5'),
                        usage=dict(cost_usd=0.08, calls=1))
        with keyed():
            job = self.run_job(generate, deep=True)
        self.assertEqual((job['mode'], job['model_name'], seen['deep']), ('deep', 'claude-sonnet-5-5', True))

    def test_budget_blocks_at_the_limit_and_resets_next_month(self):
        with keyed(), patch.object(jobs, 'BUDGET_USD', 0.01):
            self.run_job(lambda ctx, **kw: dict(provider.normalize_assessment(
                provider.to_report(raw_report(), ctx), ctx, 'claude-haiku-5-5'), usage=dict(cost_usd=0.02, calls=1)))
            with self.assertRaises(provider.BudgetExceeded) as blocked:
                jobs.create_or_reuse(self.db, 'g1', 'Another question', resolve=self.resolve)
            self.assertIn('budget', blocked.exception.message)
            next_month = datetime.now(timezone.utc).replace(day=28)
            next_month = next_month.replace(year=next_month.year + (next_month.month == 12),
                                            month=next_month.month % 12 + 1, day=2)
            self.assertFalse(jobs.month_spend(self.db, now=next_month)['blocked'])
            with patch.object(jobs, '_now', lambda: next_month):
                job, created = jobs.create_or_reuse(self.db, 'g1', 'Another question', resolve=self.resolve)
            self.assertTrue(created)

    def test_install_adds_new_columns_to_an_old_table(self):
        path = Path(self.directory.name) / 'old.sqlite'
        old = Connection(path)
        with old.cursor() as cursor:
            cursor.execute('''CREATE TABLE game_assessment_jobs (job_id TEXT PRIMARY KEY, dedupe_key TEXT NOT NULL,
                game_key TEXT NOT NULL, status TEXT NOT NULL, created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)''')
        old.commit()
        jobs.install(old)
        with old.cursor() as cursor:
            cursor.execute('SELECT * FROM game_assessment_jobs LIMIT 0')
            columns = {column[0] for column in cursor.description}
        old.close()
        self.assertTrue({'mode', 'usage_json', 'cost_usd'} <= columns)


if __name__ == '__main__':
    unittest.main()
