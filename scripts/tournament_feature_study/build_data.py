"""Build the game-level research dataset: every tournament game 2008-2026 with both teams' pre-tournament features.

Writes games.parquet (favorite-oriented: A = better seed) to the study folder.
"""
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
KAGGLE = Path.home() / ".cache/kagglehub/datasets/nishaanamin/march-madness-data/versions/167"
OUT = REPO / ".local" / "feature_study" / "games.pkl"


def read(name):
    return pd.read_csv(KAGGLE / name, low_memory=False)


def team_table():
    kb = read("KenPom Barttorvik.csv")
    keep = {"KADJ EM": "kem", "KADJ O": "kadj_o", "KADJ D": "kadj_d", "KADJ T": "kadj_t", "BADJ EM": "bem", "BADJ O": "badj_o",
            "BADJ D": "badj_d", "BARTHAG": "barthag", "WIN%": "win_pct", "EFG%": "efg", "EFG%D": "efgd", "FTR": "ftr", "FTRD": "ftrd",
            "TOV%": "tov", "TOV%D": "tovd", "OREB%": "oreb", "DREB%": "dreb", "2PT%": "two_pct", "2PT%D": "two_pctd", "3PT%": "three_pct",
            "3PT%D": "three_pctd", "BLK%": "blk", "BLKED%": "blked", "AST%": "ast", "OP AST%": "op_ast", "3PTR": "three_rate",
            "3PTRD": "three_rated", "2PTR": "two_rate", "AVG HGT": "avg_hgt", "EFF HGT": "eff_hgt", "EXP": "exp", "TALENT": "talent",
            "FT%": "ft_pct", "OP FT%": "op_ft_pct", "ELITE SOS": "elite_sos", "WAB": "wab", "SEED": "seed", "CONF": "conf"}
    teams = kb[["YEAR", "TEAM NO", "TEAM"] + list(keep)].rename(columns={"YEAR": "year", "TEAM NO": "no", "TEAM": "team", **keep})

    def merge(frame, columns, prefix=""):
        nonlocal teams
        f = frame[["YEAR", "TEAM NO"] + list(columns)].rename(columns={"YEAR": "year", "TEAM NO": "no", **columns})
        f = f.drop_duplicates(["year", "no"])
        teams = teams.merge(f, on=["year", "no"], how="left")

    merge(read("KenPom Preseason.csv"), {"PRESEASON KADJ EM": "pre_kem", "KADJ EM CHANGE": "kem_change"})
    merge(read("Resumes.csv"), {"ELO": "elo", "NET RPI": "net_rpi", "Q1 W": "q1_w", "Q3 Q4 L": "q34_l", "R SCORE": "r_score", "B POWER": "b_power"})
    merge(read("TeamRankings.csv"), {"TR RATING": "tr_rating", "SOS RATING": "tr_sos", "LUCK RATING": "tr_luck",
                                     "CONSISTENCY TR RATING": "tr_consistency", "LAST": "tr_last", "HI": "tr_hi", "LO": "tr_lo"})
    merge(read("EvanMiya.csv"), {"RELATIVE RATING": "em_rating", "INJURY RANK": "em_injury_rank", "ROSTER RANK": "em_roster_rank",
                                 "KILLSHOTS MARGIN": "killshots", "TRUE TEMPO": "em_tempo"})
    merge(read("Shooting Splits.csv"), {"THREES SHARE": "threes_share", "DUNKS SHARE": "dunks_share", "CLOSE TWOS SHARE": "close_share",
                                        "THREES D SHARE": "threes_d_share", "CLOSE TWOS FG%D": "rim_d"})
    merge(read("538 Ratings.csv"), {"POWER RATING": "five38"})
    merge(read("RPPF Ratings.csv"), {"RPPF RATING": "rppf", "NPB RATING": "npb"})
    merge(read("Z Rating Teams.csv"), {"Z RATING": "z_rating"})
    # Neutral- and away-site Barttorvik splits: how a team plays away from home.
    an = read("Barttorvik Away-Neutral.csv")
    merge(an, {"BADJ EM": "bem_away_neutral", "WIN%": "win_pct_away_neutral"})
    # Conference strength.
    conf = read("Conference Stats.csv")[["YEAR", "CONF", "BADJ EM"]].rename(columns={"YEAR": "year", "CONF": "conf", "BADJ EM": "conf_em"})
    teams = teams.merge(conf, on=["year", "conf"], how="left")
    power = {"B10", "SEC", "B12", "ACC", "BE", "P12", "P10"}
    teams["power_conf"] = teams.conf.isin(power).astype(float)
    # AP: preseason (week 1) votes and final (last week) votes.
    ap = read("AP Poll Data.csv")
    ap["AP VOTES"] = pd.to_numeric(ap["AP VOTES"], errors="coerce").fillna(0)
    first = ap[ap.WEEK == ap.groupby("YEAR").WEEK.transform("min")][["YEAR", "TEAM NO", "AP VOTES"]]
    last = ap[ap.WEEK == ap.groupby("YEAR").WEEK.transform("max")][["YEAR", "TEAM NO", "AP VOTES"]]
    merge(first, {"AP VOTES": "ap_pre_votes"})
    merge(last, {"AP VOTES": "ap_final_votes"})
    for c in ("ap_pre_votes", "ap_final_votes"):
        teams[c] = teams[c].fillna(0)
    # Derived
    pace = teams.kadj_t / 100
    teams["kem_pace"] = teams.kem
    teams["off_def_balance"] = teams.kadj_o - (teams.kadj_o.mean()) - (teams.kadj_d.mean() - teams.kadj_d)  # >0 offense-led
    teams["three_dependence"] = teams.three_rate * teams.three_pct / 100  # share of FGA that are made 3s
    teams["pre_gap"] = teams.kem - teams.pre_kem
    return teams


def kaggle_games():
    m = read("Tournament Matchups.csv")
    m = m[m.SCORE.notna()]
    rows = []
    for year, g in m.groupby("YEAR"):
        g = g.sort_values("BY YEAR NO", ascending=False).reset_index(drop=True)
        for i in range(0, len(g) - 1, 2):
            a, b = g.iloc[i], g.iloc[i + 1]
            assert a["CURRENT ROUND"] == b["CURRENT ROUND"]
            rows.append({"year": int(year), "round": int(a["CURRENT ROUND"]), "a_no": int(a["TEAM NO"]), "b_no": int(b["TEAM NO"]),
                         "a_score": float(a.SCORE), "b_score": float(b.SCORE), "a_by": int(a["BY YEAR NO"]), "b_by": int(b["BY YEAR NO"])})
    games = pd.DataFrame(rows)
    loc = read("Tournament Locations.csv")[["YEAR", "BY YEAR NO", "DISTANCE (MI)", "TIME ZONES CROSSED VALUE"]]
    loc.columns = ["year", "by", "dist", "tz"]
    for s in "ab":
        games = games.merge(loc.rename(columns={"by": f"{s}_by", "dist": f"{s}_dist", "tz": f"{s}_tz"}), on=["year", f"{s}_by"], how="left")
    return games.drop(columns=["a_by", "b_by"])


# Local (Sports Reference) names that differ from the Kaggle (KenPom-style) names for 2026.
LOCAL_TO_KAGGLE = {"UConn": "Connecticut", "NC State": "North Carolina St.", "Miami (FL)": "Miami FL", "Miami (OH)": "Miami OH",
                   "LIU": "LIU Brooklyn", "Saint Mary's (CA)": "Saint Mary's", "St. John's (NY)": "St. John's", "UNC": "North Carolina",
                   "Central Florida": "UCF", "Southern Methodist": "SMU", "Brigham Young": "BYU", "Texas Christian": "TCU",
                   "Virginia Commonwealth": "VCU", "Maryland-Baltimore County": "UMBC", "California Baptist": "Cal Baptist",
                   "Pennsylvania": "Penn", "Prairie View": "Prairie View A&M", "Hawai'i": "Hawaii", "Ole Miss": "Mississippi"}


def local_2026(teams):
    con = sqlite3.connect(REPO / ".local/ncaa.sqlite")
    bracket = json.loads(con.execute("SELECT bracket_json FROM tournament_brackets WHERE season='2025-26'").fetchone()[0])
    t26 = teams[teams.year == 2026]
    by_name = dict(zip(t26.team, t26.no))

    def kaggle_no(name):
        import re
        bare = re.sub(r" \(.*\)$", "", name)
        for cand in (name, LOCAL_TO_KAGGLE.get(name, ""), bare, bare.replace(" State", " St."), name.replace(" State", " St."), name.replace("Saint ", "St. ")):
            if cand in by_name:
                return by_name[cand]
        raise KeyError(name)

    rounds = {1: 64, 2: 32, 3: 16, 4: 8, 5: 4, 6: 2}
    rows = []
    for g in bracket["games"]:
        if g["round"] not in rounds:
            continue
        a, b = g["teams"]
        rows.append({"year": 2026, "round": rounds[g["round"]], "a_no": kaggle_no(a["team"]), "b_no": kaggle_no(b["team"]),
                     "a_score": float(a["score"]), "b_score": float(b["score"])})
    return pd.DataFrame(rows)


def attach_history(games, teams):
    from modeling.tournament_history import load_history_records, school_slugs
    from utility.program_history import school_history
    from utility.db import get_db_connection
    with get_db_connection() as connection:
        records = load_history_records(connection)
        with connection.cursor() as cursor:
            cursor.execute("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team'")
            aliases = dict(cursor.fetchall())
    names = set(teams.team)
    slugs = school_slugs(names, records, aliases)
    hist = {y: school_history(records, int(y)) for y in teams.year.unique()}
    teams = teams.copy()
    teams["school_hist"] = [hist[y].get(slugs.get(n), {}).get("weighted_wins", np.nan) if n in slugs else np.nan for y, n in zip(teams.year, teams.team)]
    # Coach: career NCAA appearances before the season, for the coach of that season.
    coach = pd.DataFrame(records)
    coach["year"] = coach.season.str[:4].astype(int) + 1
    coach = coach.sort_values("games").drop_duplicates(["year", "school_slug"], keep="last")
    coach["prior_ncaa"] = coach.career_ncaa - coach.ncaa_result.notna().astype(int)
    coach["prior_f4"] = coach.career_final_four - coach.ncaa_result.fillna("").str.contains("National").astype(int)
    key = coach.set_index(["year", "school_slug"])
    teams["coach_ncaa"] = [key.prior_ncaa.get((y, slugs.get(n)), np.nan) for y, n in zip(teams.year, teams.team)]
    teams["coach_f4"] = [key.prior_f4.get((y, slugs.get(n)), np.nan) for y, n in zip(teams.year, teams.team)]
    missing = teams[teams.school_hist.isna()].team.unique()
    print("history unmatched:", len(missing), list(missing)[:20])
    teams["school_hist"] = teams.school_hist.fillna(0.0)
    return teams


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    teams = team_table()
    teams = attach_history(teams, teams)
    games = pd.concat([kaggle_games(), local_2026(teams)], ignore_index=True)
    feats = [c for c in teams.columns if c not in ("year", "no", "team", "conf")]
    for s in "ab":
        t = teams.rename(columns={c: f"{s}_{c}" for c in feats + ["team"]}).rename(columns={"no": f"{s}_no"})
        games = games.merge(t[["year", f"{s}_no", f"{s}_team"] + [f"{s}_{c}" for c in feats]], on=["year", f"{s}_no"], how="left")
    assert games.a_kem.notna().all() and games.b_kem.notna().all()
    # Orient: A = better seed (ties stay as listed, then by rating).
    swap = (games.a_seed > games.b_seed) | ((games.a_seed == games.b_seed) & (games.a_kem < games.b_kem))
    a_cols = [c for c in games.columns if c.startswith("a_")]
    for ac in a_cols:
        bc = "b_" + ac[2:]
        games.loc[swap, [ac, bc]] = games.loc[swap, [bc, ac]].to_numpy()
    games["a_won"] = (games.a_score > games.b_score).astype(int)
    games["gap"] = games.b_seed - games.a_seed
    games["upset"] = ((games.gap > 0) & (games.a_won == 0)).astype(int)
    games["pace"] = (games.a_kadj_t + games.b_kadj_t) / 200
    games["margin"] = ((games.a_kem - games.b_kem) + (games.a_bem - games.b_bem)) / 2 * games.pace
    games.to_pickle(OUT)
    print(games.groupby("year").size().to_dict())
    print("features per team:", len(feats))
    print(games.groupby("round").upset.agg(["sum", "count"]).T)


if __name__ == "__main__":
    main()
