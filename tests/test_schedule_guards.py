from datetime import date
import unittest
from unittest.mock import MagicMock

from utility.schedule_guards import corroborated_replacements, moved_games, normalize_fixture
from scraper.schedule_scraper import parse_day_schedule
from scraper.game_broadcasts_scraper import parse_events, reconcile_day


def game(away, home):
    return dict(away_team=away, home_team=home, date='2026-11-02', gameid=f'{away}-{home}')


class ScheduleGuardTests(unittest.TestCase):
    def test_both_reported_games_are_suppressed_by_identity_and_date(self):
        for a, b in [('Wayne State (MI)', 'Detroit Mercy'), ('Paine', 'Jacksonville')]:
            self.assertIsNone(normalize_fixture('2026-11-02', a, b))
            self.assertIsNone(normalize_fixture('2026-11-02', b, a))
            self.assertEqual(normalize_fixture('2026-11-03', a, b), (a, b), 'do not blacklist future meetings')
        self.assertEqual(normalize_fixture('2026-11-02', 'Paine', 'Another Team'), ('Paine', 'Another Team'))

    def test_replacement_alias_is_scoped_not_a_paine_team_alias(self):
        self.assertEqual(normalize_fixture('2026-11-02', 'Trinity (FL)', 'Jacksonville'), ('Trinity College of Jacksonville', 'Jacksonville'))
        self.assertEqual(normalize_fixture('2026-11-03', 'Trinity (FL)', 'Jacksonville'), ('Trinity (FL)', 'Jacksonville'))

    def test_fresh_schedule_reimports_cannot_restore_either_game(self):
        html = '<div class="game_summaries">'
        for a, b in [('Wayne State (MI)', 'Detroit Mercy'), ('Paine', 'Jacksonville'), ('Trinity (FL)', 'Jacksonville')]:
            html += f'<div class="game_summary gender-m"><table class="teams"><tbody><tr><td><a>{a}</a></td><td class="right"></td></tr><tr><td><a>{b}</a></td><td class="right">7:00p</td></tr><tr><td class="desc">Men’s</td></tr></tbody></table></div>'
        rows = parse_day_schedule(html + '</div>', date(2026,11,2))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][3:5], ('Trinity College of Jacksonville', 'Jacksonville'))

    def test_explicit_exhibition_note_is_filtered_but_d2_is_not(self):
        def html(note):
            return f'<div class="game_summaries"><div class="game_summary gender-m"><table class="teams"><tbody><tr><td>Small College</td><td class="right"></td></tr><tr><td>Duke</td><td class="right">7:00p</td></tr><tr><td class="desc">{note}</td></tr></tbody></table></div></div>'
        self.assertEqual(parse_day_schedule(html('Men’s Exhibition'), date(2026,11,3)), [])
        self.assertEqual(len(parse_day_schedule(html('Men’s'), date(2026,11,3))), 2)

    def test_unique_opponent_change_requires_independent_confirmation(self):
        old, new = game('Old', 'Host'), game('New', 'Host')
        self.assertEqual(corroborated_replacements([old], [new], [new], {}), [(old, new)])
        self.assertEqual(corroborated_replacements([old], [new], [], {}), [])
        self.assertEqual(corroborated_replacements([old], [], [new], {}), [])
        self.assertEqual(corroborated_replacements([old], [new], [new], {}, completed=[old]), [])

    def test_doubleheaders_and_partial_feeds_are_not_removed(self):
        old, new = game('Old', 'Host'), game('New', 'Host')
        other = game('Other', 'Host')
        self.assertEqual(corroborated_replacements([old, other], [new, other], [new], {}), [])
        self.assertEqual(corroborated_replacements([old], [new, old], [new], {}), [])
        many = [old, game('A','B'), game('C','D'), game('E','F')]
        self.assertEqual(corroborated_replacements(many, [new], [new], {}), [])

    def test_espn_exclusion_requires_explicit_type_or_status(self):
        comp = dict(competitors=[{'homeAway':'away','team':{'location':'A'}}, {'homeAway':'home','team':{'location':'B'}}])
        payload = {'events':[dict(id='1',competitions=[comp])]}
        self.assertIsNone(parse_events(payload, date.today())[0]['excluded_reason'])
        comp['type'] = {'abbreviation':'EXH'}
        self.assertEqual(parse_events(payload, date.today())[0]['excluded_reason'], 'exhibition')
        comp['type'] = {'abbreviation':'STD'}
        comp['status'] = {'type':{'name':'STATUS_CANCELED','state':'post','completed':True}}
        self.assertEqual(parse_events(payload, date.today())[0]['excluded_reason'], 'cancelled')

    def test_previous_day_cancellation_cannot_hide_next_day_rematch(self):
        connection = MagicMock()
        stored = game('A', 'B')
        event = dict(away_names=['A'],home_names=['B'],excluded_reason='cancelled',
                     scheduled_at='2026-11-01T19:00:00Z')
        visible, added = reconcile_day(connection, date(2026,11,2), [event], [stored], {})
        self.assertEqual(visible, [stored])
        self.assertEqual(added, [])
        connection.cursor.assert_not_called()


if __name__ == '__main__':
    unittest.main()


def fixture(day, away, home):
    return dict(date=day, away_team=away, home_team=home, gameid=f'{day}-{away}-vs-{home}-m')


class MovedGameTests(unittest.TestCase):
    TODAY = '2026-11-23'

    def test_a_game_played_a_day_later_retires_its_stale_row(self):
        scheduled = [fixture('2026-11-16', 'Indiana', 'Arkansas')]
        finals = [fixture('2026-11-16', 'Other', 'Team'), fixture('2026-11-17', 'Arkansas', 'Indiana')]  # Reversed sides still match.
        retire, add = moved_games(scheduled, finals, [], today=self.TODAY)
        self.assertEqual([(r['date'], r['moved_to'], r['evidence']) for r in retire], [('2026-11-16', '2026-11-17', 'final')])
        self.assertEqual(add, [])  # The final already puts the card on the right date.

    def test_games_played_on_their_own_date_are_untouched(self):
        scheduled = [fixture('2026-11-16', 'Indiana', 'Arkansas')]
        finals = [fixture('2026-11-16', 'Indiana', 'Arkansas'), fixture('2026-11-17', 'Indiana', 'Arkansas')]
        self.assertEqual(moved_games(scheduled, finals, [], today=self.TODAY), ([], []))

    def test_an_unscraped_day_waits_instead_of_guessing(self):
        scheduled = [fixture('2026-11-14', 'High Point', 'Saint Louis')]
        finals = [fixture('2026-11-15', 'High Point', 'Saint Louis')]  # Nothing stored on Nov 14 at all.
        self.assertEqual(moved_games(scheduled, finals, [], today=self.TODAY), ([], []))

    def test_far_or_ambiguous_dates_are_left_alone(self):
        scheduled = [fixture('2026-11-10', 'A', 'B')]
        stored = [fixture('2026-11-10', 'X', 'Y')]
        self.assertEqual(moved_games(scheduled, stored + [fixture('2026-11-14', 'A', 'B')], [], today=self.TODAY), ([], []))
        two = stored + [fixture('2026-11-09', 'A', 'B'), fixture('2026-11-11', 'A', 'B')]
        self.assertEqual(moved_games(scheduled, two, [], today=self.TODAY), ([], []))

    def test_an_upcoming_game_moves_to_espns_date(self):
        scheduled = [fixture('2026-11-28', 'Duke', 'Kansas')]
        listings = [fixture('2026-11-27', 'Duke', 'Kansas')]
        retire, add = moved_games(scheduled, [], listings, today=self.TODAY)
        self.assertEqual([(r['date'], r['moved_to'], r['evidence']) for r in retire], [('2026-11-28', '2026-11-27', 'espn')])
        self.assertEqual(add, [dict(date='2026-11-27', away_team='Duke', home_team='Kansas')])
