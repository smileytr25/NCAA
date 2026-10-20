import numpy as np 


def get_conference_tournament_champ(
    conference,
    conferences,
    conference_tournament_winners,
):
    """Return the tournament champion for a conference, if one is recorded."""
    if conference not in conferences:
        raise ValueError(f"Conference not found: {conference}")

    conference_column = (
        "conference"
        if "conference" in conference_tournament_winners.columns
        else "conf"
    )
    if conference not in conference_tournament_winners[conference_column].unique():
        return None

    return conference_tournament_winners.loc[
        conference_tournament_winners[conference_column] == conference,
        "team",
    ].iloc[0]

def get_conference_standings(matchups_w_conferences_df, ap_poll, conference, conferences):
    if conference not in conferences:
        raise ValueError("Conference is not in the list of accepted conferences")

    conf_games = matchups_w_conferences_df[
        matchups_w_conferences_df["team_conference"] == conference 
    ].copy()

    conf_games["conference_game"] = conf_games["team_conference"] == conf_games["opp_conference"]

    standings = conf_games.groupby('team').agg(
        wins=("team_win", "sum"),
        losses=("team_win", lambda x: (1 - x).sum()),
        conference_wins=(
            "team_win",
            lambda x: x[conf_games.loc[x.index, "conference_game"]].sum()
        ),
        conference_losses=(
            "team_win",
            lambda x: (1-x)[conf_games.loc[x.index, "conference_game"]].sum()
        )
    ).reset_index()

    standings = standings.merge(ap_poll, on="team", how="left")
    standings["rank"] = standings["rank"].fillna("NR")

    standings["conf_win_pct"] = (
        standings["conference_wins"] / 
        (standings["conference_wins"] + standings["conference_losses"])
    ).fillna(0)

    standings["overall_win_pct"] = (
        standings["wins"] / 
        (standings["wins"] + standings["losses"])
    ).fillna(0)

    standings = standings.sort_values(
        ["conf_win_pct", "conference_losses", "overall_win_pct", "wins", "rank"],
        ascending = [False, True, False, False, True]
    ).reset_index(drop=True)

    standings["conf_win_pct"] = standings["conf_win_pct"].map("{:.3f}".format)
    standings["overall_win_pct"] = standings["overall_win_pct"].map("{:.3f}".format)

    standings = standings.replace({np.nan : None})

    return standings[
        [
            "rank",
            "team",
            "wins",
            "losses",
            "overall_win_pct",
            "conference_wins",
            "conference_losses",
            "conf_win_pct",
        ]
    ]
