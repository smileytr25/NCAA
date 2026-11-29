import test from "node:test";
import assert from "node:assert/strict";
import { fromSide, gameClock } from "./winProbability.js";

test("game clock reads each half and overtime", () => {
    assert.equal(gameClock(0), "1H 20:00");
    assert.equal(gameClock(2135), "2H 4:25");
    assert.equal(gameClock(2400 + 120), "OT 3:00");
    assert.equal(gameClock(2700 + 10), "OT2 4:50");
});

test("the home side flips probability and score", () => {
    const series = { away: "A", home: "H", points: [{ t: 0, p: 0.3, a: 0, h: 0 }, { t: 60, p: 0.25, a: 0, h: 2 }] };
    assert.deepEqual(fromSide(series, "H").map((point) => [point.p, point.us, point.them]), [[0.7, 0, 0], [0.75, 2, 0]]);
    assert.equal(fromSide(series, "A")[1].p, 0.25);
});
