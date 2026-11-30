import test from "node:test";
import assert from "node:assert/strict";
import { chanceText, crewText, edgeText, lineRows, lineText, movementText, siteText, travelText } from "./gameContext.js";

const context = {
    away_team: "Louisville", home_team: "Creighton", live: false,
    market: { away_spread: -5.5, spread: { Louisville: -5.5, Creighton: 5.5 }, total: 159.5, books: 2, probability_source: "moneyline",
        win_probability: { Louisville: 0.659, Creighton: 0.341 }, open_spread: { Louisville: -4.5, Creighton: 4.5 } },
    model: { spread: 2.1, total: 157, win_probability: 0.45 },
    torvik: { spread: -3.5, total: 160.7, win_probability: 0.623, ranking_date: "2026-11-27" },
    model_vs_market: { spread_edge: 7.6, total_edge: -2.5, probability_edge: -0.209 },
    kalshi: null,
};

test("lines name the favorite with its number", () => {
    assert.equal(lineText(-5.5, "Louisville", "Creighton"), "Louisville −5.5");
    assert.equal(lineText(3, "Louisville", "Creighton"), "Creighton −3");
    assert.equal(lineText(0, "A", "B"), "Pick’em");
    assert.equal(lineText(null, "A", "B"), null);
    assert.equal(chanceText(0.341, "Louisville", "Creighton"), "Creighton 66%");
});

test("each source becomes a row in the same terms", () => {
    const rows = lineRows(context);
    assert.deepEqual(rows.map((r) => [r.label, r.line, r.chance]), [
        ["Market", "Louisville −5.5", "Louisville 66%"],
        ["Courtside", "Creighton −2.1", "Creighton 55%"],
        ["T-Rank", "Louisville −3.5", "Louisville 62%"],
    ]);
    assert.equal(rows[0].note, "2 books");
    assert.equal(lineRows({ ...context, market: null, model: null, torvik: null, kalshi: { away_probability: 0.7 }, live: true })[0].note, "live price");
});

test("line movement and disagreement are told in words", () => {
    assert.equal(movementText(context), "Opened Louisville −4.5; now Louisville −5.5 (moved 1 toward Louisville)");
    assert.equal(movementText({ ...context, market: { ...context.market, open_spread: { Louisville: -5.5 } } }), null);
    assert.equal(edgeText(context), "Courtside likes Creighton 7.6 points more than the market.");
    assert.equal(edgeText({ ...context, model_vs_market: { spread_edge: -0.5, total_edge: 4 } }), "Courtside expects 4 more points than the market’s total.");
    assert.equal(edgeText({ ...context, model_vs_market: { spread_edge: -2, total_edge: -3 } }), "Courtside likes Louisville 2 points more than the market and expects 3 fewer points than the market’s total.");
    assert.equal(edgeText({ ...context, model_vs_market: { spread_edge: 1, total_edge: 1 } }), "Courtside and the market agree within a point and a half.");
});

test("travel reads like a scouting note", () => {
    assert.equal(travelText({ miles: 1616, time_zones: -3, elevation_change_ft: 1535, days_rest: 1, games_last_7: 3 }),
        "1,616 miles · 3 time zones west · +1,535 ft · back-to-back days, 3 games in a week");
    assert.equal(travelText({ at_home: true, days_rest: 4, games_last_7: 1 }), "4 days since last game · at home");
    assert.equal(travelText({ miles: 90, time_zones: 0, elevation_change_ft: 200, days_rest: null }), "90 miles");
    assert.equal(siteText({ venue: "Arena", city: "Laramie", state: "WY", elevation_ft: 7164, neutral_site: false }), "Arena · Laramie, WY · 7,164 ft");
});

test("crews are described only when every official is rated", () => {
    assert.match(crewText({ officials: [{}], crew_fouls_above_average: 2.1 }), /calls 2.1 more fouls/);
    assert.match(crewText({ officials: [{}], crew_fouls_above_average: -0.4 }), /average-whistle/);
    assert.match(crewText({ officials: [{}], crew_fouls_above_average: null }), /enough games/);
    assert.equal(crewText(null), null);
});
