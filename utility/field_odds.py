"""Every team's chance to make the NCAA tournament field, by simulating the rest of the season.

Each simulated season:
1. Draws every team's true strength: its current KenPom margin plus a shock that shrinks as the season goes
   (RATING_DRIFT x the share of games left; ratings moved SD ~4.7 from preseason to March in 2025-26).
2. Plays every remaining scheduled game. Conference games the schedule has not posted yet are added against
   conference opponents, up to the number of league games each conference played last season.
3. Plays each conference tournament in the league's own format (qualifiers, byes, campus rounds; see
   utility.conference_tournaments), seeded by conference record; the champion takes the automatic bid.
   Recorded champions keep theirs.
4. Fills the at-large spots from the rest by an at-large model fit on every Selection Sunday 2013-2026
   (modeling/tournament_history.py): wins above bubble and quality rank, with the committee's own noise.
   It picks 92% of real at-large teams out of sample.
5. Sends the lowest at-large teams and the lowest-rated champions to the Opening Round (First Four),
   as the projection does, and plays those games.

Wins above bubble (WAB) is computed the way Bart Torvik computes it: for each game, the result minus the
chance a bubble team (the 45th-best team) would have won it. On 2025-26 it matches Torvik's WAB with a
correlation of 0.99, within 0.4 games near the bubble.
"""
import math
from collections import defaultdict

import numpy as np

from utility import conference_tournaments

SIMULATIONS = 2000
RATING_DRIFT = 4.2            # SD of a rating's remaining move at the start of the season, in points per 100 possessions
GAME_SLOPE = 0.1628           # logistic slope per point of single-game margin (tournament calibration, margin only)
HOME_COURT = 3.2              # points
BUBBLE_RANK = 45              # the bubble team, for wins above bubble
NON_D1_RATING = -25.0         # opponents with no rating (non-Division I)
SEASON_GAMES = 31             # regular season plus conference tournament, for the share of the season left
REGULAR_SEASON_GAMES = 30     # a full Division I regular season; missing non-conference games are filled up to it
MAX_REGULAR_SEASON_GAMES = 31 # the Division I limit (with an exempt early-season event); added non-conference games never pass it
# At-large model (overwritten by the calibration file): logit = intercept + wab x WAB + log_rank x ln(quality rank).
DEFAULT_SELECTION = {"intercept": 5.899, "wab": 1.446, "log_rank": -1.735}
# Seed-list model (overwritten by the calibration file's "seeding" entry; see modeling.tournament_history.seeding_model):
# a higher score is a better seed.
DEFAULT_SEEDING = {"wab": 0.2723, "log_quality_rank": -2.7594, "log_sor_rank": -3.2685, "q1_wins": 0.2272,
                   "q12_wins": 0.147, "auto_bid": -0.9194}
# NET rank estimate (overwritten by the calibration file's "net_estimate"; see modeling.tournament_history.net_estimate_model):
# rank of intercept + quality_rank x efficiency rank + wab_rank x wins-above-bubble rank + win_pct x winning percentage.
# Fit on every team's Selection Sunday NET in 2025-26; it misses a top-100 team's NET by about 5 places.
DEFAULT_NET_ESTIMATE = {"intercept": 20.271, "quality_rank": 0.807, "wab_rank": 0.171, "win_pct": -29.667}
ELITE_RANK = 25               # strength of record measures a record against what a top-25 team would do
# NET quadrants by opponent rank and venue (home, neutral, away): the upper rank of quadrants 1 and 2.
QUADRANT_LIMITS = {1: (30, 50, 75), 2: (75, 100, 135)}


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


def matchup_margin(rating, tempo, opp_rating, opp_tempo, sign):
    return float((rating - opp_rating) * (tempo + opp_tempo) / 200 + sign * HOME_COURT)


def matchup_chance(rating, tempo, opp_rating, opp_tempo, sign):
    """Single-game win chance used by both the expected season and its timeline."""
    margin = matchup_margin(rating, tempo, opp_rating, opp_tempo, sign)
    return float(_sigmoid(GAME_SLOPE * margin))


def _season(teams, played, remaining, conference_games, rng, neutral=None):
    """Everything both the simulation and the single projected season start from: ratings, the bubble, results so far
    (wins above bubble, records), and the games left. Unposted conference games are added against league rivals, and
    unposted non-conference games against opponents like the team's scheduled ones, up to REGULAR_SEASON_GAMES.
    Added games are (team, opponent, home sign, counts in the league standings). `neutral` holds (home, away) pairs
    played or scheduled on a neutral floor; they get no home court."""
    neutral = neutral or set()
    names = [t["team"] for t in teams]
    index = {name: i for i, name in enumerate(names)}
    n = len(names)
    rating = np.array([t.get("rating") if t.get("rating") is not None else np.nan for t in teams], dtype=float)
    rating = np.where(np.isnan(rating), np.nanpercentile(rating, 5), rating)
    tempo = np.array([t.get("tempo") or 68.0 for t in teams], dtype=float)
    conference = [t.get("conference") for t in teams]
    order = np.argsort(-rating)
    bubble = min(BUBBLE_RANK, n)                       # small test leagues: the bubble cannot sit below the last team
    bubble_rating = rating[order[max(0, bubble - 5):bubble + 5]].mean()
    bubble_tempo = tempo.mean()

    def opponent(name):
        i = index.get(name)
        return (rating[i], tempo[i]) if i is not None else (NON_D1_RATING, 68.0)

    def bubble_win(opp_rating, opp_tempo, home_sign):
        return _sigmoid(GAME_SLOPE * ((bubble_rating - opp_rating) * (bubble_tempo + opp_tempo) / 200 + home_sign * HOME_COURT))

    wab = np.zeros(n)
    wins, losses, conf_wins, conf_games = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    results = []                                        # (team i, opponent j or -1, venue sign for i, won) per team-game
    for home, away, home_won in played:
        venue = 0 if (home, away) in neutral else 1
        for team, opp, sign, won in ((home, away, venue, home_won), (away, home, -venue, not home_won)):
            i = index.get(team)
            if i is None:
                continue
            results.append((i, index.get(opp, -1), sign, float(won)))
            wins[i] += won
            losses[i] += not won
            wab[i] += won - bubble_win(*opponent(opp), sign)
            j = index.get(opp)
            if j is not None and conference[i] and conference[i] == conference[j]:
                conf_games[i] += 1
                conf_wins[i] += won

    # Games left: scheduled ones, plus conference games not yet posted (one-sided: they count for the team only).
    games = []                                          # (team i, opponent j or -1 for non-Division I, home sign for i)
    scheduled_conf = np.zeros(n)
    for home, away in remaining:
        i, j = index.get(home), index.get(away)
        if i is None and j is None:
            continue
        venue = 0 if (home, away) in neutral else 1
        if i is not None and j is not None:
            games.append((i, j, venue))
            if conference[i] and conference[i] == conference[j]:
                scheduled_conf[i] += 1
                scheduled_conf[j] += 1
        else:
            games.append((i, -1, venue) if i is not None else (j, -1, -venue))
    members = defaultdict(list)
    for i, conf in enumerate(conference):
        if conf:
            members[conf].append(i)
    # Games each team already has: results plus scheduled games.
    known = wins + losses
    for i, j, _ in games:
        known[i] += 1
        if j >= 0:
            known[j] += 1
    imputed = []
    for conf, group in members.items():
        # Last season's league schedule length, but never more than a double round robin of this season's members
        # (leagues that shrank). League games are certain, so they are added in full.
        target = min((conference_games or {}).get(conf) or 20, 2 * (len(group) - 1))
        for i in group:
            need = int(max(0, target - conf_games[i] - scheduled_conf[i]))
            rivals = [j for j in group if j != i]
            for k in range(need):
                imputed.append((i, rivals[rng.integers(len(rivals))], 1 if k % 2 == 0 else -1, True))
    # Non-conference games not posted yet (holiday events with opponents still to be set): fill each team up to a
    # full regular season against opponents like the ones it has scheduled, on neutral courts.
    for i, *_ in imputed:
        known[i] += 1
    outside = defaultdict(list)
    for i, j, _ in games:
        if j >= 0 and conference[i] != conference[j]:
            outside[i].append(rating[j]); outside[j].append(rating[i])
    by_rating = np.argsort(rating)
    for i in range(n):
        need = int(max(0, min(REGULAR_SEASON_GAMES, MAX_REGULAR_SEASON_GAMES) - known[i]))
        if need:
            target = np.mean(outside[i]) if outside[i] else np.median(rating)
            pool = [k for k in by_rating if k != i and conference[k] != conference[i]]
            like = min(pool, key=lambda k: abs(rating[k] - target)) if pool else -1
            imputed.extend((i, like, 0, False) for _ in range(need))
    left = np.zeros(n)
    for i, j, _ in games:
        left[i] += 1
        if j >= 0:
            left[j] += 1
    for i, *_ in imputed:
        left[i] += 1
    return {"names": names, "index": index, "n": n, "rating": rating, "tempo": tempo, "conference": conference, "members": members,
            "bubble_win": bubble_win, "wab": wab, "wins": wins, "losses": losses, "conf_wins": conf_wins, "conf_games": conf_games,
            "games": games, "imputed": imputed, "left": left, "scheduled_conf": scheduled_conf, "results": results}


def committee_quality(teams, efficiency, net, sos=None):
    """Heuristic ensemble in the fitted model's log-rank units, not NCAA weights.

    Keep KenPom as the anchor. Missing or stale sources return their weight to
    efficiency. AP is a top-25 poll and supplies no numeric tail ranks.
    """
    base = np.log(efficiency)
    quality = base.copy()
    for key, weight in (("trank", .20), ("ap_rank", .05)):
        ranks = np.array([row.get(key) or np.nan for row in teams])
        valid = np.isfinite(ranks) & (ranks > 0)
        if key == "ap_rank":
            valid &= ranks <= 25
        else:
            weight = weight * np.array([max(0, 1 - row.get("trank_age", 0) / 30) for row in teams])
        quality += np.where(valid, weight * (np.log(ranks) - base), 0)
    if net is not None:
        quality += .30 * (np.log(net) - base)
    if sos is not None:
        quality += .05 * (np.log(sos) - base)
    return quality


def simulate_field(teams, played, remaining, conference_games=None, champions=None, field=None, selection=None,
                   simulations=SIMULATIONS, seed=0, neutral=None, net=None):
    """Chance of an automatic bid, an at-large bid, the field, the Opening Round, and the round of 64, per team.

    teams: [{"team", "conference", "rating" (KenPom adjusted margin), "tempo"}] for every Division I team.
    played: [(home, away, home_won)] games already played this season.
    remaining: [(home, away)] scheduled games not yet played.
    conference_games: {conference: league games per team} (last season's); missing games are added.
    champions: {conference: team} automatic bids already won.
    field: {"auto_slots", "at_large_slots", "opening": {"at-large": games, "auto": games}}.
    """
    rng = np.random.default_rng(seed)
    selection = {**DEFAULT_SELECTION, **(selection or {})}
    field = field or {"at_large_slots": 44, "opening": {"at-large": 6, "auto": 6}}
    champions = champions or {}
    season = _season(teams, played, remaining, conference_games, rng, neutral)
    names, index, n = season["names"], season["index"], season["n"]
    rating, tempo, conference, members = season["rating"], season["tempo"], season["conference"], season["members"]
    bubble_win, wab, conf_wins, conf_games = season["bubble_win"], season["wab"], season["conf_wins"], season["conf_games"]
    games, imputed, left, scheduled_conf = season["games"], season["imputed"], season["left"], season["scheduled_conf"]

    # True strength per simulation: shocks shrink as the season is played.
    share_left = np.clip(left / SEASON_GAMES, 0, 1)
    true = rating[None, :] + rng.standard_normal((simulations, n)) * (RATING_DRIFT * share_left)[None, :]

    final_wab = np.repeat(wab[None, :], simulations, axis=0)
    final_conf_wins = np.repeat(conf_wins[None, :], simulations, axis=0).astype(float)
    final_conf_games = conf_games + scheduled_conf + np.array([0.0] * n)
    for i, _, _, league in imputed:
        final_conf_games[i] += league

    def play(i, j, sign, two_sided):
        opp_true = true[:, j] if j >= 0 else np.full(simulations, NON_D1_RATING)
        opp_rating, opp_tempo = (rating[j], tempo[j]) if j >= 0 else (NON_D1_RATING, 68.0)
        pace = (tempo[i] + opp_tempo) / 200
        won = rng.random(simulations) < _sigmoid(GAME_SLOPE * ((true[:, i] - opp_true) * pace + sign * HOME_COURT))
        final_wab[:, i] += won - bubble_win(opp_rating, opp_tempo, sign)
        if two_sided:
            final_wab[:, j] += (~won) - bubble_win(rating[i], tempo[i], -sign)
        return won

    for i, j, sign in games:
        won = play(i, j, sign, j >= 0)
        if j >= 0 and conference[i] and conference[i] == conference[j]:
            final_conf_wins[:, i] += won
            final_conf_wins[:, j] += ~won
    for i, j, sign, league in imputed:
        won = play(i, j, sign, False)
        if league:
            final_conf_wins[:, i] += won

    # Conference tournaments in each league's own format (utility.conference_tournaments), seeded by conference
    # win share with a random tiebreak. The champion takes the automatic bid.
    auto = np.zeros((simulations, n), dtype=bool)
    seed_sum, seed_count = np.zeros(n), np.zeros(n)
    sims = np.arange(simulations)
    for conf, group in members.items():
        group = np.array(group)
        share = final_conf_wins[:, group] / np.maximum(1, final_conf_games[group])[None, :] + rng.random((simulations, len(group))) * 1e-3
        standing = group[np.argsort(-share, axis=1)]                     # [sims, members] by conference finish
        seed_sum[standing] += np.arange(1, len(group) + 1)[None, :]
        seed_count[group] += simulations
        if conf in champions and champions[conf] in index:
            auto[:, index[champions[conf]]] = True
            continue
        bracket = conference_tournaments.plan(conf, len(group))
        auto[sims, conference_tournaments.simulate(bracket, standing[:, :bracket["qualifiers"]], true, rng, GAME_SLOPE, HOME_COURT)] = True

    # At-large: best selection scores among the rest, with the committee's noise.
    quality_rank = np.argsort(np.argsort(-true, axis=1), axis=1) + 1
    # Monte Carlo uses a proxy for the future NET, regressing published ranks
    # toward each draw's efficiency as the remaining share grows.
    official = np.array([(net or {}).get(name, np.nan) for name in names])
    proxy = np.where(np.isfinite(official), official*(1-share_left) + quality_rank*share_left, quality_rank)
    score = selection["intercept"] + selection["wab"] * final_wab + selection["log_rank"] * committee_quality(teams, quality_rank, proxy)
    noisy = score + rng.logistic(size=score.shape)
    noisy[auto] = -np.inf
    at_large_slots = field.get("at_large_slots") or (field.get("size", 68) - len(members))
    picked = np.argsort(-noisy, axis=1)[:, :at_large_slots]
    at_large = np.zeros((simulations, n), dtype=bool)
    at_large[sims[:, None], picked] = True

    # Opening Round: the lowest at-large teams and the lowest-rated champions, paired with their neighbor.
    opening = np.zeros((simulations, n), dtype=bool)
    opening_win = np.zeros((simulations, n))
    for kind, teams_in, key in (("at-large", at_large, noisy), ("auto", auto, true)):
        games_of_kind = (field.get("opening") or {}).get(kind, 0)
        if not games_of_kind:
            continue
        masked = np.where(teams_in, key, np.inf)
        lowest = np.argsort(masked, axis=1)[:, :2 * games_of_kind]        # weakest first
        opening[sims[:, None], lowest] = True
        a, b = lowest[:, 0::2], lowest[:, 1::2]
        pace = (tempo[a] + tempo[b]) / 200
        p = _sigmoid(GAME_SLOPE * (true[sims[:, None], a] - true[sims[:, None], b]) * pace)
        opening_win[sims[:, None], a] = p
        opening_win[sims[:, None], b] = 1 - p

    in_field = auto | at_large
    # Seed line on the S-curve of the field by true strength (opening-round teams share their line).
    field_rank = np.where(in_field, np.argsort(np.argsort(np.where(in_field, -true, np.inf), axis=1), axis=1), -1)
    field_size = in_field.sum(axis=1, keepdims=True)
    seed_line = np.where(in_field, np.minimum(16, 1 + field_rank * 16 // np.maximum(field_size, 1)), 0)
    round_of_64 = in_field & ~opening
    r64 = round_of_64.mean(axis=0) + (opening * opening_win).mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        expected_seed = np.where(in_field.any(axis=0), (seed_line * in_field).sum(axis=0) / in_field.sum(axis=0), np.nan)
    return {name: {"auto_bid": float(auto[:, i].mean()), "at_large": float(at_large[:, i].mean()), "field": float(in_field[:, i].mean()),
                   "opening_round": float(opening[:, i].mean()), "round_of_64": float(r64[i]),
                   "expected_seed": None if np.isnan(expected_seed[i]) else float(expected_seed[i]),
                   "wab": float(wab[i]), "projected_wab": float(final_wab[:, i].mean()),
                   "conference_seed": float(seed_sum[i] / seed_count[i]) if seed_count[i] else None}
            for i, name in enumerate(names)}


def _balanced_champions(leagues, champions, index, title_odds):
    """Champions spread across seed lines (1, 2, 3, 4 or lower) as often as the title odds expect, summed over leagues.

    The candidate on each line is that seed (for 4 or lower, the likeliest champion seeded 4th or worse). Which league
    gets which line is the assignment with the highest combined title odds (sum of log chances), so a deep seed wins
    only where it is likeliest to. Leagues with a crowned champion are left out. Returns {conference: champion}.
    """
    from scipy.optimize import linear_sum_assignment
    open_leagues = [conf for conf in leagues if champions.get(conf) not in index]
    if not open_leagues:
        return {}
    candidates, expected = {}, np.zeros(4)
    for conf in open_leagues:
        seeds = leagues[conf][2]
        line = [seeds[k] if k < len(seeds) else None for k in range(3)]
        deep = seeds[3:]
        line.append(max(deep, key=lambda name: title_odds.get(name, 0.0)) if deep else None)
        candidates[conf] = line
        for k, name in enumerate(seeds):
            expected[min(k, 3)] += title_odds.get(name, 0.0)
    # Whole-number quotas that add up to the number of open leagues (largest remainders get the leftovers).
    quota = np.floor(expected * len(open_leagues) / max(expected.sum(), 1e-9)).astype(int)
    shares = expected * len(open_leagues) / max(expected.sum(), 1e-9)
    for k in np.argsort(-(shares - quota))[:len(open_leagues) - quota.sum()]:
        quota[k] += 1
    slots = [k for k in range(4) for _ in range(quota[k])]
    cost = np.array([[-math.log(max(title_odds.get(candidates[conf][k], 0.0), 1e-6)) if candidates[conf][k] else 1e6
                      for k in slots] for conf in open_leagues])
    rows, cols = linear_sum_assignment(cost)
    return {open_leagues[r]: candidates[open_leagues[r]][slots[c]] for r, c in zip(rows, cols)}


def _rank(values, descending=True):
    """1 for the best value."""
    return np.argsort(np.argsort(-values if descending else values, kind="stable"), kind="stable") + 1


def net_estimate(quality_rank, wab, wins, losses, weights=None):
    """Estimated NET rank for every team from its efficiency rank, wins above bubble and record."""
    w = {**DEFAULT_NET_ESTIMATE, **(weights or {})}
    games = wins + losses
    win_pct = np.where(games > 0, wins / np.maximum(games, 1e-9), 0.5)
    score = w["intercept"] + w["quality_rank"] * quality_rank + w["wab_rank"] * _rank(wab) + w["win_pct"] * win_pct
    return _rank(score, descending=False)


def project_season(teams, played, remaining, conference_games=None, champions=None, selection=None, seed=0, title_odds=None,
                   neutral=None, seeding=None, net=None, net_weights=None):
    """One projected season, from today's ratings to Selection Sunday.

    1. Every remaining game counts as its expected result (a 70% favorite banks 0.7 wins), giving each team's
       projected record, conference record and wins above bubble.
    2. Conference tournaments are seeded by projected conference win share (ties to the better rating) and played in
       each league's own format, the likelier team winning every game (home court in campus rounds). Those games
       go on each team's record and wins above bubble. A champion already crowned keeps its bid.
       Favorites game by game would hand nearly every title to the No. 1 seed, but top seeds win only about a
       third of conference tournaments (9 of 26 with a known champion seed in 2026; the simulation expects ~40%).
       With `title_odds` ({team: chance to win its conference tournament}, from simulate_field), champions are
       spread across seed lines as the odds expect (see _balanced_champions), and each wins every game it plays.
    3. Each team's Selection Sunday profile (wins above bubble, quality rank) gets the at-large model's score, which
       selects the at-large teams; the seed-list model (DEFAULT_SEEDING) orders the field from the team sheet: wins
       above bubble, quality rank, strength of record, Quadrant 1 and 1-2 wins, and whether the bid is automatic.

    Returns {"teams": {name: profile}, "conferences": {conference: {"plan", "standings", "rounds", "champion"}}}.
    Callers select the field from it: champions take the automatic bids, the rest rank by `selection_score`.
    """
    rng = np.random.default_rng(seed)
    selection = {**DEFAULT_SELECTION, **(selection or {})}
    seeding = {**DEFAULT_SEEDING, **{k: v for k, v in ((seeding or {}).get("weights") or seeding or {}).items() if k in DEFAULT_SEEDING}}
    champions = champions or {}
    season = _season(teams, played, remaining, conference_games, rng, neutral)
    names, index, n = season["names"], season["index"], season["n"]
    rating, tempo, conference, members, bubble_win = season["rating"], season["tempo"], season["conference"], season["members"], season["bubble_win"]
    wab, wins, losses = season["wab"].copy(), season["wins"].copy(), season["losses"].copy()
    # Every team-game of the projected season, (team, opponent or -1, venue sign, wins: 0-1, expected for games to
    # come), for the team-sheet numbers the seed list uses: quadrant wins and strength of record.
    log = list(season["results"])
    conf_wins, conf_losses = season["conf_wins"].copy(), season["conf_games"] - season["conf_wins"]

    def p_win(i, j, sign):
        opp_rating, opp_tempo = (rating[j], tempo[j]) if j >= 0 else (NON_D1_RATING, 68.0)
        return matchup_chance(rating[i], tempo[i], opp_rating, opp_tempo, sign)

    def bank(i, j, sign, p, two_sided, league):
        opp = (rating[j], tempo[j]) if j >= 0 else (NON_D1_RATING, 68.0)
        log.append((i, j, sign, p))
        if two_sided:
            log.append((j, i, -sign, 1 - p))
        wins[i] += p; losses[i] += 1 - p; wab[i] += p - bubble_win(*opp, sign)
        if league:
            conf_wins[i] += p; conf_losses[i] += 1 - p
        if two_sided:
            wins[j] += 1 - p; losses[j] += p; wab[j] += (1 - p) - bubble_win(rating[i], tempo[i], -sign)
            if league:
                conf_wins[j] += 1 - p; conf_losses[j] += p

    for i, j, sign in season["games"]:
        league = j >= 0 and conference[i] is not None and conference[i] == conference[j]
        bank(i, j, sign, p_win(i, j, sign), j >= 0, league)
    for i, j, sign, league in season["imputed"]:
        bank(i, j, sign, p_win(i, j, sign), False, league)
    regular = {"wins": wins.copy(), "losses": losses.copy(), "conf_wins": conf_wins.copy(), "conf_losses": conf_losses.copy(), "wab": wab.copy()}

    # Standings and seeds for every league first, so the champion picks can be balanced across leagues.
    leagues = {}
    for conf, group in members.items():
        share = {i: conf_wins[i] / max(1e-9, conf_wins[i] + conf_losses[i]) for i in group}
        standings = sorted(group, key=lambda i: (-share[i], -rating[i]))
        bracket = conference_tournaments.plan(conf, len(group))
        leagues[conf] = (standings, bracket, [names[i] for i in standings[:bracket["qualifiers"]]])
    picks = _balanced_champions(leagues, champions, index, title_odds) if title_odds else {}

    conferences = {}
    tournament_wins = np.zeros(n, dtype=int)
    for conf, group in members.items():
        standings, bracket, seeds = leagues[conf]
        recorded = champions.get(conf) if champions.get(conf) in index else None

        def win_chance(a, b, home):
            return p_win(index[a], index[b], home)
        rounds = conference_tournaments.project(bracket, seeds, win_chance, recorded or picks.get(conf))
        # Finals of a completed league are already in the dated game log.
        for round_ in ([] if recorded else rounds):
            for game in round_["games"]:
                (sa, a), (sb, b) = game["teams"]
                ia, ib = index[a], index[b]
                home = (1 if sa < sb else -1) if game["campus"] else 0
                a_won = game["winner"] == a
                for me, opp, sign, won in ((ia, ib, home, a_won), (ib, ia, -home, not a_won)):
                    log.append((me, opp, sign, float(won)))
                    tournament_wins[me] += int(won)
                    wins[me] += won; losses[me] += not won
                    wab[me] += won - bubble_win(rating[opp], tempo[opp], sign)
        champion = rounds[-1]["games"][0]["winner"] if rounds else seeds[0]
        conferences[conf] = {"plan": bracket, "standings": [names[i] for i in standings], "rounds": rounds,
                             "champion": recorded or champion, "recorded": recorded is not None, "upset_pick": conf in picks}

    quality_rank = np.argsort(np.argsort(-rating)) + 1
    seed_of = {name: k + 1 for c in conferences.values() for k, name in enumerate(c["standings"])}
    champions_now = {c["champion"] for c in conferences.values()}

    # The NET the team sheet will carry on Selection Sunday. Until the NET is published it is estimated from the
    # projected season (efficiency rank, wins above bubble, record). Once published, the real NET is blended in by the
    # share of the season played, so by Selection Sunday it is the real one.
    projected_net = net_estimate(quality_rank, wab, wins, losses, net_weights)
    current_net = net_estimate(quality_rank, season["wab"], season["wins"], season["losses"], net_weights)
    real = np.array([float((net or {}).get(name, np.nan)) for name in names])
    has_real = ~np.isnan(real)
    played_games = season["wins"] + season["losses"]
    share = float(np.mean(played_games / np.maximum(played_games + season["left"], 1))) if has_real.any() else 0.0
    if has_real.any():
        current_net = np.where(has_real, real, current_net)
        blended = np.where(has_real, share * real + (1 - share) * projected_net, projected_net)
        selection_sunday_net = _rank(blended, descending=False)
    else:
        selection_sunday_net = projected_net

    # Team-sheet numbers. Quadrants use the Selection Sunday NET above; strength of record is wins above what a
    # top-25 team would win, ranked.
    elite = rating[np.argsort(-rating)[max(0, min(ELITE_RANK, n) - 5):min(ELITE_RANK, n) + 5]].mean()
    q1_wins, q12_wins, above_elite = np.zeros(n), np.zeros(n), np.zeros(n)
    difficulty, opponents = np.zeros(n), np.zeros(n)
    for i, j, sign, won in log:
        opp_rating, opp_tempo = (rating[j], tempo[j]) if j >= 0 else (NON_D1_RATING, 68.0)
        above_elite[i] += won - float(_sigmoid(GAME_SLOPE * ((elite - opp_rating) * (tempo.mean() + opp_tempo) / 200 + sign * HOME_COURT)))
        if j < 0:
            continue
        difficulty[i] += 1 - bubble_win(opp_rating, opp_tempo, sign)
        opponents[i] += 1
        venue = 0 if sign > 0 else 1 if sign == 0 else 2
        if selection_sunday_net[j] <= QUADRANT_LIMITS[1][venue]:
            q1_wins[i] += won
            q12_wins[i] += won
        elif selection_sunday_net[j] <= QUADRANT_LIMITS[2][venue]:
            q12_wins[i] += won
    sor_rank = np.argsort(np.argsort(-above_elite)) + 1
    auto_bid = np.array([name in champions_now for name in names], dtype=float)
    # SOS is the expected loss rate of a bubble team on this D-I schedule.
    sos = _rank(difficulty / np.maximum(1, opponents))
    log_quality = committee_quality(teams, quality_rank, selection_sunday_net, np.where(opponents, sos, quality_rank))
    score = selection["intercept"] + selection["wab"] * wab + selection["log_rank"] * log_quality
    selection_rank = _rank(score)
    seed_score = (seeding["wab"] * wab + seeding["log_quality_rank"] * log_quality + seeding["log_sor_rank"] * np.log(sor_rank)
                  + seeding["q1_wins"] * q1_wins + seeding["q12_wins"] * q12_wins + seeding["auto_bid"] * auto_bid)
    profiles = {}
    for i, name in enumerate(names):
        profiles[name] = {
            "record": [round(float(wins[i]), 1), round(float(losses[i]), 1)],
            "regular_season_record": [round(float(regular["wins"][i]), 1), round(float(regular["losses"][i]), 1)],
            "conference_record": [round(float(regular["conf_wins"][i]), 1), round(float(regular["conf_losses"][i]), 1)],
            "conference_finish": seed_of.get(name), "conference_champion": name in champions_now,
            "wab": round(float(wab[i]), 2), "quality_rank": int(quality_rank[i]),
            "selection_score": round(float(score[i]), 3), "selection_rank": int(selection_rank[i]),
            "sor_rank": int(sor_rank[i]), "q1_wins": round(float(q1_wins[i]), 1), "q12_wins": round(float(q12_wins[i]), 1),
            "projected_sos": int(sos[i]) if opponents[i] else None,
            "trank": teams[i].get("trank"), "trank_date": teams[i].get("trank_date"),
            "ap_rank": teams[i].get("ap_rank"), "kenpom_rank": teams[i].get("kenpom_rank"),
            "projected_tournament_wins": int(tournament_wins[i]) if conference[i] not in champions else None,
            "seed_score": round(float(seed_score[i]), 3),
            "net_now": int(current_net[i]), "net_now_estimated": not bool(has_real[i]), "projected_net": int(selection_sunday_net[i])}
    return {"teams": profiles, "conferences": conferences}
