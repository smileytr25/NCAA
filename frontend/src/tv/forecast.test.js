import test from "node:test";
import assert from "node:assert/strict";
import { finalRounds, firstSites, pct, projectedRecord, regionRounds, seedLines, tournamentSites } from "./forecast.js";

test("percentages", () => {
    assert.equal(pct(0.2362), "24%");
    assert.equal(pct(0.999), "99%+");
    assert.equal(pct(0.001), "<1%");
    assert.equal(pct(null), "—");
});

test("projected records never show a game too many", () => {
    assert.equal(projectedRecord([14.5, 3.5]), "15–3");
    assert.equal(projectedRecord([25.5, 6.5]), "26–6");
    assert.equal(projectedRecord(null), "");
});

const game = (round, region, slot, extra = {}) => ({ round, region, slot, id: `${region}-${round}-${slot}`, ...extra });

test("a region's rounds in bracket order, without the opening round", () => {
    const games = [game(1, "West", 1), game(1, "West", 0), game(2, "West", 0), game(0, "West", 16), game(1, "East", 0)];
    const rounds = regionRounds(games, "West");
    assert.deepEqual(rounds.map((column) => column.name), ["First round", "Second round"]);
    assert.deepEqual(rounds[0].games.map((item) => item.slot), [0, 1]);
});

test("final rounds and the champion", () => {
    const champion = { team: "Illinois" };
    const result = finalRounds([game(6, "National", 0, { winner: champion }), game(5, "National", 1), game(5, "National", 0), game(4, "West", 0)]);
    assert.deepEqual(result.semis.map((item) => item.slot), [0, 1]);
    assert.equal(result.champion, champion);
    assert.equal(finalRounds([]).champion, null);
});

test("seed lines", () => {
    const lines = seedLines([{ team: "B", seed: 1, seed_list: 2 }, { team: "C", seed: 2, seed_list: 5 }, { team: "A", seed: 1, seed_list: 1 }]);
    assert.deepEqual(lines.map((line) => [line.seed, line.teams.map((team) => team.team)]), [[1, ["A", "B"]], [2, ["C"]]]);
});

test("sites group games by city and day, in playing order", () => {
    const site = (city, date) => ({ city, venue: `${city} Arena`, host: "Host", date });
    const game = (round, slot, where, ...teams) => ({ round, slot, site: where, teams: teams.map((team) => ({ team })) });
    const projection = { placement: { sites_assigned: true }, games: [
        game(2, 0, site("Omaha", "2027-03-20"), "A", "C"),
        game(1, 1, site("Omaha", "2027-03-18"), "C", "D"),
        game(1, 0, site("Omaha", "2027-03-18"), "A", "B"),
        game(0, 0, site("Dayton", "2027-03-16"), "B", "E"),
    ] };
    const [dayton, omaha] = tournamentSites(projection);
    assert.equal(dayton.city, "Dayton");
    assert.deepEqual(omaha.days.map((day) => [day.date, day.round, day.games.map((item) => item.slot)]),
        [["2027-03-18", "Round of 64", [0, 1]], ["2027-03-20", "Round of 32", [0]]]);
    assert.equal(firstSites(projection).B.city, "Dayton");
    assert.equal(firstSites(projection).A.date, "2027-03-18");
});

test("no sites until they're assigned", () => {
    assert.deepEqual(tournamentSites({ games: [{ round: 1, site: { city: "Omaha", date: "2027-03-18" }, teams: [] }] }), []);
    assert.deepEqual(firstSites(null), {});
});
