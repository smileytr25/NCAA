import unittest

from unittest import mock

from scraper import recruiting_scraper
from scraper.recruiting_scraper import SourceError, parse_class_rankings, parse_mock_draft, parse_recruit, stars_for
from utility.player_identity import repair_mojibake, roster_resolver
from utility.recruiting import attach_roster_photos, freshman_class_year, match_recruits, rank_classes, recruit_points


def recruit(rank, espn_id, schools=(), **athlete):
    return {"athlete": {"id": espn_id, "displayName": f"Player {rank}", "weight": 180.0, "height": 79.0,
                        "links": [{"rel": ["playercard"], "href": f"https://www.espn.com/x/{espn_id}"}],
                        "highSchool": {"properName": "AZ Compass Prep"},
                        "hometown": {"city": "Santa Ana", "stateAbbreviation": "CA"},
                        "position": {"abbreviation": "SF"}, **athlete},
            "grade": 95, "attributes": [{"name": "rank", "value": float(rank)}, {"name": "positionRank", "value": 1.0},
                                        {"name": "stateRank", "value": 2.0}, {"name": "regionRank", "value": 3.0}],
            "schools": list(schools)}


def school(team, status_id, description):
    return {"status": {"id": status_id, "description": description},
            "team": {"$ref": f"http://sports.core.api.espn.com/v2/x/seasons/2027/teams/{team}?lang=en"}}


class RepairMojibakeTests(unittest.TestCase):
    def test_repairs_latin1_and_nfkc_damage(self):
        self.assertEqual(repair_mojibake("Fedor Å1⁄2ugiÄ\u0087"), "Fedor Žugić")
        self.assertEqual(repair_mojibake("ThÃ©o Pierre-Justin"), "Théo Pierre-Justin")
        self.assertEqual(repair_mojibake("RaÃol Villar"), "Raúl Villar")
        self.assertEqual(repair_mojibake("AdriÃ Rodriguez"), "Adrià Rodriguez")
        self.assertEqual(repair_mojibake("Max GaspÃ"), "Max Gaspà")

    def test_leaves_clean_names_alone(self):
        for name in ("José Maria Palacios", "Åke Svensson", "João Silva", "Fedor Žugić", "D'Angelo Smith"):
            self.assertEqual(repair_mojibake(name), name)

    def test_roster_resolver_matches_repaired_box_names(self):
        resolve = roster_resolver([("2025-26", "Creighton", "Fedor Žugić")])
        self.assertEqual(resolve("Fedor Å1⁄2ugiÄ\u0087", "Creighton", "2025-26"), "Fedor Žugić")


class RecruitingParserTests(unittest.TestCase):
    def test_recruit_from_core_api(self):
        row = parse_recruit(recruit(2, "266055", [school(8, 0, "Undecided"), school(153, 3, "Signed")]), 2027)
        self.assertEqual((row["national_rank"], row["position_rank"], row["state_rank"], row["region_rank"]), (2, 1, 2, 3))
        self.assertEqual((row["player"], row["hometown"], row["state"], row["high_school"]), ("Player 2", "Santa Ana, CA", "CA", "AZ Compass Prep"))
        self.assertEqual((row["height"], row["weight"], row["stars"], row["grade"]), ('6\'7"', 180, 5, 95))
        self.assertEqual((row["committed_espn_team_id"], row["status"]), ("153", "Signed"))
        self.assertEqual(row["source_url"], "https://www.espn.com/x/266055")

    def test_verbal_commitments_read_as_committed_and_undecided_has_no_team(self):
        self.assertEqual(parse_recruit(recruit(5, "1", [school(41, 1, "Verbal")]), 2027)["status"], "Committed")
        undecided = parse_recruit(recruit(1, "2", [school(8, 0, "Undecided")]), 2027)
        self.assertEqual((undecided["status"], undecided["committed_espn_team_id"]), (None, None))

    def test_star_tiers_follow_scout_grade(self):
        self.assertEqual([stars_for(g) for g in (95, 90, 86, 79, 65, 50, None)], [5, 5, 4, 3, 2, None, None])

    def test_rejects_a_partial_class(self):
        payload = {"pageCount": 1, "items": [recruit(1, "1")]}
        with mock.patch.object(recruiting_scraper, "fetch_json", return_value=payload):
            with self.assertRaises(SourceError):
                recruiting_scraper.fetch_recruits(None, 2027)

    def test_blocked_html_is_reported_not_parsed(self):
        response = mock.Mock(status_code=200, text="<html><title>Access Denied</title></html>", url="https://x")
        client = mock.Mock(get=mock.Mock(return_value=response))
        with mock.patch.object(recruiting_scraper.RATE_LIMITER, "acquire"):
            with self.assertRaisesRegex(SourceError, "Access Denied"):
                recruiting_scraper.fetch_json(client, "https://x")

    def test_class_rankings(self):
        page = '<div class="article-body">' + "".join(
            f'<h2>{i}. <a href="/mens-college-basketball/team/_/id/{i}/x">Team {i}</a></h2>' for i in range(1, 26)) + "<h2>Editor's Picks</h2></div>"
        ranks = parse_class_rankings(page, 2027)
        self.assertEqual((len(ranks), ranks[0]["espn_team_id"], ranks[24]["espn_team_name"]), (25, "1", "Team 25"))

    def test_mock_draft(self):
        row = lambda pick: f"""<div class="mock-row"><div class="mock-row-pick-number">{pick}</div>
            <div class="mock-row-logo"><a><img alt="Utah" src="https://x/nba/uta.svg" /></a></div>
            <div class="mock-row-player"><a href="/players/p{pick}"><div class="mock-row-name">Player {pick}</div>
            <div class="mock-row-school-position">SF | Kansas </div></a></div>
            <div class="mock-row-measurements"><div class="section"><div>6'8"</div><div>230 lbs</div></div>
            <div class="section"><div>Freshman</div><div>19.7 yrs</div></div></div>
            <div class="mock-row-stats"><div class="stats-per-game"><div class="stat"><div class="value">15.3</div><div class="label">pts</div></div></div></div></div>"""
        page = ('<title>2027 NBA Mock Draft | Tankathon</title><time datetime="2026-11-22T19:23:00-06:00"></time><div class="mock-rows">'
                '<div class="mock-round-label">Round 1</div>' + "".join(row(i) for i in range(1, 31)) +
                '<div class="mock-round-label">Round 2</div>' + "".join(row(i) for i in range(31, 61)) + "</div>")
        picks, updated, year = parse_mock_draft(page)
        self.assertEqual((len(picks), year, updated[:10]), (60, 2027, "2026-11-22"))
        first = picks[0]
        self.assertEqual((first["round"], first["school"], first["position"], first["age"], first["stats"]["pts"]), (1, "Kansas", "SF", 19.7, 15.3))
        self.assertEqual(first["nba_logo_url"], "https://a.espncdn.com/i/teamlogos/nba/500/utah.png")
        self.assertEqual(picks[30]["round"], 2)


class ClassRankingTests(unittest.TestCase):
    def test_recruit_points_scale_with_grade_and_ignore_ungraded(self):
        self.assertEqual([recruit_points(grade) for grade in (95, 80, 70, 0, None)], [250, 100, 0, 0, 0])

    def test_quality_beats_quantity_and_conferences_rank_separately(self):
        conferences = {"Duke": "ACC", "UNC": "ACC", "Kansas": "Big 12"}
        recruits = [{"player": "A", "grade": 95, "committed_team": "Duke"}, {"player": "B", "grade": 94, "committed_team": "Duke"},
                    *({"player": f"K{i}", "grade": 80, "committed_team": "Kansas"} for i in range(6)),
                    {"player": "C", "grade": 82, "committed_team": "UNC"}, {"player": "D", "grade": 0, "committed_team": "Elon"},
                    {"player": "E", "grade": 90, "committed_team": None}]
        teams = rank_classes(recruits, conferences.get)
        self.assertEqual([(t["team"], t["rank"], t["conference_rank"]) for t in teams],
                         [("Duke", 1, 1), ("Kansas", 2, 1), ("UNC", 3, 2)])
        # Second commit is weighted e^(-1/16): 250 + 240 * 0.9394.
        self.assertEqual(teams[0]["points"], 475.5)
        self.assertEqual(teams[0]["conference_teams"], 2)

    def test_equal_points_share_a_rank(self):
        teams = rank_classes([{"player": "A", "grade": 88, "committed_team": "X"}, {"player": "B", "grade": 88, "committed_team": "Y"},
                              {"player": "C", "grade": 85, "committed_team": "Z"}], lambda team: None)
        self.assertEqual([t["rank"] for t in teams], [1, 1, 3])
        self.assertEqual([t["conference_rank"] for t in teams], [None, None, None])


class MatchRecruitsTests(unittest.TestCase):
    def test_freshman_class_year(self):
        self.assertEqual(freshman_class_year("2026-27"), 2026)

    def test_prefers_committed_team_then_unique_name(self):
        recruits = [{"player": "Jordan Smith", "committed_team": "Arkansas", "national_rank": 2},
                    {"player": "Jordan Smith", "committed_team": "Duke", "national_rank": 50},
                    {"player": "Tyran Stokes", "committed_team": "Kentucky", "national_rank": 1}]
        players = match_recruits([{"player": "Jordan Smith"}, {"player": "Tyran Stokes"}, {"player": "Walk On"}],
                                 recruits, lambda team: team == "Arkansas")
        self.assertEqual([p["recruiting"] and p["recruiting"]["national_rank"] for p in players], [2, 1, None])


    def test_roster_photos_prefer_the_committed_team_then_a_unique_name(self):
        roster = [{"team": "Kansas", "player": "Tyran Stokes", "player_id": "tyran-stokes-1"},
                  {"team": "Duke", "player": "Jordan Smith", "player_id": "jordan-smith-9"},
                  {"team": "Arkansas", "player": "Jordan Smith Jr", "player_id": "jordan-smith-12"},
                  {"team": "Maryland", "player": "Baba Oladotun", "player_id": "baba-oladotun-1"},
                  {"team": "Maryland", "player": "Derik Queen", "player_id": "derik-queen-1"}]
        recruits = attach_roster_photos([{"player": "Tyran Stokes", "committed_team": "Kentucky"},
                                         {"player": "Jordan Smith", "committed_team": "Arkansas"},
                                         {"player": "Jordan Smith", "committed_team": "Texas"},
                                         {"player": "Beckham Black", "committed_team": None},
                                         {"player": "Babatunde Oladotun", "committed_team": "Maryland"},
                                         {"player": "Marcus Queen", "committed_team": "Maryland"}],
                                        roster, lambda player_id: f"/{player_id}.jpg")
        self.assertEqual([row["photo_url"] for row in recruits], ["/tyran-stokes-1.jpg", "/jordan-smith-12.jpg", None, None, "/baba-oladotun-1.jpg", None])


if __name__ == "__main__":
    unittest.main()
