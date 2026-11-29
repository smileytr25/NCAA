import test from "node:test";
import assert from "node:assert/strict";
import { conferenceOrder, dayLabel, stillToCome, steadyFeatured, dayStrip, featuredGame, gamePhase, latestAwayChance, leader, networks, statusText } from "./tvGames.js";

const live = { espn_status_state: "in", score_status: "in_progress", espn_status_period: 2, espn_status_display_clock: "3:11", away_points: 70, home_points: 72, away_kenpom_rank: 40, home_kenpom_rank: 60 };
const final = { espn_status_state: "post", score_status: "final", espn_status_period: 3, away_points: 80, home_points: 77 };
const upcoming = { espn_status_state: "pre", espn_scheduled_at: "2026-11-29T01:30:00+00:00" };

test("phases", () => {
    assert.equal(gamePhase(live), "live");
    assert.equal(gamePhase(final), "final");
    assert.equal(gamePhase(upcoming), "upcoming");
});

test("status text", () => {
    assert.equal(statusText(live), "2nd half · 3:11 left");
    assert.equal(statusText(final), "Final/OT");
    assert.equal(statusText({ ...final, espn_status_period: 2 }), "Final");
    assert.match(statusText(upcoming), /6:30 PM/);
    assert.equal(statusText({ espn_status_state: "pre" }), "");  // No time listed: say nothing.
});

test("leader and networks", () => {
    assert.equal(leader(live), "home");
    assert.equal(leader(final), "away");
    assert.equal(leader(upcoming), null);
    assert.equal(networks({ watch: { broadcasts: [{ name: "ESPN+" }, { name: "ACCNX" }, { name: "ESPN+" }] } }), "ESPN+ · ACCNX");
    assert.equal(networks({}), "");
});

test("featured game prefers the best live game, then the next marquee tip", () => {
    const better = { ...live, away_kenpom_rank: 2, home_kenpom_rank: 5 };
    assert.equal(featuredGame({ live: [live, better], upcoming: [upcoming] }), better);
    const soonBig = { ...upcoming, espn_scheduled_at: "2026-11-29T02:00:00Z", away_kenpom_rank: 1, home_kenpom_rank: 3 };
    assert.equal(featuredGame({ upcoming: [upcoming, soonBig] }), soonBig);
    assert.equal(featuredGame({ finals: [final] }), final);
    assert.equal(featuredGame({}), null);
});

test("day strip and labels", () => {
    const days = dayStrip("2026-11-28", 1, 1);
    assert.deepEqual(days, ["2026-11-27", "2026-11-28", "2026-11-29"]);
    assert.deepEqual(dayLabel("2026-11-28", "2026-11-28"), { top: "Today", bottom: "Nov 28" });
    assert.equal(dayLabel("2026-11-27", "2026-11-28").top, "Yesterday");
    assert.equal(dayLabel("2026-11-25", "2026-11-28").top, "Wed");
    assert.deepEqual(dayStrip("2026-12-31", 0, 1), ["2026-12-31", "2027-01-01"]);
});

test("latest chance", () => {
    assert.equal(latestAwayChance({ points: [{ p: 0.3 }, { p: 0.62 }], pregame: 0.3 }), 0.62);
    assert.equal(latestAwayChance({ points: [], pregame: 0.4 }), 0.4);
    assert.equal(latestAwayChance(null), null);
});

test("conference order puts the majors first", () => {
    assert.deepEqual(conferenceOrder(["WCC", "SEC", "A-10", "ACC", "SEC", null]), ["ACC", "SEC", "A-10", "WCC"]);
});

test("a close live game beats a blowout between similar teams", () => {
    const blowout = { ...live, away_points: 31, home_points: 56, away_kenpom_rank: 300, home_kenpom_rank: 50 };
    const close = { ...live, away_points: 60, home_points: 62, away_kenpom_rank: 150, home_kenpom_rank: 160 };
    assert.equal(featuredGame({ live: [blowout, close] }), close);
});

test("untracked and long-overdue games aren't still to come today", () => {
    const now = Date.parse("2026-11-29T00:01:00Z");
    const soon = { gameid: "soon", espn_scheduled_at: "2026-11-29T01:00:00+00:00" };
    const justTipped = { gameid: "tipped", espn_scheduled_at: "2026-11-29T00:00:00+00:00" };
    const untracked = { gameid: "untracked", espn_scheduled_at: null };
    const overdue = { gameid: "overdue", espn_scheduled_at: "2026-11-28T18:00:00+00:00" };
    const today = { date: "2026-11-28", today: "2026-11-28", now };
    assert.deepEqual(stillToCome([soon, justTipped, untracked, overdue], today).map((game) => game.gameid), ["soon", "tipped"]);
    // A future day keeps everything listed, times or not.
    assert.equal(stillToCome([untracked, soon], { date: "2026-11-30", today: "2026-11-28", now }).length, 2);
});

test("the featured game stays put while it's live", () => {
    const a = { ...live, gameid: "a", away_kenpom_rank: 200, home_kenpom_rank: 200 };
    const b = { ...live, gameid: "b", away_kenpom_rank: 1, home_kenpom_rank: 2 };
    assert.equal(steadyFeatured("a", { live: [a, b] }), a);  // b is better, but a was already up.
    assert.equal(steadyFeatured(null, { live: [a, b] }), b);
    assert.equal(steadyFeatured("a", { live: [b], finals: [a] }), b);  // a ended: pick again.
    const next = { ...upcoming, gameid: "n" };
    assert.equal(steadyFeatured("n", { live: [b], upcoming: [next] }), b);  // Something live beats the wait.
});
