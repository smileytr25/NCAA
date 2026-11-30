import test from "node:test";
import assert from "node:assert/strict";
import {
    DEFAULT_LEAD, MAX_HOLD, MAX_LEAD, delayLabel, following, lockToVideo, revealLimit, unlockVideo, learnedLead, snapToBasket, gameSeconds, indexAt, initialSync, nudge, parseClock, typedClock, pause, playhead, resume,
    syncToClock, visibleComments, wallclockAt,
} from "./pivotSync.js";

const T0 = 1_700_000_000_000;
// Tip at T0; a basket 30s of game time later (40s real); a whistle at 1:00 then 90s of stoppage; halftime; 2nd half.
const events = [
    { w: T0, t: 0, period: 1 },
    { w: T0 + 40_000, t: 30, period: 1, by: "p1", made: true, value: 2, kind: "shot" },
    { w: T0 + 80_000, t: 60, period: 1, by: "p2", kind: "foul" },
    { w: T0 + 170_000, t: 60, period: 1, by: "p1", made: true, value: 1, kind: "ft" },
    { w: T0 + 200_000, t: 90, period: 1, by: "p3", made: true, value: 3, kind: "shot", ast: "p1" },
    { w: T0 + 5_000_000, t: 1200, period: 1, kind: "period_end" },
    { w: T0 + 6_200_000, t: 1200, period: 2, kind: "other" },
    { w: T0 + 6_230_000, t: 1230, period: 2, by: "p2", kind: "reb" },
];

test("parses the clocks people type", () => {
    assert.equal(parseClock("12:34"), 754);
    assert.equal(parseClock("0:45"), 45);
    assert.equal(parseClock("45.3"), 45);
    assert.equal(parseClock("3:61"), null);
    assert.equal(parseClock("soon"), null);
});

test("fills in the colon for a number pad without one", () => {
    assert.equal(typedClock("1234"), "12:34");
    assert.equal(typedClock("534"), "5:34");
    assert.equal(typedClock("12:3"), "1:23");  // Deleting a digit shifts the rest along.
    assert.equal(typedClock("45"), "45");
    assert.equal(typedClock("12:34.5"), "12:34");
    assert.equal(parseClock(typedClock("2000")), 1200);
});

test("game seconds count from tipoff through overtime", () => {
    assert.equal(gameSeconds(1, 1200), 0);
    assert.equal(gameSeconds(2, 600), 1800);
    assert.equal(gameSeconds(3, 0), 2700);
});

test("the wall clock for a game time runs the clock up to the next play", () => {
    assert.equal(wallclockAt(events, 0), T0);
    assert.equal(wallclockAt(events, 20), T0 + 30_000); // 10 game seconds before the basket
    assert.equal(wallclockAt(events, 60), T0 + 80_000); // the whistle, not the free throw 90s later
    assert.equal(wallclockAt(events, 80), T0 + 190_000); // clock restarted after the stoppage
    assert.equal(wallclockAt(events, 1210), T0 + 6_210_000);
});

test("syncing from the screen's clock works playing and paused", () => {
    const now = T0 + 9_000_000;
    const replay = syncToClock(initialSync({ live: false, tipoff: T0 }, now, 0), events, 1, 1180, now);
    assert.equal(replay.paused, true);
    assert.equal(playhead(replay, now), T0 + 30_000);
    const playing = resume(replay, now);
    assert.equal(playhead(playing, now + 5_000), T0 + 35_000);
    const paused = pause(playing, now + 5_000);
    assert.equal(playhead(paused, now + 60_000), T0 + 35_000);
    assert.equal(playhead(nudge(paused, -5_000, now), now), T0 + 30_000);
});

test("live starts behind the feed and labels its delay", () => {
    const now = T0 + 300_000;
    const sync = initialSync({ live: true, status: { completed: false } }, now, 0);
    assert.equal(sync.mode, "live");
    assert.equal(delayLabel(sync, now, T0 + 200_000), "45s behind live");
    assert.equal(delayLabel({ ...sync, offset: 2_000 }, now, T0 + 200_000), "Live");
});

test("only comments up to the playhead are shown", () => {
    const comments = [{ w: T0 + 40_000, text: "a" }, { w: T0 + 200_000, text: "b" }];
    assert.deepEqual(visibleComments(comments, T0 + 100_000).map((c) => c.text), ["a"]);
    assert.equal(indexAt(events, T0 + 180_000), 3);
    assert.equal(indexAt(events, T0 - 1), -1);
});

test("live, Pivot runs ahead of ESPN's timestamps by the lead it has learned; a replay runs on none", () => {
    const now = T0 + 9_000_000;
    const live = { live: true, status: { completed: false } };
    const start = initialSync(live, now);
    assert.equal(start.lead, DEFAULT_LEAD);
    const matched = syncToClock(start, events, 1, 1180, now);
    assert.equal(playhead(matched, now), T0 + 30_000 + DEFAULT_LEAD);
    // Nudging teaches it: the next clock sync carries the new lead.
    const nudged = nudge(nudge(matched, -5_000, now), -5_000, now);
    assert.equal(learnedLead(nudged), 0);
    assert.equal(playhead(syncToClock(nudged, events, 1, 1180, now), now), T0 + 30_000);
    // A replay's clock sync comes from ESPN's own timestamps, so their lag cancels: no lead, whatever was learned.
    const replay = initialSync({ live: false, tipoff: T0 }, now, 15_000);
    assert.equal(playhead(replay, now), T0);
    assert.equal(playhead(syncToClock(replay, events, 1, 1180, now), now), T0 + 30_000);
});

test("tapping on a basket snaps to the nearest one and learns the shift", () => {
    const now = T0 + 9_000_000;
    const sync = { ...initialSync({ live: false, tipoff: T0 }, now, 0), at: T0 + 32_000 };
    const found = snapToBasket(sync, events, now);
    assert.equal(found.event.t, 30);
    assert.equal(playhead(found.sync, now), T0 + 40_000);
    assert.equal(learnedLead(found.sync), 8_000);
    assert.equal(snapToBasket({ ...sync, at: T0 + 2_000_000 }, events, now), null);
});

test("syncing to a clock reading leans on whether the clock was running", () => {
    // A defensive rebound at 0:30 game time, then (after an unlogged out-of-bounds) a foul at 0:40, 40s later.
    const live = [
        { w: T0, t: 0, period: 1, run: true },
        { w: T0 + 30_000, t: 30, period: 1, kind: "reb", run: true },
        { w: T0 + 70_000, t: 40, period: 1, kind: "foul", run: false },
        { w: T0 + 100_000, t: 50, period: 1, kind: "shot", run: true },
    ];
    assert.equal(wallclockAt(live, 35), T0 + 35_000);
    assert.equal(wallclockAt(live, 45), T0 + 95_000); // after the whistle it holds, then runs up to the next play
});

test("after a clock sync, plays past the clock on your screen wait for it, whatever the lead", () => {
    // Tip at T0; ESPN stamps a miss, rebound and layup (19:32, 19:30, 19:29) a second apart, 28s after the tip.
    const tip = [
        { w: T0, t: 0, period: 1 },
        { w: T0 + 1_000, t: 2, period: 1, run: true },
        { w: T0 + 28_000, t: 28, period: 1, kind: "shot" },
        { w: T0 + 30_000, t: 30, period: 1, kind: "reb" },
        { w: T0 + 31_000, t: 31, period: 1, kind: "shot", made: true, value: 2 },
    ];
    const comments = [{ w: T0 + 31_000, t: 31, text: "layup" }];
    const now = T0 + 9_000_000;
    // Live with a lead of 15s (the most it can learn): synced at 19:57, the playhead is already near the miss's stamp.
    const sync = syncToClock(initialSync({ live: true, status: { completed: false } }, now, 60_000), tip, 1, 1197, now);
    assert.equal(sync.lead, MAX_LEAD);
    const at = (seconds) => indexAt(tip, playhead(sync, now + seconds * 1000), revealLimit(sync, now + seconds * 1000));
    assert.equal(at(2), 1);    // 2s later: the stamps say the miss is in, but your clock reads 19:55
    assert.equal(at(25), 2);   // 19:32 on your clock: the miss
    assert.equal(at(28), 4);   // 19:29: the layup
    assert.equal(visibleComments(comments, playhead(sync, now + 5_000), revealLimit(sync, now + 5_000)).length, 0);
    // The guard holds a play only so long past its stamp, so a stray clock value can't hide the rest of the game.
    assert.equal(indexAt(tip, T0 + 28_000 + MAX_HOLD, 0), 2);
    // Before any match there's no guard.
    assert.equal(revealLimit(initialSync({ live: false, tipoff: T0 }, now), now), Infinity);
});

test("a nudge before you've matched fixes your stream's delay, not ESPN's lag", () => {
    const now = T0 + 300_000;
    const live = initialSync({ live: true, status: { completed: false } }, now, DEFAULT_LEAD);
    const nudged = nudge(nudge(nudge(live, 5_000, now), 5_000, now), 5_000, now);
    assert.equal(playhead(nudged, now), playhead(live, now) + 15_000);
    assert.equal(learnedLead(nudged), DEFAULT_LEAD);
    const matched = syncToClock(nudged, events, 1, 1180, now);
    assert.equal(learnedLead(nudge(matched, 5_000, now)), DEFAULT_LEAD + 5_000);
});

test("the keys to the game show before tipoff, wherever the playhead is", () => {
    const comments = [{ w: T0, t: 0, pregame: true, text: "keys" }, { w: T0, t: 0, text: "tip" }];
    assert.deepEqual(visibleComments(comments, T0 - 60_000).map((c) => c.text), ["keys"]);
    assert.deepEqual(visibleComments(comments, T0 - 60_000, -5).map((c) => c.text), ["keys"]);
});

test("locked to the TV's video, Pivot pauses, skips and rewinds with it", () => {
    const now = T0 + 9_000_000;
    const video = { package: "tv.app", position: 600_000, speed: 1, at: now };
    // Synced to 19:40 (20s in) while the video is 10 minutes in.
    const synced = syncToClock(initialSync({ live: false, tipoff: T0 }, now), events, 1, 1180, now);
    const locked = lockToVideo(synced, video, now);
    assert.ok(following(locked, video));
    assert.equal(playhead(locked, now + 4_000, video), T0 + 34_000);  // plays along
    const paused = { ...video, position: 602_000, speed: 0, at: now + 2_000 };
    assert.equal(playhead(locked, now + 60_000, paused), T0 + 32_000);  // the video paused at 2s: so does Pivot
    const back = { ...video, position: 590_000, at: now + 5_000 };
    assert.equal(playhead(locked, now + 5_000, back), T0 + 20_000);  // rewound 15s
    assert.equal(revealLimit(locked, now + 5_000, back), 10);  // the clock guard moves with it (10s before the sync)
    assert.equal(playhead(locked, now + 9_999, null), T0 + 30_000);  // no video: hold where it was locked
    assert.ok(!following(locked, { ...video, package: "other.app" }));
    // The controls work on a plain timer at the same moment, playing or paused like the video.
    const controls = unlockVideo(locked, paused, now + 60_000);
    assert.equal(controls.lock, undefined);
    assert.deepEqual([controls.paused, playhead(controls, now + 90_000)], [true, T0 + 32_000]);
    assert.equal(playhead(lockToVideo(nudge(controls, 5_000, now + 60_000), paused, now + 60_000), now + 60_000, paused), T0 + 37_000);
    assert.equal(delayLabel(locked, now, null, video), "Following your TV");
});
