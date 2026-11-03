import assert from "node:assert/strict";
import { test } from "node:test";
import { liveGameStatus } from "../src/lib/liveGameStatus.js";

test("live cards identify halves, halftime, and overtime with time remaining", () => {
    const game = { score_status: "in_progress", espn_status_period: 1, espn_status_display_clock: "12:34" };
    assert.equal(liveGameStatus(game), "1st half · 12:34 left");
    assert.equal(liveGameStatus({ ...game, espn_status_period: 2 }), "2nd half · 12:34 left");
    assert.equal(liveGameStatus({ ...game, espn_status_name: "STATUS_HALFTIME" }), "Halftime");
    assert.equal(liveGameStatus({ ...game, espn_status_period: 3 }), "Overtime · 12:34 left");
    assert.equal(liveGameStatus({ ...game, espn_status_period: 4 }), "2OT · 12:34 left");
    assert.equal(liveGameStatus({ ...game, score_status: "final" }), null);
    assert.equal(liveGameStatus({ espn_status_state: "pre", espn_status_name: "STATUS_SCHEDULED" }), null);
    assert.equal(liveGameStatus({ espn_status_state: "in", espn_status_name: "STATUS_DELAYED" }), null);
    assert.equal(liveGameStatus({ ...game, espn_status_name: "STATUS_DELAYED" }), "Delayed");
});
