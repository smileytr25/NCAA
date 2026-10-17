DROP TABLE IF EXISTS games;
CREATE TABLE IF NOT EXISTS games (
    season VARCHAR NOT NULL,
    gameid VARCHAR NOT NULL,
    date DATE,
    venue VARCHAR,
    home_team VARCHAR,
    away_team VARCHAR,
    home_points INT,
    away_points INT,
    home_rank INT,
    away_rank INT,
    winner VARCHAR,
    PRIMARY KEY (season, gameid)
);

DROP TABLE IF EXISTS teams;
CREATE TABLE IF NOT EXISTS teams (
    season VARCHAR NOT NULL,
    gameid VARCHAR NOT NULL,
    team VARCHAR,
    location VARCHAR,
    rank INT,
    points INT,
    result VARCHAR,
    UNIQUE (season, gameid, team)
);

DROP TABLE IF EXISTS conferences;
CREATE TABLE IF NOT EXISTS conferences (
    team VARCHAR,
    conference VARCHAR 
);

DROP TABLE IF EXISTS current_ap;
CREATE TABLE IF NOT EXISTS current_ap (
    team VARCHAR,
    rank INT 
);

DROP TABLE IF EXISTS matchups;
CREATE TABLE IF NOT EXISTS matchups (
    season VARCHAR NOT NULL,
    gameid VARCHAR NOT NULL,
    team VARCHAR,
    opponent VARCHAR,
    date DATE,
    location VARCHAR,
    opponent_location VARCHAR,
    team_poss FLOAT,
    opponent_poss FLOAT,
    team_ortg FLOAT,
    opponent_ortg FLOAT,
    team_drtg FLOAT,
    opponent_drtg FLOAT,
    team_netrtg FLOAT,
    opponent_netrtg FLOAT,
    team_games_before INT,
    opponent_games_before INT,
    team_game_number INT,
    opponent_game_number INT,
    team_wins_before INT,
    team_losses_before INT,
    opponent_wins_before INT,
    opponent_losses_before INT,
    team_winpct_before FLOAT,
    opponent_winpct_before FLOAT,
    team_is_ranked BOOLEAN,
    opponent_is_ranked BOOLEAN,
    team_is_higher_ranked BOOLEAN,
    team_rank INT,
    opponent_rank INT,
    team_win INT,
    team_loss INT,
    opponent_win INT,
    opponent_loss INT,
    team_pts INT,
    opponent_pts INT,
    team_ast INT,
    opponent_ast INT,
    team_trb INT,
    opponent_trb INT,
    team_orb INT,
    opponent_orb INT,
    team_drb INT,
    opponent_drb INT,
    team_stl INT,
    opponent_stl INT,
    team_blk INT,
    opponent_blk INT,
    team_tov INT,
    opponent_tov INT,
    team_pf INT,
    opponent_pf INT,
    team_fgm INT,
    opponent_fgm INT,
    team_fga INT,
    opponent_fga INT,
    team_fg3m INT,
    opponent_fg3m INT,
    team_fg3a INT,
    opponent_fg3a INT,
    team_ftm INT,
    opponent_ftm INT,
    team_fta INT,
    opponent_fta INT,
    team_fg2m INT,
    opponent_fg2m INT,
    team_fg2a INT,
    opponent_fg2a INT,
    UNIQUE (season, gameid, team)
);

DROP TABLE IF EXISTS schedule;
CREATE TABLE IF NOT EXISTS schedule (
    season VARCHAR NOT NULL,
    gameid VARCHAR NOT NULL,
    date DATE,
    team VARCHAR,
    opponent VARCHAR,
    location VARCHAR,
    team_rank INT,
    opponent_rank INT,
    UNIQUE (season, gameid, team)
);

DROP TABLE IF EXISTS player_photos;
CREATE TABLE IF NOT EXISTS player_photos (
    season VARCHAR NOT NULL,
    player VARCHAR NOT NULL,
    team VARCHAR NOT NULL,
    photo_url VARCHAR,
    UNIQUE (season, player, team)
);

DROP TABLE IF EXISTS logo_images;
CREATE TABLE IF NOT EXISTS logo_images (
    season VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    logo_url VARCHAR NOT NULL,
    UNIQUE (season, name)
);

DROP TABLE IF EXISTS team_totals;
CREATE TABLE IF NOT EXISTS team_totals (
    season VARCHAR NOT NULL,
    team VARCHAR NOT NULL,
    mp INT,
    fgm INT,
    fga INT,
    ft INT,
    fta INT,
    fg3m INT,
    fg3a INT,
    orb INT,
    drb INT,
    trb INT,
    ast INT,
    stl INT,
    blk INT,
    tov INT,
    pf INT,
    pts INT,
    wins INT,
    losses INT,
    fg_pct FLOAT,
    fg3_pct FLOAT,
    ft_pct FLOAT,
    fg2_pct FLOAT,
    UNIQUE (season, team)
);

DROP TABLE IF EXISTS team_ratings;
CREATE TABLE IF NOT EXISTS team_ratings (
    team VARCHAR,
    adjoff FLOAT,
    adjdef FLOAT,
    adjpythagorean FLOAT 
);
