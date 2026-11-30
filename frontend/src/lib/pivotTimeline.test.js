import test from "node:test";
import assert from "node:assert/strict";
import { buildTimeline } from "./pivotTimeline.js";

const roster = { r1: { name: "Ray One", short: "R. One", side: "away" }, h1: { name: "Hal One", short: "H. One", side: "home" } };
const season = { players: { r1: { games: 5, ppg: 11.2 } } };
const e = (id, fields) => ({ id, period: 1, clock: "19:00", text: id, value: 0, made: false, a: 0, h: 0, ...fields });
const events = [
    e("tip", { t: 0, kind: "other" }),
    e("s1", { t: 20, kind: "shot", side: "away", by: "r1", made: true, value: 3, three: true, a: 3, p: 0.6 }),
    e("sub", { t: 25, kind: "sub", side: "home", a: 3 }),
    e("f1", { t: 30, kind: "foul", side: "home", by: "h1", tf: 7, a: 3, p: 0.6 }),
    e("m1", { t: 40, kind: "shot", side: "away", by: "r1", a: 3, p: 0.59 }),
    e("s2", { t: 50, kind: "shot", side: "away", by: "r1", made: true, value: 2, a: 5, p: 0.64 }),
];
const comments = [{ id: "c1", play: "s1", text: "three!" }, { id: "c2", play: "f1", text: "bonus" }];

test("plays newest first, each with its running line and comments right after it", () => {
    const rows = buildTimeline(events, events.length - 1, comments, roster, season);
    assert.deepEqual(rows.map((row) => row.id), ["s2", "m1", "c2", "f1", "subs-sub", "c1", "s1", "tip"]);
    assert.equal(rows[0].context, "R. One: 5 pts, 2-3 FG, 1-1 3PT · avg 11.2");
    assert.equal(rows.find((row) => row.id === "f1").context, "H. One: 1 foul · team foul 7 this half · bonus");
    assert.ok(!rows.some((row) => row.kind === "sub"));  // single substitutions come grouped, as "subs" rows
});

test("only through the playhead, and the filters", () => {
    assert.deepEqual(buildTimeline(events, 1, comments, roster, season).map((row) => row.id), ["c1", "s1", "tip"]);
    assert.deepEqual(buildTimeline(events, events.length - 1, comments, roster, season, "key").map((row) => row.id), ["s2", "c2", "f1", "c1", "s1"]);
    assert.deepEqual(buildTimeline(events, events.length - 1, comments, roster, season, "pivot").map((row) => row.id), ["c2", "c1"]);
});

test("pregame keys open the feed before the tip is reached, and stay at the start after", () => {
    const events = [{ id: "tip", w: 1, t: 0, period: 1, clock: "20:00", text: "Start game", kind: "other" }];
    const keys = [{ id: "k-away", play: "tip", kind: "keys", pregame: true, side: "away" }, { id: "k-home", play: "tip", kind: "keys", pregame: true, side: "home" }];
    assert.deepEqual(buildTimeline(events, -1, keys).map((row) => row.id), ["k-home", "k-away"]);
    const tipoff = { id: "c-tip", play: "tip", kind: "tipoff" };
    assert.deepEqual(buildTimeline(events, 0, [...keys, tipoff]).map((row) => row.id), ["c-tip", "tip", "k-home", "k-away"]);
});

test("substitutions made together become one row per stoppage, under Everything only", () => {
    const events = [
        { id: "1", period: 1, clock: "16:38", t: 202, kind: "foul", side: "away", text: "Foul on A" },
        { id: "2", period: 1, clock: "16:38", t: 202, kind: "sub", side: "home", by: "h1", text: "Moustapha Thiam subbing out for Michigan" },
        { id: "3", period: 1, clock: "16:38", t: 202, kind: "sub", side: "home", by: "h2", text: "Quinn Costello subbing in for Michigan" },
        { id: "4", period: 1, clock: "16:38", t: 202, kind: "sub", side: "away", text: "Joshua Clark subbing in for Marquette" },
        { id: "5", period: 1, clock: "16:24", t: 216, kind: "shot", side: "home", made: true, value: 2, text: "Layup" },
        { id: "6", period: 1, clock: "16:10", t: 230, kind: "sub", side: "away", text: "Nolan Minessale subbing out for Marquette" },
    ];
    const roster = { h1: { name: "Moustapha Thiam", short: "M. Thiam" }, h2: { name: "Quinn Costello", short: "Q. Costello" } };
    const rows = buildTimeline(events, events.length - 1, [{ id: "c", play: "3", kind: "lineup" }], roster);
    assert.deepEqual(rows.map((row) => row.id), ["subs-6", "5", "c", "subs-2", "1"]);
    const stoppage = rows.find((row) => row.id === "subs-2");
    assert.deepEqual(stoppage.teams, { home: { in: ["Q. Costello"], out: ["M. Thiam"] }, away: { in: ["Joshua Clark"], out: [] } });
    assert.deepEqual(rows.find((row) => row.id === "subs-6").teams.away, { in: [], out: ["Nolan Minessale"] });
    assert.ok(!buildTimeline(events, events.length - 1, [], roster, null, "key").some((row) => row.type === "subs"));
});
