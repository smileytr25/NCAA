DROP TABLE IF EXISTS games;
CREATE TABLE IF NOT EXISTS games (
    season VARCHAR NOT NULL,
    gameid VARCHAR NOT NULL,
    date DATE,
    home_team VARCHAR,
    away_team VARCHAR,
    home_points INT,
    away_points INT,
    home_rank INT,
    away_rank INT,
    winner VARCHAR,
    PRIMARY KEY (season, gameid)
);

DROP TABLE IF EXISTS players_box_advanced;
DROP TABLE IF EXISTS players_box;
DROP TABLE IF EXISTS players_box_w_conferences;
CREATE TABLE IF NOT EXISTS players_box (
    gameid VARCHAR NOT NULL,
    player VARCHAR NOT NULL,
    date DATE,
    team VARCHAR,
    opponent VARCHAR,
    result VARCHAR,
    role VARCHAR,
    mp FLOAT,
    fgm INT,
    fga INT,
    fg_pct FLOAT,
    fg3m INT,
    fg3a INT,
    fg3_pct FLOAT,
    fg2m INT,
    fg2a INT,
    fg2_pct FLOAT,
    ftm INT,
    fta INT,
    ft_pct FLOAT,
    orb INT,
    drb INT,
    trb INT,
    ast INT,
    stl INT,
    blk INT,
    tov INT,
    pf INT,
    pts INT,
    gmsc FLOAT,
    PRIMARY KEY (gameid, player)
);

CREATE TABLE IF NOT EXISTS players_box_advanced (
    gameid VARCHAR NOT NULL,
    player VARCHAR NOT NULL,
    team VARCHAR,
    opponent VARCHAR,
    result VARCHAR,
    role VARCHAR,
    mp FLOAT,
    ts_pct FLOAT,
    efg_pct FLOAT,
    fg3a_ratio FLOAT,
    ftr FLOAT,
    orb_pct FLOAT,
    drb_pct FLOAT,
    trb_pct FLOAT,
    ast_pct FLOAT,
    stl_pct FLOAT,
    blk_pct FLOAT,
    tov_pct FLOAT,
    usg_pct FLOAT,
    ortg FLOAT,
    drtg FLOAT,
    bpm FLOAT,
    PRIMARY KEY (gameid, player)
);
ALTER TABLE players_box_advanced ADD COLUMN IF NOT EXISTS ftr FLOAT;

CREATE TABLE IF NOT EXISTS players_box_w_conferences (
    LIKE players_box INCLUDING ALL,
    conference VARCHAR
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

DROP TABLE IF EXISTS teams_w_conferences;
CREATE TABLE IF NOT EXISTS teams_w_conferences (
    LIKE teams INCLUDING ALL,
    conference VARCHAR
);

DROP TABLE IF EXISTS conferences;
CREATE TABLE IF NOT EXISTS conferences (
    team VARCHAR,
    conference VARCHAR 
);

DROP TABLE IF EXISTS conference_tournament_winners;
CREATE TABLE IF NOT EXISTS conference_tournament_winners (
    season INTEGER NOT NULL,
    conference VARCHAR NOT NULL,
    team VARCHAR NOT NULL,
    tournament_date DATE,
    source VARCHAR,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (season, conference)
);

DROP TABLE IF EXISTS name_mappings;
CREATE TABLE IF NOT EXISTS name_mappings (
    mapping_type VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    source_name VARCHAR NOT NULL,
    canonical_name VARCHAR NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (mapping_type, source, source_name)
);

DROP TABLE IF EXISTS current_ap;
DROP TABLE IF EXISTS ap_polls;
CREATE TABLE IF NOT EXISTS ap_polls (
    poll_id BIGINT NOT NULL,
    season VARCHAR NOT NULL,
    poll_date TEXT NOT NULL,
    rank INT NOT NULL,
    team VARCHAR NOT NULL,
    first_place_votes INT NOT NULL DEFAULT 0,
    points INT NOT NULL DEFAULT 0,
    previous_rank INT,
    wins INT NOT NULL DEFAULT 0,
    losses INT NOT NULL DEFAULT 0,
    PRIMARY KEY (poll_id, team)
);

CREATE TABLE IF NOT EXISTS current_ap (
    poll_id BIGINT NOT NULL,
    season VARCHAR NOT NULL,
    poll_date TEXT NOT NULL,
    rank INT NOT NULL,
    team VARCHAR NOT NULL,
    first_place_votes INT NOT NULL DEFAULT 0,
    points INT NOT NULL DEFAULT 0,
    previous_rank INT,
    wins INT NOT NULL DEFAULT 0,
    losses INT NOT NULL DEFAULT 0,
    PRIMARY KEY (poll_id, team)
);

DROP TABLE IF EXISTS net_rankings;
CREATE TABLE IF NOT EXISTS net_rankings (
    season VARCHAR NOT NULL,
    ranking_date DATE NOT NULL,
    net_rank INT NOT NULL,
    team VARCHAR NOT NULL,
    conference VARCHAR,
    previous_rank INT,
    wins INT NOT NULL,
    losses INT NOT NULL,
    quad1_wins INT NOT NULL,
    quad1_losses INT NOT NULL,
    quad2_wins INT NOT NULL,
    quad2_losses INT NOT NULL,
    quad3_wins INT NOT NULL,
    quad3_losses INT NOT NULL,
    quad4_wins INT NOT NULL,
    quad4_losses INT NOT NULL,
    home_wins INT NOT NULL,
    home_losses INT NOT NULL,
    road_wins INT NOT NULL,
    road_losses INT NOT NULL,
    neutral_wins INT NOT NULL,
    neutral_losses INT NOT NULL,
    non_div1_wins INT NOT NULL,
    non_div1_losses INT NOT NULL,
    UNIQUE (ranking_date, team)
);

DROP TABLE IF EXISTS kenpom_rankings;
CREATE TABLE IF NOT EXISTS kenpom_rankings (
    season VARCHAR NOT NULL,
    ranking_date DATE NOT NULL,
    kenpom_rank INT NOT NULL,
    team VARCHAR NOT NULL,
    conference VARCHAR,
    record VARCHAR,
    net_rating FLOAT,
    off_rating FLOAT,
    off_rating_rank INT,
    def_rating FLOAT,
    def_rating_rank INT,
    tempo FLOAT,
    tempo_rank INT,
    luck FLOAT,
    luck_rank INT,
    sos_net_rating FLOAT,
    sos_net_rating_rank INT,
    sos_off_rating FLOAT,
    sos_off_rating_rank INT,
    sos_def_rating FLOAT,
    sos_def_rating_rank INT,
    ncsos_net_rating FLOAT,
    ncsos_net_rating_rank INT,
    UNIQUE (ranking_date, team)
);

DROP TABLE IF EXISTS barttorvik_rankings;
CREATE TABLE IF NOT EXISTS barttorvik_rankings (
    season VARCHAR NOT NULL,
    ranking_date DATE NOT NULL,
    barttorvik_rank INT NOT NULL,
    team VARCHAR NOT NULL,
    conference VARCHAR,
    games INT,
    record VARCHAR,
    adjoe FLOAT, adjoe_rank INT,
    adjde FLOAT, adjde_rank INT,
    barthag FLOAT, barthag_rank INT,
    efg_pct FLOAT, efg_pct_rank INT,
    efgd_pct FLOAT, efgd_pct_rank INT,
    tor FLOAT, tor_rank INT,
    tord FLOAT, tord_rank INT,
    orb FLOAT, orb_rank INT,
    drb FLOAT, drb_rank INT,
    ftr FLOAT, ftr_rank INT,
    ftrd FLOAT, ftrd_rank INT,
    two_p_pct FLOAT, two_p_pct_rank INT,
    two_pd_pct FLOAT, two_pd_pct_rank INT,
    three_p_pct FLOAT, three_p_pct_rank INT,
    three_pd_pct FLOAT, three_pd_pct_rank INT,
    three_pr FLOAT, three_pr_rank INT,
    three_prd FLOAT, three_prd_rank INT,
    adjt FLOAT, adjt_rank INT,
    wab FLOAT, wab_rank INT,
    UNIQUE (ranking_date, team)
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

DROP TABLE IF EXISTS matchups_w_conferences;
CREATE TABLE IF NOT EXISTS matchups_w_conferences (
    LIKE matchups INCLUDING ALL,
    team_conference VARCHAR,
    opp_conference VARCHAR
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
    season VARCHAR NOT NULL,
    ranking_date DATE NOT NULL,
    team VARCHAR NOT NULL,
    adjoff DOUBLE PRECISION NOT NULL,
    adjdef DOUBLE PRECISION NOT NULL,
    adjpythagorean DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (season, ranking_date, team)
);

DROP TABLE IF EXISTS game_distribution_metrics;
CREATE TABLE IF NOT EXISTS game_distribution_metrics (
    team VARCHAR(255) NOT NULL,
    opponent VARCHAR(255) NOT NULL,
    gamedate DATE NOT NULL,
    n_samples INTEGER NOT NULL DEFAULT 20000,
    sims INTEGER NOT NULL DEFAULT 200,
    blowout_margin NUMERIC NOT NULL DEFAULT 15.0,
    metrics_json TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (team, opponent, gamedate, n_samples, sims, blowout_margin)
);

DROP TABLE IF EXISTS game_point_predictions;
CREATE TABLE IF NOT EXISTS game_point_predictions (
    team VARCHAR(255) NOT NULL,
    opponent VARCHAR(255) NOT NULL,
    gamedate DATE NOT NULL,
    location VARCHAR(20) NOT NULL,
    prediction_json TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (team, opponent, gamedate)
);

