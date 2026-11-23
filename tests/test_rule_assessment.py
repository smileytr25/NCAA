"""Deterministic rule engine: validity, determinism, wording rules and fallback."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from utility import assessment_jobs as jobs
from utility.espn_game_summary import half_breakdown, summarize_plays
from utility.game_assessment import (ProviderUnavailable, build_game_context, stat_comparisons, validate_assessment)
from utility.rule_assessment import Engine, article, rule_assessment
from utility.sqlite_compat import Connection

DIST = {'Away U': dict(q5=50, q10=55, q25=62, median_pts=70, q75=78, q90=85, q95=90),
        'Home State': dict(q5=55, q10=60, q25=67, median_pts=75, q75=83, q90=90, q95=95)}
GAME = dict(gameid='g1', date='2026-11-10', season='2026-27', away_team='Away U', home_team='Home State',
            away_points=81, home_points=77, neutral_site=False, venue_name='Home Arena')


def plays():
    """A realistic-ish log: Home leads early, Away runs 12-0 late, wins by 4."""
    log, away, home, order = [], 0, 0, 0
    script = [('h', 2)] * 8 + [('a', 2)] * 6 + [('h', 3)] * 4 + [('a', 3)] * 4 + [('a', 2)] * 9 + [('h', 2)] * 10 + [('a', 2)] * 6
    for index, (side, points) in enumerate(script):
        if side == 'a': away += points
        else: home += points
        period = 1 if index < 18 else 2
        seconds = max(1, 1200 - (index % 18) * 66) if period == 1 else max(1, 1200 - (index - 18) * 40)
        clock = f'{seconds // 60}:{seconds % 60:02d}'
        log.append(dict(id=f'40{index:04d}', order=order, period=period, clock=clock, seconds=seconds, away=away,
                        home=home, team='1' if side == 'a' else '2', type='JumpShot' if index % 7 else 'Lost Ball Turnover',
                        text=f'play {index}', shooting=True, attempted=points, made=True, value=points,
                        athlete='a1' if side == 'a' else 'h1'))
        order += 1
    return log, away, home


def context(provenance='verified_archive', box=True, espn=True, players=True):
    log, away, home = plays()
    game = dict(GAME, away_points=away, home_points=home)
    facts = summarize_plays(log, {'1': 'Away U', '2': 'Home State'}, {'Away U': 'away', 'Home State': 'home'},
                            'Away U', 'Home State') if espn else []
    if espn:
        facts += half_breakdown(log, {'1': 'Away U', '2': 'Home State'}, {'Away U': 'away', 'Home State': 'home'},
                                'Away U', 'Home State', {'a1': 'Jordan Vale', 'h1': 'Sam Ortiz'})
    for fact in facts:
        fact['source'] = 'ESPN game summary'
    prediction = (dict(provenance='unavailable') if provenance == 'unavailable' else
                  dict(provenance=provenance, teams=DIST, captured_at='2026-11-09T12:00:00+00:00',
                       scheduled_at='2026-11-10T19:00:00+00:00', generated_at='2026-11-12', data_through='2026-11-09'))
    stats = {}
    if box:
        stats = {'Away U': stat_comparisons(dict(points=away, efg=61.0, three_pct=45.0, three_attempts=22, three_rate=48.0,
                                                 ball_security=12.0, possessions=66, offensive_rating=82.0), dict(points=210, efg=50.0, three_pct=33.0,
                                                 three_rate=30.0, ball_security=19.0, possessions=213), 3),
                 'Home State': stat_comparisons(dict(points=home, efg=49.0, rebounding=22.0, defense=61.0, possessions=66, offensive_rating=73.0),
                                                dict(points=228, efg=53.0, rebounding=33.0, defense=47.0, possessions=204), 3)}
    team_context = {'Away U': dict(kenpom=dict(kenpom_rank=88, off_rating=108.0, off_rating_rank=60, def_rating=106.0, def_rating_rank=120, ranking_date='2026-11-09'),
                                   style=dict(labels=['Two-point heavy', 'Fast pace'], sample_games=3), sample_games=3),
                    'Home State': dict(kenpom=dict(kenpom_rank=30, off_rating=114.0, off_rating_rank=40, def_rating=95.0, def_rating_rank=25, ranking_date='2026-11-09'),
                                       style=dict(labels=['Second-chance offense'], sample_games=3), sample_games=3)}
    player_box = dict(source='players_box', teams={
        'Away U': [dict(player='Jordan Vale', line='31 pts, 11-19 FG, 5-9 3PT, 4-4 FT, 5 reb, 3 ast, 2 tov in 36 min',
                        stats=dict(points=31, fg=[11, 19], three=[5, 9], rebounds=5, assists=3, turnovers=2))],
        'Home State': [dict(player='Sam Ortiz', line='14 pts, 5-16 FG, 0-5 3PT, 4-6 FT, 12 reb, 1 ast, 5 tov in 33 min',
                            stats=dict(points=14, fg=[5, 16], three=[0, 5], rebounds=12, assists=1, turnovers=5))]}) if players else None
    return build_game_context(game, prediction, team_context, dict(available=box, teams=stats), player_box,
                              dict(availability='available' if espn else 'unavailable', facts=facts))


class RuleEngineTests(unittest.TestCase):
    def test_every_data_combination_validates_and_is_deterministic(self):
        for provenance in ('verified_archive', 'reconstructed', 'unavailable'):
            for box in (True, False):
                for espn in (True, False):
                    for players in (True, False):
                        with self.subTest(provenance=provenance, box=box, espn=espn, players=players):
                            packet = context(provenance, box, espn, players)
                            report = rule_assessment(packet)
                            validate_assessment(report, packet)
                            self.assertEqual(report, rule_assessment(packet))
                            self.assertEqual(report['generator'], 'rules')
                            self.assertFalse(report['ai_generated'])

    def test_reconstruction_and_missing_forecast_are_described_honestly(self):
        reconstructed = rule_assessment(context('reconstructed'))
        self.assertIn('reconstruct', reconstructed['pregame_vs_result']['text'].lower())
        self.assertNotIn('archived before tipoff', reconstructed['pregame_vs_result']['text'])
        missing = rule_assessment(context('unavailable'))['pregame_vs_result']['text'].lower()
        self.assertRegex(missing, r'no usable pregame forecast|no pregame score distribution')

    def test_underdog_is_never_called_the_favorite(self):
        report = rule_assessment(context())  # Away U wins with a sub-50% forecast probability.
        self.assertNotIn('Away U entered as the', report['summary']['text'])
        self.assertNotRegex(report['summary']['text'], r'made Away U an? [\d.]+% favorite')

    def test_favorite_and_underdog_wording_match_probability(self):
        for home_median, expected in ((60, 'favorite'), (75, 'underdog'), (95, 'underdog')):
            packet = context()
            dists = json.loads(json.dumps(DIST))
            dists['Home State'] = {key: value - 75 + home_median for key, value in dists['Home State'].items()}
            packet = build_game_context(dict(GAME, away_points=packet['game']['away_points'], home_points=packet['game']['home_points']),
                                        dict(provenance='verified_archive', teams=dists, captured_at='x', scheduled_at='y'),
                                        packet['pregame_team_context'], packet['team_box_stats'])
            probability = packet['pregame_prediction']['comparison']['win_probability']['Away U']
            summary = rule_assessment(packet)['summary']['text']
            if probability >= .5:
                self.assertNotIn('underdog', summary)
            elif probability >= .35:
                self.assertIn('underdog', summary)

    def test_uses_play_by_play_players_and_style(self):
        report = rule_assessment(context())
        everything = json.dumps(report)
        self.assertIn('Jordan Vale', everything)
        self.assertRegex(everything, r'\d+-0')  # A scoring run is described.
        self.assertTrue(any(i.startswith('pbp-') for t in report['team_assessments'] for o in t['observations'] for i in o['evidence_ids']))
        self.assertTrue(any('style-' in i for t in report['team_assessments'] for o in t['observations'] for i in o['evidence_ids']))

    def test_question_steers_the_summary(self):
        plain = rule_assessment(context())
        asked = rule_assessment(context(), 'How did rebounding and the three-point shooting look?')
        self.assertNotEqual(plain['summary']['text'], asked['summary']['text'])
        self.assertRegex(asked['summary']['text'], r'rebounding|three-point')
        injured = rule_assessment(context(), 'Was the point guard injured?')['summary']['text']
        self.assertIn('not in the stored data', injured)
        vague = rule_assessment(context(), 'What vibe did the crowd have?')['summary']['text']
        self.assertIn('do not speak directly to your question', vague)

    def test_different_games_read_differently(self):
        first = rule_assessment(context())
        renamed = json.loads(json.dumps(context()).replace('Away U', 'Coastal Tech').replace('Home State', 'Plains A&M'))
        renamed['game']['game_key'] = 'game:2026-11-10:Coastal Tech|Plains A&M'
        second = rule_assessment(renamed)
        strip = lambda report, a, b: json.dumps(report).replace(a, 'A').replace(b, 'B')
        self.assertNotEqual(strip(first, 'Away U', 'Home State'), strip(second, 'Coastal Tech', 'Plains A&M'))

    def test_scout_notes_lead_with_cited_march_takeaways(self):
        for packet in (context(), context('unavailable', box=True, espn=False, players=False)):
            report = rule_assessment(packet)
            valid_ids = {item['id'] for item in packet['evidence']}
            teams = report['scout_notes']['teams']
            self.assertEqual({row['team'] for row in teams}, {'Away U', 'Home State'})
            for row in teams:
                self.assertEqual(row['sections'][0]['key'], 'march')
                march = row['sections'][0]['paragraphs']
                self.assertTrue(march[0]['text'].startswith('Résumé:'))
                self.assertLessEqual(len(march), 5)
                for section in row['sections']:
                    for paragraph in section['paragraphs']:
                        self.assertTrue(paragraph['evidence_ids'])
                        self.assertLessEqual(set(paragraph['evidence_ids']), valid_ids)

    def test_march_notes_flag_strengths_watch_items_and_close_games(self):
        notes = {row['team']: ' '.join(p['text'] for p in row['sections'][0]['paragraphs'])
                 for row in rule_assessment(context())['scout_notes']['teams']}
        self.assertIn('Strength to bank:', notes['Away U'])
        self.assertIn('Watch item:', notes['Home State'])
        self.assertIn('Close-game rep:', notes['Away U'])
        blowout = context()
        blowout['game'].update(away_points=95, home_points=60)
        self.assertFalse(any(p['text'].startswith('Close-game rep') for team in ('Away U', 'Home State')
                             for p in Engine(blowout).march_notes(team)))

    def test_scout_notes_never_repeat_a_line_or_a_player(self):
        for packet in (context(), context('reconstructed', espn=False), context(players=False)):
            notes = rule_assessment(packet)['scout_notes']
            sections = notes['game'] + [section for row in notes['teams'] for section in row['sections']]
            texts = [p['text'] for section in sections for p in section['paragraphs']]
            self.assertEqual(len(texts), len(set(texts)))
            for row in notes['teams']:
                for section in row['sections']:
                    if section['key'] == 'players':
                        names = [p['text'].split(' ')[0] for p in section['paragraphs']]
                        self.assertEqual(len(names), len(set(names)))

    def test_scout_notes_explain_how_the_game_was_decided(self):
        notes = rule_assessment(context())['scout_notes']
        keys = [section['key'] for section in notes['game']]
        self.assertIn('decided', keys)
        decided = next(s for s in notes['game'] if s['key'] == 'decided')['paragraphs']
        self.assertTrue(decided[0]['text'].startswith('Four factors:'))
        march = ' '.join(p['text'] for p in rule_assessment(context())['scout_notes']['teams'][0]['sections'][0]['paragraphs'])
        self.assertIn('vs the matchup', march)

    def test_validator_rejects_invented_numbers_in_scout_notes(self):
        packet = context()
        report = rule_assessment(packet)
        report['scout_notes']['teams'][0]['sections'][0]['paragraphs'][0]['text'] = 'Résumé: they shot 97% from deep.'
        with self.assertRaises(Exception):
            validate_assessment(report, packet)

    def test_articles(self):
        for number, expected in (('8', 'an'), ('11', 'an'), ('18', 'an'), ('83.7%', 'an'), ('80', 'an'),
                                 ('12', 'a'), ('7', 'a'), ('61.5%', 'a'), ('110', 'a')):
            self.assertEqual(article(number), expected, number)


class StoryTests(unittest.TestCase):
    def test_library_has_at_least_100_clean_templates(self):
        import re
        from utility.game_assessment import CAUSAL_CLAIM, MEDIAN_MISUSE
        from utility.story_templates import TEMPLATES, template_count
        self.assertGreaterEqual(template_count(), 100)
        for slot, options in TEMPLATES.items():
            self.assertGreaterEqual(len(options), 2, slot)
            for template in options:
                self.assertIsNone(CAUSAL_CLAIM.search(template), template)
                for part in re.split(r'(?<=[.!?])\s+', template):
                    self.assertFalse(re.search(r'\bmedian', part, re.I) and MEDIAN_MISUSE.search(part), template)

    def test_story_is_chronological_and_cited(self):
        report = rule_assessment(context())
        self.assertEqual([s['key'] for s in report['story']], ['coming_in', 'first_half', 'second_half', 'reflection'])
        coming_in = ' '.join(p['text'] for p in report['story'][0]['paragraphs'])
        self.assertRegex(coming_in, r'KenPom')
        self.assertRegex(coming_in, r'forecast')
        reflection = ' '.join(p['text'] for p in report['story'][-1]['paragraphs'])
        self.assertRegex(reflection, r'upset|underdog|favorite')
        self.assertIn('Jordan Vale', reflection)
        for section in report['story']:
            for paragraph in section['paragraphs']:
                self.assertTrue(paragraph['evidence_ids'])

    def test_story_without_play_by_play_still_reads_in_order(self):
        report = rule_assessment(context(espn=False))
        self.assertEqual([s['key'] for s in report['story']], ['coming_in', 'game_flow', 'reflection'])

    def test_half_breakdown_adds_up_to_the_final(self):
        log, away, home = plays()
        halves = half_breakdown(log, {'1': 'Away U', '2': 'Home State'}, {'Away U': 'away', 'Home State': 'home'},
                                'Away U', 'Home State', {'a1': 'Jordan Vale', 'h1': 'Sam Ortiz'})
        self.assertEqual(sum(h['data']['points']['Away U'] for h in halves), away)
        self.assertEqual(sum(h['data']['points']['Home State'] for h in halves), home)
        self.assertEqual(halves[-1]['data']['end'], {'Away U': away, 'Home State': home})


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.db = Connection(Path(self.directory.name) / 'db.sqlite')
        jobs.install(self.db)
        self.resolve = lambda connection, gameid: dict(GAME, game_key='game:2026-11-10:Away U|Home State')

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def run_job(self, generate):
        job, _ = jobs.create_or_reuse(self.db, 'g1', resolve=self.resolve)
        claimed = jobs.claim_next(self.db, 'w')
        jobs.process(self.db, claimed, 'w', build_context=lambda *args: context(), generate=generate)
        return jobs.public_job(jobs.get_job(self.db, job['job_id']))

    def test_rate_limit_falls_back_to_rules(self):
        def limited(*args, **kwargs):
            raise ProviderUnavailable('slow down', code='rate_limited')
        job = self.run_job(limited)
        self.assertEqual(job['status'], 'complete')
        self.assertEqual(job['assessment']['generator'], 'rules')
        self.assertEqual(job['fallback']['code'], 'rate_limited')
        self.assertTrue(all('data' not in item for item in job['evidence']))

    def test_non_fallback_errors_still_fail(self):
        from utility.game_assessment import ProviderAuthFailed
        def denied(*args, **kwargs):
            raise ProviderAuthFailed('bad key', retryable=False)
        self.assertEqual(self.run_job(denied)['status'], 'failed')

    def test_rules_only_mode_never_calls_the_model(self):
        from tests.test_game_assessment import clean_env
        with clean_env(GAME_ASSESSMENT_ENGINE='rules'):
            job = self.run_job(lambda *a, **k: self.fail('model called'))
        self.assertEqual(job['fallback']['code'], 'rules_only')

    def test_http_429_falls_back_without_waiting(self):
        from utility.game_assessment import generate_assessment

        class Limited:
            status_code, headers = 429, {'retry-after': '30'}
            def json(self): return {'error': 'rate limit'}
        calls = []
        from tests.test_game_assessment import clean_env
        with clean_env(GAME_ASSESSMENT_API_KEY='k'):
            job = self.run_job(lambda ctx, **kw: generate_assessment(ctx, post=lambda *a, **k: calls.append(1) or Limited(), **kw))
        self.assertEqual(len(calls), 1)
        self.assertEqual(job['assessment']['generator'], 'rules')


if __name__ == '__main__':
    unittest.main()
