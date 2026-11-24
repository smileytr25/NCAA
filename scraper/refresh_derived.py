"""Rebuild game-derived tables from canonical games and player box scores.

Safe to rerun after a daily scrape. All changes occur in one transaction; use
--dry-run to execute the same SQL and roll it back after checking counts.
"""

import argparse

from dotenv import load_dotenv

from utility.db import get_db_connection


REFRESH_SQL = """
-- Recompute from canonical box scores so re-running a scrape never double-counts.
DELETE FROM team_totals;
INSERT INTO team_totals (
    season, team, mp, fgm, fga, ft, fta, fg3m, fg3a, orb, drb,
    trb, ast, stl, blk, tov, pf, pts, wins, losses,
    fg_pct, fg3_pct, ft_pct, fg2_pct
)
SELECT g.season, pb.team, ROUND(SUM(COALESCE(pb.mp, 0)))::int,
       SUM(COALESCE(pb.fgm, 0))::int, SUM(COALESCE(pb.fga, 0))::int,
       SUM(COALESCE(pb.ftm, 0))::int, SUM(COALESCE(pb.fta, 0))::int,
       SUM(COALESCE(pb.fg3m, 0))::int, SUM(COALESCE(pb.fg3a, 0))::int,
       SUM(COALESCE(pb.orb, 0))::int, SUM(COALESCE(pb.drb, 0))::int,
       SUM(COALESCE(pb.trb, 0))::int, SUM(COALESCE(pb.ast, 0))::int,
       SUM(COALESCE(pb.stl, 0))::int, SUM(COALESCE(pb.blk, 0))::int,
       SUM(COALESCE(pb.tov, 0))::int, SUM(COALESCE(pb.pf, 0))::int,
       SUM(COALESCE(pb.pts, 0))::int,
       COUNT(DISTINCT pb.gameid) FILTER (WHERE pb.result = 'W')::int,
       COUNT(DISTINCT pb.gameid) FILTER (WHERE pb.result = 'L')::int,
       SUM(COALESCE(pb.fgm, 0))::float / NULLIF(SUM(COALESCE(pb.fga, 0)), 0),
       SUM(COALESCE(pb.fg3m, 0))::float / NULLIF(SUM(COALESCE(pb.fg3a, 0)), 0),
       SUM(COALESCE(pb.ftm, 0))::float / NULLIF(SUM(COALESCE(pb.fta, 0)), 0),
       (SUM(COALESCE(pb.fgm, 0)) - SUM(COALESCE(pb.fg3m, 0)))::float /
           NULLIF(SUM(COALESCE(pb.fga, 0)) - SUM(COALESCE(pb.fg3a, 0)), 0)
FROM players_box pb JOIN games g ON g.gameid = pb.gameid
WHERE pb.player <> 'School Totals'
GROUP BY g.season, pb.team;

WITH schedule_rows AS (
    SELECT season, gameid, date, away_team AS team, home_team AS opponent,
           'away' AS location, away_rank AS team_rank, home_rank AS opponent_rank
    FROM games WHERE away_team IS NOT NULL AND home_team IS NOT NULL
    UNION ALL
    SELECT season, gameid, date, home_team, away_team,
           'home', home_rank, away_rank
    FROM games WHERE away_team IS NOT NULL AND home_team IS NOT NULL
), deduped_schedule AS (
    SELECT DISTINCT ON (season, gameid, team)
           season, gameid, date, team, opponent, location, team_rank, opponent_rank
    FROM schedule_rows
    ORDER BY season, gameid, team, date DESC, location
)
INSERT INTO schedule (season, gameid, date, team, opponent, location, team_rank, opponent_rank)
SELECT season, gameid, date, team, opponent, location, team_rank, opponent_rank
FROM deduped_schedule
ON CONFLICT (season, gameid, team) DO UPDATE SET
    date = EXCLUDED.date, opponent = EXCLUDED.opponent,
    location = CASE WHEN schedule.location = 'neutral' THEN 'neutral' ELSE EXCLUDED.location END,
    team_rank = EXCLUDED.team_rank,
    opponent_rank = EXCLUDED.opponent_rank;

WITH conference_aliases AS (
    SELECT season, team, MAX(conference) AS conference
    FROM (
        SELECT season, team, conference FROM conferences
        UNION ALL
        SELECT c.season, nm.source_name, c.conference
        FROM conferences c
        JOIN name_mappings nm
          ON nm.mapping_type = 'team'
         AND (nm.canonical_name = c.team OR nm.source_name = c.team)
    ) aliases
    GROUP BY season, team
), player_rows AS (
    SELECT gameid,player,date,team,opponent,result,role,mp,fgm,fga,fg_pct,
           fg3m,fg3a,fg3_pct,fg2m,fg2a,fg2_pct,ftm,fta,ft_pct,orb,drb,trb,
           ast,stl,blk,tov,pf,pts,gmsc,conference FROM (
    SELECT pb.*, c.conference, ROW_NUMBER() OVER (
        PARTITION BY pb.gameid,pb.player ORDER BY (c.conference IS NOT NULL) DESC,c.conference
    ) AS conference_choice
    FROM players_box pb
    JOIN games g ON g.gameid = pb.gameid
    LEFT JOIN conference_aliases c
      ON c.season = g.season
     AND REPLACE(c.team, '–', '-') = REPLACE(pb.team, '–', '-')
    ) ranked_players WHERE conference_choice=1
)
INSERT INTO players_box_w_conferences
SELECT * FROM player_rows
ON CONFLICT (gameid, player) DO UPDATE SET
    date = EXCLUDED.date, team = EXCLUDED.team, opponent = EXCLUDED.opponent,
    result = EXCLUDED.result, role = EXCLUDED.role, mp = EXCLUDED.mp,
    fgm = EXCLUDED.fgm, fga = EXCLUDED.fga, fg_pct = EXCLUDED.fg_pct,
    fg3m = EXCLUDED.fg3m, fg3a = EXCLUDED.fg3a, fg3_pct = EXCLUDED.fg3_pct,
    fg2m = EXCLUDED.fg2m, fg2a = EXCLUDED.fg2a, fg2_pct = EXCLUDED.fg2_pct,
    ftm = EXCLUDED.ftm, fta = EXCLUDED.fta, ft_pct = EXCLUDED.ft_pct,
    orb = EXCLUDED.orb, drb = EXCLUDED.drb, trb = EXCLUDED.trb,
    ast = EXCLUDED.ast, stl = EXCLUDED.stl, blk = EXCLUDED.blk,
    tov = EXCLUDED.tov, pf = EXCLUDED.pf, pts = EXCLUDED.pts,
    gmsc = EXCLUDED.gmsc, conference = EXCLUDED.conference;

TRUNCATE TABLE matchups_w_conferences, matchups;

WITH player_totals AS (
    SELECT gameid, team,
           COALESCE(SUM(fgm), 0)::int AS fgm, COALESCE(SUM(fga), 0)::int AS fga,
           COALESCE(SUM(fg2m), 0)::int AS fg2m, COALESCE(SUM(fg2a), 0)::int AS fg2a,
           COALESCE(SUM(fg3m), 0)::int AS fg3m, COALESCE(SUM(fg3a), 0)::int AS fg3a,
           COALESCE(SUM(ftm), 0)::int AS ftm, COALESCE(SUM(fta), 0)::int AS fta,
           COALESCE(SUM(orb), 0)::int AS orb, COALESCE(SUM(drb), 0)::int AS drb,
           COALESCE(SUM(trb), 0)::int AS trb, COALESCE(SUM(ast), 0)::int AS ast,
           COALESCE(SUM(stl), 0)::int AS stl, COALESCE(SUM(blk), 0)::int AS blk,
           COALESCE(SUM(tov), 0)::int AS tov, COALESCE(SUM(pf), 0)::int AS pf
    FROM players_box WHERE player <> 'School Totals' GROUP BY gameid, team
),
sides AS (
    SELECT season, gameid, date, away_team AS team, home_team AS opponent,
           'away' AS location, 'home' AS opponent_location,
           away_rank AS team_rank, home_rank AS opponent_rank,
           away_points AS team_pts, home_points AS opponent_pts
    FROM games WHERE away_team IS NOT NULL AND home_team IS NOT NULL
    UNION ALL
    SELECT season, gameid, date, home_team, away_team,
           'home', 'away', home_rank, away_rank, home_points, away_points
    FROM games WHERE away_team IS NOT NULL AND home_team IS NOT NULL
),
base AS (
    SELECT s.*, t.fgm AS team_fgm, t.fga AS team_fga, t.fg2m AS team_fg2m,
           t.fg2a AS team_fg2a, t.fg3m AS team_fg3m, t.fg3a AS team_fg3a,
           t.ftm AS team_ftm, t.fta AS team_fta, t.orb AS team_orb,
           t.drb AS team_drb, t.trb AS team_trb, t.ast AS team_ast,
           t.stl AS team_stl, t.blk AS team_blk, t.tov AS team_tov, t.pf AS team_pf,
           o.fgm AS opponent_fgm, o.fga AS opponent_fga, o.fg2m AS opponent_fg2m,
           o.fg2a AS opponent_fg2a, o.fg3m AS opponent_fg3m, o.fg3a AS opponent_fg3a,
           o.ftm AS opponent_ftm, o.fta AS opponent_fta, o.orb AS opponent_orb,
           o.drb AS opponent_drb, o.trb AS opponent_trb, o.ast AS opponent_ast,
           o.stl AS opponent_stl, o.blk AS opponent_blk, o.tov AS opponent_tov,
           o.pf AS opponent_pf,
           (t.fga - t.orb + t.tov + 0.475 * t.fta) AS team_poss,
           (o.fga - o.orb + o.tov + 0.475 * o.fta) AS opponent_poss
    FROM sides s
    LEFT JOIN player_totals t ON t.gameid = s.gameid AND t.team = s.team
    LEFT JOIN player_totals o ON o.gameid = s.gameid AND o.team = s.opponent
)
INSERT INTO matchups (
    season, gameid, team, opponent, date, location, opponent_location,
    team_poss, opponent_poss, team_ortg, opponent_ortg,
    team_drtg, opponent_drtg, team_netrtg, opponent_netrtg,
    team_is_ranked, opponent_is_ranked, team_is_higher_ranked,
    team_rank, opponent_rank, team_win, team_loss, opponent_win, opponent_loss,
    team_pts, opponent_pts, team_ast, opponent_ast, team_trb, opponent_trb,
    team_orb, opponent_orb, team_drb, opponent_drb, team_stl, opponent_stl,
    team_blk, opponent_blk, team_tov, opponent_tov, team_pf, opponent_pf,
    team_fgm, opponent_fgm, team_fga, opponent_fga,
    team_fg3m, opponent_fg3m, team_fg3a, opponent_fg3a,
    team_ftm, opponent_ftm, team_fta, opponent_fta,
    team_fg2m, opponent_fg2m, team_fg2a, opponent_fg2a
)
SELECT season, gameid, team, opponent, date, location, opponent_location,
       team_poss, opponent_poss,
       100.0 * team_pts / NULLIF(team_poss, 0),
       100.0 * opponent_pts / NULLIF(opponent_poss, 0),
       100.0 * opponent_pts / NULLIF(opponent_poss, 0),
       100.0 * team_pts / NULLIF(team_poss, 0),
       100.0 * team_pts / NULLIF(team_poss, 0) - 100.0 * opponent_pts / NULLIF(opponent_poss, 0),
       100.0 * opponent_pts / NULLIF(opponent_poss, 0) - 100.0 * team_pts / NULLIF(team_poss, 0),
       team_rank IS NOT NULL, opponent_rank IS NOT NULL,
       team_rank IS NOT NULL AND (opponent_rank IS NULL OR team_rank < opponent_rank),
       team_rank, opponent_rank,
       (team_pts > opponent_pts)::int, (team_pts < opponent_pts)::int,
       (opponent_pts > team_pts)::int, (opponent_pts < team_pts)::int,
       team_pts, opponent_pts, team_ast, opponent_ast, team_trb, opponent_trb,
       team_orb, opponent_orb, team_drb, opponent_drb, team_stl, opponent_stl,
       team_blk, opponent_blk, team_tov, opponent_tov, team_pf, opponent_pf,
       team_fgm, opponent_fgm, team_fga, opponent_fga,
       team_fg3m, opponent_fg3m, team_fg3a, opponent_fg3a,
       team_ftm, opponent_ftm, team_fta, opponent_fta,
       team_fg2m, opponent_fg2m, team_fg2a, opponent_fg2a
FROM base;

-- Preserve explicitly imported neutral sites when rebuilding derived rows.
UPDATE matchups m SET location='neutral', opponent_location='neutral'
WHERE EXISTS (SELECT 1 FROM schedule s WHERE s.gameid=m.gameid AND s.location='neutral');

WITH conference_aliases AS (
    SELECT season, team, conference FROM conferences
    UNION
    SELECT c.season, nm.source_name, c.conference
    FROM conferences c
    JOIN name_mappings nm
      ON nm.mapping_type = 'team'
     AND (nm.canonical_name = c.team OR nm.source_name = c.team)
)
INSERT INTO matchups_w_conferences
SELECT m.*, c.conference, oc.conference
FROM matchups m
LEFT JOIN conference_aliases c
  ON c.season = m.season
 AND REPLACE(c.team, '–', '-') = REPLACE(m.team, '–', '-')
LEFT JOIN conference_aliases oc
  ON oc.season = m.season
 AND REPLACE(oc.team, '–', '-') = REPLACE(m.opponent, '–', '-');
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Run and verify in a transaction, then roll back")
    args = parser.parse_args()
    load_dotenv()
    connection = get_db_connection()
    try:
        from utility.schedule_guards import apply_schedule_corrections
        apply_schedule_corrections(connection)
        connection.commit()
        with connection.cursor() as cursor:
            cursor.execute(REFRESH_SQL.replace('FROM games', 'FROM display_games').replace('JOIN games', 'JOIN display_games'))
            cursor.execute("""
                SELECT (SELECT COUNT(*) FROM schedule),
                       (SELECT COUNT(*) FROM players_box_w_conferences),
                       (SELECT COUNT(*) FROM matchups),
                       (SELECT COUNT(*) FROM matchups_w_conferences),
                       (SELECT COUNT(*) FROM team_totals)
            """)
            counts = cursor.fetchone()
        if args.dry_run:
            connection.rollback()
        else:
            connection.commit()
        print(f"{'Dry run' if args.dry_run else 'Refreshed'}: schedule={counts[0]}, player_conferences={counts[1]}, matchups={counts[2]}, matchup_conferences={counts[3]}, team_totals={counts[4]}")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
