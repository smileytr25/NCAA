import test from "node:test";
import assert from "node:assert/strict";
import { marqueeValue, sortGames } from "../src/lib/gameSort.js";

const games = [
    { gameid: "late", date: "2026-11-01", espn_scheduled_at: "2026-11-01T23:00:00Z", away_team: "Late", home_team: "Game", away_kenpom_rank: 10, home_kenpom_rank: 20 },
    { gameid: "early", date: "2026-11-01", espn_scheduled_at: "2026-11-01T18:00:00Z", away_team: "Early", home_team: "Game", away_kenpom_rank: 50, home_kenpom_rank: 60 },
    { gameid: "marquee", date: "2026-11-01", espn_scheduled_at: "2026-11-01T20:00:00Z", away_team: "Marquee", home_team: "Game", away_kenpom_rank: 2, home_kenpom_rank: 5 },
];

test("schedule sorting orders by ESPN time", () => {
    assert.deepEqual(sortGames(games, "time").map((game) => game.gameid), ["early", "marquee", "late"]);
});

test("marquee sorting uses the lower combined KenPom rank", () => {
    assert.equal(marqueeValue(games[2]), 7);
    assert.deepEqual(sortGames(games, "marquee").map((game) => game.gameid), ["marquee", "late", "early"]);
});
