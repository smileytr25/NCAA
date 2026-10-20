from pathlib import Path

import numpy as np
import pandas as pd
from utility.conference_standings import get_conference_standings, get_conference_tournament_champ
from utility.team_ratings import get_national_sos_rankings

def _build_conference_standings(matchups_w_conferences_df, ap_poll, conferences):
    standings = []
    for conference in conferences:
        current = get_conference_standings(matchups_w_conferences_df, ap_poll, conference, conferences).copy()
        current["conference"] = conference
        standings.append(current)
    
    if not standings:
        return pd.DataFrame()

    result = pd.concat(standings, ignore_index=True).rename(columns={"rank": "ap_rank"})
    result = result.drop(columns=["wins", "losses", "overall_win_pct"])
    result["conf_rank"] = result.groupby("conference").cumcount().add(1)
    return result.drop(columns="conference")

def _apply_seed_adjustments(field):
    def move(field, from_seed, to_seed, bid_type, count, worst=False):
        candidates = field[(field.seed == from_seed) & (field.bid_type == bid_type)]
        if len(candidates) < count:
            candidates = field[field.seed == from_seed]
        candidates = candidates.sort_values("s_curve", ascending=worst).head(count)
        field.loc[candidates.index, "seed"] = to_seed

    move(field, 17, 16, "auto", 4)
    move(field, 16, 15, "auto", 2)
    move(field, 15, 14, "auto", 2)
    move(field, 14, 13, "auto", 2)
    move(field, 13, 12, "auto", 2)
    move(field, 12, 10, "auto", 2)
    move(field, 10, 11, "at-large", 2, worst=True)
    return field

def _assign_regions(field):
    regions = np.array(["West", "East", "Midwest", "South"])
    result = field.sort_values(["seed", "s_curve"]).copy()
    result["region"] = None
    region_sums = {region: 0 for region in regions}

    for seed in range(1, 17):
        if seed in (11, 16):
            continue

        ordered = sorted(regions, key=lambda region: region_sums[region], reverse=True)
        result.loc[result.seed == seed, "region"] = ordered

        for region in regions:
            region_sums[region] = result.loc[result.region == region, "s_curve"].sum()

    for seed in (11, 16):
        paired = result[result.seed == 17 - seed].sort_values("s_curve", ascending=False)
        result.loc[(result.seed == seed) & ~result.first_four, "region"] = paired.region.head(2).tolist()
        remaining = paired.region.tail(2).tolist()
        result.loc[(result.seed == seed) & result.first_four, "region"] = remaining + remaining[::-1]
    
    return result

def _assign_first_round_opponents(field):
    result = field.copy()
    result["first_rd_opp"] = None
    matchups = {seed: 17 - seed for seed in range(1, 17)}

    for region in result.region.dropna().unique():
        regional = result[result.region == region]
        first_four = regional[regional.first_four]
        result.loc[first_four.index, "first_rd_opp"] = first_four.team.iloc[::-1].to_numpy()
        
        for seed, opponent_seed in matchups.items():
            if seed in first_four.seed.values:
                continue
            
            if opponent_seed in first_four.seed.values:
                teams = regional[(regional.seed == opponent_seed) & ~regional.first_four].team.tolist()
                result.loc[(result.region == region) & (result.seed == seed), "first_rd_opp"] = "/".join(teams)
            
            else:
                teams = regional[(regional.seed.isin([seed, opponent_seed])) & ~regional.first_four]
                result.loc[teams.index, "first_rd_opp"] = teams.team.iloc[::-1].to_numpy()
    
    return result

def generate_bracket_html(field, output_path="../public/bracket.html"):
    rows = []
    for region in ["West", "East", "Midwest", "South"]:
        rows.append(f"<h2>{region}</h2>")
        regional = field[field.region == region].sort_values("seed")
        
        for _, row in regional.iterrows():
            rows.append(
                f"<div class='game'><b>{int(row.seed)} {row.team}</b>"
                f" vs {row.first_rd_opp or 'TBD'}</div>"
            )

    html = "<!doctype html><html><head><title>NCAA Tournament Bracket</title></head>"
    html += "<body><h1>NCAA Tournament Bracket</h1>" + "".join(rows) + "</body></html>"
    Path(output_path).write_text(html)
    return output_path

def show_bracketology(net_rankings_df, matchups_w_conferences_df, ap_poll, team_ratings, conference_tournament_winners, output_path="../public/bracket.html", field_path="./data/field.csv"):
    net = net_rankings_df.copy()
    net["w_pct"] = net["wins"] / (net["wins"] + net["losses"])
    
    conferences = [c for c in net.conference.dropna().unique() if c not in {"SoCon", "Summit League", "Patriot"}]
    conferences += ["Southern", "Summit", "Patriot League"]
    standings = _build_conference_standings(matchups_w_conferences_df, ap_poll, conferences)
    
    net = net.merge(standings, left_on="team", right_on="team", how="left")
    sos = get_national_sos_rankings(team_ratings, matchups_w_conferences_df)
    net = net.merge(sos, left_on="team", right_on="team", how="left")
    
    net["conf_tournament_champ"] = net.apply(
        lambda row: row.team == get_conference_tournament_champ(
            row.conference, conferences, conference_tournament_winners
        ) if pd.notna(row.conference) else False,
        axis=1,
    )

    has_champ = net.groupby("conference")["conf_tournament_champ"].transform("any")
    automatic = net[(net.conf_rank == 1) & ~has_champ | net.conf_tournament_champ].sort_values("net_rank").copy()
    automatic["bid_type"] = "auto"
    
    at_large = net[(has_champ & ~net.conf_tournament_champ) | (~has_champ & (net.conf_rank != 1))].sort_values("net_rank").head(37).copy()
    at_large["bid_type"] = "at-large"
    
    field = pd.concat([automatic, at_large], ignore_index=True)
    field["seed_score"] = -2 * field.net_rank + 0.4 * (26 - pd.to_numeric(field.ap_rank, errors="coerce")).clip(lower=0).fillna(0)
    field = field.sort_values("seed_score", ascending=False).reset_index(drop=True)
    field["s_curve"] = np.arange(1, len(field) + 1)
    field["seed"] = (field.s_curve - 1) // 4 + 1
    field["first_four"] = field.seed.isin([11, 16])
    
    field = _assign_seed_adjustments(field)
    field = _assign_regions(field)
    field = _assign_first_round_opponents(field)
    
    generate_bracket_html(field, output_path)
    field.to_csv(field_path, index=False)
    return field
