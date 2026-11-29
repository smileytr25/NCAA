# Courtside without a server (GitHub Pages)

The TV app and your phone keep working while the Mac is off, with no server, no card, and no cost. GitHub publishes
Courtside's data as files every two hours, and your devices get live scores, play-by-play, and live win probability
straight from ESPN.

## What works without the Mac

| | TV | Phone |
|---|---|---|
| Today, live scores, games by day | ✅ | ✅ |
| Game pages: score, box score, plays, team stats, live win probability | ✅ | ✅ |
| Pregame forecasts | ✅ | ✅ |
| Rankings, Season Forecast, teams | ✅ | ✅ |
| Watch with Pivot | Mac only | — |
| Open on TV (phone → TV) | — | Mac only |

Live scores and plays come straight from ESPN. Everything else comes from GitHub's files: rankings, forecasts, final box
scores and new games are as fresh as the last publish, which runs every two hours.

## One-time setup (about 5 minutes)

1. **Merge the code into `main`.** The publishing job runs from `main`.
2. **Turn on GitHub Pages:** on GitHub, open the repository's **Settings › Pages**. Under **Build and deployment ›
   Source**, choose **GitHub Actions**. You don't need to pick a branch.
3. **Publish the first time:** go to **Actions**, select **Static site (Courtside on the TV and phone without the
   Mac)**, and click **Run workflow**. It takes about 30–45 minutes. After that it runs on its own every two hours, and
   after any change to the apps.
4. **Check it:** open <https://smileytr25.github.io/NCAA/> in a browser. You should see Courtside's phone layout with
   today's games.

## The TV

Nothing to do. The next time the Mac puts Courtside on the TV (**Settings › Watch on your TV › Put Courtside on …**),
it also gives the TV app the site's address. To do it right away, click **Give the TV this site** in the same place.
From then on the TV app uses the Mac when it's on, with Watch with Pivot, and the site when it's off.

## Your phone

Open <https://smileytr25.github.io/NCAA/> in Safari, tap **Share › Add to Home Screen**, then open Courtside from the
home screen. It runs full screen like an app.

## Good to know

- The site is public, like the repository and its data. There's nothing personal on it: no watchlists, no settings,
  no keys.
- To publish right away, for example after a big night of games, run the workflow from **Actions**.
- If a run fails, the last good version stays up. The run's log in **Actions** says what went wrong.
