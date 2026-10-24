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

Matchup predictions use trained quantile models when artifacts are present in `models/` or Cloudflare R2. When those artifacts are unavailable, the endpoint returns a clearly labeled form estimate from historical efficiency and pace. It needs at least three stored games for each team, and the page shows the data-through date. The R2 `models/latest/` path currently lacks the required model files; run the model development workflow to restore trained predictions.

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

## Current coverage and launch gaps

The connected database currently contains completed game and player data through **December 21, 2025**, while NET rankings run through **April 6, 2026**. The AP current-poll table is empty. Rankings pages show their source date, and the home page shows the latest result date. The remaining 2025–26 games and 2026–27 ingestion are required before calling the platform current.

The `schedule` table has archive and completed-game rows, but there is no reliable future-game import yet. A source and scraper for future schedules, including time zone and postponement updates, remain to be implemented. No conference tournament winners are recorded, so every automatic bracket place currently uses a NET leader proxy. Hosting targets for the static frontend and Flask API have not been selected, so this repository does not deploy them automatically.
