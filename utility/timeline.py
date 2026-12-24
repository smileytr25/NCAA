"""Season film inputs. Never reconstruct a historical schedule from today's fixtures."""
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from utility.util import get_season


def captured_day(value):
    stamp = datetime.fromisoformat(str(value))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(ZoneInfo("America/Phoenix")).date().isoformat()


def title_history(query, season, cutoff):
    """One market board per capture day. Compare against the full prior field."""
    from utility.market_lines import title_board

    table = query("SELECT to_regclass('market_futures') AS ready", ())
    if not table or not table[0]["ready"]:
        return []
    captures = query("""SELECT source,team,probability,captured_on,captured_at
        FROM market_futures WHERE market='title' AND season=%s AND captured_on<=%s
        ORDER BY captured_on,source,team""", (season, cutoff))
    days = {}
    for row in captures:
        day = max(row["captured_on"], captured_day(row["captured_at"]))
        if day <= cutoff.isoformat():
            days.setdefault(day, {}).setdefault(row["source"], []).append(row)

    history, latest, prior = [], {}, {}
    for day, updates in sorted(days.items()):
        latest.update(updates)
        board = title_board([row for group in latest.values() for row in group], day)
        rows = board["rows"]
        if not rows:
            continue
        leaders = []
        for row in rows[:5]:
            team, chance = row["team"], row["probability"]
            change = chance - prior[team] if team in prior else None
            leaders.append(dict(team=team, probability=chance, change=change))
        history.append(dict(date=day, previous=history[-1]["date"] if history else None,
                            sources={k: v["date"] for k, v in board["sources"].items()}, rows=leaders))
        prior = {row["team"]: row["probability"] for row in rows}
    return history


def attach_predictions(query, games, season, cutoff, ratings):
    """Batch the saved matchup distributions, then use the locked season model."""
    from utility.field_odds import matchup_chance, matchup_margin, NON_D1_RATING

    day = cutoff.isoformat()
    aliases = {r["source_name"]: r["canonical_name"] for r in query(
        "SELECT source_name,canonical_name FROM name_mappings WHERE mapping_type='team'", ())}
    teams = {r["team"]: r for r in ratings if r.get("net_rating") is not None}

    def canon(team):
        names = (team, team.replace("–", "-"))
        return next((n for n in (*names, *(aliases.get(n) for n in names)) if n in teams), team)

    def key(row):
        return row["gamedate"], frozenset((row["team"], row["opponent"]))

    saved = {}
    for row in query("""SELECT team,opponent,gamedate,metrics_json,created_at FROM game_distribution_metrics
                        WHERE gamedate>=%s ORDER BY created_at""", (cutoff,)):
        if row["created_at"] and captured_day(row["created_at"]) <= day:
            saved[key(row)] = row
    points = {}
    for row in query("""SELECT team,opponent,gamedate,prediction_json,created_at FROM game_point_predictions
                        WHERE gamedate>=%s""", (cutoff,)):
        if row["created_at"] and captured_day(row["created_at"]) <= day:
            raw = row["prediction_json"]
            pred = json.loads(raw) if isinstance(raw, str) else raw
            if all((pred.get(k) or day) <= day for k in ("data_through","input_history_through","input_kenpom_date")):
                points[key(row)] = pred
    neutral = {frozenset((canon(r["home_team"]),canon(r["away_team"]))) for r in query(
        "SELECT home_team,away_team FROM game_broadcasts WHERE season=%s AND neutral_site IS TRUE", (season,))}
    for game in games:
        if game["date"] < day:
            continue
        a,b = game["away_team"],game["home_team"]
        pair = game["date"],frozenset((a,b))
        names = [canon(a),canon(b)]
        game["model_teams"] = names
        if pair in points and not game.get("ranges"):
            pred = points[pair]
            game["ranges"] = [[pred.get(t,{}).get(k) for k in ("q10","median_pts","q90")] for t in (a,b)]
            game["forecast_date"] = day
        if pair in saved:
            raw = saved[pair]["metrics_json"]
            metrics = json.loads(raw) if isinstance(raw,str) else raw
            chance = metrics.get("win_probability",{}).get(a,{}).get("p50")
            if chance is not None and 0 <= chance <= 1:
                game.update(away_chance=chance, method="Pregame simulations")
                continue
        away,home = (teams.get(t) for t in names)
        if not away and not home:
            continue
        game["neutral"] = frozenset(names) in neutral
        inputs = (
            away["net_rating"] if away else NON_D1_RATING, (away or {}).get("tempo") or 68,
            home["net_rating"] if home else NON_D1_RATING, (home or {}).get("tempo") or 68,
            0 if game["neutral"] else -1)
        game["away_chance"] = matchup_chance(*inputs)
        game["away_margin"] = round(matchup_margin(*inputs), 1)
        game["method"] = "Season model · KenPom" + (" · unrated opponent estimate" if not away or not home else "")


def supplemental_finals(query, season, cutoff, games):
    """Fill the lag after the last box-score import with confirmed ESPN finals."""
    through = max((str(g["date"])[:10] for g in games), default=season[:4]+"-10-01")
    if through >= cutoff.isoformat():
        return []
    table = query("SELECT to_regclass('game_broadcasts') AS ready", ())
    if not table or not table[0]["ready"]:
        return []
    return query("""SELECT game_date AS date,home_team,away_team,home_points,away_points,
        source_event_id AS espn_id FROM display_broadcasts
        WHERE season=%s AND source='espn' AND game_date>%s AND game_date<=%s AND is_final
        AND home_points IS NOT NULL AND away_points IS NOT NULL AND home_points<>away_points
        ORDER BY game_date,source_event_id""", (season, through, cutoff))


def timeline(query, dedupe, cutoff, today, ratings_at=None):
    season = get_season(cutoff)
    start = season[:4] + "-10-01"
    end = str(int(season[:4]) + 1) + "-10-01"
    day = cutoff.isoformat()
    live = cutoff == today
    games = query("""SELECT gameid,date,away_team,home_team,away_points,home_points
        FROM display_games WHERE season=%s AND date<=%s AND home_points IS NOT NULL
        AND away_points IS NOT NULL ORDER BY date,gameid""", (season, cutoff))
    players = query("""SELECT player,team,gameid,pts FROM players_box
        WHERE date BETWEEN %s AND %s AND player <> 'School Totals' ORDER BY pts DESC,player""", (start, cutoff))
    by_id = {g["gameid"]: g for g in games}
    for player in players:
        game = by_id.get(player.pop("gameid"))
        player["team"] = (player["team"] or "").replace("\xe2\x80\x93", "–")
        if game and player["team"] in (game["home_team"], game["away_team"]):
            game.setdefault("box", []).append(player)
    polls = query("""SELECT poll_date AS date,team,rank FROM ap_polls
        WHERE season=%s AND poll_date<=%s AND rank BETWEEN 1 AND 25 ORDER BY poll_date,rank""", (season, cutoff))
    net = query("""SELECT ranking_date AS date,team,net_rank AS rank FROM net_rankings
        WHERE season=%s AND ranking_date<=%s AND source_through_date<=%s AND net_rank=1
        ORDER BY ranking_date""", (season, cutoff, cutoff))
    champions = query("""SELECT tournament_date AS date,team,conference FROM conference_tournament_winners
        WHERE season=%s AND tournament_date<=%s""", (int(season[:4])+1, cutoff))
    logos = query("SELECT name,logo_url FROM logo_images WHERE season=%s", (season,))
    fixtures = {}
    if live:
        rows = query("""SELECT gameid,date,team AS away_team,opponent AS home_team
            FROM display_schedule WHERE season=%s AND date>=%s AND location='away' ORDER BY date,gameid""",
                     (season, start))
        fixtures = {g["gameid"]: g for g in dedupe(rows)}
    forecasts = query("""SELECT gameid,game_date AS date,away_team,home_team,captured_at,prediction_json
        FROM model_prediction_archive WHERE game_date>=%s AND game_date<%s""", (cutoff, end))
    for row in forecasts:
        captured = captured_day(row.pop("captured_at"))
        raw = row.pop("prediction_json")
        if captured > day or (live and row["gameid"] not in fixtures):
            continue
        prediction = json.loads(raw) if isinstance(raw, str) else raw
        if (prediction.get("data_through") or captured) > day:
            continue
        game = fixtures.setdefault(row["gameid"], row)
        game["forecast_date"] = captured
        game["ranges"] = [[prediction.get(team, {}).get(k) for k in ("q10", "median_pts", "q90")]
                          for team in (game["away_team"], game["home_team"])]
    archive = None
    if not live:
        rows = query("""SELECT updated_at,projection_json FROM bracket_simulations
            WHERE season=%s AND cutoff_date<=%s ORDER BY cutoff_date DESC""", (season, cutoff))
        for row in rows:
            if captured_day(row["updated_at"]) <= day:
                raw = row["projection_json"]
                archive = json.loads(raw) if isinstance(raw, str) else raw
                break
    if live:
        key = lambda g: (g["date"], frozenset((g["away_team"], g["home_team"])))
        ids = {key(g): g["gameid"] for g in fixtures.values()}
        for g in supplemental_finals(query, season, cutoff, games):
            g["gameid"] = ids.get(key(g))
            games.append(g)
    final_pairs = {(g["date"], frozenset((g["away_team"], g["home_team"]))) for g in games}
    scheduled = [g for g in fixtures.values() if g["gameid"] not in by_id
                 and (g["date"], frozenset((g["away_team"], g["home_team"]))) not in final_pairs]
    if live and ratings_at:
        attach_predictions(query, scheduled, season, cutoff, ratings_at(cutoff))
    return dict(timeline_version=2, season=season, as_of=day, live=live, games=games, scheduled=scheduled,
                title_history=title_history(query, season, cutoff), polls=polls, net=net, champions=champions, archive=archive,
                logos={r["name"]: r["logo_url"] for r in logos})
