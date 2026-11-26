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

test('saved games sort by marquee, date and team, each reversible', async () => {
    const { sortSaved } = await import('../src/lib/gameSort.js');
    const items = [
        { kind: 'game', title: 'Butler vs Duke', date: '2026-11-20', away_kenpom_rank: 60, home_kenpom_rank: 3 },
        { kind: 'game', title: 'Arizona vs Kansas', date: '2026-11-25', away_kenpom_rank: 5, home_kenpom_rank: 8 },
        { kind: 'team', title: 'Creighton', team: 'Creighton', kenpom_rank: 30 },
    ];
    const titles = (rows) => rows.map((row) => row.title);
    assert.deepEqual(titles(sortSaved(items, 'marquee')), ['Arizona vs Kansas', 'Creighton', 'Butler vs Duke']);
    assert.deepEqual(titles(sortSaved(items, 'marquee', true)), ['Butler vs Duke', 'Creighton', 'Arizona vs Kansas']);
    assert.deepEqual(titles(sortSaved(items, 'date')), ['Butler vs Duke', 'Arizona vs Kansas', 'Creighton']);
    assert.deepEqual(titles(sortSaved(items, 'team', true)), ['Creighton', 'Butler vs Duke', 'Arizona vs Kansas']);
});
