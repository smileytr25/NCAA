/**
 * Watch with Pivot: map your playback position to a moment in the game.
 *
 * The feed (``/games/:id/pivot-live``) is a list of plays, each with ``w`` (wall-clock ms, when it happened) and
 * ``t`` (game seconds since tipoff). The sync state says which wall-clock moment your video is showing:
 *
 *   playing: playhead = now - offset   (live: offset is your stream's delay; replay: now - the moment on screen)
 *   paused:  playhead = at
 *
 * Syncing from the game clock you see ("12:34, 2nd half") finds the wall-clock moment the real clock read that,
 * so the same control works live and on a replay, and never needs to show a play you haven't seen.
 */

export const HALF = 1200;
export const OVERTIME = 300;
export const DEFAULT_LIVE_DELAY = 45_000; // Streams usually trail the arena by 30 to 60 seconds.
// ESPN stamps a play when the scorer logs it, several seconds after it happens on screen. Pivot runs this far ahead
// of the timestamps; every correction you make (a basket tap, a nudge) teaches it your number for next time.
export const DEFAULT_LEAD = 10_000;
// Scorers log within seconds; a bigger "lead" is a stream-delay fix or a skip mistaken for ESPN's lag, and it would
// show plays before they happen on your screen.
export const MAX_LEAD = 15_000;
export const LEAD_KEY = "pivot-lead";
export const SNAP_WINDOW = 45_000;
// The longest the clock-speed guard (``revealLimit``) holds back a play whose timestamp has passed, so one stray
// clock value in the feed can't hide the plays after it.
export const MAX_HOLD = 30_000;

export function periodEnd(period) {
    return period <= 2 ? period * HALF : 2 * HALF + (period - 2) * OVERTIME;
}

export function periodLength(period) {
    return period <= 2 ? HALF : OVERTIME;
}

/** Game seconds since tipoff with ``left`` seconds on the clock in ``period``. */
export function gameSeconds(period, left) {
    return periodEnd(period) - Math.min(Math.max(0, left), periodLength(period));
}

export function periodOf(t) {
    if (t <= HALF) return 1;
    if (t <= 2 * HALF) return 2;
    return 2 + Math.ceil((t - 2 * HALF) / OVERTIME);
}

export function periodName(period) {
    if (period === 1) return "1st half";
    if (period === 2) return "2nd half";
    return period === 3 ? "OT" : `${period - 2}OT`;
}

export function clockText(seconds) {
    const s = Math.max(0, Math.round(seconds));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** "12:34" -> 754, "0:45" or "45" or "45.3" -> 45; null when it isn't a clock. */
export function parseClock(text) {
    const value = String(text ?? "").trim();
    let match = /^(\d{1,2}):([0-5]\d)(?:\.\d)?$/.exec(value);
    if (match) return Number(match[1]) * 60 + Number(match[2]);
    match = /^(\d{1,2})(?:\.\d)?$/.exec(value);
    return match ? Number(match[1]) : null;
}

/** The clock as someone types it on a number pad with no colon: digits only, the colon filled in before the last two
 * ("1234" → "12:34", "534" → "5:34"). Typing a colon yourself works the same; anything past four digits is dropped. */
export function typedClock(text) {
    const digits = String(text ?? "").replace(/\D/g, "").slice(0, 4);
    return digits.length > 2 ? `${digits.slice(0, -2)}:${digits.slice(-2)}` : digits;
}

/** Whether a play (or comment) at ``item`` has reached the playhead ``wall``, within game-clock ``limit``. Pregame
 * comments (the keys to the game) have nothing to give away: they're always there. */
function reached(item, wall, limit) {
    if (item.pregame) return true;
    return item.w <= wall && (item.t === undefined || item.t <= limit || wall - item.w >= MAX_HOLD);
}

/**
 * Index of the last event at or before wall-clock ``wall``; -1 before the first. With ``limit`` (see
 * ``revealLimit``), plays later on the game clock than your screen can be showing wait for it, however ESPN
 * stamped them.
 */
export function indexAt(events, wall, limit = Infinity) {
    let lo = 0, hi = events.length - 1, found = -1;
    while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (events[mid].w <= wall) { found = mid; lo = mid + 1; } else hi = mid - 1;
    }
    while (found >= 0 && !reached(events[found], wall, limit)) found -= 1;
    return found;
}

/**
 * The wall-clock moment the game clock read ``t`` game seconds. Between two plays the clock runs at real speed:
 * after a live-ball play (``run``: a miss, rebound, steal) it runs on from that play and any unlogged stop comes
 * later; after a whistle it stays stopped as long as it can and runs up to the next play.
 */
export function wallclockAt(events, t) {
    if (!events.length) return null;
    const next = events.findIndex((event) => event.t >= t);
    if (next === -1) {
        const last = events.at(-1);
        return last.w + (t - last.t) * 1000;
    }
    const after = events[next];
    if (next === 0) return after.w - (after.t - t) * 1000;
    const before = events[next - 1];
    if (before.run) return Math.min(after.w, before.w + (t - before.t) * 1000);
    return Math.max(before.w, after.w - (after.t - t) * 1000);
}

// --- sync state ------------------------------------------------------------------------------------------------

const clampLead = (ms) => Math.max(-MAX_LEAD, Math.min(MAX_LEAD, Math.round(ms)));

/**
 * ``lead`` is applied at the last sync; ``correction`` is what you've adjusted by hand since. Corrections teach the
 * lead only after you've matched Pivot to your screen (a clock sync or a basket tap): before that, a nudge is fixing
 * your stream's delay, not ESPN's lag.
 */
export function learnedLead(sync) {
    return clampLead((sync?.lead ?? 0) + (sync?.anchor ? sync?.correction ?? 0 : 0));
}

/**
 * The latest game time (seconds since tipoff) your screen can be showing. The game clock never runs faster than
 * real time, so from the last moment you matched (``anchor``: game time ``t`` at playhead ``wall``) it has run at
 * most as long as the playhead has. When ESPN pushes several plays at once, or Pivot's lead runs ahead, a play
 * whose clock your screen hasn't reached yet waits for it. Infinity before any match.
 */
export function revealLimit(sync, now, video = null) {
    if (!sync?.anchor) return Infinity;
    return sync.anchor.t + (playhead(sync, now, video) - sync.anchor.wall) / 1000;
}

/**
 * A replay runs on no lead: a clock sync finds the moment from ESPN's own timestamps, so their lag cancels out. (A
 * learned lead there only soaked up the video's drift, and showed plays early.) Live, the lead covers how long
 * ESPN takes to log a play after the arena sees it.
 */
export function initialSync(feed, now, lead = DEFAULT_LEAD) {
    const live = feed?.live && !feed?.status?.completed;
    lead = clampLead(lead);
    if (live) return { mode: "live", paused: false, offset: DEFAULT_LIVE_DELAY - lead, at: null, synced: false, lead, correction: 0 };
    const tip = feed?.tipoff ?? now;
    return { mode: "replay", paused: true, offset: now - tip, at: tip, synced: false, lead: 0, correction: 0 };
}

// --- following the TV's video -------------------------------------------------------------------------------------
// ``video`` is the TV player's state (``/api/tv/playback``): ``position`` ms into the video as of ``at`` (the
// server's clock), running at ``speed`` (0 paused). A sync with a ``lock`` (the video at ``pos`` was the game at
// ``head``) follows the video: pause, buffer, rewind or skip it, and Pivot goes with it.

/** The video's position at ``now``. */
export function videoPosition(video, now) {
    return video.position + (video.speed || 0) * (now - video.at);
}

/** Whether ``sync`` is following ``video`` (locked to it, and it's the same app). */
export function following(sync, video) {
    return Boolean(sync?.lock && video && video.package === sync.lock.package);
}

/** Lock ``sync`` to the video from ``now``: the playhead it has now goes with the video's position now. */
export function lockToVideo(sync, video, now) {
    if (!video) return sync;
    const head = playhead(sync, now, video);
    return { ...sync, lock: { package: video.package, pos: videoPosition(video, now), head } };
}

/** The same moment as a plain timer sync, playing or paused like the video (the controls work on these). */
export function unlockVideo(sync, video, now) {
    if (!sync?.lock) return sync;
    const head = playhead(sync, now, video);
    const rest = { ...sync };
    delete rest.lock;
    return following(sync, video) && video.speed ? { ...rest, paused: false, offset: now - head } : { ...rest, paused: true, at: head };
}

export function playhead(sync, now, video = null) {
    if (following(sync, video)) return sync.lock.head + videoPosition(video, now) - sync.lock.pos;
    if (sync.lock) return sync.lock.head;  // Locked, but the video's gone: hold where it was.
    return sync.paused ? sync.at : now - sync.offset;
}

export function pause(sync, now) {
    return sync.paused ? sync : { ...sync, paused: true, at: playhead(sync, now) };
}

export function resume(sync, now) {
    return sync.paused ? { ...sync, paused: false, offset: now - sync.at } : sync;
}

/** Put the playhead at wall-clock ``wall``, keeping play/pause as it is. */
export function seek(sync, wall, now, synced = true) {
    return sync.paused ? { ...sync, at: wall, synced } : { ...sync, offset: now - wall, synced };
}

export function nudge(sync, ms, now) {
    return { ...seek(sync, playhead(sync, now) + ms, now, sync.synced), correction: (sync.correction ?? 0) + ms };
}

/** Sync to the clock on your screen: ``period`` and ``left`` seconds, plus (live) the lead you've taught Pivot. */
export function syncToClock(sync, events, period, left, now) {
    const t = gameSeconds(period, left);
    const wall = wallclockAt(events, t);
    if (wall === null) return sync;
    const lead = sync.mode === "live" ? learnedLead(sync) : 0;
    return { ...seek(sync, wall + lead, now), lead, correction: 0, anchor: { t, wall: wall + lead } };
}

/**
 * "I just saw a basket": snap to the made basket nearest the playhead (within ``SNAP_WINDOW``), wherever ESPN's
 * timestamp for it landed. Returns ``{ sync, event }``, or ``null`` when no basket is close enough.
 */
export function snapToBasket(sync, events, now) {
    const head = playhead(sync, now);
    let best = null;
    for (const event of events) {
        if (!(event.made && event.value > 0) || Math.abs(event.w - head) > SNAP_WINDOW) continue;
        if (!best || Math.abs(event.w - head) < Math.abs(best.w - head)) best = event;
    }
    if (!best) return null;
    const shift = best.w - head;
    const correction = (sync.anchor ? sync.correction ?? 0 : 0) + shift;
    return { event: best, sync: { ...seek(sync, best.w, now), correction, anchor: { t: best.t, wall: best.w } } };
}

/** Live and playing, with the playhead within a few seconds of the newest play: nothing to wait for. */
export function delayLabel(sync, now, latest, video = null) {
    if (following(sync, video)) return video.speed ? "Following your TV" : "Paused on your TV";
    if (sync.mode !== "live") return sync.paused ? "Paused" : "Replay";
    if (sync.paused) return "Paused";
    const behind = Math.round(sync.offset / 1000);
    if (latest && now - sync.offset >= latest && behind < 5) return "Live";
    return `${behind}s behind live`;
}

// --- what has happened by the playhead -------------------------------------------------------------------------

export function visibleComments(comments, wall, limit = Infinity) {
    return (comments || []).filter((comment) => reached(comment, wall, limit));
}

export function storageKey(gameid) {
    return `pivot-sync:${gameid}`;
}
