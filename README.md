# Courtside college basketball platform

## Local SQLite data and Git updates

The application and all data jobs now use SQLite. Browsing does not connect to
Neon. The verified migration contains 32 tables and 526,486 original rows.

- `data/sqlite/`: committed snapshot, manifest, and checksums. Each independently
  compressed page chunk is small enough for ordinary Git; unchanged chunks stay
  unchanged between updates.
- `.local/ncaa.sqlite`: ignored working database, restored automatically.
- `.local/personal.sqlite`: private watchlists, never included in published data.
- `.local/neon-full.sqlite` and `.local/neon-full-typed.sqlite`: private full
  migration backups. Browser March Lab notes stay in the browser.
- `models/`: trained model artifacts, available locally after a pull.

After the migration is published, updating the app's dataset is simply:

```sh
git pull --ff-only
```

The next API request imports the new checked snapshot and refreshes cached
frames/models. No database merge, Neon credentials, manual SQL import, or server
restart is needed. Your personal database is separate and is preserved. The last
five working-database versions before updates are backed up in `.local/backups/`.
A corrupt or incomplete snapshot is rejected before modifying the working copy.

When started with `python api.py`, the API checks its tracked Git branch every
five minutes. If the worktree is clean and the branch is strictly behind its
upstream, it runs `git pull --ff-only` and restarts itself so the new code is
loaded. Local edits, untracked files, detached branches, divergent history, and
Git failures are left untouched. Set `NCAA_REPO_SYNC_ENABLED=0` to disable it,
or adjust `NCAA_REPO_SYNC_INTERVAL` (seconds) and
`NCAA_REPO_SYNC_STARTUP_DELAY` (seconds).

For a fresh checkout:

```sh
python -m pip install -r requirements.txt
python -m utility.sqlite_sync restore
python api.py
```

`NCAA_SQLITE_PATH` optionally selects a working database explicitly (and disables
automatic snapshot replacement for that path). `NCAA_PERSONAL_SQLITE_PATH`
optionally selects the separate personal store. `DATABASE_URL` is never used at
runtime. Polling and automatic model downloads default to off; the scheduled
GitHub jobs own shared dataset updates.

Every scraper workflow restores the current snapshot, runs its existing scraper
against local SQLite, verifies it, and pushes a data commit. Jobs need Contents:
write permission. A publication race reloads the newer snapshot and reruns the
idempotent task; it never force-pushes or merges binary databases. A failed scrape
publishes nothing. Model training commits the resulting local artifacts instead
of uploading to R2. `DAY_SCORES_URL` remains necessary for the daily scraper;
Neon and R2 secrets are no longer needed for these workflows.

The one-time export command is `python -m utility.migrate_neon_to_sqlite` with
`NEON_DATABASE_URL` configured privately. It refuses to overwrite an existing
backup, uses a read-only repeatable-read transaction, verifies each table's row
count, and checks indexes, views, integrity, and foreign keys. Do not rerun it for
normal updates. Historical Neon references below describe the old deployment.


React, Tailwind, and Flask on top of the existing Postgres data model. The API reads a local SQLite database; the scraper workflows write canonical tables and rebuild derived tables.

### Pivot postgame assessments

The site-wide companion **Pivot** writes cited postgame assessments using a hosted
Hugging Face model. Jobs run in the API's background worker and are stored in
`.local/personal.sqlite`. Set `HF_TOKEN` in `.env`. See
[docs/game-assessments.md](docs/game-assessments.md) for setup, fine-tuning and
troubleshooting.

### Model evaluation and favorite-team themes

While the API is running, a low-priority pregame worker starts after 45 seconds
and checks the next two days plus today every five minutes. It archives up to
25 missing forecasts per batch, one at a time, in a separate process with one
numerical compute thread, a four-minute process limit, short database timeouts,
and a Postgres advisory lock shared across API instances. Existing archived
forecasts are immutable and skipped. No HTTP requests or open browser are needed.
Set `PREGAME_ARCHIVING_ENABLED=0` to disable it. For a manual batch, run
`venv/bin/python -u -m utility.pregame_worker`.

Known ESPN tipoff times are strict capture deadlines. Without a published time,
the worker uses midnight Arizona time at the beginning of game day, allowing
tomorrow's games to be archived conservatively. Already-started games cannot be
backfilled as verified pregame forecasts. The API worker must run before these
deadlines, or the independent daily GitHub Actions job below must capture the
forecasts. Games first
discovered after their deadline leave gaps.
Saved forecasts become part of evaluation once a final score is available.

The **Daily verified pregame distributions** workflow (`.github/workflows/pregame-archive.yml`)
runs at 3:17 AM Arizona time (10:17 UTC) without the API or a browser. It refreshes
the current Arizona day's schedule and ESPN tipoff times/venues, then archives
**all** games for that date, without the background worker's 25-game limit.
The command installs the archive table itself and never overwrites an existing
snapshot. It retries incomplete runs twice and fails visibly if a scheduled game
is still missing a verified forecast. Coverage counts appear in the Actions logs.
No-game days succeed with zero scheduled games. Missing tipoff times retain the
conservative midnight deadline, so a same-day morning run reports those games
as missed instead of labeling them verified. GitHub may delay scheduled jobs.

The workflow uses the committed SQLite snapshot. The existing
`R2_BUCKET`, `CLOUDFLARE_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, and `R2_SECRET_ACCESS_KEY`
secrets supply trained model artifacts when available; otherwise the prediction
code uses its existing adjusted/KenPom/form/default fallback distributions.
Commit the workflow to the default branch to enable its schedule. Use **Run
workflow** with an optional Arizona `game_date` for a manual retry; past deadlines
cannot be backfilled as verified. Locally, the equivalent command is
`venv/bin/python -u -m utility.pregame_worker --date YYYY-MM-DD --all-games --strict`.

Open **Model evaluation** in the navigation for season/date-lock-aware accuracy,
AP-upset precision/recall/F1, per-team MAE/RMSE/bias, seven-quantile pinball loss,
interval coverage and interval scores. The custom SVG chart switches between
cumulative and daily results. Only stored forecasts with final scores are scored;
coverage counts expose missing predictions. Sports Reference finals supersede ESPN.
Existing cache entries are explicitly retrospective, because their timestamps do
not prove when the current contents were computed. **Verified pregame** uses the
immutable `model_prediction_archive` installed by the API on startup. Opening a
prediction before its known ESPN tipoff captures the first forecast for that
date/matchup. Live forecasts never replace it. No fitting occurs on the evaluation
endpoint. Quantile/interval losses and error metrics are lower-is-better; coverage
should approach its stated nominal percentage. Undefined rates display as dashes.

The Settings gear and navigation entry open `/settings`. Choosing a favorite team
immediately updates the entire semantic palette, including surfaces, accents,
controls and charts. The preference is local to the browser and survives reloads;
Restore Courtside colors resets it. Brand colors are bundled from the
[ESPN team directory](https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams?limit=500&groups=50)
in `frontend/src/data/teamThemes.json`. Accents are adjusted for at least 4.5:1
contrast on card surfaces; semantic outcome/warning colors retain their meaning.
Classification definitions follow [standard precision and recall](https://developers.google.com/machine-learning/crash-course/classification/accuracy-precision-recall).

## March Lab

`/march-lab` replaces the separate Schedule page. Games (`/today`) is the single
calendar/results view. March Lab combines an overlooked-team radar, a film room,
and a personal season notebook for tournament preparation.

`/api/march-lab` uses the selected season/date lock, canonical finals plus
confirmed ESPN finals, current same-season KenPom/AP snapshots, and stored box
scores. Radar candidates are KenPom 16–100 outside the AP Top 25; when no poll
exists, poll visibility stays unknown. Up to 18 leads include nine reserved
places outside the five major conferences, when available, and at most three
per league. Box-score traits need three games before percentile comparisons.
Every card explains its evidence, sample limits, a film question, and a next test.

The film room prioritizes up to 36 completed matchups using radar relevance,
opposition strength, ranking-gap wins, close finishes, contrasting tempos, and
known neutral venues. Each team appears at most four times. Current-at-cutoff
rankings are explicitly retrospective for earlier games. Scores are hidden by
default. Replay buttons search YouTube for the exact matchup/date; they are not
verified replay links. ESPN-only finals have no premature box-score link.

Evidence briefs use the free deterministic engine in `utility/scouting.py`.
Team cards show plain observations drawn from 19 box-score rates, ratings, and
results. Both high and low extremes can stand out; sample size reduces their
priority, and published percentiles require three team games and eight peers.
Film cards show each team's playing style and KenPom profile alongside matchup
numbers. Final scores and game-specific rates stay hidden until revealed.
Extra numbers, sources, and strictly earlier game baselines expand in place.
There are no LLM calls or inference costs. Selection scoring, stat discovery,
source boundaries, and limitations are in `docs/scouting-explanations.md`.

The **Trapezoid** tab plots all same-season KenPom teams by adjusted tempo and
AdjO minus AdjD. It credits Ryan Hammer and links the published 2025 reference
chart and creator interview. Default coordinates are an explicitly approximate
Courtside reconstruction: floor +25, bottom tempo 62–70, widening 2.5 possessions
per 16 extra margin points. The sides extend upward; “near” is within two margin
points below the boundary at the same pace. Filters leave the reference fixed.
An adjustable floor and tempo corners update chart classifications, radar
badges, and the Film room's **Trapezoid test** filter together. This study lens
never changes forecast odds, radar eligibility, or film ordering. Research and
boundary derivation are in `docs/trapezoid-research.md`.

Tracking teams or saving games creates notebook entries, with observations,
scouting reads, and watched status stored locally by season. Existing game
watchlists remain available in the film room. No new database tables are needed.
Shared logo lookup now handles punctuation-equivalent school names, including
`SIU Edwardsville` / `SIU-Edwardsville`, without confusing Southern Illinois.

## Run locally

1. Restore the SQLite snapshot with `python -m utility.sqlite_sync restore`. The daily scraper also needs `DAY_SCORES_URL` in its GitHub Actions secret; it is not needed to browse existing data.
2. Install Python dependencies from `requirements.txt` and run `python api.py` from the repository root. Flask listens on port 4000 by default.
3. In `frontend`, run `npm ci` and `npm run dev`. Open `http://localhost:5173`. Vite proxies `/api` to Flask; set `VITE_API_PROXY_TARGET` before starting Vite if Flask runs on a different local port.
4. For a separate frontend host, set `VITE_API_BASE_URL` to the public API URL ending in `/api` before `npm run build`. The static build is in `frontend/dist`. Serve Flask as the `api:app` WSGI application with a writable `.local/` directory on the API host.

The frontend design pass follows [Unslop by Damir Sokolovsky](https://github.com/heydamir/unslop) (CC BY 4.0): restrained chrome, consistent spacing, and game data as the visual focus.

Do not run `db_init.sql` against an existing Neon database: it drops tables and their contents.

## Product routes

The React app includes the home overview, day game carousel and standouts, Games calendar, game box scores with pregame records, team and player directories and detail pages with statistic ranks, leaderboards, NET/KenPom/AP rankings, conference standings, searchable matchup comparison, March Lab, and a projected tournament bracket. The bracket follows the NCAA's select, seed, and place process: KenPom and the AP poll order the teams (the NET and Quadrant results join once published), seasons from 2026-27 use the 76-team format (32 automatic bids, 44 at-large, a 24-team Opening Round paired by neighbors on the seed list), and placement applies conference separation, regional balance, and rematch avoidance (`utility/bracket_projection.py`). Recorded conference tournament winners claim automatic places when available; otherwise the best-ranked team in each conference is a placeholder.

Game outcomes use a win probability from a blend of the site's opponent-adjusted model and KenPom, calibrated to every NCAA tournament game since 2008. Which upsets appear is decided per seed pairing: the underdog is picked when its win probability reaches that pairing's threshold, tuned so replayed historical tournaments show the same upsets per round, and a round never has fewer or more upsets than real tournaments have had. The thresholds live in `modeling/tournament_calibration.json`. To regenerate them (and see the history, model comparison, and backtest):

```bash
pip install kagglehub
python -m modeling.tournament_history --write
```

The projected bracket is a realistic one, not the most accurate one: backtested picks get about 35 of 63 games right against about 40 for always picking the favorite. It is an estimate, and the page identifies the source date and placeholder count.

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

GitHub Actions uses the committed SQLite snapshot and needs `DAY_SCORES_URL` for the daily scraper. The AP workflow scrapes the latest poll on its weekly schedule. Run it manually with `historical_backfill=true` once to populate every available men's AP poll since 1949; it is safe to rerun because archive poll IDs are stable. The committed `.env` examples contain no secrets. The frontend code never receives the Neon connection string.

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
For current-season dates without NET, the same projection path uses a composite
of available KenPom, schedule strength, standings record, and AP rank instead.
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
eight out, and additional KenPom Top 100 candidates. Before NET is published,
the watchlist uses the same
composite of KenPom, schedule strength, standings record, and AP rank. Incomplete conference data does not create extra at-large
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
backfill. It uses the committed SQLite snapshot; no ESPN API key is needed.
Games must already exist in `games` or `schedule`. Matching requires both teams
on the same scoreboard day and uses recorded plus explicit ESPN school aliases;
neutral-site orientation may be reversed. There is no fuzzy-name matching.
Unmatched source events are reported. Each successful date commits independently,
so a failed remote request can be safely retried. Repeated runs upsert existing
ESPN events instead of duplicating listings. API enrichment batches dates and
stays compatible when the additive table has not yet been installed.

Validate with `venv/bin/python -m unittest discover -s tests -p 'test_game_broadcasts.py'`.

### Same-day ESPN final scores

Schedule integrity uses a persistent `schedule_exclusions` ledger with reasons,
source URLs and timestamps. Games/Schedule, overview panels, watchlists,
prediction routes and evaluation read the `display_games`, `display_schedule`
and `display_broadcasts` views; raw source rows and archived forecasts remain.
The API and importers install the additive guard schema automatically. Confirmed
one-off source corrections live in `scraper/data/schedule_corrections.json`.
Both November 2 fixtures Wayne State (MI)–Detroit Mercy (exhibition) and
Paine–Jacksonville (superseded) are excluded; the independently identified
Trinity College of Jacksonville replacement is a separate fixture.

The ESPN importer respects explicit exhibition/cancellation/postponement flags.
For an opponent change, it requires a unique slot, agreement between a freshly
fetched Sports Reference daily schedule and ESPN, no existing canonical final,
and no ambiguous doubleheader. Empty/clearly truncated pages and fetch failures
cannot retire a stored slot. Absence from ESPN or a non-D-I opponent alone never
removes a game. Re-importing stale rows cannot bypass the display-view guards.
The recent-score poll also discovers unresolved fixtures with no ESPN row yet.
Derived-data refresh and model-history loading exclude suppressed canonical games.

Pregame early-season behavior: when either team has fewer than three stored D-I
games in the requested season, use both teams' adjusted KenPom offense, defense,
and tempo from the latest **earlier-date, same-season** snapshot. Expected
efficiency is offense + opposing defense − the snapshot's national efficiency;
tempo combines the teams' deviations from national tempo. Neutral games have
zero home-court adjustment. This is our KenPom-based approximation, not official
FanMatch, and its broad intervals use available historical scoring variation.
If a valid pair is unavailable, an explicitly labeled prior-season estimate is
tried before the division default. With sufficient current-season history, the
usual trained/opponent-adjusted path applies. Prediction-cache versioning tracks
this policy independently of trained feature versions; published pregame archive
entries are never rewritten. Methods and snapshot dates remain in the payload.

ESPN `state=pre` games may have 0–0 scores; only `state=in` with an active
game status is live. Canceled/postponed games never become score fallbacks.
ESPN's explicit `neutralSite` and venue are stored separately from home/away
designation. The Sports Reference daily summary lists first/second teams without
the `N` marker found on school schedule pages; designation is not venue evidence.
Neutral venues remove home advantage in predictions and imported modeling history.

Live forecasts use a Gamma–Poisson Bayesian scoring model, initialized from the
pregame median and 10–90% spread. Observed points and elapsed minutes update the
rate; the remaining-score negative-binomial distribution supplies final score
ranges and deterministic win/upset/blowout probabilities. Ranges narrow toward
the recorded score as time expires, and active overtime uses five-minute periods.
This is an approximate count model, not a calibrated possession model: it does
not yet capture shared pace, late fouling, or overtime before it begins. Invalid
clocks leave the pregame forecast in place rather than treating live scores as
finals. Live forecasts are never written into the pregame prediction cache.

Distribution display convention: before tipoff, show the pregame distribution.
During play, bands/odds update with the live forecast; the signed badge beside
the live score is the current forecast **median minus the pregame median**, not
points scored since the previous update. A dashed tick marks the original median.
At final, show the original pregame bands with the actual final-score needle and
a persistent **final score minus pregame median** badge. Final-game odds are
labeled pregame odds. Score/status revisions bypass the previous forecast's
browser cache so the transition to final does not retain a stale live projection.

The ESPN importer stores confirmed final scores in `game_broadcasts`, using the
additive `migrations/20261101_espn_final_scores.sql` migration. `--recent-scores`
refreshes only yesterday and today in Arizona time, without scanning future dates.
The API starts a background ESPN refresh on initialization and checks every two
minutes while running. A Postgres transaction advisory lock prevents overlapping
refreshes across workers, and `espn_poll_state` shares the two-minute cooldown
across restarts and instances. A restart checks immediately but skips a refresh
if another process attempted one within two minutes. Runs have a 105-second
timeout and log to the API console. ESPN polling is always enabled while the API
host is running.
The API host must stay running for polling to continue. The separate ESPN score
GitHub workflow has been removed; the TV/streaming listings workflow remains.

The global ESPN countdown in the header reads `/api/espn/status`. It uses the
shared last-attempt time plus 120 seconds, accounts for server clock skew, and
shows active, unavailable and retry states. The API timer targets start-
to-start cadence rather than adding another two minutes after each import.
On successful completion, open panels invalidate their live-data caches and
refresh in place. The status endpoint and browser never trigger a scrape.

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
