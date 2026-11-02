from datetime import date

import numpy as np
import pandas as pd


def compute_all_team_ratings(
    matchups_df,
    conn=None,
    season=None,
    ranking_date=None,
):
    all_teams = matchups_df["team"].unique()
    nat_avg_oe = matchups_df["team_ortg"].mean()
    nat_avg_de = matchups_df["team_drtg"].mean()

    team_ratings = {t: {"AdjO": nat_avg_oe, "AdjD": nat_avg_de} for t in all_teams}

    def compute_adjusted_efficiencies():
        new = {}
        for team in all_teams:
            games = matchups_df[matchups_df.team == team]
            adj_o, adj_d = [], []

            for _, game in games.iterrows():
                opponent = game.opponent
                if opponent not in team_ratings:
                    continue
                adj_o.append(game.team_ortg * (nat_avg_oe / team_ratings[opponent]["AdjD"]))
                adj_d.append(game.team_drtg * (nat_avg_oe / team_ratings[opponent]["AdjO"]))

            new[team] = {
                "AdjO": np.mean(adj_o) if adj_o else nat_avg_oe,
                "AdjD": np.mean(adj_d) if adj_d else nat_avg_de,
            }
        return new

    for _ in range(30):
        team_ratings = compute_adjusted_efficiencies()

    exponent = 10.25
    for team in all_teams:
        offense = team_ratings[team]["AdjO"]
        defense = team_ratings[team]["AdjD"]
        team_ratings[team]["Pyth"] = (offense**exponent) / (offense**exponent + defense**exponent)

    if conn is not None:
        if season is None:
            season = str(pd.to_datetime(matchups_df["date"]).dt.year.max())
        if ranking_date is None:
            ranking_date = date.today()

        rows = [
            # NumPy scalar values are rendered by psycopg2 as expressions such
            # as ``np.float64(104.2)``. PostgreSQL then interprets ``np`` as a
            # schema name. Convert every numeric rating to a native float
            # before sending the batch to the database.
            (season, ranking_date, str(team), float(ratings["AdjO"]),
             float(ratings["AdjD"]), float(ratings["Pyth"]))
            for team, ratings in team_ratings.items()
        ]
        with conn.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO team_ratings
                    (season, ranking_date, team, adjoff, adjdef, adjpythagorean)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (season, ranking_date, team) DO UPDATE SET
                    adjoff = EXCLUDED.adjoff,
                    adjdef = EXCLUDED.adjdef,
                    adjpythagorean = EXCLUDED.adjpythagorean
                """,
                rows,
            )
        conn.commit()

    return team_ratings


def get_team_sos(team, team_ratings, matchups_df):
    exponent = 10.25
    opponents = matchups_df.loc[matchups_df.team == team, "opponent"]
    adj_o = [team_ratings[opponent]["AdjO"] for opponent in opponents if opponent in team_ratings]
    adj_d = [team_ratings[opponent]["AdjD"] for opponent in opponents if opponent in team_ratings]

    sos_adj_o = np.mean(adj_o)
    sos_adj_d = np.mean(adj_d)
    sos_pyth = (sos_adj_o**exponent) / (sos_adj_o**exponent + sos_adj_d**exponent)
    return float(sos_pyth)


def get_national_sos_rankings(
    team_ratings,
    matchups_w_conferences_df,
    n=25,
    top_n_net=50,
    sort_by="SOS",
    find_rank=None,
):
    rankings = matchups_w_conferences_df.loc[
        matchups_w_conferences_df.team_conference != "Not D1", ["team", "team_conference"]
    ].drop_duplicates()
    rankings["sos"] = rankings["team"].apply(
        lambda team: get_team_sos(team, team_ratings, matchups_w_conferences_df)
    )

    rating_df = pd.DataFrame([
        {"Team": team, "AdjEM": ratings["AdjO"] - ratings["AdjD"]}
        for team, ratings in team_ratings.items()
    ]).sort_values("AdjEM", ascending=False)
    top_teams = set(rating_df["Team"].iloc[:top_n_net])

    def count_top_opponents(team):
        opponents = matchups_w_conferences_df.loc[
            matchups_w_conferences_df.team == team, "opponent"
        ]
        return sum(opponent in top_teams for opponent in opponents)

    count_column = f"top{top_n_net}_opp_count"
    rankings[count_column] = rankings["team"].apply(count_top_opponents)
    sort_column = "sos" if sort_by == "SOS" else count_column
    rankings = rankings.sort_values(sort_column, ascending=False)
    rankings["rank"] = np.arange(1, len(rankings) + 1)
    result = rankings[["rank", "team", "team_conference", "sos", count_column]].iloc[:n]

    if find_rank and isinstance(find_rank, list):
        found_ranks = {
            team: rankings.loc[rankings.team == team, "rank"].iloc[0]
            for team in find_rank
        }
        return result.reset_index(drop=True), found_ranks

    return result.reset_index(drop=True)
