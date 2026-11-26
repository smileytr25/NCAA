# Courtside

Courtside is a men's college basketball analytics site: scores and box scores,
team and player stats, rankings, pregame and live score forecasts, a projected
NCAA tournament bracket, and March Lab, a workspace for scouting teams ahead of
the tournament. A Flask API serves a local SQLite database to a React frontend.

Every page follows a global **season and date lock** in the header, so you can
view the site as it looked on any past date. Rankings, records, forecasts and
brackets only use data available at that date.

## Features

### Games and scores
- **Home** gives an overview of the day: a carousel of games, standout
  performances and the latest results.
- **Games** (`/today`) shows the calendar and results for any day. Cards show
  scores, KenPom Top 100 badges, and TV and streaming listings from ESPN.
- **Live scores**: ESPN finals appear within minutes (marked *Final · ESPN*)
  until the official Sports Reference box score arrives and takes over.
- **Game pages** (`/games/:id`) show the full box score, each team's record
  coming in, the pregame forecast and how the result compared with it.
- **Watchlists** let you save games into named lists from any game card.

### Forecasts
- **Pregame forecasts**: each matchup gets a score distribution for both teams
  (median plus 50/80/90% ranges) and a win probability. The forecasts come from
  an opponent-adjusted model or trained quantile models. Early-season games
  without enough history fall back to KenPom ratings.
- **Live forecasts**: during a game, the distribution updates with the score
  and clock. The badge next to the live score shows how far the projection has
  moved from the pregame median.
- **Verified archive**: a forecast is saved before tipoff and never changed
  afterward. That makes it possible to grade the model honestly.
- **Model evaluation** (`/model-evaluation`) grades those archived forecasts.
  It reports accuracy, AP-upset precision and recall, per-team error, quantile
  loss and interval coverage, by day or cumulatively.

### Teams and players
- **Team pages** cover the schedule, results, roster, stats and national ranks.
- **Advanced analytics** (`/teams/:team/analytics`):
  - The Four Factors with national percentiles.
  - Player production shares and effective contributors.
  - Close-game, bounce-back, venue and AP-underdog splits.
- **Season transition** (`/teams/:team/transition`):
  - Returning production and departing top contributors.
  - Incoming transfers, with their stats from their previous teams.
- **Players** has a directory and player pages with game logs and stat ranks.
  Player photos come from season rosters.
- **Leaders** (`/stats`) ranks per-game production for players and teams.
- **Matchup** (`/matchup`) compares any two teams side by side and forecasts a
  hypothetical game at home, away or a neutral site.

### Rankings and conferences
- **Rankings** shows the NET, KenPom and AP poll. The AP archive goes back to
  1948-49. Every ranking shows its source date.
- **Conferences** shows standings by season. Conference membership is tracked
  per season, so realignment is handled correctly.

Each season's membership lives in `static/conferences-<season>.csv`. To change
it, edit the CSV, push it, then run **Actions → Conference membership import**
with the season. The import makes the season match the CSV exactly and
rebuilds the tables that carry each team's conference. A local import is
overwritten by the next data snapshot.

### Bracketology
- **Projected bracket** follows the NCAA's select, seed and place process:
  - Teams are ordered by KenPom and the AP poll, joined by the NET and
    Quadrant results once they're published.
  - From 2026-27 the bracket uses the 76-team format.
  - Placement applies conference separation, regional balance and rematch
    avoidance.
  - Upsets are picked per seed pairing, using thresholds calibrated to every
    NCAA tournament since 2008.
- **Actual tournament** shows real brackets, with links to each game's box score.
- **Teams to watch** lists conference-bid contenders, projected at-large teams,
  the last four in, the first eight out, and other KenPom Top 100 candidates.

### March Lab
`/march-lab` is a workspace for studying teams before the tournament.
- **Under the radar**: up to 18 teams ranked KenPom 16–100 that are outside the
  AP Top 25. Each card explains its evidence, the sample-size limits, a question
  to answer on film, and a next test. Search finds any team.
- **Film room**: up to 36 completed games worth watching, where both teams are
  in the KenPom top 150. Games are ranked by radar relevance, opponent strength,
  upsets, close finishes, tempo contrasts and neutral sites. Scores stay hidden
  until you reveal them, and each game has a YouTube replay search.
- **Trapezoid**: every team plotted by adjusted tempo against adjusted margin,
  with an adjustable version of Ryan Hammer's "trapezoid of excellence".
- **Notebook**: teams you track and games you save, with notes per team, a
  scouting read, and saved study questions. Search filters by team or
  conference.
- **Team notes**: once you mark a game studied, its notes are grouped under
  each team. Search filters by team or opponent.

The notebook is saved in your browser, separately for each season.

### Pivot: AI game assessments
Pivot is the assistant behind the **Ask Pivot** button in the corner of every
page. Choose **Assess with Pivot** on a finished game, and it writes a report in
the background while you keep browsing. The report is a set of scout notes,
with an **Analytics** tab holding every computed metric:
- A short summary and the pregame forecast against the result.
- **Where it was decided**: the four factors, shooting, pace and the stretches
  that swung the game.
- **Half by half**, including down the stretch when the game was close.
- For each team:
  - **Keep in mind for March**: résumé value, how each end did against the
    opponent's KenPom ratings, and close-game experience.
  - **Player by player**: who shined and who underperformed against their
    season.
  - **Lineups and impact**: units, pairs and on/off plus-minus.
  - **Strengths and weaknesses** this game showed.
- Questions to check on film, and the data limitations.

Every statement cites the evidence it comes from, and the validator rejects
any number that isn't in that evidence. You can ask follow-up questions, edit
the report, and save it to the March Lab notebook.

Reports are written by Claude Haiku 5.5, with an on-demand **Deep dive** on
Claude Sonnet 5.5. Settings shows this month's spend against a monthly budget.
Setup is described in [docs/game-assessments.md](docs/game-assessments.md).

### Analytics booklet
**More → Analytics booklet** (`/booklet`) collects every saved game Analytics
page for the season into one booklet:
- **One chapter per team**, with games in date order. Each game lives in its
  home team's chapter; the other team's chapter links to it instead of
  repeating it.
- **A season summary** opens each chapter: average four factors, leaders by
  Game Score, and on-court impact.
- **Print chapter / Save PDF** prints a chapter as dark text on white, one game
  per page.

Every Pivot report saves its page automatically. To fill in every game:

```sh
python -m utility.analytics.archive build --season 2026-27     # Analytics pages, free
python -m utility.assessment_jobs season --season 2026-27      # Claude reports for games without one
```

Both commands resume where they stopped, and the report run stops at the
monthly budget. Set `PIVOT_AUTO_ASSESS=1` in `.env` to have the API queue
reports for new finals every hour. Pages are saved in `.local/analytics.sqlite`.

### Settings
Choose a favorite team in **Settings** to re-theme the whole site in its
colors: surfaces, accents, controls and charts. Accents are adjusted for
readable contrast. The choice is saved in your browser.

## Running locally

```sh
python -m pip install -r requirements.txt
python -m utility.sqlite_sync restore     # unpack the committed database snapshot
python api.py                             # API on http://localhost:4000

cd frontend
npm ci
npm run dev                               # site on http://localhost:5173
```

Vite forwards `/api` to Flask. If Flask runs on a different port, set
`VITE_API_PROXY_TARGET`. For Pivot's reports, add `ANTHROPIC_API_KEY` to
`.env`.

### Desktop app (macOS)

`Courtside.app` runs the API and shows the site in its own window, with no
browser or Vite dev server needed:

```sh
desktop/build.sh --install    # builds the app and copies it to /Applications
```

On launch the app runs `python -m utility.desktop serve`. That command
installs `requirements.txt` if it changed, rebuilds `frontend/dist` if the
frontend changed, then starts the API on http://127.0.0.1:4310. The API serves
the built site as well. Quitting the app stops the API. The log is in
`~/Library/Logs/Courtside/api.log`, and **Courtside → Show API Log** opens it.

**Settings → Updates** shows commits waiting on GitHub. It has **Check now**,
**Update now**, and a switch for installing updates automatically. Data-only
updates apply without a restart. A code update rebuilds the site, restarts
the API and reloads the window. The app records this folder's path, so run
`desktop/build.sh` again if you move the repository or change
`desktop/Courtside.swift`.

Tests:

```sh
venv/bin/python -m unittest discover -s tests
cd frontend && npm test && npm run lint
```

## How the data stays current

GitHub Actions workflows scrape the data and commit an updated SQLite snapshot
to `data/sqlite/`:
- **Daily:** scores and box scores.
- **On their own schedules:** NET, KenPom and AP rankings, rosters, team logos
  and photos, TV listings and tournament brackets.

A separate workflow saves verified pregame forecasts every morning.

To update your copy, run `git pull`. The API loads the new snapshot on its next
request, and your personal data in `.local/personal.sqlite` stays untouched.
While running, the API also:
- refreshes ESPN scores every two minutes;
- saves pregame forecasts before tipoff;
- pulls new commits by itself, as long as you have no local changes. It
  restarts only when the pull changed more than the data snapshot. Turn
  automatic installs off under **Settings → Updates** (it still checks), or
  set `NCAA_REPO_SYNC_ENABLED=0` to stop syncing entirely.

## Further reading

- [docs/game-assessments.md](docs/game-assessments.md): Pivot assessments.
- [docs/scouting-explanations.md](docs/scouting-explanations.md): how March Lab
  picks teams, games and stats.
- [docs/trapezoid-research.md](docs/trapezoid-research.md): the Trapezoid
  boundary.
- [docs/sqlite-transition.md](docs/sqlite-transition.md): the data storage setup.
