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
        AND EXISTS (SELECT 1 FROM display_games g WHERE g.gameid=m.gameid)
    """, connection, params=tuple(params))
    if not history.empty:
        neutral_ids = tournament_game_ids(connection)
        history.loc[history.gameid.isin(neutral_ids), ["location", "opponent_location"]] = "neutral"
        # The same aliases must be used when opponents connect the schedule graph.
        from scraper.roster_scraper import team_resolver
        resolve = team_resolver(connection, season or history.season.max())
        history["team"] = history.team.map(resolve)
        history["opponent"] = history.opponent.map(resolve)
        # Daily summaries designate first/second teams, not actual venues.
        from utility.game_broadcasts import name_key
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('game_broadcasts')")
            if cursor.fetchone()[0]:
                cursor.execute(f"""SELECT game_date,away_team,home_team FROM game_broadcasts b
                    WHERE (to_jsonb(b)->>'neutral_site')::boolean IS TRUE AND game_date {operator} %s""", (cutoff,))
                neutral_pairs = {(str(day)[:10], tuple(sorted((name_key(resolve(a)), name_key(resolve(b))))))
                                 for day, a, b in cursor.fetchall()}
                neutral_mask = [(str(day)[:10], tuple(sorted((name_key(a), name_key(b))))) in neutral_pairs
                                for day, a, b in zip(history.date, history.team, history.opponent)]
                history.loc[neutral_mask, ['location', 'opponent_location']] = 'neutral'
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


def load_pregame_kenpom(connection, cutoff):
    """Never use game-day/later ratings to reconstruct a pregame forecast."""
    from utility.util import get_season
    season = get_season(cutoff)
    rows = pd.read_sql_query('''SELECT season,ranking_date,team,off_rating,def_rating,tempo
        FROM kenpom_rankings WHERE season=%s AND ranking_date=(
            SELECT MAX(ranking_date) FROM kenpom_rankings WHERE season=%s AND ranking_date<%s)
        ORDER BY kenpom_rank''', connection, params=(season, season, cutoff))
    if not rows.empty:
        from scraper.roster_scraper import team_resolver
        resolve = team_resolver(connection, season)
        with connection.cursor() as cursor:
            cursor.execute('''SELECT team FROM conferences WHERE season=%s
                UNION SELECT team FROM schedule WHERE season=%s
                UNION SELECT opponent FROM schedule WHERE season=%s''', (season, season, season))
            known = {row[0] for row in cursor.fetchall()}
        explicit_aliases = {
            'Cal St. Bakersfield': 'Cal State Bakersfield',
            'Cal St. Fullerton': 'Cal State Fullerton',
            'Grambling St.': 'Grambling', 'Sam Houston St.': 'Sam Houston',
            'Southeast Missouri': 'Southeast Missouri State',
        }
        def canonical(name):
            resolved = resolve(name)
            target = explicit_aliases.get(resolved)
            if target in known:
                return target
            # KenPom abbreviates terminal "State" even where no alias row
            # exists. Require an exact current-season school before expanding.
            expanded = resolved[:-4] + ' State' if resolved.endswith(' St.') else resolved
            return expanded if expanded in known else resolved
        rows['team'] = rows.team.map(canonical)
    return rows
