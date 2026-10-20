import numpy as np
import pandas as pd
from flask import jsonify


def get_player_pg_stats(player, players_box_df, team=None):
    if player not in players_box_df["player"].unique():
        raise Exception("player not found in data")

    player_games = players_box_df[players_box_df.player.eq(player)]

    if team:
        player_games = player_games[player_games.team.eq(team)]

    if len(player_games) == 0:
        raise Exception(f"player {player} not found on team {team}")
    
    player_team = player_games.iloc[0]["team"]
    conference = player_games.iloc[0]["conference"]

    pg_stats = (
        player_games
        .drop(["gameid", "date", "team", "opponent", "result", "role", "conference"], axis=1)
        .groupby("player")
        .agg("mean")
    )

    pg_stats["player"] = player 
    pg_stats["team"] = player_team 
    pg_stats["conference"] = conference 
    pg_stats["gp"] = len(player_games[player_games.mp > 0])
    pg_stats["gs"] = len(player_games[player_games.role == "Starter"])

    col_order = [
        "player", "team", "conference", "gp", "gs", "mp", "pts", "fgm", "fga",
        "fg_pct", "fg2m", "fg2a", "fg2_pct", "fg3m", "fg3a", "fg3_pct", "ftm",
        "fta", "ft_pct", "orb", "drb", "trb", "ast", "stl", "blk", "tov", "pf",
        "gmsc"
    ]

    return pg_stats[col_order].reset_index(drop=True)

def get_players_pg_stats(players, players_box_df):
    frames = [get_player_pg_stats(player, players_box_df) for player in players]
    df = pd.concat(frames, axis=0)
    return df 


def get_team_player_pg_stat_leaders(team, stat, players_box_df, n=None):
    if team not in players_box_df["team"].unique() or stat not in players_box_df.columns:
        raise Exception("Team or stat is not valid")

    players = players_box_df.loc[players_box_df.team == team, "player"].unique()
    df = get_players_pg_stats(players, players_box_df)
    df[stat] = df[stat].astype(float)
    df = df.sort_values(stat, ascending=False).loc[:, ["player", stat]]
    df[stat] = df[stat].map("{:.3f}".format)
    df["rank"] = np.arange(1, len(df) + 1)

    result = df[["rank", "player", stat]]
    return result if n is None else result.head(n)


def get_team_player_pg_stat_rank(team, stat, player, players_box_df):
    if stat not in players_box_df.columns:
        raise Exception("stat is not valid")

    id_cols = ["player", "team", "conference"]
    df = players_box_df[players_box_df.team.eq(team)].copy()

    games_df = (
        df.groupby(["player", "team"])
        .agg(games_played=("gameid", "nunique"))
        .reset_index()
    )
    team_games_df = (
        df.groupby("team")
        .agg(team_games=("gameid", "nunique"))
        .reset_index()
    )
    games_df = games_df.merge(team_games_df, on="team", how="left")
    games_df["qualifies_games"] = games_df["games_played"] >= 0.75 * games_df["team_games"]

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]
    stats_df = (
        df[id_cols + numeric_cols]
        .groupby(id_cols)[numeric_cols]
        .mean()
        .reset_index()
    )
    stats_df = stats_df.merge(
        games_df[["player", "team", "games_played", "qualifies_games"]],
        on=["player", "team"],
        how="left",
    )

    percentage_requirements = {
        "fg_pct": ("fgm", 4),
        "fg2_pct": ("fg2m", 2),
        "fg3_pct": ("fg3m", 2),
        "ft_pct": ("ftm", 2),
    }
    if stat in percentage_requirements:
        made_column, attempts_per_game = percentage_requirements[stat]
        made = df.groupby(["player", "team"])[made_column].sum().reset_index()
        stats_df = stats_df.drop(made_column, axis=1).merge(made, on=["player", "team"])
        stats_df = stats_df[stats_df[made_column] >= attempts_per_game * stats_df["games_played"]]

    leaders = stats_df[stats_df["qualifies_games"]].sort_values(stat).reset_index(drop=True)
    leaders["rank"] = np.arange(1, len(leaders) + 1)
    rank = leaders.loc[leaders.player == player, "rank"].iloc[0]
    return {"Rank": int(rank)}

def get_conference_player_pg_stat_leaders(conference, stat, players_box_df, conferences, n=25):
    if conference not in conferences:
        raise Exception("conference is not valid")

    if stat not in players_box_df.columns:
        raise Exception("stat is not valid")

    df = players_box_df[players_box_df["conference"] == conference].copy()
    
    games_df = (
        df
        .groupby(["player", "team"])
        .agg(games_played=("gameid", "nunique"))
        .reset_index()
    )

    team_games_df = (
        df 
        .groupby("team")
            .agg(team_games=("gameid", "nunique"))
        .reset_index()
    )

    games_df = games_df.merge(team_games_df, on="team", how="left")

    games_df["qualifies_games"] = (
        games_df["games_played"] >= 0.75 * games_df["team_games"]
    )

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]

    stats_df = (
        df.groupby(["player", "team"])[numeric_cols]
        .mean()
        .reset_index()
    )

    stats_df = stats_df.merge(
        games_df[["player", "team", "games_played", "qualifies_games"]],
        on=["player", "team"],
        how="left"
    )

    makes = (
        df.groupby(["player", "team"])
        .agg(
            FGM=("fgm", "sum"),
            FG2M=("fg2m", "sum"),
            FG3M=("fg3m", "sum"),
            FTM=("ftm", "sum")
        )
        .reset_index()
    )

    stats_df = stats_df.merge(makes, on=["player", "team"], how="left")

    if stat in ["fg2_pct", "fg3_pct"]:
        stats_df = stats_df[
            stats_df[f"fg{stat[2]}m"] >= 2 * stats_df["games_played"]
        ]
    
    elif stat == "ft_pct":
        stats_df = stats_df[
            stats_df["ftm"] >= 2 * stats_df["games_played"]
        ]
    
    elif stat == "fg_pct":
        stats_df = stats_df[
            stats_df["fgm"] >= 4 * stats_df["games_played"]
        ]
    
    stats_df = stats_df[stats_df["qualifies_games"]]

    leaders = (
        stats_df 
        .sort_values(stat, ascending=False)
        .head(int(n))
        .reset_index(drop=True)
    )

    leaders["rank"] = np.arange(1, len(leaders) + 1)
    leaders[stat] = leaders[stat].map("{:.3f}".format)

    return leaders[["rank", "player", "team", stat]]

def get_conference_player_pg_stat_rank(players_box_df, conference, stat, player):
    if stat not in players_box_df.columns:
        raise Exception(f"{stat} is not valid")

    id_cols = ["player", "team", "conference"]

    df = players_box_df[players_box_df.conference.eq(conference)].copy()

    games_df = (
        df.groupby(["player", "team"])
        .agg(games_played=("gameid", "nunique"))
        .reset_index()
    )

    team_games_df = (
        df.groupby("team")
        .agg(team_games=("gameid", "nunique"))
        .reset_index()
    )

    games_df = games_df.merge(team_games_df, on="team", how="left")

    games_df["qualifies_games"] = (
        games_df["games_played"] >= 0.75 * games_df["team_games"]
    )

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]

    stats_df = (
        df[id_cols + numeric_cols]
        .groupby(id_cols)[numeric_cols]
        .mean()
        .reset_index()
    )

    stats_df = stats_df.merge(
        games_df[["player", "team", "games_played", "qualifies_games"]],
        on=["player", "team"],
        how="left"
    )

    if stat == "fg_pct":
        total_fgm = df.groupby(["player", "team"])["fgm"].sum().reset_index()
        stats_df = stats_df.drop("fgm", axis=1).merge(total_fgm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["fgm"] >= 4 * stats_df["games_played"]
        ]

    elif stat == "fg2_pct":
        total_tpm = df.groupby(["player", "team"])["fg2m"].sum().reset_index()
        stats_df = stats_df.drop("fg2m", axis=1).merge(total_tpm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["fg2m"] >= 2 * stats_df["games_played"]
        ]

    elif stat == "fg3_pct":
        total_tpm = df.groupby(["player", "team"])["fg3m"].sum().reset_index()
        stats_df = stats_df.drop("fg3m", axis=1).merge(total_tpm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["fg3m"] >= 2 * stats_df["games_played"]
        ]

    elif stat == "ft_pct":
        total_ftm = df.groupby(["player", "team"])["ftm"].sum().reset_index()
        stats_df = stats_df.drop("ftm", axis=1).merge(total_ftm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["ftm"] >= 2 * stats_df["games_played"]
        ]

    stats_df = stats_df[stats_df["qualifies_games"]]

    leaders = (
        stats_df
        .sort_values(stat, ascending=False)
        .reset_index(drop=True)
    )

    leaders["rank"] = np.arange(1, len(leaders) + 1)
    leaders[stat] = leaders[stat].map("{:.3f}".format)

    rank = leaders[leaders.player == player]["rank"].iloc[0]
    return jsonify({"Rank" : int(rank)})

def get_national_player_pg_stat_leaders(stat, players_box_df, n=25):
    if stat not in players_box_df.columns:
        raise Exception("stat is not valid")

    id_cols = ["player", "team", "conference"]

    df = players_box_df[players_box_df.conference.ne("Not D1")].copy()

    games_df = (
        df.groupby(["player", "team"])
        .agg(games_played=("gameid", "nunique"))
        .reset_index()
    )

    team_games_df = (
        df.groupby("team")
        .agg(team_games=("gameid", "nunique"))
        .reset_index()
    )

    games_df = games_df.merge(team_games_df, on="team", how="left")

    # 75% team games rule
    games_df["qualifies_games"] = (
        games_df["games_played"] >= 0.75 * games_df["team_games"]
    )

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]

    stats_df = (
        df[id_cols + numeric_cols]
        .groupby(id_cols)[numeric_cols]
        .mean()
        .reset_index()
    )

    stats_df = stats_df.merge(
        games_df[["player", "team", "games_played", "qualifies_games"]],
        on=["player", "team"],
        how="left"
    )

    if stat == "fg_pct":
        total_fgm = df.groupby(["player", "team"])["fgm"].sum().reset_index()
        stats_df = stats_df.drop("fgm", axis=1).merge(total_fgm, on=["player", "team"])
        print(stats_df.columns)
        stats_df = stats_df[
            stats_df["fgm"] >= 4 * stats_df["games_played"]
        ]

    elif stat == "fg2_pct":
        total_tpm = df.groupby(["player", "team"])["fg2m"].sum().reset_index()
        stats_df = stats_df.drop("fg2m", axis=1).merge(total_tpm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["fg2m"] >= 2 * stats_df["games_played"]
        ]

    elif stat == "fg3_pct":
        total_tpm = df.groupby(["player", "team"])["fg3m"].sum().reset_index()
        stats_df = stats_df.drop("fg3m", axis=1).merge(total_tpm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["fg3m"] >= 2 * stats_df["games_played"]
        ]

    elif stat == "ft_pct":
        total_ftm = df.groupby(["player", "team"])["ftm"].sum().reset_index()
        stats_df = stats_df.drop("ftm", axis=1).merge(total_ftm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["ftm"] >= 2 * stats_df["games_played"]
        ]

    stats_df = stats_df[stats_df["qualifies_games"]]

    leaders = (
        stats_df
        .sort_values(stat, ascending=False)
        .head(n)
        .reset_index(drop=True)
    )

    leaders["rank"] = np.arange(1, len(leaders) + 1)
    leaders[stat] = leaders[stat].map("{:.3f}".format)

    return leaders[["rank", "player", "team", "conference", stat]]

def get_national_player_pg_stat_rank(stat, player, players_box_df):
    if stat not in players_box_df.columns:
        raise Exception("stat is not valid")

    id_cols = ["player", "team", "conference"]

    df = players_box_df[players_box_df.conference.ne("Not D1")].copy()

    games_df = (
        df.groupby(["player", "team"])
        .agg(games_played=("gameid", "nunique"))
        .reset_index()
    )

    team_games_df = (
        df.groupby("team")
        .agg(team_games=("gameid", "nunique"))
        .reset_index()
    )

    games_df = games_df.merge(team_games_df, on="team", how="left")

    # 75% team games rule
    games_df["qualifies_games"] = (
        games_df["games_played"] >= 0.75 * games_df["team_games"]
    )

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]

    stats_df = (
        df[id_cols + numeric_cols]
        .groupby(id_cols)[numeric_cols]
        .mean()
        .reset_index()
    )

    stats_df = stats_df.merge(
        games_df[["player", "team", "games_played", "qualifies_games"]],
        on=["player", "team"],
        how="left"
    )

    if stat == "fg_pct":
        total_fgm = df.groupby(["player", "team"])["fgm"].sum().reset_index()
        stats_df = stats_df.drop("fgm", axis=1).merge(total_fgm, on=["player", "team"])
        print(stats_df.columns)
        stats_df = stats_df[
            stats_df["fgm"] >= 4 * stats_df["games_played"]
        ]

    elif stat == "fg2_pct":
        total_tpm = df.groupby(["player", "team"])["fg2m"].sum().reset_index()
        stats_df = stats_df.drop("fg2m", axis=1).merge(total_tpm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["fg2m"] >= 2 * stats_df["games_played"]
        ]

    elif stat == "fg3_pct":
        total_tpm = df.groupby(["player", "team"])["fg3m"].sum().reset_index()
        stats_df = stats_df.drop("fg3m", axis=1).merge(total_tpm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["fg3m"] >= 2 * stats_df["games_played"]
        ]

    elif stat == "ft_pct":
        total_ftm = df.groupby(["player", "team"])["ftm"].sum().reset_index()
        stats_df = stats_df.drop("ftm", axis=1).merge(total_ftm, on=["player", "team"])
        stats_df = stats_df[
            stats_df["ftm"] >= 2 * stats_df["games_played"]
        ]

    stats_df = stats_df[stats_df["qualifies_games"]]

    leaders = (
        stats_df
        .sort_values(stat, ascending=False)
        .reset_index(drop=True)
    )

    leaders["rank"] = np.arange(1, len(leaders) + 1)
    leaders[stat] = leaders[stat].map("{:.3f}".format)

    rank = leaders[leaders.player == player]["rank"].iloc[0]
    return jsonify({"Rank" : int(rank)})

def get_team_pg_stats(team, matchups_w_conferences_df):
    if team not in matchups_w_conferences_df["team"].unique():
        raise Exception("team not found in data")
    
    team_games = (
        matchups_w_conferences_df[matchups_w_conferences_df.team == team]
        [["team", "team_conference", "team_win", "team_loss", "team_pts", "team_trb", "team_orb", "team_drb", 
          "team_ast", "team_stl", "team_blk", "team_tov", "team_fga", "team_fgm", "team_fg2m", "team_fg2a", "team_fg3m", "team_fg3a", 
          "team_ftm", "team_fta", "team_pf", "team_poss", "team_ortg", "team_drtg", "team_netrtg", "opponent_pts", 
          "opponent_trb", "opponent_orb", "opponent_drb", "opponent_ast", "opponent_stl", 
          "opponent_blk", "opponent_tov", "opponent_fga", "opponent_fgm", "opponent_fg2m", 
          "opponent_fg2a", "opponent_fg3m", "opponent_fg3a", "opponent_ftm", "opponent_fta", "opponent_pf"
        ]]
    )
                                            
    numeric_cols = [i for i in team_games.columns if i not in ["team", "team_conference"]]

    df = (
        team_games
        .groupby(["team", "team_conference"])[numeric_cols]
        .agg({**{k : "mean" for k in numeric_cols}, "team_win" : "sum", "team_loss" : "sum"})
        .reset_index()
    )

    df = df.rename(columns={
        "opponent_pts" : "pts_allowed",
        "opponent_trb" : "trb_allowed",
        "opponent_orb" : "orb_allowed",
        "opponent_drb" : "drb_allowed",
        "opponent_ast" : "ast_allowed",
        "opponent_stl" : "stl_allowed",
        "opponent_blk" : "shots_blocked",
        "opponent_tov" : "forced_tov",
        "opponent_fga" : "fga_allowed",
        "opponent_fgm" : "fgm_allowed", 
        "opponent_fg2m" : "fg2m_allowed",
        "opponent_fg2a" : "fg2a_allowed",
        "opponent_fg3m" : "fg3m_allowed",
        "opponent_fg3a" : "fg3a_allowed",
        "opponent_ftm" : "ftm_allowed",
        "opponent_fta" : "fta_allowed",
        "opponent_pf" : "pf_drawn",
        "team_win" : "W", 
        "team_loss" : "L"
    })

    df["team_fg2_pct"] = df["team_fg2m"] / df["team_fg2a"]
    df["team_fg3_pct"] = df["team_fg3m"] / df["team_fg3a"]
    df["team_ft_pct"] = df["team_ftm"] / df["team_fta"]
    df["team_fg_pct"] = df["team_fgm"] / df["team_fga"]
    df["fg2_pct_allowed"] = df["fg2m_allowed"] / df["fg2a_allowed"]
    df["fg3_pct_allowed"] = df["fg3m_allowed"] / df["fg3a_allowed"]
    df["ft_pct_allowed"] = df["ftm_allowed"] / df["fta_allowed"]
    df["fg_pct_allowed"] = df["fgm_allowed"] / df["fga_allowed"]
    df["gp"] = [len(team_games)]

    numeric_cols = [i for i in df.columns if i not in ["team", "team_conference", "W", "L", "gp"]]

    df[numeric_cols] = df[numeric_cols].map("{:.3f}".format)

    return df

def get_teams_pg_stats(teams, matchups_w_conferences_df):
    frames = [get_team_pg_stats(team, matchups_w_conferences_df) for team in teams]
    df = pd.concat(frames, axis=0)
    return df 

def get_conference_team_pg_stat_leaders(conference, stat, matchups_w_conferences_df, conferences, n=25):
    if conference not in conferences:
        raise Exception("conference or stat is not valid")

    teams = matchups_w_conferences_df[matchups_w_conferences_df.team_conference == conference]["team"].unique()

    df = get_teams_pg_stats(teams, matchups_w_conferences_df)

    df[stat] = df[stat].astype("float")

    df = (
        df
        .sort_values(stat, ascending=("_allowed" in stat or stat == "shots_blocked" or stat == "team_tov"))
        .loc[:, ["team", stat]]
    )
    df["rank"] = np.arange(1, len(df) + 1)

    return df[["rank", "team", stat]].head(n)

def get_conference_team_pg_stat_rank(conference, team, stat, matchups_w_conferences_df):
    id_cols = ["team", "team_conference"]

    numeric_cols = matchups_w_conferences_df.select_dtypes(include="number").columns.tolist()

    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]

    df = (
        matchups_w_conferences_df[matchups_w_conferences_df.team_conference == conference][id_cols + numeric_cols]
        .groupby(["team", "team_conference"])[numeric_cols]
        .mean()
        .rename(columns={
            "opponent_pts" : "pts_allowed",
            "opponent_trb" : "trb_allowed",
            "opponent_orb" : "orb_allowed",
            "opponent_drb" : "drb_allowed",
            "opponent_ast" : "ast_allowed",
            "opponent_stl" : "stl_allowed",
            "opponent_blk" : "shots_blocked",
            "opponent_tov" : "forced_tov",
            "opponent_fga" : "fga_allowed",
            "opponent_fgm" : "fgm_allowed", 
            "opponent_fg2m" : "fg2m_allowed",
            "opponent_fg2a" : "fg2a_allowed",
            "opponent_fg3m" : "fg3m_allowed",
            "opponent_fg3a" : "fg3a_allowed",
            "opponent_ftm" : "ftm_allowed",
            "opponent_fta" : "fta_allowed",
            "opponent_pf" : "pf_drawn",
            "team_win" : "W", 
            "team_loss" : "L"
        })
        .reset_index()
    )

    df["team_fg2_pct"] = df["team_fg2m"] / df["team_fg2a"]
    df["team_fg3_pct"] = df["team_fg3m"] / df["team_fg3a"]
    df["team_ft_pct"] = df["team_ftm"] / df["team_fta"]
    df["team_fg_pct"] = df["team_fgm"] / df["team_fga"]
    df["fg2_pct_allowed"] = df["fg2m_allowed"] / df["fg2a_allowed"]
    df["fg3_pct_allowed"] = df["fg3m_allowed"] / df["fg3a_allowed"]
    df["ft_pct_allowed"] = df["ftm_allowed"] / df["fta_allowed"]
    df["fg_pct_allowed"] = df["fgm_allowed"] / df["fga_allowed"]
    df = df.sort_values(stat, ascending=("_allowed" in stat or 'blocked' in stat))
    df["rank"] = np.arange(1, len(df)+1)

    found_rank = df[df.team == team]["rank"].iloc[0]

    return {"Rank" : int(found_rank)}

def get_national_team_pg_stat_leaders(stat, matchups_w_conferences_df, n=25, find_rank=None):
    id_cols = ["team", "team_conference"]

    numeric_cols = matchups_w_conferences_df.select_dtypes(include="number").columns.tolist()

    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]

    df = (
        matchups_w_conferences_df[matchups_w_conferences_df.team_conference != "Not D1"][id_cols + numeric_cols]
        .groupby(["team", "team_conference"])[numeric_cols]
        .mean()
        .rename(columns={
            "opponent_pts" : "pts_allowed",
            "opponent_trb" : "trb_allowed",
            "opponent_orb" : "orb_allowed",
            "opponent_drb" : "drb_allowed",
            "opponent_ast" : "ast_allowed",
            "opponent_stl" : "stl_allowed",
            "opponent_blk" : "shots_blocked",
            "opponent_tov" : "forced_tov",
            "opponent_fga" : "fga_allowed",
            "opponent_fgm" : "fgm_allowed", 
            "opponent_fg2m" : "fg2m_allowed",
            "opponent_fg2a" : "fg2a_allowed",
            "opponent_fg3m" : "fg3m_allowed",
            "opponent_fg3a" : "fg3a_allowed",
            "opponent_ftm" : "ftm_allowed",
            "opponent_fta" : "fta_allowed",
            "opponent_pf" : "pf_drawn",
            "team_win" : "W", 
            "team_loss" : "L"
        })
        .reset_index()
    )

    df["team_fg2_pct"] = df["team_fg2m"] / df["team_fg2a"]
    df["team_fg3_pct"] = df["team_fg3m"] / df["team_fg3a"]
    df["team_ft_pct"] = df["team_ftm"] / df["team_fta"]
    df["team_fg_pct"] = df["team_fgm"] / df["team_fga"]
    df["fg2_pct_allowed"] = df["fg2m_allowed"] / df["fg2a_allowed"]
    df["fg3_pct_allowed"] = df["fg3m_allowed"] / df["fg3a_allowed"]
    df["ft_pct_allowed"] = df["ftm_allowed"] / df["fta_allowed"]
    df["fg_pct_allowed"] = df["fgm_allowed"] / df["fga_allowed"]
    ascending = ("_allowed" in stat or "_blocked" in stat or stat == "team_tov")
    print(ascending)
    df = df.sort_values(stat, ascending=ascending)
    df["rank"] = np.arange(1, len(df)+1)
    sliced_df = df.loc[:, ["rank", "team", "team_conference", stat]].head(n)
    sliced_df[stat] = df[stat].map("{:.3f}".format)
    
    if find_rank and not isinstance(find_rank, list):
        found_rank = df[df.team == find_rank]["rank"].iloc[0]
        print(f"{stat} rank for {find_rank}: {found_rank}")
    elif find_rank and isinstance(find_rank, list):
        for team in find_rank:
            found_rank = df[df.team == team]["rank"].iloc[0]
            print(f"{stat} rank for {team}: {found_rank}")

    return sliced_df.reset_index(drop=True)

def get_national_team_pg_stat_rank(stat, team, matchups_w_conferences_df):
    id_cols = ["team", "team_conference"]

    numeric_cols = matchups_w_conferences_df.select_dtypes(include="number").columns.tolist()

    numeric_cols = [c for c in numeric_cols if c not in ["gameid", "date"]]

    df = (
        matchups_w_conferences_df[matchups_w_conferences_df.team_conference != "Not D1"][id_cols + numeric_cols]
        .groupby(["team", "team_conference"])[numeric_cols]
        .mean()
        .rename(columns={
            "opponent_pts" : "pts_allowed",
            "opponent_trb" : "trb_allowed",
            "opponent_orb" : "orb_allowed",
            "opponent_drb" : "drb_allowed",
            "opponent_ast" : "ast_allowed",
            "opponent_stl" : "stl_allowed",
            "opponent_blk" : "shots_blocked",
            "opponent_tov" : "forced_tov",
            "opponent_fga" : "fga_allowed",
            "opponent_fgm" : "fgm_allowed", 
            "opponent_fg2m" : "fg2m_allowed",
            "opponent_fg2a" : "fg2a_allowed",
            "opponent_fg3m" : "fg3m_allowed",
            "opponent_fg3a" : "fg3a_allowed",
            "opponent_ftm" : "ftm_allowed",
            "opponent_fta" : "fta_allowed",
            "opponent_pf" : "pf_drawn",
            "team_win" : "W", 
            "team_loss" : "L"
        })
        .reset_index()
    )

    df["team_fg2_pct"] = df["team_fg2m"] / df["team_fg2a"]
    df["team_fg3_pct"] = df["team_fg3m"] / df["team_fg3a"]
    df["team_ft_pct"] = df["team_ftm"] / df["team_fta"]
    df["team_fg_pct"] = df["team_fgm"] / df["team_fga"]
    df["fg2_pct_allowed"] = df["fg2m_allowed"] / df["fg2a_allowed"]
    df["fg3_pct_allowed"] = df["fg3m_allowed"] / df["fg3a_allowed"]
    df["ft_pct_allowed"] = df["ftm_allowed"] / df["fta_allowed"]
    df["fg_pct_allowed"] = df["fgm_allowed"] / df["fga_allowed"]
    df = df.sort_values(stat, ascending=("_allowed" in stat or "_blocked" in stat))
    df["rank"] = np.arange(1, len(df)+1)

    found_rank = df[df.team == team]["rank"].iloc[0]

    return jsonify({"Rank" : int(found_rank)})
