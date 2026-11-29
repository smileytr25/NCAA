import test from "node:test";
import assert from "node:assert/strict";
import { boxScore, snapshotAt, teamStats } from "./pivotStats.js";

const roster = { r1: { name: "Ray One", short: "R. One", side: "away" }, r2: { name: "Sam Two", side: "away" }, h1: { name: "Hal One", side: "home" } };
let id = 0;
const play = (fields) => ({ id: String((id += 1)), period: 1, clock: "19:00", text: "play", value: 0, made: false, ...fields });
// Away scores 2 then a three; home turns it over, away scores off it; a miss, an offensive board and a put-back;
// home's 7th foul; home scores at the rim and takes the lead with an and-one free throw.
const events = [
    play({ t: 0, kind: "other", a: 0, h: 0 }),
    play({ t: 20, kind: "shot", side: "away", by: "r1", made: true, value: 2, a: 2, h: 0, ast: "r2" }),
    play({ t: 40, kind: "shot", side: "away", by: "r2", made: true, value: 3, three: true, a: 5, h: 0 }),
    play({ t: 50, kind: "to", side: "home", by: "h1", a: 5, h: 0 }),
    play({ t: 55, kind: "shot", side: "away", by: "r1", made: true, value: 2, rim: true, pot: 2, a: 7, h: 0 }),
    play({ t: 70, kind: "shot", side: "home", by: "h1", a: 7, h: 0 }),
    play({ t: 72, kind: "reb", side: "home", by: "h1", oreb: true, a: 7, h: 0 }),
    play({ t: 74, kind: "sub", side: "home", text: "X subbing in for Home", a: 7, h: 0 }),
    play({ t: 75, kind: "foul", side: "home", by: "h1", tf: 7, a: 7, h: 0 }),
    play({ t: 90, kind: "shot", side: "home", by: "h1", made: true, value: 2, rim: true, sc: 2, a: 7, h: 2, p: 0.6 }),
    play({ t: 90, kind: "ft", side: "home", by: "h1", made: true, value: 1, sc: 1, a: 7, h: 3, p: 0.58 }),
];

test("team totals count only through the playhead", () => {
    const early = teamStats(events, 2);
    assert.equal(early.teams.away.pts, 5);
    assert.equal(early.teams.home.to, 0);
    const all = teamStats(events, events.length - 1);
    const { away, home } = all.teams;
    assert.deepEqual([away.fgm, away.fga, away.tpm, away.tpa, away.ast], [3, 3, 1, 1, 1]);
    assert.deepEqual([home.fgm, home.fga, home.ftm, home.fta, home.oreb, home.to, home.pf], [1, 2, 1, 1, 1, 1, 1]);
    assert.equal(away.pot, 2);
    assert.equal(home.sc, 3);
    assert.equal(away.rim, 2);
    assert.equal(home.fouls, 7);
    assert.equal(away.bonus, "bonus"); // home's 7th foul puts away in the bonus
    assert.equal(away.largest, 7);
    assert.equal(away.efg, (3 + 0.5) / 3);
    assert.deepEqual(teamStats(events, 4).run, { side: "away", points: 7 }); // the 7-0 start
    assert.equal(all.run, null); // home's three points ended it
});

test("lead changes, ties and time leading", () => {
    const seq = [
        play({ t: 0, kind: "other", a: 0, h: 0 }),
        play({ t: 60, kind: "shot", side: "away", made: true, value: 2, a: 2, h: 0 }),
        play({ t: 120, kind: "shot", side: "home", made: true, value: 2, a: 2, h: 2 }),
        play({ t: 150, kind: "shot", side: "home", made: true, value: 3, a: 2, h: 5 }),
        play({ t: 300, kind: "shot", side: "away", made: true, value: 2, a: 4, h: 5 }),
    ];
    const stats = teamStats(seq, seq.length - 1);
    assert.equal(stats.lead.ties, 1);
    assert.equal(stats.lead.changes, 1);
    assert.equal(stats.teams.away.led, 60);
    assert.equal(stats.teams.home.led, 150);
    assert.equal(stats.teams.home.largest, 3);
});

test("the box score lists players by points, with shooting lines", () => {
    const box = boxScore(events, events.length - 1, roster);
    assert.deepEqual(box.away.map((row) => [row.name, row.pts, row.fgm, row.fga, row.ast]), [["Ray One", 4, 2, 2, 0], ["Sam Two", 3, 1, 1, 1]]);
    assert.deepEqual(box.home.map((row) => [row.pts, row.reb, row.oreb, row.to, row.pf, row.ftm]), [[3, 1, 1, 1, 1, 1]]);
});

test("the analytics snapshot is the latest at or before the playhead", () => {
    const feed = { events, snapshots: [{ id: events[2].id, n: 1 }, { id: events[8].id, n: 2 }] };
    assert.equal(snapshotAt(feed, 1), null);
    assert.equal(snapshotAt(feed, 5).n, 1);
    assert.equal(snapshotAt(feed, 8).n, 2);
});
