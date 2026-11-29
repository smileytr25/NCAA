import test from "node:test";
import assert from "node:assert/strict";
import { applyScoreboard, clockSeconds, espnSides, mergeDay, readScoreboard, scoringRun } from "./espn.js";
import { gameIdOf, slug, staticFile } from "./paths.js";
import { awayWinProbability, normalCdf, scoreChanges, winProbabilitySeries } from "./winProbability.js";

test("file names match the publisher's (tests/test_static_site.py)", () => {
    assert.equal(slug("2026-11-28-St. John's (NY)-vs-Iona-m"), "2026-11-28-st-john-s-ny-vs-iona-m");
    assert.equal(slug("Texas A&M–Corpus Christi"), "texas-a-m-corpus-christi");
    assert.equal(slug("Miami (FL)"), "miami-fl");
});

test("each API request maps to its file", () => {
    assert.equal(staticFile("/games/day", { date: "2026-11-28" }), "days/2026-11-28.json");
    assert.equal(staticFile("/games/2026-11-28-St.%20John's%20(NY)-vs-Iona-m"), "games/2026-11-28-st-john-s-ny-vs-iona-m.json");
    assert.equal(staticFile("/games/2026-11-28-Elon-vs-NC%20State-m/prediction"), "predictions/2026-11-28-elon-vs-nc-state-m.json");
    assert.equal(staticFile("/teams/St.%20John's%20(NY)"), "teams/st-john-s-ny.json");
    assert.equal(staticFile("/rankings", { source: "ap" }), "rankings/ap.json");
    assert.equal(staticFile("/rankings", { source: "nope" }), "rankings/net.json");
    assert.equal(staticFile("/bracket/tournament"), "bracket.json");
    assert.equal(staticFile("/tv/app"), null);  // Needs a server.
    assert.equal(staticFile("/games/day", { date: "../etc" }), null);
    assert.equal(gameIdOf("/games/A%20B/live"), "A B");
    assert.equal(gameIdOf("/games/day"), null);
});

test("ESPN's teams line up by ID, even when ESPN has them the other way round", () => {
    const game = { away_team: "UNLV", home_team: "Auburn", espn_ids: { away: "2439", home: "2" } };
    const neutral = [{ id: "2", homeAway: "home" }, { id: "2439", homeAway: "away" }];
    assert.deepEqual(espnSides(neutral, game), { 2: "home", 2439: "away" });
    const flipped = [{ id: "2", homeAway: "away" }, { id: "2439", homeAway: "home" }];
    assert.deepEqual(espnSides(flipped, game), { 2: "home", 2439: "away" });
    // One team unknown (a non-Division I opponent): it's the other side.
    assert.deepEqual(espnSides(flipped, { espn_ids: { home: "2" } }), { 2: "home", 2439: "away" });
    // Neither known: ESPN's listing, turned round when the publisher said so.
    assert.deepEqual(espnSides(flipped, { espn_flip: true }), { 2: "home", 2439: "away" });
    assert.deepEqual(espnSides(flipped, {}), { 2: "away", 2439: "home" });
});

const scoreboard = { events: [{ id: "401", competitions: [{ date: "2026-11-29T02:00Z", status: { period: 2, displayClock: "3:11", type: { state: "in", name: "STATUS_IN_PROGRESS", completed: false } },
    competitors: [{ homeAway: "home", score: "70", team: { id: "2" } }, { homeAway: "away", score: "72", team: { id: "2439" } }] }] },
{ id: "402", competitions: [{ status: { period: 2, displayClock: "0:00", type: { state: "post", name: "STATUS_FINAL", completed: true } },
    competitors: [{ homeAway: "home", score: "60", team: { id: "9" } }, { homeAway: "away", score: "65", team: { id: "8" } }] }] }] };

test("today's games pick up live scores and move between live, upcoming, and final", () => {
    const events = readScoreboard(scoreboard);
    const live = { gameid: "a", away_team: "UNLV", home_team: "Auburn", espn_ids: { away: "2439", home: "2" }, broadcast_source_event_id: "401", espn_status_state: "pre" };
    const done = { gameid: "b", away_team: "X", home_team: "Y", espn_ids: { away: "8", home: "9" }, broadcast_source_event_id: "402", espn_status_state: "in", score_status: "in_progress" };
    const untouched = { gameid: "c", broadcast_source_event_id: "999", espn_status_state: "pre" };
    const updated = applyScoreboard(live, events);
    assert.equal(updated.away_points, 72);
    assert.equal(updated.home_points, 70);
    assert.equal(updated.score_status, "in_progress");
    assert.equal(updated.espn_status_display_clock, "3:11");
    const day = mergeDay({ date: "d", games: [], in_progress: [done], scheduled: [live, untouched] }, events);
    assert.deepEqual(day.in_progress.map((game) => game.gameid), ["a"]);
    assert.deepEqual(day.games.map((game) => game.gameid), ["b"]);
    assert.deepEqual(day.scheduled.map((game) => game.gameid), ["c"]);
});

test("clocks and runs", () => {
    assert.equal(clockSeconds("12:34"), 754);
    assert.equal(clockSeconds("45.2"), 45.2);
    assert.equal(clockSeconds(""), null);
    const plays = [{ away: 0, home: 0 }, { away: 2, home: 0 }, { away: 5, home: 0 }, { away: 5, home: 2 }, { away: 7, home: 2 }];
    assert.deepEqual(scoringRun(plays), { side: "away", points: 2, against: 0 });
});

test("win probability", () => {
    assert.ok(Math.abs(normalCdf(0) - 0.5) < 1e-7);
    assert.ok(Math.abs(normalCdf(1.96) - 0.9750021) < 1e-6);
    assert.ok(Math.abs(normalCdf(-1) - 0.1586553) < 1e-6);
    const even = { median_pts: 72, q10: 60, q90: 84 };
    const strong = { median_pts: 82, q10: 70, q90: 94 };
    assert.ok(Math.abs(awayWinProbability(even, even, 0, 0, 0, 1) - 0.5) < 1e-7);
    const favored = awayWinProbability(strong, even, 0, 0, 0, 1);  // Ten points better: about 73%.
    assert.ok(favored > 0.7 && favored < 0.76);
    assert.equal(awayWinProbability(even, even, 70, 60, 2400, 2), 1);  // The buzzer: decided.
    const plays = [
        { period: 1, seconds: 1180, away: 2, home: 0, made: true, text: "layup" },
        { period: 2, seconds: 0, away: 60, home: 58, made: true, text: "buzzer" },
    ];
    const changes = scoreChanges(plays, true);
    assert.deepEqual(changes.map((row) => row.elapsed), [20, 2400]);
    const series = winProbabilitySeries({ A: even, B: even }, "A", "B", changes, { final: true });
    assert.equal(series.points[0].p, 0.5);  // Rounded to four places.
    assert.equal(series.points.at(-1).p, 1);
    assert.equal(series.game_seconds, 2400);
    assert.equal(winProbabilitySeries({ A: even }, "A", "B", changes), null);
});
