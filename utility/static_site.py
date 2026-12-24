"""Courtside as files: the data the TV and phone apps read when there's no server (GitHub Pages).

The API answers every request here, in-process, exactly as it would on the Mac, and each answer is saved as JSON.
The apps' static mode (frontend/src/static) reads these files in place of the API, and gets live scores, play-by-play
and live win probability from ESPN on the device. Run on a schedule by .github/workflows/static-site.yml.

    venv/bin/python -m utility.static_site --out site            # writes site/data/...

What's written, under ``<out>/data/``:

* ``overview.json``, ``teams.json``, ``team-colors.json``, ``bracket.json``, ``rankings/{ap,net,kenpom}.json``
* ``days/<date>.json``: each day of the season (without the day's player lines, which the TV and phone don't use)
* ``teams/<slug>.json`` and ``games/<slug>.json``: every team page and game page
* ``predictions/<slug>.json``: pregame forecasts, nearest games first, within a time budget
* ``manifest.json``: when it was made and what it covers

Each game also gets ``espn_ids`` (``{away, home}``: each team's ESPN team ID, from the team-color catalog) so the
device lines ESPN's live data up with the right team by ID, and ``espn_flip`` (True when ESPN's listing has the teams
the other way round), a fallback only for games where neither team is in the catalog.
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlencode

QUIET = dict(NCAA_REPO_SYNC_ENABLED="0", BOOKLET_AUTO_BUILD="0", GAME_ASSESSMENT_WORKER_ENABLED="0",
             PREGAME_ARCHIVING_ENABLED="0", MODEL_DOWNLOAD_ENABLED="0")


def slug(text):
    """A file name for a team or game ID; frontend/src/static/paths.js does the same."""
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def season_start(today):
    year = today.year if today.month >= 10 else today.year - 1
    return date(year, 10, 1)


def strip_day(day):
    """A day's file: the games, without the day's player lines (``players``)."""
    return {key: value for key, value in day.items() if key != "players"}


class Publisher:
    def __init__(self, out, client, connection, today, log=print):
        self.out, self.client, self.connection, self.today, self.log = Path(out), client, connection, today, log
        self.slugs = {}
        self.errors = []
        self._aliases = None
        self._listings = {}
        self.espn_ids = {}  # our team name -> ESPN team ID

    # ---- writing ----
    def write(self, relative, data):
        path = self.out / "data" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, separators=(",", ":"), default=str))

    def name(self, kind, value):
        """The file slug for ``value``; refuses two different values sharing one."""
        key = slug(value)
        seen = self.slugs.setdefault(kind, {}).setdefault(key, value)
        if seen != value:
            raise RuntimeError(f"Two {kind} share the file name {key!r}: {seen!r} and {value!r}")
        return key

    def get(self, path, **params):
        query = f"?{urlencode(params)}" if params else ""
        response = self.client.get(f"/api{path}{query}")
        if response.status_code != 200:
            self.errors.append(f"{response.status_code} {path}")
            return None
        return response.get_json()

    # ---- ESPN orientation ----
    def espn_flip(self, game):
        """True when ESPN lists ``game``'s teams the other way round; None without an ESPN listing."""
        from utility.game_assessment_context import _listing, _mappings
        from utility.game_broadcasts import alias_index, names_match
        if not game.get("broadcast_source_event_id"):
            return None
        if self._aliases is None:
            self._aliases = alias_index(_mappings(self.connection))
        key = (str(game["date"])[:10], game["away_team"], game["home_team"])
        if key not in self._listings:
            self._listings[key] = _listing(self.connection, key[0], key[1], key[2], self._aliases)
        listing = self._listings[key]
        if not listing:
            return None
        return not names_match(listing["away_team"], game["away_team"], self._aliases)

    def tag(self, game):
        ids = {side: self.espn_ids.get(game[f"{side}_team"]) for side in ("away", "home")}
        flip = self.espn_flip(game)
        tagged = {**game, "espn_ids": {side: value for side, value in ids.items() if value}}
        return {**tagged, "espn_flip": flip} if flip is not None else tagged

    # ---- the site ----
    def run(self, prediction_seconds=900):
        started = time.monotonic()
        as_of = self.today.isoformat()
        for name, path in (("overview", "/overview"), ("teams", "/teams"), ("team-colors", "/team-colors"),
                           ("timeline", "/timeline"), ("bracket", "/bracket/tournament")):
            data = self.get(path, as_of=as_of) if name != "team-colors" else self.get(path)
            if data is not None:
                self.write(f"{name}.json", data)
            if name == "team-colors" and data:
                self.espn_ids = {team: str(row["espn_id"]) for team, row in (data.get("teams") or {}).items() if row.get("espn_id")}
        for source in ("ap", "net", "kenpom"):
            data = self.get("/rankings", source=source, as_of=as_of)
            if data is not None:
                self.write(f"rankings/{source}.json", data)
        self.log(f"basics in {time.monotonic() - started:.0f}s")

        calendar = self.get("/games/calendar") or {}
        first = max(season_start(self.today), date.fromisoformat(calendar.get("min_date") or self.today.isoformat()))
        last = date.fromisoformat(calendar.get("max_date") or (self.today + timedelta(days=14)).isoformat())
        last = max(last, self.today + timedelta(days=14))
        games = {}
        day = first
        while day <= last:
            data = self.get("/games/day", date=day.isoformat(), as_of=as_of)
            if data is not None:
                data = strip_day(data)
                for bucket in ("games", "in_progress", "scheduled"):
                    data[bucket] = [self.tag(game) for game in data.get(bucket) or []]
                    for game in data[bucket]:
                        games[game["gameid"]] = game
                self.write(f"days/{day.isoformat()}.json", data)
            day += timedelta(days=1)
        self.log(f"{(last - first).days + 1} days, {len(games)} games in {time.monotonic() - started:.0f}s")

        teams = self.get("/teams", as_of=as_of) or []
        for team in teams:
            data = self.get(f"/teams/{quote(team['team'], safe='')}", as_of=as_of)
            if data is not None:
                self.write(f"teams/{self.name('teams', team['team'])}.json", data)
        self.log(f"{len(teams)} teams in {time.monotonic() - started:.0f}s")

        for gameid, listed in games.items():
            data = self.get(f"/games/{quote(gameid, safe='')}")
            if data is not None and data.get("game"):
                data["game"] = {**data["game"], "espn_ids": listed.get("espn_ids", {}),
                                **({"espn_flip": listed["espn_flip"]} if "espn_flip" in listed else {}),
                                "broadcast_source_event_id": data["game"].get("broadcast_source_event_id") or listed.get("broadcast_source_event_id")}
                self.write(f"games/{self.name('games', gameid)}.json", data)
        self.log(f"game pages in {time.monotonic() - started:.0f}s")

        # Forecasts: nearest games first, so the ones people open are always there even if time runs out.
        budget_end = time.monotonic() + prediction_seconds
        nearest = sorted(games.values(), key=lambda game: abs((date.fromisoformat(str(game["date"])[:10]) - self.today).days))
        predicted = 0
        for game in nearest:
            if time.monotonic() > budget_end:
                self.log(f"forecast budget reached after {predicted} games")
                break
            data = self.get(f"/games/{quote(game['gameid'], safe='')}/prediction")
            if data is not None:
                self.write(f"predictions/{self.name('games', game['gameid'])}.json", data)
                predicted += 1
        self.log(f"{predicted} forecasts in {time.monotonic() - started:.0f}s")

        self.write("manifest.json", dict(
            published_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), today=self.today.isoformat(),
            days=[first.isoformat(), last.isoformat()], games=len(games), teams=len(teams), forecasts=predicted,
            missing=len(self.errors)))
        return self.errors


def load_api():
    """The API in-process, with every background worker off (this is a one-shot read)."""
    os.environ.update(QUIET)
    import utility.espn_poller as poller
    poller.start = lambda: None
    import api
    return api


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="site", help="the site folder (data goes in <out>/data)")
    parser.add_argument("--today", help="YYYY-MM-DD (Arizona); default today")
    parser.add_argument("--prediction-seconds", type=int, default=900, help="time budget for pregame forecasts")
    args = parser.parse_args(argv)
    from utility.util import arizona_today
    from utility.db import get_db_connection
    today = date.fromisoformat(args.today) if args.today else arizona_today()
    out = Path(args.out)
    shutil.rmtree(out / "data", ignore_errors=True)
    api = load_api()
    connection = get_db_connection()
    try:
        errors = Publisher(out, api.app.test_client(), connection, today).run(args.prediction_seconds)
    finally:
        connection.close()
    if errors:
        print(f"{len(errors)} requests had no data (skipped), e.g. {errors[:5]}", file=sys.stderr)
    print(f"Wrote {out / 'data'}")


if __name__ == "__main__":
    main()
