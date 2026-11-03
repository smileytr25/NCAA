# Courtside college basketball platform

React, Tailwind, and Flask on top of the existing Postgres data model. The API reads Neon on each request; the scraper workflows write canonical tables and rebuild derived tables.

## Run locally

1. Put `DATABASE_URL` in a local `.env` file. The daily scraper also needs `DAY_SCORES_URL` in its GitHub Actions secret; it is not needed to browse existing data.
2. Install Python dependencies from `requirements.txt` and run `python api.py` from the repository root. Flask listens on port 4000 by default.
3. In `frontend`, run `npm ci` and `npm run dev`. Open `http://localhost:5173`. Vite proxies `/api` to Flask; set `VITE_API_PROXY_TARGET` before starting Vite if Flask runs on a different local port.
4. For a separate frontend host, set `VITE_API_BASE_URL` to the public API URL ending in `/api` before `npm run build`. The static build is in `frontend/dist`. Serve Flask as the `api:app` WSGI application with `DATABASE_URL` configured on the API host.

Do not run `db_init.sql` against an existing Neon database: it drops tables and their contents.

## Product routes

The React app includes the home overview, day game carousel and standouts, schedule, game box scores with pregame records, team and player directories and detail pages with statistic ranks, leaderboards, NET/KenPom/AP rankings, conference standings, searchable matchup comparison, and a projected 68-team bracket. The bracket uses the latest NET snapshot: recorded conference tournament winners claim automatic places when available; otherwise the highest NET team in each conference is a placeholder. The remaining places and seeds follow NET order. It is an estimate, and the page identifies the source date and placeholder count.

Matchup predictions use versioned quantile models when compatible artifacts are
available. Otherwise they use the opponent-adjusted scoring model. Both require
at least three stored D-I games per team and use only results preceding the
prediction date. Quantile artifacts also need a training date earlier than the
prediction date; historical games never use models trained on their outcomes.

The adjusted model fits offensive strength, opposing defensive strength, and
home-court effects jointly across the season's D-I schedule. Eight-game ridge
shrinkage limits unstable small samples. Possessions are checked against the
opposing side and implausible derived efficiencies are recomputed from final
scores. This adjusts for opponent quality without a school-size penalty. Known
NCAA tournament games are neutral; hypothetical games respect Home/Away/Neutral.
Other venue corrections depend on the available schedule metadata.

The quantile training workflow now builds the same opponent-adjusted features
for each game using earlier dates only, excludes future NET snapshots, and uses
a chronological holdout instead of shuffled cross-validation. Artifacts and their
training manifest live in `models/opponent-adjusted-v2/`, mirrored under
`models/latest/opponent-adjusted-v2/` in R2. Run **Train NCAA models** to publish
new compatible quantile artifacts; the adjusted model is available immediately.

To reproduce a frozen-history evaluation against raw averages:

```bash
venv/bin/python -m modeling.evaluate_opponent_adjustment --season 2025-26 --start 2026-02-01 --end 2026-03-15
```

On 1,890 held-out games in that period, score MAE changed from 10.320 to 8.364,
margin MAE from 13.380 to 9.018, and winner accuracy from 61.48% to 67.14%.
These are one season's validation results, not an estimate of future accuracy.

## Data flow

| Job | Canonical or derived data |
| --- | --- |
| Daily scraper | `games`, `teams`, `players_box`, `players_box_advanced` |
| Derived refresh, after daily scraper | `schedule` entries for completed games, `players_box_w_conferences`, `team_totals`, `matchups`, `matchups_w_conferences` |
| Adjusted team ratings, after refresh | `team_ratings` for the latest available game season |
| NET, KenPom, AP, logos, photos | Independent workflows with their own source and cadence |

`python -m scraper.refresh_derived --dry-run` runs all refresh SQL in a transaction and rolls it back. `python -m scraper.refresh_derived` commits it. Repeating the refresh yields the same counts and team totals. The AP job checks that its poll belongs to the current basketball season and reuses the same poll ID on repeat runs.

The original `NCAAPlatform.zip` also contains 2,469 completed games through December 21, 2025, player boxes, and 5,832 scheduled games through March 8, 2026. Run `python -m scraper.import_legacy_archive --check` to validate and count its rows offline, or `--dry-run` to test inserts in a rolled-back Neon transaction. `--apply` inserts missing canonical rows without replacing existing scraper or manual data, then `python -m scraper.refresh_derived` rebuilds the dependent tables. The ZIP is currently local and untracked; archive import is a one-time operation, not a scheduled workflow. It was applied on October 23, 2026, and repeated runs are safe.

GitHub Actions needs `DATABASE_URL` for all database jobs and `DAY_SCORES_URL` for the daily scraper. The AP workflow scrapes the latest poll on its weekly schedule. Run it manually with `historical_backfill=true` once to populate every available men's AP poll since 1949; it is safe to rerun because archive poll IDs are stable. The committed `.env` examples contain no secrets. The frontend code never receives the Neon connection string.

### Season rosters and player photos

Scrape a season with `venv/bin/python -u -m scraper.roster_scraper --season 2026-27`.
Use `--team Florida` to scrape just one team, or `--dry-run` to validate without
writing. The **Team roster scraper** GitHub Action accepts the same season and
optional team. The scraper discovers school URLs from the season school directory,
uses the shared 15-request/minute rate limiter, and prints progress per team.

`team_season_roster` stores only player name, jersey number (text, preserving 00),
class, height, and weight, plus season, team and the exact Sports Reference player
ID. Photos use that ID directly rather than guessing a slug from a name. All API
photo lookups include team and season context; existing `player_photos` corrections
remain a fallback for players whose roster has not been scraped. The legacy
`/players/player_photos?player=...&team=...&season=2026-27` endpoint requires a team
for individual lookups. Scrape 2025-26 too to backfill last season's identifiers.

The player photos job now reads roster IDs for its selected season and only adds
missing legacy photo entries. It preserves existing URLs. A roster scrape makes
photos available through the API immediately, without running that extra job.

Every team has a `/teams/<team>/transition` page for the selected season, backed
by `/api/teams/<team>/transition`. It compares the previous and current roster,
shows incoming transfers with prior-team per-game statistics, and calculates
returning shares from box-score totals. Preseason team overviews show a condensed
transition summary instead of empty current-season stat cards. Import both seasons
for complete roster comparisons; earlier box-score appearances supplement missing
prior roster rows. Player IDs take precedence over name matches, and ambiguous
names remain unclassified. Class experience uses FR=0 through graduate=4 and
excludes unknown classes. Missing datasets display as unavailable, not zero retention.

### Conference imports

Conference membership is keyed by `(season, team)`. The existing rows have been migrated to `2025-26`. To import the next season, create a CSV with at least:

```csv
team,conference
Duke,ACC
Arizona,Big 12
```

Then run from the repository root:

```bash
venv/bin/python -m scraper.import_conferences path/to/conferences-2026-27.csv --season 2026-27
venv/bin/python -m scraper.refresh_derived
```

An optional `season` column is also accepted. The importer upserts rows, so it can be rerun after correcting a team or conference. API queries and derived player/matchup tables match memberships to the selected point-in-time season.

## Team advanced analytics

Every team has an **Advanced analytics** tab at `/teams/:team/analytics`.
`GET /api/teams/<team>/analytics?as_of=YYYY-MM-DD` returns season-to-date Four Factors,
national offense/defense percentiles (D-I teams with 3+ games), player production
shares and effective contributor counts, and descriptive resilience metrics.
The free-throw factor uses **FTM/FGA**; turnover percentage uses the college
coefficient **0.475**. Percentiles invert lower-is-better factors. All samples
respect the global date and season. Close games mean a final margin of five
points or fewer, bounce-back results use the next completed game after a loss,
and AP underdog records use ranks available on each game's date. Venue splits
use stored matchup locations. These metrics are not opponent-adjusted.

Season transition pages also identify departing top-three contributors in points,
assists and minutes, and incoming transfers' shares and ranks within their previous
teams. Incoming shares from different source teams are never summed. Production
shares use player totals, so incomplete box-score coverage can affect them.

## NCAA tournament archive

Bracketology provides separate **Projected bracket** and **Actual tournament** tabs.
Tournament imports use explicit Sports Reference postseason brackets to record
rounds, regions, seeds and source games. Each source matchup is linked to the
existing game by date and both mapped team names. Completed actual games open
their stored box scores. Future results and advancing teams are hidden at earlier
global dates.

```bash
venv/bin/python -m scraper.tournament_scraper --season 2025-26
```

Use `--dry-run` to validate without writes. The **NCAA tournament brackets** Actions
workflow runs this importer manually; the daily scraper runs `--auto` to refresh
incomplete tournaments after game ingestion. The importer creates three additive
tables: `tournament_brackets`, `bracket_net_snapshots`, and `bracket_simulations`.

The historical projection is a reconstruction from the latest available NET
archive before the tournament, with game history frozen before the First Four.
The dated NET archive comes from Bracketologists; fetch dates are not treated as
ranking effective dates. All 67 games are simulated with the existing neutral-site
opponent-adjusted model and cached by season, cutoff date and model version. Latest trained
artifacts lack a verified historical training cutoff, so they are not used for
this retrospective prediction. The projected field and regions remain estimates,
including conference-leader automatic-bid placeholders when winners are absent.

## Current coverage and launch gaps

The connected database currently contains completed game and player data through **December 21, 2025**, while NET rankings run through **April 6, 2026**. The AP current-poll table is empty. Rankings pages show their source date, and the home page shows the latest result date. The remaining 2025–26 games and 2026–27 ingestion are required before calling the platform current.

The `schedule` table has archive and completed-game rows, but there is no reliable future-game import yet. A source and scraper for future schedules, including time zone and postponement updates, remain to be implemented. No conference tournament winners are recorded, so every automatic bracket place currently uses a NET leader proxy. Hosting targets for the static frontend and Flask API have not been selected, so this repository does not deploy them automatically.

### Games of interest and teams to watch

Games & results and Schedule show a gold **KenPom Top 100** badge when either
team ranks 1–100 in the latest same-season snapshot at or before both the game
date and global date lock. The badge identifies the team and rank; its tooltip
shows the snapshot date. Missing rankings never imply a Top 100 designation.

Bracketology’s **Teams to watch** tab uses `/api/bracket/watchlist` and follows
the global lock independently of the frozen historical tournament simulation.
The watchlist uses 76 places (32 automatic, 44 at-large) from 2026–27 and the
68-place, 31-conference format for the recent historical seasons. It includes
conference-bid contenders, projected at-large teams, the last four in, first
eight out, and additional KenPom Top 100 candidates. Without NET, KenPom supplies
watch candidates only. Incomplete conference data does not create extra at-large
places. The existing historical bracket simulation remains a 68-team reconstruction.

This is an editorial estimate informed by the NCAA's selection criteria, not an
official committee formula. Its ordering and missing committee inputs are detailed
in the tab, alongside links to NCAA selection and expansion rules. Ranking source
dates and incomplete coverage are visible. Tournament eligibility is not certified.

Validate with `venv/bin/python -m unittest discover -s tests -p 'test_field_watchlist.py'`
and `npm --prefix frontend run build` / `npm --prefix frontend run lint`.

Preseason season defaults now use the latest observed ranking/poll date through
Arizona today, so an early AP poll does not hide a later stored KenPom snapshot.
An explicit earlier lock is preserved; Teams to watch offers a button to move to
the latest available KenPom season/date. Fresh sessions open the newest available
season, and existing explicit season/date selections remain in effect.

The schedule importer reads the whole school-name cell (including unlinked
opponents), ignores poll ranks, and skips incomplete names with a warning. The
four malformed November 2, 2026 schedule rows were corrected from the daily
source: Indiana University Kokomo at Evansville and Southeastern Baptist at West
Florida. Game cards wrap long school names and show a placeholder if a future
source record lacks a name.

### TV and streaming listings

Game panels on Home, Games & results, Schedule, team pages, and completed game
pages show US broadcast networks/streaming services from ESPN's public men's
college basketball scoreboard feed:
`https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard`.
This is an undocumented feed, with no availability guarantee. Listings include
source links and fetch timestamps; they are refreshed metadata, not a historical
record of what was announced at a past global date lock. A completed game's
listing does not establish replay availability. Subscription and regional access
requirements depend on the broadcaster. Missing/ambiguous listings say
**TV / stream not listed**, rather than implying that a game is untelevised.

`game_broadcasts` stores one current record per ESPN event, with the schedule
date, both matched school names, scheduled UTC timestamp, JSON TV/stream options,
source URL, and fetch timestamp. The standalone additive migration is
`migrations/20261101_game_broadcasts.sql`; it never drops an existing table. The
importer applies it automatically, except in dry-run mode. Do not run the full
`db_init.sql` against an existing database.

```bash
# Read-only matching check, including remote source requests:
venv/bin/python -m scraper.game_broadcasts_scraper --start-date 2026-11-02 --end-date 2026-11-02 --dry-run
# Default: yesterday through the next 14 days, for dates with stored games:
venv/bin/python -m scraper.game_broadcasts_scraper
# Historical and season-long future backfill:
venv/bin/python -m scraper.game_broadcasts_scraper --all-stored --season 2026-27
```

The **Game TV and streaming listings** Actions workflow refreshes twice daily at
6 AM and 4 PM Arizona time. Manual runs accept dates, season, or an all-stored
backfill. It uses the existing `DATABASE_URL` secret; no ESPN API key is needed.
Games must already exist in `games` or `schedule`. Matching requires both teams
on the same scoreboard day and uses recorded plus explicit ESPN school aliases;
neutral-site orientation may be reversed. There is no fuzzy-name matching.
Unmatched source events are reported. Each successful date commits independently,
so a failed remote request can be safely retried. Repeated runs upsert existing
ESPN events instead of duplicating listings. API enrichment batches dates and
stays compatible when the additive table has not yet been installed.

Validate with `venv/bin/python -m unittest discover -s tests -p 'test_game_broadcasts.py'`.

### Same-day ESPN final scores

The ESPN importer stores confirmed final scores in `game_broadcasts`, using the
additive `migrations/20261101_espn_final_scores.sql` migration. `--recent-scores`
refreshes only yesterday and today in Arizona time, without scanning future dates.
The API starts a background ESPN refresh on initialization and checks every five
minutes while running. A Postgres transaction advisory lock prevents overlapping
refreshes across workers, and `espn_poll_state` shares the five-minute cooldown
across restarts and instances. A restart checks immediately but skips a refresh
if another process attempted one within five minutes. Runs have a four-minute
timeout and log to the API console. Set `ESPN_POLLING_ENABLED=0` to disable it.
The API host must stay running for polling to continue. The separate ESPN score
GitHub workflow has been removed; the TV/streaming listings workflow remains.

Home, Games & results, and Schedule use ESPN scores for matched scheduled games
until the Sports Reference result arrives. Cards say **Final · ESPN** and **Box
score pending**. They do not link to missing local box scores or request completed
game predictions. Sports Reference automatically takes precedence, including score
corrections. ESPN scores never enter canonical `games`, player boxes, team stats,
or model training data. In-progress, postponed, canceled, incomplete-score, and
tied-score responses cannot become final fallbacks. Reversed home/away scores are
mapped to the stored teams, and results respect the global date lock. Home and
day panels recheck the API every two minutes; page loads read the database rather
than scraping ESPN.

```bash
venv/bin/python -m scraper.game_broadcasts_scraper --recent-scores
cd frontend && node --test tests/gameCards.test.mjs
```
