import test from "node:test";
import assert from "node:assert/strict";
import { lineScoreColumns, madeAttempted, rotation, statusLine, teamStatRows } from "./gameCenter.js";

test("status line reads the clock, halftime, and finals", () => {
    assert.equal(statusLine({ period: 2, clock: "14:29", name: "STATUS_IN_PROGRESS" }), "14:29 · 2nd half");
    assert.equal(statusLine({ period: 1, clock: "0:00", name: "STATUS_HALFTIME" }), "Halftime");
    assert.equal(statusLine({ period: 3, clock: "2:10", name: "STATUS_IN_PROGRESS" }), "2:10 · OT");
    assert.equal(statusLine({ completed: true, detail: "Final/OT" }), "Final/OT");
});

test("line score adds overtime columns only when played", () => {
    assert.deepEqual(lineScoreColumns({ away: { linescores: [30] }, home: { linescores: [28] } }), ["1st", "2nd"]);
    assert.deepEqual(lineScoreColumns({ away: { linescores: [30, 30, 8] }, home: { linescores: [] } }), ["1st", "2nd", "OT"]);
    assert.deepEqual(lineScoreColumns({ away: { linescores: [1, 2, 3, 4] } }), ["1st", "2nd", "OT1", "OT2"]);
});

test("team stats split each bar and favor fewer turnovers", () => {
    const rows = teamStatRows({ away: { stats: { fg_pct: "43", fg: "23-53", to: "13" } }, home: { stats: { fg_pct: "50", fg: "25-50", to: "9" } } });
    const fg = rows.find((row) => row.key === "fg_pct");
    assert.equal(fg.awayText, "43% · 23-53");
    assert.equal(fg.leader, "home");
    assert.equal(rows.find((row) => row.key === "to").leader, "home");
    assert.equal(rows.length, 2);
    assert.deepEqual(madeAttempted("18-37"), [18, 37]);
    assert.equal(madeAttempted("n/a"), null);
});

test("rotation splits starters, bench by minutes, and players yet to play", () => {
    const { starters, bench, idle } = rotation([
        { name: "A", starter: true, played: true }, { name: "B", played: true, min: "4" },
        { name: "C", played: true, min: "12" }, { name: "D", played: false },
    ]);
    assert.deepEqual([starters, bench, idle].map((rows) => rows.map((row) => row.name)), [["A"], ["C", "B"], ["D"]]);
});
