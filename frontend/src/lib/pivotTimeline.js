/**
 * Watch with Pivot: one timeline of plays and Pivot's comments, newest first, through your point in the game.
 *
 * Every play carries a short running-stats line computed from the plays before it: the scorer's points and shooting
 * (with season average when known), the fouler's count and the team's toward the bonus, turnover and offensive
 * rebound tallies. Comments sit right under the play that triggered them.
 */
import { BONUS, DOUBLE_BONUS } from "./pivotStats.js";

const blankPlayer = () => ({ pts: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, reb: 0, ast: 0, pf: 0, to: 0, stl: 0, blk: 0 });
const blankTeam = () => ({ tpm: 0, tpa: 0, to: 0, oreb: 0, fouls: 0 });

export const FILTERS = [["all", "Everything"], ["key", "Key plays"], ["pivot", "Pivot only"]];

function nameOf(roster, id) {
    const person = roster?.[id];
    return person ? person.short || person.name : null;
}

/** The context line for one play, from tallies that already include it. */
function contextFor(event, player, team, roster, season) {
    const who = event.by ? nameOf(roster, event.by) : null;
    const avg = event.by ? season?.players?.[event.by] : null;
    if (event.kind === "shot" && who && player) {
        const line = `${who}: ${player.pts} pts, ${player.fgm}-${player.fga} FG${player.tpa ? `, ${player.tpm}-${player.tpa} 3PT` : ""}`;
        return avg && avg.games >= 2 ? `${line} · avg ${avg.ppg}` : line;
    }
    if (event.kind === "ft" && who && player && event.made) return `${who}: ${player.pts} pts, ${player.ftm}-${player.fta} FT`;
    if (event.kind === "foul" && team) {
        const bonus = team.fouls >= DOUBLE_BONUS ? " · double bonus" : team.fouls >= BONUS ? " · bonus" : "";
        return `${who ? `${who}: ${player.pf} foul${player.pf === 1 ? "" : "s"} · ` : ""}team foul ${team.fouls} this half${bonus}`;
    }
    if (event.kind === "to" && team) return `Turnover ${team.to} for the team${who && player.to > 1 ? ` · ${player.to} by ${who}` : ""}`;
    if (event.kind === "reb" && event.oreb && team) return `Offensive rebound ${team.oreb}${who && player.reb > 1 ? ` · ${who} has ${player.reb} boards` : ""}`;
    if (event.kind === "stl" && who) return `${who}: ${player.stl} steal${player.stl === 1 ? "" : "s"}`;
    if (event.kind === "blk" && who) return `${who}: ${player.blk} block${player.blk === 1 ? "" : "s"}`;
    return null;
}

const KEY_KINDS = new Set(["to", "stl", "blk", "timeout", "period_end"]);

/** Who a substitution moves, and which way: ``{ who, way: "in" | "out" }``. */
function subOf(event, roster) {
    const text = String(event.text || "");
    const way = /subbing out|leaves|to the bench/i.test(text) ? "out" : "in";
    const who = nameOf(roster, event.by) || text.split(/ (subbing|enters|leaves|goes)/i)[0].trim() || "A player";
    return { who, way };
}

/** One row for the substitutions made together at one stoppage: per team, who came in and who went out. */
function subsRow(batch, roster) {
    const teams = {};
    for (const event of batch) {
        const { who, way } = subOf(event, roster);
        const side = event.side || "other";
        (teams[side] ||= { in: [], out: [] })[way].push(who);
    }
    const first = batch[0];
    return { type: "subs", id: `subs-${first.id}`, ids: batch.map((event) => event.id), kind: "subs", period: first.period, clock: first.clock, teams };
}

/** ``[{type: "play", ...} | {type: "comment", ...}]`` newest first. */
export function buildTimeline(events, upto, comments, roster, season, filter = "all") {
    const players = {}, teams = { away: blankTeam(), home: blankTeam() };
    let half = 1, previousP = null;
    const plays = [];
    // Substitutions logged together (one stoppage) become one row.
    let subs = [];
    const flushSubs = () => { if (subs.length) plays.push(subsRow(subs, roster)); subs = []; };
    for (let i = 0; i <= upto && i < events.length; i += 1) {
        const event = events[i];
        const eventHalf = event.period === 1 ? 1 : 2;
        if (eventHalf !== half) { half = eventHalf; teams.away.fouls = 0; teams.home.fouls = 0; }
        const player = event.by ? (players[event.by] ||= blankPlayer()) : null;
        const team = event.side ? teams[event.side] : null;
        if (event.ast) (players[event.ast] ||= blankPlayer()).ast += 1;
        if (event.kind === "shot") {
            if (player) { player.fga += 1; if (event.three) player.tpa += 1; }
            if (team && event.three) team.tpa += 1;
            if (event.made) {
                if (player) { player.fgm += 1; player.pts += event.value; if (event.three) player.tpm += 1; }
                if (team && event.three) team.tpm += 1;
            }
        } else if (event.kind === "ft" && player) {
            player.fta += 1;
            if (event.made) { player.ftm += 1; player.pts += event.value || 1; }
        } else if (event.kind === "reb") {
            if (player) player.reb += 1;
            if (team && event.oreb) team.oreb += 1;
        } else if (event.kind === "foul") {
            if (player) player.pf += 1;
            if (team) team.fouls = event.tf ?? team.fouls + 1;
        } else if (event.kind === "to") {
            if (player) player.to += 1;
            if (team) team.to += 1;
        } else if (event.kind === "stl" && player) player.stl += 1;
        else if (event.kind === "blk" && player) player.blk += 1;
        const move = event.p != null && previousP != null ? event.p - previousP : 0;
        if (event.p != null) previousP = event.p;
        if (event.kind === "sub") {
            if (subs.length && (subs[0].clock !== event.clock || subs[0].period !== event.period)) flushSubs();
            subs.push(event);
            continue;
        }
        flushSubs();
        const scoring = Boolean(event.made && event.value > 0);
        plays.push({ type: "play", ...event, scoring, move, context: contextFor(event, player, team, roster, season) });
    }
    flushSubs();
    const byPlay = {}, pregame = [];
    // Pregame comments (the keys) open the feed whether or not the tip has been reached: oldest, so last here.
    for (const comment of comments || []) (comment.pregame ? pregame : (byPlay[comment.play] ||= [])).push({ type: "comment", ...comment });
    const out = [];
    for (let i = plays.length - 1; i >= 0; i -= 1) {
        const play = plays[i];
        const attached = (play.ids || [play.id]).flatMap((id) => byPlay[id] || []);
        // Substitutions show only under Everything (and their comments, if any, under Key plays and Pivot only).
        const keep = filter === "all" || (filter === "key" && play.type !== "subs" && (play.scoring || KEY_KINDS.has(play.kind) || attached.length));
        // Newest first: the play's comments read right after the play that caused them, so they come first here.
        out.push(...attached.slice().reverse());
        if (keep && filter !== "pivot") out.push(play);
    }
    out.push(...pregame.slice().reverse());
    return out;
}
