import unittest

from utility.game_broadcasts import dedupe_fixtures


def game(gameid, away, home, day="2026-11-25"):
    return {"gameid": gameid, "date": day, "away_team": away, "home_team": home}


class DedupeFixturesTests(unittest.TestCase):
    def test_flipped_copy_keeps_espn_order(self):
        rows = [game("a", "Kansas State", "Gonzaga"), game("b", "Gonzaga", "Kansas State")]
        listings = [{"game_date": "2026-11-25", "away_team": "Gonzaga", "home_team": "Kansas St."}]
        self.assertEqual([row["gameid"] for row in dedupe_fixtures(rows, listings)], ["b"])

    def test_flipped_copy_without_listing_keeps_first(self):
        rows = [game("a", "Kansas State", "Gonzaga"), game("b", "Gonzaga", "Kansas State")]
        self.assertEqual([row["gameid"] for row in dedupe_fixtures(rows)], ["a"])

    def test_aliases_count_as_the_same_team(self):
        rows = [game("a", "UConn", "Duke"), game("b", "Duke", "Connecticut")]
        mappings = [{"source_name": "UConn", "canonical_name": "Connecticut"}]
        self.assertEqual(len(dedupe_fixtures(rows, (), mappings)), 1)

    def test_other_dates_and_same_order_rows_are_kept(self):
        rows = [game("a", "Kansas State", "Gonzaga"), game("b", "Gonzaga", "Kansas State", "2026-11-26"),
                game("c", "Kansas State", "Gonzaga")]
        self.assertEqual([row["gameid"] for row in dedupe_fixtures(rows)], ["a", "b", "c"])
