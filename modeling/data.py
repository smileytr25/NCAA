"""Shared, cutoff-safe modeling data and explicit venue corrections."""

import json

import pandas as pd


def tournament_game_ids(connection):
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('tournament_brackets')")
        if cursor.fetchone()[0] is None:
            return set()
        cursor.execute("SELECT bracket_json FROM tournament_brackets")
        ids = set()
        for (bracket,) in cursor.fetchall():
            bracket = json.loads(bracket) if isinstance(bracket, str) else bracket
            ids.update(game["gameid"] for game in bracket.get("games", []) if game.get("gameid"))
    return ids


def load_history(connection, cutoff, season=None, inclusive=False):
    operator = "<=" if inclusive else "<"
    params = [cutoff]
    clause = ""
    if season:
        clause = " AND m.season=%s"
        params.append(season)
    history = pd.read_sql_query(f"""
        SELECT m.* FROM matchups m WHERE m.date {operator} %s {clause}
    """, connection, params=tuple(params))
    if not history.empty:
        neutral_ids = tournament_game_ids(connection)
        history.loc[history.gameid.isin(neutral_ids), ["location", "opponent_location"]] = "neutral"
        # The same aliases must be used when opponents connect the schedule graph.
        from scraper.roster_scraper import team_resolver
        resolve = team_resolver(connection, season or history.season.max())
        history["team"] = history.team.map(resolve)
        history["opponent"] = history.opponent.map(resolve)
        with connection.cursor() as cursor:
            cursor.execute("SELECT season,team FROM conferences WHERE conference <> 'Not D1'")
            members = set(cursor.fetchall())
        history["team_is_d1"] = [(s, t) in members for s, t in zip(history.season, history.team)]
        history["opponent_is_d1"] = [(s, t) in members for s, t in zip(history.season, history.opponent)]
    return history


def game_location(connection, gameid, team, default):
    if gameid in tournament_game_ids(connection):
        return "neutral"
    with connection.cursor() as cursor:
        cursor.execute("SELECT location FROM schedule WHERE gameid=%s AND team=%s LIMIT 1", (gameid, team))
        row = cursor.fetchone()
    return row[0] if row and row[0] in {"home", "away", "neutral"} else default


def load_net_rankings(connection, cutoff):
    net = pd.read_sql_query("SELECT season,team,net_rank,source_through_date FROM net_rankings WHERE source_through_date < %s",
                            connection, params=(cutoff,))
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('bracket_net_snapshots')")
        if cursor.fetchone()[0]:
            cursor.execute("SELECT season,snapshot_date,rankings FROM bracket_net_snapshots WHERE snapshot_date < %s", (cutoff,))
            archived = []
            for season, day, rows in cursor.fetchall():
                rows = json.loads(rows) if isinstance(rows, str) else rows
                archived.extend({"team": row["team"], "net_rank": row["net_rank"], "season": season,
                                 "source_through_date": day} for row in rows)
            if archived:
                net = pd.concat([net, pd.DataFrame(archived)], ignore_index=True)
    return net
