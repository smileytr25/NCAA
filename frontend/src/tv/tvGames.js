/** Game helpers for the TV screens (src/tv): phase, status text, the featured game, and the day strip. */
import { liveGameStatus } from "../lib/liveGameStatus.js";
import { marqueeValue } from "../lib/gameSort.js";
import { formatGameTime } from "../lib/formatters.js";

const hasScore = (game) => game?.away_points != null && game?.home_points != null;

/** "live", "final", or "upcoming". */
export function gamePhase(game) {
    if (!game) return "upcoming";
    if (game.espn_status_state === "in" || game.score_status === "in_progress") return "live";
    if (game.espn_status_state === "post" || game.score_status === "final" || (hasScore(game) && game.espn_status_state !== "pre")) return "final";
    return "upcoming";
}

/** The line under a matchup: "2nd half · 3:11 left", "Final/OT", "7:30 PM MST"; empty when the time isn't known. */
export function statusText(game) {
    const phase = gamePhase(game);
    if (phase === "live") return liveGameStatus({ ...game, score_status: "in_progress" }) || "Live";
    if (phase === "final") {
        const period = Number(game.espn_status_period);
        return period > 3 ? `Final/${period - 2}OT` : period === 3 ? "Final/OT" : "Final";
    }
    if (game.espn_status_name === "STATUS_POSTPONED") return "Postponed";
    if (game.espn_status_name === "STATUS_CANCELED") return "Canceled";
    return game.espn_scheduled_at ? formatGameTime(game.espn_scheduled_at) : "";
}

/** "away" or "home" once a side is ahead (or has won), else null. */
export function leader(game) {
    if (!hasScore(game)) return null;
    const away = Number(game.away_points), home = Number(game.home_points);
    return away === home ? null : away > home ? "away" : "home";
}

/** The networks a game is listed on ("ESPN+ · ACCNX"), or "". */
export function networks(game) {
    return [...new Set((game?.watch?.broadcasts || []).map((item) => item.name).filter(Boolean))].join(" · ");
}

const byMarquee = (games) => [...games].sort((a, b) => marqueeValue(a) - marqueeValue(b));
const byTime = (games) => [...games].sort((a, b) => String(a.espn_scheduled_at || "").localeCompare(String(b.espn_scheduled_at || "")));

/** Live games by how worth watching they are: good teams, and close (each point of margin counts like 3 ranking spots). */
const byDrama = (games) => [...games].sort((a, b) => (marqueeValue(a) + 3 * Math.abs((a.away_points ?? 0) - (a.home_points ?? 0)))
    - (marqueeValue(b) + 3 * Math.abs((b.away_points ?? 0) - (b.home_points ?? 0))));

/** The game the home screen leads with: the best live game, else the best of the next few to tip, else the best final. */
export function featuredGame({ live = [], upcoming = [], finals = [] } = {}) {
    if (live.length) return byDrama(live)[0];
    if (upcoming.length) return byMarquee(byTime(upcoming).slice(0, 6))[0];
    if (finals.length) return byMarquee(finals)[0];
    return null;
}

/** ``count`` ISO dates centered on ``center`` (one per day), for the Games screen's day strip. */
export function dayStrip(center, before = 7, after = 7) {
    const start = new Date(`${center}T12:00:00Z`);
    if (!Number.isFinite(start.getTime())) return [];
    return Array.from({ length: before + after + 1 }, (_, i) => {
        const day = new Date(start);
        day.setUTCDate(start.getUTCDate() + i - before);
        return day.toISOString().slice(0, 10);
    });
}

/** "Today", "Yesterday", "Tomorrow", or "Sat" for a day near ``today``; with the date as a second line. */
export function dayLabel(date, today) {
    const diff = Math.round((Date.parse(`${date}T12:00:00Z`) - Date.parse(`${today}T12:00:00Z`)) / 86400000);
    const named = { 0: "Today", [-1]: "Yesterday", 1: "Tomorrow" }[diff];
    const day = new Date(`${date}T12:00:00Z`);
    const weekday = new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: "UTC" }).format(day);
    const short = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" }).format(day);
    return { top: named || weekday, bottom: short };
}

/** The away team's chance at tipoff (the line's first point, or the series' pregame number). */
export function tipoffAwayChance(series) {
    const value = series?.pregame ?? series?.points?.[0]?.p;
    return Number.isFinite(value) ? value : null;
}

/** The away side's chance to win at the latest point of a win-probability series, or the pregame number. */
export function latestAwayChance(series) {
    const points = series?.points || [];
    const last = points[points.length - 1];
    const value = last?.p ?? series?.pregame;
    return Number.isFinite(value) ? value : null;
}

const MAJOR = ["ACC", "Big 12", "Big East", "Big Ten", "SEC"];

/** Conferences for the Teams screen: the five major ones first, then the rest A to Z. */
export function conferenceOrder(names) {
    const unique = [...new Set(names.filter(Boolean))];
    return [...MAJOR.filter((name) => unique.includes(name)), ...unique.filter((name) => !MAJOR.includes(name)).sort((a, b) => a.localeCompare(b))];
}

/**
 * Games still to come, from a day's "scheduled" list. Games ESPN doesn't track (most against non-Division I schools)
 * have no time and never get a score, so on today or an earlier day they're left out: they've usually been played.
 * The same goes for a timed game more than four hours past tip-off that never reported.
 */
export function stillToCome(scheduled, { date, today, now = Date.now() } = {}) {
    const future = date && today && date > today;
    return (scheduled || []).filter((game) => {
        if (future) return true;
        const tip = Date.parse(game.espn_scheduled_at || "");
        if (!Number.isFinite(tip)) return false;
        return now - tip < 4 * 3600 * 1000;
    });
}

/**
 * The home hero, kept steady: the game already featured stays while it's live (or, with nothing live, while it's
 * still to come), so a score refresh never swaps it; otherwise the best game is picked fresh.
 */
export function steadyFeatured(previousId, { live = [], upcoming = [], finals = [] } = {}) {
    if (previousId) {
        const stillLive = live.find((game) => game.gameid === previousId);
        if (stillLive) return stillLive;
        const stillComing = !live.length && upcoming.find((game) => game.gameid === previousId);
        if (stillComing) return stillComing;
    }
    return featuredGame({ live, upcoming, finals });
}
