import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from utility import static_site
from utility.static_site import Publisher, slug, strip_day


class Response:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def get_json(self):
        return self.data


GAME = {"gameid": "2026-11-28-St. John's (NY)-vs-Iona-m", "date": "2026-11-28", "away_team": "St. John's (NY)",
        "home_team": "Iona", "broadcast_source_event_id": "401", "away_points": 80, "home_points": 70}


class FakeApi:
    """Answers like the API for one day with one game, and records what was asked."""

    def __init__(self):
        self.asked = []

    def get(self, url):
        self.asked.append(url)
        path = url.split("?")[0]
        answers = {
            "/api/timeline": {"games": []}, "/api/overview": {"top_25": []}, "/api/teams": [{"team": "St. John's (NY)"}, {"team": "Iona"}],
            "/api/team-colors": {"teams": {"St. John's (NY)": {"espn_id": 2599}, "Iona": {"espn_id": 314}}},
            "/api/bracket/tournament": {"projection": None}, "/api/rankings": {"rows": []},
            "/api/games/calendar": {"min_date": "2026-11-28", "max_date": "2026-11-28"},
        }
        if path in answers:
            return Response(answers[path])
        if path == "/api/games/day":
            day = url.split("date=")[1][:10]
            return Response({"date": day, "games": [GAME] if day == "2026-11-28" else [], "in_progress": [], "scheduled": [], "players": [{"x": 1}]})
        if path.startswith("/api/teams/"):
            return Response({"team": {"team": "x"}})
        if path.endswith("/prediction"):
            return Response({"prediction": {}})
        if path.startswith("/api/games/"):
            return Response({"game": dict(GAME), "players": []})
        return Response({"error": "no"}, 404)


class StaticSiteTests(unittest.TestCase):
    def test_slugs_match_the_frontend(self):
        # frontend/src/static/static.test.js checks the same names.
        self.assertEqual(slug("2026-11-28-St. John's (NY)-vs-Iona-m"), "2026-11-28-st-john-s-ny-vs-iona-m")
        self.assertEqual(slug("Texas A&M–Corpus Christi"), "texas-a-m-corpus-christi")
        self.assertEqual(slug("Miami (FL)"), "miami-fl")

    def test_a_day_file_leaves_out_the_player_lines(self):
        self.assertEqual(strip_day({"games": [1], "players": [2]}), {"games": [1]})

    def test_two_names_sharing_a_file_is_an_error(self):
        publisher = Publisher("x", None, None, date(2026, 11, 28))
        self.assertEqual(publisher.name("teams", "Miami (FL)"), "miami-fl")
        with self.assertRaises(RuntimeError):
            publisher.name("teams", "Miami FL")

    def test_games_carry_their_espn_team_ids(self):
        publisher = Publisher("x", None, None, date(2026, 11, 28))
        publisher.espn_ids = {"St. John's (NY)": "2599", "Iona": "314"}
        with patch.object(Publisher, "espn_flip", return_value=False):
            tagged = publisher.tag(GAME)
        self.assertEqual(tagged["espn_ids"], {"away": "2599", "home": "314"})
        self.assertFalse(tagged["espn_flip"])

    def test_a_run_writes_every_file(self):
        api = FakeApi()
        with tempfile.TemporaryDirectory() as folder, patch.object(Publisher, "espn_flip", return_value=None):
            errors = Publisher(folder, api, None, date(2026, 11, 28)).run(prediction_seconds=60)
            data = Path(folder) / "data"
            names = sorted(str(path.relative_to(data)) for path in data.rglob("*.json"))
            day = json.loads((data / "days/2026-11-28.json").read_text())
            game = json.loads((data / "games/2026-11-28-st-john-s-ny-vs-iona-m.json").read_text())
            manifest = json.loads((data / "manifest.json").read_text())
        self.assertEqual(errors, [])
        for expected in ("timeline.json", "overview.json", "teams.json", "team-colors.json", "bracket.json", "rankings/ap.json",
                         "rankings/net.json", "rankings/kenpom.json", "teams/st-john-s-ny.json", "teams/iona.json",
                         "predictions/2026-11-28-st-john-s-ny-vs-iona-m.json"):
            self.assertIn(expected, names)
        self.assertNotIn("players", day)
        self.assertEqual(day["games"][0]["espn_ids"], {"away": "2599", "home": "314"})
        self.assertEqual(game["game"]["espn_ids"], {"away": "2599", "home": "314"})
        self.assertEqual(manifest["games"], 1)
        # The day after today is published too (the Games screen looks ahead).
        self.assertIn("days/2026-12-12.json", names)

    def test_the_season_starts_in_october(self):
        self.assertEqual(static_site.season_start(date(2026, 11, 28)), date(2026, 10, 1))
        self.assertEqual(static_site.season_start(date(2027, 3, 1)), date(2026, 10, 1))


if __name__ == "__main__":
    unittest.main()
