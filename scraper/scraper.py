import pandas as pd 
import numpy as np 
import requests 
from psycopg2.extras import execute_values
from bs4 import BeautifulSoup, Comment 
import time 
from io import StringIO 
import os 
import argparse
import re
import unicodedata 
from dotenv import load_dotenv
from datetime import datetime, timedelta
from utility.db import get_db_connection
from utility.util import arizona_today, get_season
from utility.rate_limiter import RateLimiter

load_dotenv()

SPORTS_REFERENCE_RATE_LIMITER = RateLimiter(max_requests=15, window_seconds=60)

def normalize_name(s):
    if s is None:
        return None

    try:
        s = s.encode("latin1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass

    s = unicodedata.normalize("NFKC", s)
    s = s.replace("’", "'").replace("‘", "'")

    return s.strip()

def get_game_box_score(game_link: str, date: str, gameID: str) -> pd.DataFrame:
    box_score_url = f"https://www.sports-reference.com{game_link}"

    SPORTS_REFERENCE_RATE_LIMITER.acquire()
    r = requests.get(box_score_url)
    if r.status_code == 404:
        return 

    if r.status_code != 200:
        print(f"Rate limited. Waiting {r.headers['Retry-After']} seconds.")
        time.sleep(int(r.headers['Retry-After']))
        SPORTS_REFERENCE_RATE_LIMITER.acquire()
        r = requests.get(box_score_url)
    
    soup = BeautifulSoup(r.text, "html.parser")
    comments = soup.find_all(string=lambda s: isinstance(s, Comment))

    line_score = None 
    four_factors = None 
   
    for c in comments:
        if '<table' in c and 'id="line-score"' in c:
            line_score = BeautifulSoup(c, "html.parser").find("table", id="line-score")
        
        elif '<table' in c and 'id="four-factors"' in c:
            four_factors = BeautifulSoup(c, "html.parser").find("table", id="four-factors")

    box_score_basics = soup.find_all("table", id=lambda x: x and x.startswith("box-score-basic-"))
    away_box_score_basic, home_box_score_basic = box_score_basics 

    box_score_advanced = soup.find_all("table", id=lambda x: x and x.startswith("box-score-advanced-"))
    away_box_score_advanced, home_box_score_advanced = box_score_advanced

    scorebox_meta = soup.find("div", class_="scorebox_meta")
    venue_link = scorebox_meta.find(
        "a",
        href=re.compile(r"/cbb/venues/")
    ) if scorebox_meta else None
    where = venue_link.get_text(" ", strip=True) if venue_link else None

    if not where and scorebox_meta:
        # Preserve a useful value if Sports-Reference renders venue text
        # without a venue link on a particular box score.
        meta_values = [value.strip() for value in scorebox_meta.stripped_strings if value.strip()]
        where = meta_values[-1] if meta_values else None

    line_score = pd.read_html(StringIO(str(line_score)))[0]
    four_factors = pd.read_html(StringIO(str(four_factors)))[0]
    away_box_score_basic = pd.read_html(StringIO(str(away_box_score_basic)))[0]
    home_box_score_basic = pd.read_html(StringIO(str(home_box_score_basic)))[0]
    away_box_score_advanced = pd.read_html(StringIO(str(away_box_score_advanced)))[0]
    home_box_score_advanced = pd.read_html(StringIO(str(home_box_score_advanced)))[0]

    box_score_dict = {
        "GameID": gameID,
        "Date": date,
        "Venue": where,
        "line_score": line_score,
        "four_factors": four_factors,
        "away_box_score_basic": away_box_score_basic,
        "home_box_score_basic": home_box_score_basic,
        "away_box_score_advanced": away_box_score_advanced,
        "home_box_score_advanced": home_box_score_advanced
    }

    return box_score_dict

def get_day_games(date: str):
    day_scores_url = os.getenv("DAY_SCORES_URL")
    if not day_scores_url:
        raise RuntimeError("DAY_SCORES_URL environment variable is not set")

    year, month, day = map(int, date.split("-"))

    SPORTS_REFERENCE_RATE_LIMITER.acquire()

    r = requests.get(day_scores_url.format(month, day, year))
    if r.status_code != 200:
        print(f"Rate limited. Waiting {r.headers['Retry-After']} seconds.")
        time.sleep(int(r.headers['Retry-After']))
        SPORTS_REFERENCE_RATE_LIMITER.acquire()
        r = requests.get(day_scores_url.format(month, day, year))

    soup = BeautifulSoup(r.text, "html.parser")
    summaries = soup.find("div", class_="game_summaries")
    if summaries is None:
        return None 

    games = summaries.find_all("div", class_="game_summary nohover gender-m")
    return games 

def get_day_games_data(month: int, day: int, year: int, throttle: int = 15, throttle_time: int = 60) -> pd.DataFrame:
    date = f"{year}-{month:02d}-{day:02d}"
    
    games = get_day_games(date)

    men_game_data_rows = [] # Game level summaries
    men_team_data_rows = [] # Team level summaries
    men_game_box_scores = [] # Detailed box score dictionaries

    if games is None:
        print(f"No men's game summaries found for {date}")
        return pd.DataFrame(), pd.DataFrame(), []

    print(f"Found {len(games)} men's game summaries for {date}")

    for game in games:
        teams = game.find_all("tr", class_=["winner", "loser"])
        
        if teams[0].find_all("td")[-2].text == "": # If no score for the game yet, skip
            continue 

        if len(teams) < 2: # If there aren't two teams, skip
            continue 

        for team in teams: # Add a team perspective game summary row to the list for each team
            location = "home" if teams.index(team) == 1 else "away" # home team is always the second team 
            team_name = team.find("a").text 
            
            pollrank = team.find("span", class_="pollrank")
            if pollrank:
                rank = pollrank.text.replace("(", "").replace(")", "")

            else:
                rank = "NR"

            points = team.find_all("td")[-2].text 
    
            team_data_row = {
                "GameID": f"{date}-{teams[0].find('a').text}-vs-{teams[1].find('a').text}-m",
                "Date": date,
                "Team": team_name,
                "Location": location,
                "Rank": rank,
                "Points": points,
                "Result": "W" if location == "home" and int(points) > int(teams[0].find_all("td")[-2].text) else
                          "L" if location == "home" else 
                          "W" if location == "away" and int(points) > int(teams[1].find_all("td")[-2].text) else 
                          "L"
            }

            men_team_data_rows.append(team_data_row)
        
        game_link = game.find("td", class_="right gamelink").find("a")["href"]
        gameID = f"{date}-{teams[0].find('a').text}-vs-{teams[1].find('a').text}-m"

        box_score_dict = get_game_box_score(game_link, date, gameID) # Add the box score dictionary to the list
        if box_score_dict is None:
            print(f"Skipping unavailable box score: {gameID}")
            continue

        men_game_box_scores.append(box_score_dict)

        game_data_row = { # Add a game level summary to the list 
            "GameID": gameID,
            "Date": date,
            "Venue": box_score_dict["Venue"],
            "Home Team": teams[1].find("a").text,
            "Home Rank": team_data_row["Rank"] if team_data_row["Location"] == "home" else 
                         teams[1].find("span", class_="pollrank").text.replace("(", "").replace(")", "") if teams[1].find("span", class_="pollrank") else "NR",
            "Home Points": teams[1].find_all("td")[-2].text,
            "Away Team": teams[0].find("a").text,
            "Away Rank": team_data_row["Rank"] if team_data_row["Location"] == "away" else 
                         teams[0].find("span", class_="pollrank").text.replace("(", "").replace(")", "") if teams[0].find("span", class_="pollrank") else "NR",
            "Away Points": teams[0].find_all("td")[-2].text,
            "Winner": teams[1].find("a").text if int(teams[1].find_all("td")[-2].text) > int(teams[0].find_all("td")[-2].text) else teams[0].find("a").text 
        }

        men_game_data_rows.append(game_data_row)

        print(
            f"Done with {game_data_row['Away Team']} @ "
            f"{game_data_row['Home Team']} on {game_data_row['Date']}"
        )

    men_games_df = pd.DataFrame(men_game_data_rows)
    men_teams_df = pd.DataFrame(men_team_data_rows)

    return men_games_df, men_teams_df, men_game_box_scores

def get_days_game_data(dates: list[tuple[int, int, int]], throttle: int = 15, throttle_time: int = 60):
    games_df = pd.DataFrame() 
    game_frames = [] 

    teams_df = pd.DataFrame() 
    team_frames = [] 

    box_scores = []

    for month, day, year in dates:
        data = get_day_games_data(month, day, year, throttle, throttle_time)
        if data is None:
            continue 

        men_games_df, men_teams_df, men_game_box_scores = data 

        game_frames.append(men_games_df)
        team_frames.append(men_teams_df)
        box_scores.extend(men_game_box_scores)

        print("Done with date:", f"{year}-{month:02d}-{day:02d}")

    games_df = pd.concat([games_df] + game_frames, ignore_index=True)
    teams_df = pd.concat([teams_df] + team_frames, ignore_index=True)

    return games_df, teams_df, box_scores 
        
def get_dates(start, end):
    start_date = datetime.strptime(start, "%Y-%m-%d")
    end_date = datetime.strptime(end, "%Y-%m-%d")
    if end_date < start_date:
        raise ValueError("end date must be on or after start date")

    delta = end_date - start_date 

    dates = [] 
    
    for i in range(delta.days + 1):
        day = start_date + timedelta(days=i)
        dates.append((day.month, day.day, day.year))

    return dates 

def format_line_score(line_score: pd.DataFrame) -> pd.DataFrame:
    data = {
        "Team": line_score[("Scoring", "Unnamed: 0_level_1")],
        "H1": line_score[("Scoring", "1")],
        "H2": line_score[("Scoring", "2")],
        "T": line_score[("Scoring", "T")]
    }

    if "OT" in line_score[("Scoring",)].columns:
        data["OT"] = line_score[("Scoring", "OT")]
    
    line_score = pd.DataFrame(data)
    return line_score 

def format_four_factors(four_factors: pd.DataFrame) -> pd.DataFrame:
    data = {
        "Team" : four_factors[("Unnamed: 0_level_0", "Unnamed: 0_level_1")],
        "Pace" : four_factors[("Unnamed: 1_level_0", "Pace")],
        "eFG%" : four_factors[("Four Factors", "eFG%")],
        "TOV%" : four_factors[("Four Factors", "TOV%")],
        "ORB%" : four_factors[("Four Factors", "ORB%")],
        "FT/FGA" : four_factors[("Four Factors", "FT/FGA")],
        "ORtg" : four_factors[("Unnamed: 6_level_0", "ORtg")],
    }

    four_factors = pd.DataFrame(data)
    return four_factors

def format_box_score_basic(box_score: dict, location: str) -> pd.DataFrame:
    gameID = box_score["GameID"]
    date = box_score["Date"]
    box_score_basic = box_score["away_box_score_basic"] if location == "away" else box_score["home_box_score_basic"]
    team = box_score["line_score"].iloc[0, 0] if location == "away" else box_score["line_score"].iloc[1,0]
    opp_team = box_score["line_score"].iloc[1, 0] if location == "away" else box_score["line_score"].iloc[0, 0]
    result = box_score["line_score"].iloc[0,-1] > box_score["line_score"].iloc[1, -1] if location == "away" else box_score["line_score"].iloc[1,-1] > box_score["line_score"].iloc[0,-1]
    box = "W" if result else "L"

    data = {
        "Player" : box_score_basic[("Unnamed: 0_level_0", "Starters")] if "Starters" in box_score_basic[("Unnamed: 0_level_0",)].columns else box_score_basic[("Unnamed: 0_level_0", "Player")],
        "GameID" : gameID,
        "Date" : date, 
        "Team" : [team] * len(box_score_basic),
        "Opponent" : [opp_team] * len(box_score_basic),
        "MP" : box_score_basic[("Basic Box Score Stats", "MP")],
        "FG" : box_score_basic[("Basic Box Score Stats", "FG")],
        "FGA" : box_score_basic[("Basic Box Score Stats", "FGA")],
        "FG%" : box_score_basic[("Basic Box Score Stats", "FG%")],
        "2P" : box_score_basic[("Basic Box Score Stats", "2P")],
        "2PA" : box_score_basic[("Basic Box Score Stats", "2PA")],
        "2P%" : box_score_basic[("Basic Box Score Stats", "2P%")],
        "3P" : box_score_basic[("Basic Box Score Stats", "3P")],
        "3PA" : box_score_basic[("Basic Box Score Stats", "3PA")],
        "3P%" : box_score_basic[("Basic Box Score Stats", "3P%")],
        "FT" : box_score_basic[("Basic Box Score Stats", "FT")],
        "FTA" : box_score_basic[("Basic Box Score Stats", "FTA")],
        "FT%" : box_score_basic[("Basic Box Score Stats", "FT%")],
        "ORB" : box_score_basic[("Basic Box Score Stats", "ORB")],
        "DRB" : box_score_basic[("Basic Box Score Stats", "DRB")],
        "TRB" : box_score_basic[("Basic Box Score Stats", "TRB")],
        "AST" : box_score_basic[("Basic Box Score Stats", "AST")],
        "STL" : box_score_basic[("Basic Box Score Stats", "STL")],
        "BLK" : box_score_basic[("Basic Box Score Stats", "BLK")],
        "TOV" : box_score_basic[("Basic Box Score Stats", "TOV")],
        "PF" : box_score_basic[("Basic Box Score Stats", "PF")],
        "PTS" : box_score_basic[("Basic Box Score Stats", "PTS")],
        "GmSc" : box_score_basic[("Basic Box Score Stats", "GmSc")],
        "Result" : [box] * len(box_score_basic)
    }

    role = ["Starter" for i in range(5)] + ["Reserve" for i in range(len(box_score_basic) - 5)]
    data["Role"] = role 

    box_score_basic = pd.DataFrame(data)
    box_score_basic["Venue"] = box_score["Venue"]
    box_score_basic = box_score_basic.drop(5, axis=0)

    return box_score_basic 

def format_box_score_advanced(box_score: dict, location: str) -> pd.DataFrame:
    box_score_advanced = box_score["away_box_score_advanced"] if location == "away" else box_score["home_box_score_advanced"]
    team = box_score["line_score"].iloc[0,0] if location == "away" else box_score["line_score"].iloc[1,0]
    opp_team = box_score["line_score"].iloc[1,0] if location == "away" else box_score["line_score"].iloc[0,0]
    result = box_score["line_score"].iloc[0,-1] > box_score["line_score"].iloc[1,-1] if location == "away" else box_score["line_score"].iloc[1,-1] > box_score["line_score"].iloc[0,-1]
    box = "W" if result else "L"

    data = {
        "Player" : box_score_advanced[("Unnamed: 0_level_0", "Starters")] if "Starters" in box_score_advanced[("Unnamed: 0_level_0",)].columns else box_score_advanced[("Unnamed: 0_level_0", "Player")],
        "GameID" : box_score["GameID"],
        "Team" : [team] * len(box_score_advanced),
        "Opponent" : [opp_team] * len(box_score_advanced),
        "MP" : box_score_advanced[("Advanced Box Score Stats", "MP")],
        "TS%" : box_score_advanced[("Advanced Box Score Stats", "TS%")],
        "eFG%" : box_score_advanced[("Advanced Box Score Stats", "eFG%")],
        "3PAr" : box_score_advanced[("Advanced Box Score Stats", "3PAr")],
        "FTr" : box_score_advanced[("Advanced Box Score Stats", "FTr")],
        "ORB%" : box_score_advanced[("Advanced Box Score Stats", "ORB%")],
        "DRB%" : box_score_advanced[("Advanced Box Score Stats", "DRB%")],
        "TRB%" : box_score_advanced[("Advanced Box Score Stats", "TRB%")],
        "AST%" : box_score_advanced[("Advanced Box Score Stats", "AST%")],
        "STL%" : box_score_advanced[("Advanced Box Score Stats", "STL%")],
        "BLK%" : box_score_advanced[("Advanced Box Score Stats", "BLK%")],
        "TOV%" : box_score_advanced[("Advanced Box Score Stats", "TOV%")],
        "USG%" : box_score_advanced[("Advanced Box Score Stats", "USG%")],
        "ORtg" : box_score_advanced[("Advanced Box Score Stats", "ORtg")],
        "DRtg" : box_score_advanced[("Advanced Box Score Stats", "DRtg")],
        "Result" : [box] * len(box_score_advanced)
    }

    role = ["Starter" for i in range(5)] + ["Reserve" for i in range(len(box_score_advanced) - 5)]
    data["Role"] = role

    if "BPM" in box_score_advanced[("Advanced Box Score Stats",)].columns:
        data["BPM"] = box_score_advanced[("Advanced Box Score Stats", "BPM")]
    
    else:
        data["BPM"] = [np.nan] * len(box_score_advanced)

    box_score_advanced = pd.DataFrame(data)
    box_score_advanced["Venue"] = box_score["Venue"]
    box_score_advanced = box_score_advanced.drop(5, axis=0)

    return box_score_advanced

def format_box_score(box_score: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    four_factors = format_four_factors(box_score["four_factors"])
    away_box_score_basic = format_box_score_basic(box_score, "away")
    home_box_score_basic = format_box_score_basic(box_score, "home")
    away_box_score_advanced = format_box_score_advanced(box_score, "away")
    home_box_score_advanced = format_box_score_advanced(box_score, "home")

    return (four_factors, away_box_score_basic, home_box_score_basic, away_box_score_advanced, home_box_score_advanced)

def create_basic_player_games_df(box_scores: list[dict]) -> pd.DataFrame:
    players_df = pd.DataFrame()

    for box in box_scores:
        box_score_home = box["home_box_score_basic"]
        box_score_away = box["away_box_score_basic"]
        players_df = pd.concat([players_df, box_score_home, box_score_away], ignore_index=True)

    return players_df

def create_advanced_player_games_df(box_scores: list[dict]) -> pd.DataFrame:
    players_df = pd.DataFrame()

    for box in box_scores:
        box_score_home = box["home_box_score_advanced"]
        box_score_away = box["away_box_score_advanced"]
        players_df = pd.concat([players_df, box_score_home, box_score_away], ignore_index=True)

    return players_df

def get_team_totals_df(box_scores: list[dict]) -> pd.DataFrame:
    team_totals_df = pd.DataFrame()

    for box in box_scores:
        if "Player" not in box["home_box_score_basic"].columns:
            print(box["home_box_score_basic"].columns)

        home_box_score_basic = box["home_box_score_basic"]
        away_box_score_basic = box["away_box_score_basic"]

        if "Player" in box["home_box_score_basic"].columns:
            home_team_totals = home_box_score_basic[home_box_score_basic["Player"] == "School Totals"]

        else:
            home_team_totals = home_box_score_basic[home_box_score_basic["Starters"] == "School Totals"]

        if "Player" in box["away_box_score_basic"].columns:
            away_team_totals = away_box_score_basic[away_box_score_basic["Player"] == "School Totals"]
        
        else:
            away_team_totals = away_box_score_basic[away_box_score_basic["Starters"] == "School Totals"]

        team_totals_df = pd.concat([team_totals_df, home_team_totals, away_team_totals], ignore_index=True)

    return team_totals_df

def update_data(date_start, date_end):
    season = get_season(date_start)
    
    dates = get_dates(date_start, date_end)
    games_df, teams_df, box_scores = get_days_game_data(dates)

    if not box_scores:
        print(f"No completed box scores found between {date_start} and {date_end}; nothing to update.")
        return

    # Open the database connection only after scraping is complete. A long
    # historical scrape can otherwise leave the SSL connection idle long
    # enough for the database provider to close it before inserts begin.
    conn = get_db_connection()
    cursor = conn.cursor()

    for box in box_scores:
        (four_factors, away_box_score_basic, home_box_score_basic, away_box_score_advanced, home_box_score_advanced) = format_box_score(box)

        box["four_factors"] = four_factors
        box["away_box_score_basic"] = away_box_score_basic
        box["home_box_score_basic"] = home_box_score_basic
        box["away_box_score_advanced"] = away_box_score_advanced
        box["home_box_score_advanced"] = home_box_score_advanced

    basic_players_box_df = create_basic_player_games_df(box_scores)
    advanced_players_box_df = create_advanced_player_games_df(box_scores)
    
    team_totals_df = get_team_totals_df(box_scores)
    team_totals_df = team_totals_df.drop(["Player", "Opponent", "Role", "GmSc", "GameID", "Date", "Venue"], axis=1)
    team_totals_df["W"] = (team_totals_df["Result"] == "W").astype(int)
    team_totals_df["L"] = (team_totals_df["Result"] == "L").astype(int)
    team_totals_df = team_totals_df.drop(columns=["Result"])

    team_totals_df[[i for i in team_totals_df.columns if i != "Team"]] = team_totals_df[[i for i in team_totals_df.columns if i != "Team"]].astype(float)

    team_totals = team_totals_df.groupby("Team").agg({
        "MP": "sum",
        "FG": "sum",
        "FGA": "sum",
        "FT": "sum",
        "FTA": "sum",
        "3P": "sum",
        "3PA": "sum",
        "ORB": "sum",
        "DRB": "sum",
        "TRB": "sum",
        "AST": "sum",
        "STL": "sum",
        "BLK": "sum",
        "TOV": "sum",
        "PF": "sum",
        "PTS": "sum",
        "W": "sum",
        "L": "sum",
        "FG%": "mean",
        "FT%": "mean",
        "3P%": "mean",
        "2P%": "mean"
    })

    team_totals = team_totals.round(2).reset_index()

    sql_order = [
        "GameID", "Player", "Date", "Team", "Opponent", "Venue", "Result", "Role",
        "MP", "FG", "FGA", "FG%", "3P", "3PA", "3P%", "2P", "2PA", "2P%", 
        "FT", "FTA", "FT%", "ORB", "DRB", "TRB", "AST", "STL", "BLK", "TOV", "PF",
        "PTS", "GmSc"
    ]

    basic_players_to_insert = basic_players_box_df[sql_order].copy()
    basic_players_to_insert["Player"] = basic_players_to_insert["Player"].map(normalize_name)
    basic_duplicate_mask = basic_players_to_insert.duplicated(
        subset=["GameID", "Player"], keep=False
    )
    basic_duplicate_keys = (
        basic_players_to_insert.loc[basic_duplicate_mask, ["GameID", "Player"]]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    )
    basic_duplicate_keys = list(basic_duplicate_keys)
    if basic_duplicate_keys:
        print(
            f"Duplicate basic player keys before deduplication "
            f"({len(basic_duplicate_keys)}): {basic_duplicate_keys}"
        )
    basic_players_to_insert = basic_players_to_insert.drop_duplicates(
        subset=["GameID", "Player"], keep="last"
    )

    basic_player_rows = []
    for _, row in basic_players_to_insert.iterrows():
        values = row.tolist()
        basic_player_rows.append(values)

    insert_query = """
        INSERT INTO players_box (
            gameid, player, date, team, opponent, venue, result, role,
            mp, fgm, fga, fg_pct, fg3m, fg3a, fg3_pct, fg2m, fg2a, fg2_pct,
            ftm, fta, ft_pct, orb, drb, trb, ast, stl, blk, tov, pf, pts, gmsc
        ) VALUES %s
        ON CONFLICT (gameid, player) DO UPDATE SET
            date = EXCLUDED.date,
            team = EXCLUDED.team,
            opponent = EXCLUDED.opponent,
            venue = EXCLUDED.venue,
            result = EXCLUDED.result,
            role = EXCLUDED.role,
            mp = EXCLUDED.mp,
            fgm = EXCLUDED.fgm,
            fga = EXCLUDED.fga,
            fg_pct = EXCLUDED.fg_pct,
            fg3m = EXCLUDED.fg3m,
            fg3a = EXCLUDED.fg3a,
            fg3_pct = EXCLUDED.fg3_pct,
            fg2m = EXCLUDED.fg2m,
            fg2a = EXCLUDED.fg2a,
            fg2_pct = EXCLUDED.fg2_pct,
            ftm = EXCLUDED.ftm,
            fta = EXCLUDED.fta,
            ft_pct = EXCLUDED.ft_pct,
            orb = EXCLUDED.orb,
            drb = EXCLUDED.drb,
            trb = EXCLUDED.trb,
            ast = EXCLUDED.ast,
            stl = EXCLUDED.stl,
            blk = EXCLUDED.blk,
            tov = EXCLUDED.tov,
            pf = EXCLUDED.pf,
            pts = EXCLUDED.pts,
            gmsc = EXCLUDED.gmsc;
    """
    execute_values(
        cursor,
        insert_query,
        basic_player_rows,
        template="(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        page_size=1000,
    )

    conn.commit() 

    sql_order_adv = [
        "GameID", "Player", "Team", "Opponent", "Venue", "Result", "Role",
        "MP", "TS%", "eFG%", "3PAr", "FTr", "ORB%", "DRB%", "TRB%", "AST%",
        "STL%", "BLK%", "TOV%", "USG%", "ORtg", "DRtg", "BPM"
    ]

    advanced_players_to_insert = advanced_players_box_df[sql_order_adv].copy()
    advanced_players_to_insert["Player"] = advanced_players_to_insert["Player"].map(normalize_name)
    advanced_duplicate_mask = advanced_players_to_insert.duplicated(
        subset=["GameID", "Player"], keep=False
    )
    advanced_duplicate_keys = (
        advanced_players_to_insert.loc[advanced_duplicate_mask, ["GameID", "Player"]]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    )
    advanced_duplicate_keys = list(advanced_duplicate_keys)
    if advanced_duplicate_keys:
        print(
            f"Duplicate advanced player keys before deduplication "
            f"({len(advanced_duplicate_keys)}): {advanced_duplicate_keys}"
        )
    advanced_players_to_insert = advanced_players_to_insert.drop_duplicates(
        subset=["GameID", "Player"], keep="last"
    )

    advanced_player_rows = []
    for _, row in advanced_players_to_insert.iterrows():
        values = row.tolist()
        advanced_player_rows.append(values)

    insert_query = """
        INSERT INTO players_box_advanced (
            gameid, player, team, opponent, venue, result, role,
            mp, ts_pct, efg_pct, fg3a_ratio, ftr, orb_pct, drb_pct, trb_pct, ast_pct,
            stl_pct, blk_pct, tov_pct, usg_pct, ortg, drtg, bpm
        ) VALUES %s
        ON CONFLICT (gameid, player) DO UPDATE SET
            team = EXCLUDED.team,
            opponent = EXCLUDED.opponent,
            venue = EXCLUDED.venue,
            result = EXCLUDED.result,
            role = EXCLUDED.role,
            mp = EXCLUDED.mp,
            ts_pct = EXCLUDED.ts_pct,
            efg_pct = EXCLUDED.efg_pct,
            fg3a_ratio = EXCLUDED.fg3a_ratio,
            ftr = EXCLUDED.ftr,
            orb_pct = EXCLUDED.orb_pct,
            drb_pct = EXCLUDED.drb_pct,
            trb_pct = EXCLUDED.trb_pct,
            ast_pct = EXCLUDED.ast_pct,
            stl_pct = EXCLUDED.stl_pct,
            blk_pct = EXCLUDED.blk_pct,
            tov_pct = EXCLUDED.tov_pct,
            usg_pct = EXCLUDED.usg_pct,
            ortg = EXCLUDED.ortg,
            drtg = EXCLUDED.drtg,
            bpm = EXCLUDED.bpm;
    """
    execute_values(
        cursor,
        insert_query,
        advanced_player_rows,
        template="(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        page_size=1000,
    )
        
    conn.commit()

    sql_order_games = [
        "GameID", "Date", "Venue", "Home Team", "Away Team",
        "Home Points", "Away Points", "Home Rank", "Away Rank", "Winner"
    ]
    for index, row in games_df[sql_order_games].iterrows():
        insert_query = """
        INSERT INTO games (
            season, gameid, date, venue, home_team, away_team,
            home_points, away_points, home_rank, away_rank, winner
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (season, gameid) DO NOTHING;
        """
        values = row.tolist()
        values[7] = None if values[7] == "NR" else int(values[7])
        values[8] = None if values[8] == "NR" else int(values[8])

        cursor.execute(insert_query, (season, *values))
        if index % 1000 == 0:
            conn.commit()

    conn.commit()

    sql_order_teams = [
        "GameID", "Team", "Location", "Rank", "Points", "Result"
    ]

    for index, row in teams_df[sql_order_teams].iterrows():
        insert_query = """
        INSERT INTO teams (
            season, gameid, team, location, rank, points, result
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (season, gameid, team) DO NOTHING;
        """
        values = row.tolist()
        values[4] = None if values[4] == "NR" else int(values[4])
        cursor.execute(insert_query, (season, *values))
        if index % 1000 == 0:
            conn.commit()

    conn.commit()

    sql_order_team_totals = [
        "Team", "MP", "FG", "FGA", "FT", "FTA", "3P", "3PA", "ORB", "DRB",
        "TRB", "AST", "STL", "BLK", "TOV", "PF", "PTS", "W", "L",
        "FG%", "3P%", "FT%", "2P%"
    ]

    for index, row in team_totals[sql_order_team_totals].iterrows():
        insert_query = """
        INSERT INTO team_totals (
            season, team, mp, fgm, fga, ft, fta, fg3m, fg3a, orb, drb,
            trb, ast, stl, blk, tov, pf, pts, wins, losses,
            fg_pct, fg3_pct, ft_pct, fg2_pct
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s
        ) 
        ON CONFLICT (season, team) DO UPDATE SET
            mp = team_totals.mp + EXCLUDED.mp,
            fgm = team_totals.fgm + EXCLUDED.fgm,
            fga = team_totals.fga + EXCLUDED.fga,
            ft = team_totals.ft + EXCLUDED.ft,
            fta = team_totals.fta + EXCLUDED.fta,
            fg3m = team_totals.fg3m + EXCLUDED.fg3m,
            fg3a = team_totals.fg3a + EXCLUDED.fg3a,
            orb = team_totals.orb + EXCLUDED.orb,
            drb = team_totals.drb + EXCLUDED.drb,
            trb = team_totals.trb + EXCLUDED.trb,
            ast = team_totals.ast + EXCLUDED.ast,
            stl = team_totals.stl + EXCLUDED.stl,
            blk = team_totals.blk + EXCLUDED.blk,
            tov = team_totals.tov + EXCLUDED.tov,
            pf = team_totals.pf + EXCLUDED.pf,
            pts = team_totals.pts + EXCLUDED.pts,
            wins = team_totals.wins + EXCLUDED.wins,
            losses = team_totals.losses + EXCLUDED.losses,
            fg_pct = ROUND((team_totals.fgm + EXCLUDED.fgm)::numeric /
                           NULLIF(team_totals.fga + EXCLUDED.fga, 0), 2),
            fg3_pct = ROUND((team_totals.fg3m + EXCLUDED.fg3m)::numeric /
                            NULLIF(team_totals.fg3a + EXCLUDED.fg3a, 0), 2),
            ft_pct = ROUND((team_totals.ft + EXCLUDED.ft)::numeric /
                           NULLIF(team_totals.fta + EXCLUDED.fta, 0), 2),
            fg2_pct = ROUND(((team_totals.fgm + EXCLUDED.fgm) -
                             (team_totals.fg3m + EXCLUDED.fg3m))::numeric /
                            NULLIF((team_totals.fga + EXCLUDED.fga) -
                                   (team_totals.fg3a + EXCLUDED.fg3a), 0), 2);
        """
        cursor.execute(insert_query, (season, *tuple(row)))
        if index % 1000 == 0:
            conn.commit()

    conn.commit()

def prepare_features(date_start, date_end):
    conn = get_db_connection()
    cursor = conn.cursor()
    season = get_season(date_start)

    cursor.execute("SELECT * FROM teams;")
    teams_df = pd.DataFrame(cursor.fetchall(), columns=[desc[0] for desc in cursor.description])

    cursor.execute("SELECT * FROM players_box;")
    players_df = pd.DataFrame(cursor.fetchall(), columns=[desc[0] for desc in cursor.description])

    players_df = players_df[players_df.player != "School Totals"]

    df = players_df.copy()
    df = df.sort_values(["player", "date"]).copy()
    df["games_before"] = df.groupby("player").cumcount()

    non_pct_cols = [col for col in df.columns if col.startswith('cum_') and not col.endswith(('pct', '_pct'))]
    df[non_pct_cols] = df[non_pct_cols].fillna(0)

    team_stats = [
        "pts","trb","orb","drb","ast","stl","blk","tov",
        "fga","fgm","fg2m","fg2a","fg3m","fg3a","ftm","fta","pf"
    ]
    team_games = df.groupby(["team", "gameid"], as_index=False)[team_stats].sum()
    game_dates = df[["gameid", "date"]].drop_duplicates()
    team_games = team_games.merge(
        game_dates,
        on="gameid",
        how="left"
    )

    team_games = team_games.sort_values(["team", "date"]).reset_index(drop=True)
    team_games["games_before"] = team_games.groupby("team").cumcount()
    team_games["team_game_number"] = team_games["games_before"] + 1

    non_pct_cols = [col for col in team_games.columns if col.startswith('cum_') and not col.endswith(('pct', '_pct'))]
    team_games[non_pct_cols] = team_games[non_pct_cols].fillna(0)

    base = team_games.copy()
    opp = base.rename(columns={c: f"opp_{c}" for c in base.columns if c not in ["gameid"]})

    matchups = base.merge(opp, on="gameid", how="left")
    matchups = matchups[matchups["team"] != matchups["opp_team"]].reset_index(drop=True)
    
    matchups = matchups.sort_values(["team", "date"]).reset_index(drop=True)
    matchups["win"] = (matchups["pts"] > matchups["opp_pts"]).astype(int)
    matchups["loss"] = 1 - matchups["win"]

    s = matchups.groupby("team")["win"].cumsum()
    s = s.groupby(matchups["team"]).shift(1)
    matchups["wins_before"] = s.fillna(0)

    s = matchups.groupby("team")["loss"].cumsum()
    s = s.groupby(matchups["team"]).shift(1)
    matchups["losses_before"] = s.fillna(0)

    matchups["win_pct_before"] = (
        matchups["wins_before"] /
        (matchups["wins_before"] + matchups["losses_before"]).replace(0, pd.NA)
    ).fillna(0) 

    matchups = matchups.sort_values(["opp_team", "opp_date"]).reset_index(drop=True)
    matchups["opp_win"] = (matchups["opp_pts"] > matchups["pts"]).astype(int)
    matchups["opp_loss"] = 1 - matchups["opp_win"]

    s = matchups.groupby("opp_team")["opp_win"].cumsum()
    s = s.groupby(matchups["opp_team"]).shift(1)
    matchups["opp_wins_before"] = s.fillna(0)

    s = matchups.groupby("opp_team")["opp_loss"].cumsum()
    s = s.groupby(matchups["opp_team"]).shift(1)
    matchups["opp_losses_before"] = s.fillna(0)

    matchups["opp_win_pct_before"] = (
        matchups["opp_wins_before"] / 
        (matchups["opp_wins_before"] + matchups["opp_losses_before"]).replace(0, pd.NA)
    ).fillna(0)

    matchups = matchups.merge(
        teams_df,
        on=("gameid", "team"),
        how="left"
    ).merge(
        teams_df,
        on=("gameid", "opp_team"),
        left_on=("gameid", "opp_team"),
        right_on=("gameid", "team"),
        how="left"
    ).rename(columns = {
        "team_x": "team",
        "location_x": "location",
        "rank_x": "rank",
        "rank_y": "opp_rank",
        "location_y": "opp_location"
    }).drop(columns = [
        "points_x", "points_y", "result_x", "result_y", "team_y"
    ])

    matchups["rank"] = matchups["rank"].replace("NR", None).astype(float)
    matchups["opp_rank"] = matchups["opp_rank"].replace("NR", None).astype(float)

    matchups["team_is_ranked"] = matchups["rank"].notna().astype(int)
    matchups["opp_is_ranked"] = matchups["opp_rank"].notna().astype(int)

    matchups["team_is_higher_ranked"] = (
        (
            (matchups["team_is_ranked"] == 1) &
            (matchups["opp_is_ranked"] == 1) &
            (matchups["rank"] < matchups["opp_rank"])
        ) | 
        (
            (matchups["team_is_ranked"] == 1) &
            (matchups["opp_is_ranked"] == 0)
        )
    )

    matchups["poss"] = matchups["fga"] - matchups["orb"] + matchups["tov"] + .475 * matchups["fta"]
    matchups["opp_poss"] = matchups["opp_fga"] - matchups["opp_orb"] + matchups["opp_tov"] + .475 * matchups["opp_fta"]

    matchups["ortg"] = 100 * matchups["pts"] / matchups["poss"]
    matchups["opp_drtg"] = 100 * matchups["pts"] / matchups["poss"]
    matchups["drtg"] = 100 * matchups["opp_pts"] / matchups["opp_poss"]
    matchups["opp_ortg"] = 100 * matchups["opp_pts"] / matchups["opp_poss"]

    matchups["netrtg"] = matchups["ortg"] - matchups["drtg"]
    matchups["opp_netrtg"] = matchups["opp_pts"] - matchups["opp_drtg"]

    sql_order_matchups = [
        "gameid", "team", "opp_team", "date", "location", "opp_location", "poss", "opp_poss",
        "ortg", "opp_ortg", "drtg", "opp_drtg", "netrtg", "opp_netrtg", "games_before", "opp_games_before",
        "team_game_number", "opp_team_game_number", "wins_before", "losses_before", "opp_wins_before", "opp_losses_before",
        "win_pct_before", "opp_win_pct_before", "team_is_ranked", "opp_is_ranked", "team_is_higher_ranked", "rank", "opp_rank", 
        "win", "loss", "opp_win", "opp_loss", "pts", "opp_pts", "ast", "opp_ast",
        "trb", "opp_trb", "orb", "opp_orb", "drb", "opp_drb",
        "stl", "opp_stl", "blk", "opp_blk", "tov", "opp_tov", "pf", "opp_pf",
        "fgm", "opp_fgm", "fga", "opp_fga", "fg3m", "opp_fg3m", "fg3a", "opp_fg3a",
        "ftm", "opp_ftm", "fta", "opp_fta", "fg2m", "opp_fg2m", "fg2a", "opp_fg2a"
    ]

    for index, row in matchups[sql_order_matchups].iterrows():
        insert_query = """
        INSERT INTO matchups (
            season, gameid, team, opponent, date, location, opponent_location, team_poss, opponent_poss,
            team_ortg, opponent_ortg, team_drtg, opponent_drtg, team_netrtg,
            opponent_netrtg, team_games_before, opponent_games_before,
            team_game_number, opponent_game_number, team_wins_before,
            team_losses_before, opponent_wins_before, opponent_losses_before,
            team_winpct_before, opponent_winpct_before, team_is_ranked, opponent_is_ranked, team_is_higher_ranked,
            team_rank, opponent_rank, team_win, team_loss, opponent_win,
            opponent_loss, team_pts, opponent_pts, team_ast, opponent_ast,
            team_trb, opponent_trb, team_orb, opponent_orb, team_drb,
            opponent_drb, team_stl, opponent_stl, team_blk, opponent_blk,
            team_tov, opponent_tov, team_pf, opponent_pf, team_fgm,
            opponent_fgm, team_fga, opponent_fga, team_fg3m,
            opponent_fg3m, team_fg3a, opponent_fg3a, team_ftm,
            opponent_ftm, team_fta, opponent_fta, team_fg2m,
            opponent_fg2m, team_fg2a, opponent_fg2a
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (season, gameid, team) DO NOTHING;
        """

        values = row.tolist()
        values[27] = None if values[27] == "NR" or pd.isna(values[27]) else int(values[27])
        values[28] = None if values[28] == "NR" or pd.isna(values[28]) else int(values[28])
        values[24] = values[24] == 1
        values[25] = values[25] == 1
        values[26] = values[26] == 1

        cursor.execute(insert_query, (season, *values))
        if index % 1000 == 0:
            conn.commit()
        
    conn.commit()

    sql = """
    INSERT INTO players_box_w_conferences
    SELECT
        pb.*,
        c.conference
    FROM players_box pb
    LEFT JOIN conferences c
    ON pb.team = c.team
    WHERE pb.date BETWEEN %s AND %s
    ON CONFLICT (gameid, player) DO NOTHING;
    """

    cursor.execute(sql, (date_start, date_end))
    conn.commit()

    sql = """
    DROP TABLE IF EXISTS matchups_w_conferences;
    DROP TABLE IF EXISTS teams_w_conferences;

    CREATE TABLE teams_w_conferences AS
    SELECT t.*, c.conference
    FROM teams t
    LEFT JOIN conferences c ON t.team = c.team;

    CREATE TABLE matchups_w_conferences AS
    SELECT m.*, c.conference AS team_conference, c2.conference AS opp_conference
    FROM matchups m
    LEFT JOIN conferences c ON m.team = c.team
    LEFT JOIN conferences c2 ON m.opponent = c2.team;
    """

    cursor.execute(sql)
    conn.commit()
    cursor.close()
    conn.close()

def model_and_train(start_date, end_date):
    update_data(start_date, end_date)
    prepare_features(start_date, end_date)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Scrape NCAA men's basketball games for a date or inclusive date range."
    )
    parser.add_argument(
        "--start-date",
        help="First date to scrape, in YYYY-MM-DD format. Defaults to yesterday when omitted.",
    )
    parser.add_argument(
        "--end-date",
        help="Last date to scrape, in YYYY-MM-DD format (inclusive). Defaults to start date.",
    )
    args = parser.parse_args()

    if bool(args.start_date) != bool(args.end_date):
        parser.error("--start-date and --end-date must be provided together")

    if args.start_date and args.end_date:
        try:
            # Parse here so invalid dates produce a useful CLI error instead of a traceback.
            start_date = datetime.strptime(args.start_date, "%Y-%m-%d").date()
            end_date = datetime.strptime(args.end_date, "%Y-%m-%d").date()
        except ValueError:
            parser.error("dates must use YYYY-MM-DD format")

        if end_date < start_date:
            parser.error("--end-date must be on or after --start-date")

        update_data(start_date.isoformat(), end_date.isoformat())
    else:
        scrape_date = (arizona_today() - timedelta(days=1)).isoformat()
        update_data(scrape_date, scrape_date)

