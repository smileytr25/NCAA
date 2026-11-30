/**
 * Watch with Pivot: team and player stats through the plays you've reached (never past your sync point).
 *
 * Every number is a plain count over ``events[0..upto]`` from ``/games/:id/pivot-live``. The server tags each play
 * with what it meant for possessions (``pot`` points off a turnover, ``sc`` second-chance points, ``rim`` a shot at
 * the rim, ``oreb``, ``tf`` the fouling team's count this half), so these sums agree with Pivot's comments.
 */
import { HALF, periodEnd, periodName } from "./pivotSync.js";

// Each team in its own color: the panel sets these per game from the teams' colors (lib/matchupColors).
export const SIDE_COLOR = { away: "var(--viz-away)", home: "var(--viz-home)" };

/** "H2 4:14", "OT 1:02": where a play or comment happened. */
export const stamp = (item) => (item.pregame ? "Pregame" : `${item.period <= 2 ? `H${item.period}` : periodName(item.period)} ${item.clock}`);

export const BONUS = 7;
export const DOUBLE_BONUS = 10;

const blankTeam = () => ({
    pts: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, oreb: 0, dreb: 0, ast: 0, stl: 0, blk: 0, to: 0, pf: 0,
    pot: 0, sc: 0, rim: 0, rimA: 0, fouls: 0, largest: 0, led: 0,
});

const pct = (made, tries) => (tries ? made / tries : null);

/** Team totals, game flow and derived rates through ``events[upto]``. */
export function teamStats(events, upto) {
    const teams = { away: blankTeam(), home: blankTeam() };
    let changes = 0, ties = 0, leader = null, lastLeader = null, lastT = 0, a = 0, h = 0, half = 1;
    const run = { side: null, points: 0 }; // the unanswered run still going
    for (let i = 0; i <= upto && i < events.length; i += 1) {
        const event = events[i];
        const eventHalf = event.period === 1 ? 1 : 2;
        if (eventHalf !== half) { half = eventHalf; teams.away.fouls = 0; teams.home.fouls = 0; }
        // Time each team has led, in game seconds.
        if (leader) teams[leader].led += Math.max(0, event.t - lastT);
        lastT = event.t;
        const team = event.side ? teams[event.side] : null;
        if (team) {
            if (event.kind === "shot") {
                team.fga += 1;
                if (event.three) team.tpa += 1;
                if (event.rim) team.rimA += 1;
                if (event.made) {
                    team.fgm += 1;
                    if (event.three) team.tpm += 1;
                    if (event.rim) team.rim += event.value;
                }
            } else if (event.kind === "ft") {
                team.fta += 1;
                if (event.made) team.ftm += 1;
            } else if (event.kind === "reb") {
                if (event.oreb) team.oreb += 1; else team.dreb += 1;
            } else if (event.kind === "to") team.to += 1;
            else if (event.kind === "stl") team.stl += 1;
            else if (event.kind === "blk") team.blk += 1;
            else if (event.kind === "foul") { team.pf += 1; team.fouls = event.tf ?? team.fouls + 1; }
            if (event.ast) team.ast += 1;
            team.pot += event.pot || 0;
            team.sc += event.sc || 0;
        }
        if (event.a !== a || event.h !== h) {
            const da = event.a - a, dh = event.h - h;
            if (da >= 0 && dh >= 0 && da + dh > 0) {
                const scorer = da > dh ? "away" : "home", points = Math.max(da, dh);
                if (run.side === scorer) run.points += points;
                else { run.side = scorer; run.points = points; }
            }
            a = event.a; h = event.h;
            const now = a === h ? null : a > h ? "away" : "home";
            if (now === null && leader) ties += 1;
            // A lead that swings through a tie still counts as a lead change (as box scores count it).
            if (now && lastLeader && now !== lastLeader) changes += 1;
            if (now) { teams[now].largest = Math.max(teams[now].largest, Math.abs(a - h)); lastLeader = now; }
            leader = now;
        }
    }
    teams.away.pts = a; teams.home.pts = h;
    for (const [side, team] of Object.entries(teams)) {
        const other = teams[side === "away" ? "home" : "away"];
        team.reb = team.oreb + team.dreb;
        team.fgPct = pct(team.fgm, team.fga);
        team.tpPct = pct(team.tpm, team.tpa);
        team.ftPct = pct(team.ftm, team.fta);
        team.efg = team.fga ? (team.fgm + 0.5 * team.tpm) / team.fga : null;
        team.orebPct = team.oreb + other.dreb ? team.oreb / (team.oreb + other.dreb) : null;
        team.poss = team.fga - team.oreb + team.to + 0.475 * team.fta;
        team.ppp = team.poss > 0 ? team.pts / team.poss : null;
        team.toPct = team.poss > 0 ? team.to / team.poss : null;
        team.ftRate = team.fga ? team.fta / team.fga : null;
    }
    for (const side of ["away", "home"]) {
        const opponentFouls = teams[side === "away" ? "home" : "away"].fouls;
        teams[side].bonus = opponentFouls >= DOUBLE_BONUS ? "double" : opponentFouls >= BONUS ? "bonus" : null;
    }
    const possessions = (teams.away.poss + teams.home.poss) / 2;
    const played = upto >= 0 && events[upto] ? events[upto].t : 0;
    return {
        teams, possessions, lead: { changes, ties, leader },
        run: run.side && run.points >= 6 ? run : null,
        // Possessions per 40 minutes, once there's enough game to say.
        pace: played >= 300 ? (possessions / played) * 2 * HALF : null,
        elapsed: played,
        remaining: upto >= 0 && events[upto] ? Math.max(0, periodEnd(Math.max(2, events[upto].period)) - played) : 2 * HALF,
    };
}

/** Each player's line through ``events[upto]``: ``{ away: [...], home: [...] }``, best scorers first. */
export function boxScore(events, upto, roster) {
    const rows = {};
    const row = (id) => (rows[id] ||= { id, pts: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, reb: 0, oreb: 0, ast: 0, stl: 0, blk: 0, to: 0, pf: 0 });
    for (let i = 0; i <= upto && i < events.length; i += 1) {
        const event = events[i];
        if (event.ast) row(event.ast).ast += 1;
        if (!event.by) continue;
        const player = row(event.by);
        if (event.kind === "shot") {
            player.fga += 1;
            if (event.three) player.tpa += 1;
            if (event.made) { player.fgm += 1; if (event.three) player.tpm += 1; player.pts += event.value; }
        } else if (event.kind === "ft") {
            player.fta += 1;
            if (event.made) { player.ftm += 1; player.pts += event.value || 1; }
        } else if (event.kind === "reb") { player.reb += 1; if (event.oreb) player.oreb += 1; }
        else if (event.kind === "stl") player.stl += 1;
        else if (event.kind === "blk") player.blk += 1;
        else if (event.kind === "to") player.to += 1;
        else if (event.kind === "foul") player.pf += 1;
    }
    const out = { away: [], home: [] };
    for (const value of Object.values(rows)) {
        const person = roster?.[value.id];
        if (!person || !out[person.side]) continue;
        out[person.side].push({ ...value, name: person.name, short: person.short, jersey: person.jersey });
    }
    for (const side of ["away", "home"]) out[side].sort((x, y) => y.pts - x.pts || y.reb - x.reb || y.ast - x.ast);
    return out;
}

/** The latest snapshot at or before the play you've reached. */
export function snapshotAt(feed, upto) {
    const position = {};
    feed.events.forEach((event, i) => { position[event.id] = i; });
    let found = null;
    for (const snap of feed.snapshots || []) {
        const at = position[snap.id];
        if (at !== undefined && at <= upto && (!found || at >= found.at)) found = { at, snap };
    }
    return found?.snap || null;
}
