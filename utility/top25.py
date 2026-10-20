import pandas as pd 

def get_top_25(ap_poll, teams_w_conferences_df, matchups_df):
    teams_conferences = teams_w_conferences_df[["team", "conference"]].copy()

    result = ap_poll.merge(
        teams_conferences.drop_duplicates(),
        on="team",
        how="left"
    )

    matchup_results = matchups_df[["team", "team_win", "team_loss"]].copy()

    records = matchup_results.groupby("team").agg(
        w=("team_win", "sum"),
        l=("team_loss", "sum")
    ).reset_index()

    result = result.merge(records, on="team", how="left")

    final_result = (
        result.rename(columns={"rank": "current_rank"})
        [["current_rank", "team", "conference", "w", "l"]]
        .drop_duplicates()
        .sort_values("current_rank")
        .reset_index(drop=True)
    )

    return final_result.where(pd.notna(final_result), None)



