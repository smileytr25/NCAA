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
    assert.deepEqual(rows.map((row) => row.id), ["s2", "m1", "c2", "f1", "c1", "s1", "tip"]);
    assert.equal(rows[0].context, "R. One: 5 pts, 2-3 FG, 1-1 3PT · avg 11.2");
    assert.equal(rows.find((row) => row.id === "f1").context, "H. One: 1 foul · team foul 7 this half · bonus");
    assert.ok(!rows.some((row) => row.kind === "sub"));
});

test("only through the playhead, and the filters", () => {
    assert.deepEqual(buildTimeline(events, 1, comments, roster, season).map((row) => row.id), ["c1", "s1", "tip"]);
    assert.deepEqual(buildTimeline(events, events.length - 1, comments, roster, season, "key").map((row) => row.id), ["s2", "c2", "f1", "c1", "s1"]);
    assert.deepEqual(buildTimeline(events, events.length - 1, comments, roster, season, "pivot").map((row) => row.id), ["c2", "c1"]);
});
