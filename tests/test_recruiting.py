import unittest

from scraper.recruiting_scraper import parse_class_rankings, parse_mock_draft, parse_player_ranks, parse_player_rankings
from utility.player_identity import repair_mojibake, roster_resolver
from utility.recruiting import freshman_class_year, match_recruits


def ranking_row(rank, espn_id, name, school=""):
    return f"""<tr class="oddrow player-3550-{espn_id}"><td>{rank}</td>
    <td><div class="name"><a href="https://www.espn.com/college-sports/basketball/recruiting/player/_/id/{espn_id}/x"><strong>{name}</strong></a></div></td>
    <td><b>SF</b></td><td>Santa Ana, CA<br>AZ Compass Prep</td><td>6'7''</td><td>180</td>
    <td><ul class="mod-rating"><li class="star five-star"></li></ul></td><td>95<td>{school}</td></tr>"""


SIGNED = """<div class="school-logo"><a href="https://www.espn.com/college-sports/basketball/recruiting/school/_/id/153/class/2027/unc">
<img src="x.png"/></a><div class="school-status"><span class="school-name">N Carolina<br /></span>Signed<br /></div></div>"""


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
    def test_player_rankings(self):
        page = "<table>" + "".join(ranking_row(i, 1000 + i, f"Player {i}", SIGNED if i == 2 else "") for i in range(1, 101)) + "</table>"
        players = parse_player_rankings(page, 2027)
        self.assertEqual(len(players), 100)
        second = players[1]
        self.assertEqual((second["national_rank"], second["player"], second["state"], second["high_school"]), (2, "Player 2", "CA", "AZ Compass Prep"))
        self.assertEqual((second["height"], second["weight"], second["stars"], second["grade"]), ('6\'7"', 180, 5, 95))
        self.assertEqual((second["committed_espn_team_id"], second["status"]), ("153", "Signed"))
        self.assertIsNone(players[0]["committed_espn_team_id"])

    def test_rejects_partial_rankings(self):
        with self.assertRaises(ValueError):
            parse_player_rankings("<table>" + ranking_row(1, 1, "Only One") + "</table>", 2027)

    def test_player_ranks(self):
        page = "<div>Scout Grade 95 <b>1</b> POSITION <b>3</b> REGIONAL <b>2nd</b> STATE</div>"
        self.assertEqual(parse_player_ranks(page), {"position_rank": 1, "region_rank": 3, "state_rank": 2})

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


if __name__ == "__main__":
    unittest.main()
