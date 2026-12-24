"""Men's 2027 site allocation. City centers for travel, not tip-off coordinates.
Hosts/dates https://www.ncaa.com/mens-final-four/future-info
Opening sites https://www.ncaa.com/news/basketball-men/article/2026-07-09/wichita-serve-2027-and-2028-opening-round-host-march-madness
"""
from collections import Counter, defaultdict
from itertools import permutations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linear_sum_assignment, milp

from utility.venues import home_sites, miles, previous_season

# City: venue, first day of play in March, hosts, coordinates
SITES = {
    "Dayton": ("UD Arena", 16, {"Dayton"}, (39.76, -84.19)),
    "Wichita": ("INTRUST Bank Arena", 16, {"Wichita State"}, (37.69, -97.34)),
    "Pittsburgh": ("PPG Paints Arena", 18, {"Duquesne"}, (40.44, -80.00)),
    "Omaha": ("CHI Health Center", 18, {"Creighton"}, (41.26, -95.94)),
    "Fort Worth": ("Ariat Arena", 18, {"North Texas"}, (32.75, -97.33)),
    "Spokane": ("Numerica Veterans Arena", 18, {"Idaho"}, (47.66, -117.43)),
    "Charlotte": ("Spectrum Center", 19, {"Charlotte"}, (35.23, -80.84)),
    "Minneapolis": ("Target Center", 19, {"Minnesota"}, (44.98, -93.27)),
    "Louisville": ("KFC Yum! Center", 19, {"Louisville"}, (38.25, -85.76)),
    "Sacramento": ("Golden 1 Center", 19, {"Sacramento State", "Sac State"}, (38.58, -121.49)),
    "San Antonio": ("Frost Bank Center", 25, {"UTSA"}, (29.42, -98.49)),
    "Los Angeles": ("Crypto.com Arena", 25, {"Pepperdine"}, (34.05, -118.24)),
    "Kansas City": ("T-Mobile Center", 26, set(), (39.10, -94.58)),
    "New York": ("Madison Square Garden", 26, {"St. John's (NY)", "St. John's"}, (40.75, -73.99)),
    "Detroit": ("Ford Field", 3, set(), (42.33, -83.05)),
}
HOSTS = {
    "Detroit": "Michigan State University",
    "Dayton": "University of Dayton", "Wichita": "Wichita State University",
    "Pittsburgh": "Duquesne University", "Omaha": "Creighton University",
    "Fort Worth": "University of North Texas", "Spokane": "University of Idaho",
    "Charlotte": "UNC Charlotte & ACC", "Minneapolis": "University of Minnesota",
    "Louisville": "University of Louisville", "Sacramento": "Sacramento State",
    "San Antonio": "UTSA", "Los Angeles": "Pepperdine University",
    "Kansas City": "Big 12 Conference", "New York": "Big East & St. John's University",
}
REGIONAL = {"West": "Los Angeles", "South": "San Antonio", "Midwest": "Kansas City", "East": "New York"}
PODS = [city for city, site in SITES.items() if site[1] in (18, 19)]
OPENING = ["Dayton", "Wichita"]


def geography(query, season, cutoff):
    homes, blocked = {}, defaultdict(set)
    if not all(query("SELECT to_regclass(%s) AS ready", (table,), one=True)["ready"]
               for table in ("game_sites", "game_broadcasts", "places")):
        return homes, blocked
    for year in (previous_season(season), season):
        rows = query("""SELECT b.home_team,b.away_team,s.city,s.state,s.venue_name,
            COALESCE(b.neutral_site,s.neutral_site) AS neutral_site
            FROM game_broadcasts b JOIN game_sites s ON s.espn_event_id=b.source_event_id
            WHERE b.source='espn' AND b.season=%s AND b.game_date<=%s""", (year, cutoff))
        homes.update(home_sites(rows))
    coords = {(p["city"], p["state"]): (p["latitude"], p["longitude"]) for p in
              query("SELECT city,state,latitude,longitude FROM places WHERE resolved AND latitude IS NOT NULL AND longitude IS NOT NULL")}
    visits = Counter((r[side], r["venue_name"]) for r in rows for side in ("home_team", "away_team"))
    aliases = {"Dickies Arena": "Fort Worth", "Spokane Arena": "Spokane", "University of Dayton Arena": "Dayton"}
    for city, (venue, *_) in SITES.items():
        for (team, name), count in visits.items():
            if count > 3 and (name == venue or aliases.get(name) == city):
                blocked[city].add(team)
    return {team: coords[place] for team, place in homes.items() if place in coords}, blocked


def assign(field, homes, blocked):
    """Name intact regions, then jointly allocate 16 pods with two per site.
    Include every possible Opening Round winner when checking exclusions.
    """
    def eligible(teams, city):
        _, day, hosts, _ = SITES[city]
        return all(t["team"] not in hosts and t["team"] not in blocked.get(city, ())
                   and not (t["team"] in ("BYU", "Brigham Young") and day in (19, 26)) for t in teams)

    def distance(team, city):
        return miles(homes[team["team"]], SITES[city][3]) if team["team"] in homes else 0

    def entries(region):
        return [t for g in region["games"] for side in ("top", "bottom") for t in g[side]["teams"]]

    regions = sorted(field["regions"], key=lambda r: entries(r)[0]["seed_list"])
    groups = [entries(r) for r in regions]
    possible = [order for order in permutations(REGIONAL)
                if all(eligible(group, REGIONAL[name]) for group, name in zip(groups, order))]
    if not possible:
        return None
    # No. 1 gets the first choice, then the next No. 1, subject to exclusions.
    names = min(possible, key=lambda order: tuple(round(distance(g[0], REGIONAL[n]))
                                                  for g, n in zip(groups, order)))
    # A play-in occupies one slot even though two teams are eligible.
    pods = []
    for name, region in zip(names, regions):
        for i in range(4):
            games = region["games"][2*i:2*i+2]
            pods.append((name, i, [t for g in games for side in ("top", "bottom") for t in g[side]["teams"]]))
    costs, allowed, dates = [], [], []
    for _, _, teams in pods:
        leader = min(teams, key=lambda t: t["seed_list"])
        for city in PODS:
            costs.append((18-leader["seed_list"]) * distance(leader, city)
                         + .06 * sum(distance(t, city) for t in teams))
            allowed.append(eligible(teams, city))
            dates.append((len(teams)-4) if SITES[city][1] == 18 else 0)
    # Six Tuesday winners feed Thursday, six Wednesday winners feed Friday.
    matrix = np.vstack([np.kron(np.eye(16), np.ones(8)), np.tile(np.eye(8), (1, 16)), dates])
    rhs = [1]*16 + [2]*8 + [6]
    solution = milp(costs, integrality=1, bounds=Bounds(0, np.array(allowed, dtype=float)),
                    constraints=LinearConstraint(matrix, rhs, rhs))
    if not solution.success:
        return None
    locations = {}
    for (name, i, _), j in zip(pods, solution.x.reshape(16, 8).argmax(axis=1)):
        locations[name, i] = PODS[j]
    opening = defaultdict(list)
    for name, region in zip(names, regions):
        for i, game in enumerate(region["games"]):
            for side in (game["top"], game["bottom"]):
                if side["play_in"]:
                    city = locations[name, i//2]
                    opening[SITES[city][1]-2].append((name, side, city))
    playins = {}
    for day, games in opening.items():
        costs = [[sum(distance(t, site) for t in side["teams"]) + 2*miles(SITES[site][3], SITES[dest][3])
                  if eligible(side["teams"], site) else np.inf for site in OPENING*3] for _, side, dest in games]
        try:
            rows, choices = linear_sum_assignment(costs)
        except ValueError:
            return None
        for i, j in zip(rows, choices):
            region, side, _ = games[i]
            playins[region, side["seed"]] = (OPENING[j%2], day)
    rename = {r["name"]: name for r, name in zip(regions, names)}
    for r, name in zip(regions, names):
        r["name"] = name
        for t in entries(r):
            t["region"] = name
    for g in field["first_four"]:
        g["region"] = rename[g["region"]]
    placement = field["placement"]
    placement["region_totals"] = {rename[r]: v for r, v in placement["region_totals"].items()}
    placement["located_teams"] = sum(t["team"] in homes for t in field["field"])
    field["regions"] = [regions[i] for i in (0, 3, 1, 2)]
    return locations, playins


def attach_games(result, plan):
    locations, playins = plan
    for bracket in [result, *result.get("strategies", {}).values()]:
        for g in bracket["games"]:
            region, slot, r = g["region"], g["slot"], g["round"]
            if r == 0:
                city, day = playins[region, slot]
            else:
                city = (locations[region, slot//2 if r == 1 else slot] if r <= 2 else
                        REGIONAL[region] if r <= 4 else "Detroit")
                day = SITES[city][1] + (2 if r in (2, 4, 6) else 0)
            g["site"] = {"city": city, "venue": SITES[city][0], "host": HOSTS.get(city), "date": f"2027-{4 if r>=5 else 3:02}-{day:02}",
                         "projected": True}
