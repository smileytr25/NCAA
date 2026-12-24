import { test } from "node:test";
import assert from "node:assert/strict";
import { formatUpdateTime, liveProbabilityMatches, scoreSyncHealth } from "./freshness.js";

test("score refresh health tracks last success independently of the next attempt", () => {
    const last = "2026-12-24T02:40:00Z";
    const status = { succeeded: true, last_success_at: last, interval_seconds: 120 };
    assert.equal(scoreSyncHealth(status, Date.parse(last) + 120000), "current");
    assert.equal(scoreSyncHealth(status, Date.parse(last) + 241000), "stale");
    assert.equal(scoreSyncHealth({ ...status, succeeded: false }, Date.parse(last) + 120000), "failed");
    assert.equal(scoreSyncHealth(status, Date.parse(last), true), "unavailable");
    assert.ok(formatUpdateTime(last));
    assert.equal(formatUpdateTime(null), null);
});

test("an in-progress slate only shows probability for its matching live score", () => {
    const game = { score_status: "in_progress", away_points: 57, home_points: 62 };
    const base = { live: true, points: [{ a: 57, h: 62 }] };
    assert.equal(liveProbabilityMatches(game, base), true);
    assert.equal(liveProbabilityMatches(game, { ...base, final: true }), false);
    assert.equal(liveProbabilityMatches(game, { ...base, points: [{ a: 69, h: 71, p: 0 }] }), false);
    assert.equal(liveProbabilityMatches({ ...game, score_status: "final" }, base), false);
});
