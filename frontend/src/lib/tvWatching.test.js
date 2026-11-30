import test from "node:test";
import assert from "node:assert/strict";
import { newTvWatch, pivotAvailable } from "./desktop.js";

test("the Mac announces each game the TV starts, once", () => {
    const status = { state: "done", gameid: "2026-11-10-Kansas-vs-Kentucky-m", title: "Kansas at Kentucky" };
    assert.deepEqual(newTvWatch(status, null), { gameid: status.gameid, title: "Kansas at Kentucky" });
    assert.equal(newTvWatch(status, status.gameid), null);
    assert.equal(newTvWatch({ state: "error", gameid: "x" }, null), null);
    assert.equal(newTvWatch({ state: "idle" }, null), null);
    assert.equal(newTvWatch({ state: "playing", gameid: "g" }, null).title, "This game");
    assert.equal(newTvWatch({ state: "done", gameid: "2026-11-28-St. John's (NY)-vs-Iona-m" }, null).title, "St. John's (NY) at Iona");
});

test("no Watch with Pivot for a finished game ESPN never posted plays for", () => {
    assert.equal(pivotAvailable({ gameid: "g" }), true);
    assert.equal(pivotAvailable({ gameid: "g", no_play_by_play: true }), false);
    assert.equal(pivotAvailable({}), false);
    assert.equal(pivotAvailable(null), false);
});
