/**
 * The API, without a server: the static site's stand-in for every request the TV and phone apps make.
 *
 * Published answers (utility/static_site.py) are read from the site's ``data/`` files, and anything live comes
 * straight from ESPN on the device:
 *
 * - ``/games/day`` and ``/games/:id`` near today pick up live scores and status from ESPN's scoreboard.
 * - ``/games/:id/live`` is built from ESPN's game summary (espn.js), as the API builds it.
 * - ``/games/:id/win-probability`` runs the win-probability model here (winProbability.js) on that summary and the
 *   published pregame forecast.
 * - ``/espn/status`` reports a new "update" every 20 seconds, so the apps' existing live refresh (tv/live.js) keeps
 *   everything current without a server telling it when.
 *
 * Anything that needs a server (Watch with Pivot, Open on TV, settings) answers "not available", and the apps hide it.
 */
import { arizonaToday } from "../lib/timepoint";
import { mergeDay, applyScoreboard, readScoreboard, scoreboardUrl, summaryUrl, gameCenter } from "./espn";
import { gameIdOf, staticFile } from "./paths";
import { seriesFromSummary } from "./winProbability";

export const STATIC_SITE = import.meta.env?.VITE_STATIC === "1";
const DATA = `${(import.meta.env?.BASE_URL || "/").replace(/\/?$/, "/")}data/`;
const TICK_MS = 20000;   // How often live views refresh (ESPN's feeds cache for about 10 seconds).
const LIVE_MS = 10000;

class NotAvailable extends Error {
    constructor(path) { super(`Not available without a server (${path})`); this.status = 404; }
}

async function json(url, { optional = false } = {}) {
    const response = await fetch(url);
    if (response.status === 404 && optional) return null;
    if (!response.ok) throw new Error(`Couldn’t load ${url.replace(DATA, "")} (${response.status})`);
    return response.json();
}

// Short-lived caches for ESPN, shared by everything on screen.
const espnCache = new Map();
function cached(key, ms, load) {
    const hit = espnCache.get(key);
    if (hit && Date.now() - hit.at < ms) return hit.value;
    const value = load().catch((error) => { espnCache.delete(key); throw error; });
    espnCache.set(key, { at: Date.now(), value });
    return value;
}

const addDays = (day, count) => {
    const date = new Date(`${day}T12:00:00Z`);
    date.setUTCDate(date.getUTCDate() + count);
    return date.toISOString().slice(0, 10);
};
const nearToday = (day) => Math.abs((Date.parse(`${day}T12:00:00Z`) - Date.parse(`${arizonaToday()}T12:00:00Z`)) / 86400000) <= 1;

/**
 * ESPN's scoreboard events for ``day``, and the next day's too when one of ``wanted`` (ESPN event IDs) isn't on it:
 * a late tip in Arizona is the next day on ESPN's Eastern calendar.
 */
async function scoreboard(day, wanted = []) {
    const load = (date) => cached(`scoreboard:${date}`, LIVE_MS, () => json(scoreboardUrl(date)).then(readScoreboard));
    const today = await load(day);
    if (wanted.every((id) => !id || today[String(id)])) return today;
    return { ...await load(addDays(day, 1)).catch(() => ({})), ...today };
}

const eventIds = (day) => [...(day.in_progress || []), ...(day.scheduled || []), ...(day.games || [])].map((game) => game.broadcast_source_event_id);

const summary = (eventId) => cached(`summary:${eventId}`, LIVE_MS, () => json(summaryUrl(eventId)));

async function gameFile(gameid) {
    const data = await json(DATA + staticFile(`/games/${encodeURIComponent(gameid)}`), { optional: true });
    if (!data?.game) throw new NotAvailable(`/games/${gameid}`);
    return data;
}

const EMPTY_DAY = (date) => ({ date, games: [], in_progress: [], scheduled: [] });

/** The answer the API would give for ``path`` and ``params``. */
export async function staticGet(path, params = {}) {
    if (path === "/espn/status") {
        // A new "update" every 30 seconds: the apps then refetch what's live (scores, plays, win probability).
        return { succeeded: true, last_completed_at: String(Math.floor(Date.now() / TICK_MS)) };
    }
    if (path === "/games/day") {
        const day = await json(DATA + staticFile(path, params), { optional: true }) || EMPTY_DAY(params.date);
        if (!nearToday(params.date)) return day;
        try { return mergeDay(day, await scoreboard(params.date, eventIds(day))); } catch { return day; }
    }
    const gameid = gameIdOf(path);
    if (gameid && path.endsWith("/live")) {
        const { game } = await gameFile(gameid);
        const eventId = game.broadcast_source_event_id;
        if (!eventId) return { center: null, reason: "no ESPN event is linked to this game" };
        try {
            return { center: gameCenter(await summary(eventId), game, eventId), reason: null };
        } catch {
            return { center: null, reason: "ESPN’s game feed didn’t answer" };
        }
    }
    if (gameid && path.endsWith("/win-probability")) {
        const [{ game }, prediction] = await Promise.all([gameFile(gameid), json(DATA + staticFile(`/games/${encodeURIComponent(gameid)}/prediction`), { optional: true })]);
        if (!prediction?.prediction) return { series: null, reason: "no pregame forecast is on file for this game" };
        if (!game.broadcast_source_event_id) return { series: null, reason: "no ESPN event is linked to this game" };
        try {
            const series = seriesFromSummary(await summary(game.broadcast_source_event_id), game, prediction.prediction);
            return series ? { series: { ...series, espn_event_id: String(game.broadcast_source_event_id) }, reason: null } : { series: null, reason: "not enough play-by-play to chart" };
        } catch {
            return { series: null, reason: "ESPN’s game feed didn’t answer" };
        }
    }
    if (gameid && !path.endsWith("/prediction")) {
        const data = await gameFile(gameid);
        if (!nearToday(String(data.game.date).slice(0, 10))) return data;
        try { return { ...data, game: applyScoreboard(data.game, await scoreboard(String(data.game.date).slice(0, 10), [data.game.broadcast_source_event_id])) }; } catch { return data; }
    }
    const file = staticFile(path, params);
    if (!file) throw new NotAvailable(path);
    const data = await json(DATA + file, { optional: true });
    if (data == null) throw new NotAvailable(path);
    return data;
}
