import { useEffect, useMemo, useRef, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { CircleDot, Minus, Pause, Play, Plus, RefreshCw, Sparkles, Tv, X } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { Segmented, TeamMark } from "../components/ui";
import { BoxTab, LiveTab, PregameKeys, StatusChips, TeamTab } from "../components/pivot/PivotTabs";
import AnalyticsTab from "../components/pivot/PivotAnalytics";
import { SIDE_COLOR } from "../lib/pivotStats";
import { useTeamColors } from "../context/TeamColorsContext";
import { vizVars } from "../lib/matchupColors";
import { desktopPost, isDesktop } from "../lib/desktop";
import { useTv } from "../lib/streaming";
import { apiLink, sendData } from "../services/apiClient";
import { installTvRemote } from "../lib/tvRemote";
import {
    DEFAULT_LEAD, delayLabel, indexAt, initialSync, LEAD_KEY, learnedLead, nudge, parseClock, typedClock, pause,
    following, lockToVideo, periodName, playhead, resume, revealLimit, snapToBasket, unlockVideo, videoPosition, storageKey, syncToClock, visibleComments,
} from "../lib/pivotSync";

const pct = (p) => (p > 0.995 ? ">99%" : p < 0.005 ? "<1%" : `${Math.round(p * 100)}%`);
const TABS = [["live", "Live"], ["analytics", "Analytics"], ["team", "Team"], ["box", "Box"]];

/** "Tips at 6:30 PM." (or nothing when ESPN has no time). */
function tipText(scheduledAt) {
    const when = scheduledAt ? new Date(scheduledAt) : null;
    if (!when || Number.isNaN(when.getTime())) return "";
    const day = when.toDateString() === new Date().toDateString() ? ""
        : ` ${new Intl.DateTimeFormat("en-US", { weekday: "short", month: "short", day: "numeric" }).format(when)},`;
    return `Tips${day} at ${new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit" }).format(when)}.`;
}

/** The game clock as of the last play you've reached (Pivot doesn't guess at the clock between plays). */
function lastPlayClock(event) {
    if (!event) return { text: "Before tipoff", period: 1, left: 1200 };
    const left = parseClock(event.clock) ?? 0;
    if (event.kind === "period_end") {
        return { text: event.period === 1 ? "Halftime" : `End of ${periodName(event.period)}`, period: event.period, left: 0 };
    }
    return { text: `${event.clock} · ${periodName(event.period)}`, period: event.period, left, asOf: true };
}

/**
 * The TV's video player (``/api/tv/playback``), polled every second while Pivot follows it. A failed poll keeps the
 * last answer; "nothing playing" holds the video where it was, so Pivot pauses with it.
 */
function useTvPlayback(enabled) {
    const [video, setVideo] = useState(null);
    useEffect(() => {
        if (!enabled) return undefined;
        let stopped = false;
        const read = async () => {
            try {
                const response = await fetch(apiLink("/tv/playback"), { cache: "no-store" });
                if (!response.ok) return;
                const { playback } = await response.json();
                if (stopped) return;
                setVideo((last) => playback || (last && { ...last, position: videoPosition(last, Date.now()), at: Date.now(), speed: 0 }));
            } catch { /* The Mac is away: keep the last answer. */ }
        };
        read();
        const timer = setInterval(read, 1000);
        return () => { stopped = true; clearInterval(timer); };
    }, [enabled]);
    return enabled ? video : null;
}

function useNow(ms = 500) {
    const [now, setNow] = useState(() => Date.now());
    useEffect(() => {
        const id = setInterval(() => setNow(Date.now()), ms);
        return () => clearInterval(id);
    }, [ms]);
    return now;
}

function readLead() {
    try {
        const value = Number(localStorage.getItem(LEAD_KEY));
        return localStorage.getItem(LEAD_KEY) !== null && Number.isFinite(value) ? value : DEFAULT_LEAD;
    } catch { return DEFAULT_LEAD; }
}

function readSync(gameid) {
    try { return JSON.parse(localStorage.getItem(storageKey(gameid)) || "null"); } catch { return null; }
}

/**
 * The sync the Mac's panel and the TV's share: read from the server every couple of seconds, with when it was saved
 * and the server's clock (so the TV, whose clock may be a little off, shows the same moment). Each side shows the
 * newer of its own change and this, so pausing or nudging on either moves both.
 */
function useSharedSync(gameid, enabled) {
    const [shared, setShared] = useState({ sync: null, saved: 0, skew: 0, loaded: false });
    useEffect(() => {
        if (!enabled) return undefined;
        let stopped = false;
        const read = async () => {
            const sent = Date.now();
            try {
                const response = await fetch(apiLink(`/pivot/sync/${encodeURIComponent(gameid)}`), { cache: "no-store" });
                const data = await response.json();
                const back = Date.now();
                if (!stopped) setShared({ sync: data.sync || null, saved: data.saved || 0, skew: data.now - (sent + back) / 2, loaded: true });
            } catch { /* The Mac is away: keep the last sync. */ }
        };
        read();
        const id = setInterval(read, 2000);
        return () => { stopped = true; clearInterval(id); };
    }, [gameid, enabled]);
    return shared;
}

/** Slide Pivot out on the Google TV chosen in Settings (shown only when one is paired). */
function TvButton({ gameid }) {
    const { tv } = useTv();
    const [on, setOn] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    if (tv?.kind !== "google") return null;
    const toggle = async () => {
        setBusy(true); setError(null);
        try {
            const result = await sendData("/tv/pivot", { body: { host: tv.host, gameid, show: !on } });
            setOn(!on);
            // The panel covers the video until the TV has restarted once with windows switched on.
            if (result.showing && !result.side_by_side) setError("Restart the TV once to put the game beside Pivot instead of under it.");
        } catch (reason) { setError(reason.message); } finally { setBusy(false); }
    };
    return <button type="button" onClick={toggle} disabled={busy} title={error || (on ? `Hide Pivot on ${tv.name}` : `Show Pivot on ${tv.name}`)}
        className={`btn btn-sm h-8 shrink-0 gap-1 px-2 ${on ? "btn-secondary" : "btn-ghost"} ${error && !on ? "text-negative" : ""}`}>
        <Tv size={14} aria-hidden="true" />{busy ? "…" : on ? "On TV" : "TV"}
    </button>;
}

function Scoreboard({ feed, event, clock, game }) {
    const teams = feed.teams || {};
    const a = event?.a ?? 0, h = event?.h ?? 0;
    const p = event?.p ?? feed.pregame;
    const side = (key) => <div className={`flex min-w-0 items-center gap-2 ${key === "home" ? "flex-row-reverse text-right" : ""}`}>
        <TeamMark name={teams[key]?.name} src={teams[key]?.logo} size="h-9 w-9" />
        <div className="min-w-0">
            <p className="truncate text-[12px] font-medium text-slate-400">
                {teams[key]?.abbreviation || teams[key]?.name || game?.[`${key}_team`]}
                {/* Who has the ball after the last play you've reached (none while it's loose). */}
                {event?.ball === key && <span title="Has the ball" aria-label="has the ball" className="mx-1 inline-block h-1.5 w-1.5 rounded-full align-middle" style={{ background: SIDE_COLOR[key] }} />}
            </p>
            <p className="text-[26px] font-semibold leading-none tabular-nums tracking-[-0.03em] text-slate-100">{key === "away" ? a : h}</p>
        </div>
    </div>;
    return <section aria-label="Score at your point in the game" className="px-4 pt-3">
        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
            {side("away")}
            <p className="text-center text-[12px] font-medium leading-tight tabular-nums text-slate-300" title="The game clock at the last play ESPN logged before your point in the game">
                {clock.text}{clock.asOf && <span className="block text-[10.5px] font-normal text-slate-500">last play</span>}
            </p>
            {side("home")}
        </div>
        {p != null && <div className="mt-3" title="Win probability from the pregame line (or Courtside's forecast when there is none) and the score at this moment">
            <div className="flex h-1.5 overflow-hidden rounded-full bg-white/[0.06]" role="img" aria-label={`${teams.away?.name} ${pct(p)}, ${teams.home?.name} ${pct(1 - p)}`}>
                <span className="pivot-bar" style={{ width: `${p * 100}%`, background: SIDE_COLOR.away }} />
                <span className="pivot-bar flex-1" style={{ background: SIDE_COLOR.home }} />
            </div>
            <div className="mt-1 flex justify-between text-[11px] tabular-nums text-slate-500">
                <span>{pct(p)} to win</span><span>{pct(1 - p)}</span>
            </div>
        </div>}
    </section>;
}

function Trace({ events, upto, pregame }) {
    const points = useMemo(() => {
        const rows = [{ t: 0, p: pregame }];
        for (let i = 0; i <= upto && i < events.length; i += 1) {
            const event = events[i];
            if (event.p != null && event.p !== rows.at(-1).p) rows.push({ t: event.t, p: event.p });
        }
        return rows;
    }, [events, upto, pregame]);
    if (pregame == null || points.length < 2) return null;
    const total = Math.max(2400, points.at(-1).t), W = 340, H = 44;
    const x = (t) => (t / total) * W, y = (p) => 3 + (1 - p) * (H - 6);
    const d = points.flatMap((point, i) => (i ? [[point.t, points[i - 1].p], [point.t, point.p]] : [[point.t, point.p]]))
        .map(([t, p], i) => `${i ? "L" : "M"}${x(t).toFixed(1)},${y(p).toFixed(1)}`).join(" ");
    const last = points.at(-1);
    return <svg viewBox={`0 0 ${W} ${H}`} className="mx-4 mt-2 block h-11 w-[calc(100%-2rem)]" preserveAspectRatio="none" aria-hidden="true">
        <line x1="0" x2={W} y1={y(0.5)} y2={y(0.5)} stroke="var(--color-line-strong)" strokeWidth="1" />
        <line x1={x(1200)} x2={x(1200)} y1="0" y2={H} stroke="var(--color-line)" strokeDasharray="2 3" />
        <path d={d} fill="none" stroke="var(--color-slate-200)" strokeWidth="1.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
        <circle cx={x(last.t)} cy={y(last.p)} r="2.5" fill="var(--color-slate-100)" />
    </svg>;
}

function SyncBar({ sync, setSync, now, events, latest, clock, onReset, clockNow = Date.now, focusFirst = false, label = null, followingTv = false }) {
    const [open, setOpen] = useState(false);
    const first = useRef(null);
    useEffect(() => { if (focusFirst) first.current?.focus(); }, [focusFirst]);
    const [period, setPeriod] = useState(clock.period || 1);
    const [text, setText] = useState("");
    const [error, setError] = useState(null);
    const openForm = () => {
        setPeriod(clock.period || 1);
        setText(clock.text === "Before tipoff" ? "20:00" : `${Math.floor(clock.left / 60)}:${String(clock.left % 60).padStart(2, "0")}`);
        setError(null);
        setOpen((value) => !value);
    };
    const match = (event) => {
        event.preventDefault();
        const left = parseClock(text);
        if (left === null) return setError("Type the clock as it reads, like 1234 for 12:34.");
        setSync(syncToClock(sync, events, Number(period), left, clockNow()));
        setOpen(false);
    };
    const periods = Math.max(2, ...events.map((e) => e.period));
    // "I just saw a basket": snap to it, with a few seconds to undo a wrong match.
    const [snap, setSnap] = useState(null);
    useEffect(() => {
        if (!snap) return undefined;
        const id = setTimeout(() => setSnap(null), 7000);
        return () => clearTimeout(id);
    }, [snap]);
    const sawBasket = () => {
        const at = clockNow();
        const found = snapToBasket(sync, events, at);
        if (!found) return setSnap({ miss: true });
        setSnap({ previous: sync, event: found.event, shift: found.event.w - playhead(sync, at) });
        setSync(found.sync);
    };
    const shiftText = (ms) => (Math.abs(ms) < 1000 ? "already in step" : `${ms > 0 ? "ahead" : "back"} ${Math.round(Math.abs(ms) / 1000)}s`);
    return <section aria-label="Sync with your video" className="mx-4 mt-3 rounded-xl bg-white/[0.04] p-2">
        <div className="flex items-center gap-1">
            {/* Following the TV's video, its own pause is Pivot's pause. */}
            {!followingTv && <button ref={first} type="button" className="btn btn-ghost btn-sm h-8 w-8 px-0" onClick={() => setSync(sync.paused ? resume(sync, clockNow()) : pause(sync, clockNow()))}
                aria-label={sync.paused ? "Resume" : "Pause"} title={sync.paused ? "Resume (your video is playing)" : "Pause (your video is paused)"}>
                {sync.paused ? <Play size={15} /> : <Pause size={15} />}
            </button>}
            <button ref={followingTv ? first : undefined} type="button" className="btn btn-ghost btn-sm h-8 px-2 text-[12px]" onClick={() => setSync(nudge(sync, -5000, clockNow()))} title="Pivot is ahead of your video: back 5 seconds" aria-label="Back 5 seconds"><Minus size={13} />5s</button>
            <button type="button" className="btn btn-ghost btn-sm h-8 px-2 text-[12px]" onClick={() => setSync(nudge(sync, 5000, clockNow()))} title="Pivot is behind your video: ahead 5 seconds" aria-label="Ahead 5 seconds"><Plus size={13} />5s</button>
            <span className="ml-1 min-w-0 flex-1 truncate text-[12px] tabular-nums text-slate-400">
                {sync.mode === "live" && !sync.paused && <span aria-hidden="true" className="live-dot mr-1.5 inline-block align-middle" />}
                {label || delayLabel(sync, now, latest)}{sync.synced ? "" : " · not synced"}
            </span>
            <button type="button" className={`btn btn-sm h-8 px-3 text-[12px] ${sync.synced ? "btn-ghost" : "btn-primary"}`} onClick={openForm} aria-expanded={open}>Sync</button>
        </div>
        <button type="button" onClick={sawBasket} className="btn btn-secondary btn-sm mt-1.5 h-8 w-full text-[12px]"
            title="Tap the moment a shot goes in on your screen. Pivot lines up with that basket and remembers the adjustment.">
            <CircleDot size={13} />I just saw a basket
        </button>
        {snap && <p role="status" className="mt-1.5 flex items-center gap-2 px-1 text-[12px] leading-5 text-slate-400">
            {snap.miss ? "No basket within 45 seconds of here. Use Sync with the clock instead."
                : <><span className="min-w-0 flex-1">Matched {snap.event.text.replace(/\.$/, "")} ({snap.event.a}–{snap.event.h}), {shiftText(snap.shift)}.</span>
                    <button type="button" className="shrink-0 font-medium text-accent" onClick={() => { setSync(snap.previous); setSnap(null); }}>Undo</button></>}
        </p>}
        {open && <form onSubmit={match} className="mt-2 border-t border-line px-1 pb-1 pt-2.5">
            <p className="text-[12px] leading-5 text-slate-400">Type the game clock on your screen right now (just the digits, like 1234 for 12:34), then press Match.</p>
            <div className="mt-2 flex items-center gap-2">
                <div className="select-wrap"><select className="field h-9 text-[13px]" value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Period">
                    {Array.from({ length: periods }, (_, i) => <option key={i + 1} value={i + 1}>{periodName(i + 1)}</option>)}
                </select></div>
                <input className="field h-9 w-20 text-center text-[14px] tabular-nums" value={text} onChange={(e) => setText(typedClock(e.target.value))} aria-label="Game clock" inputMode="numeric" autoFocus />
                <button type="submit" className="btn btn-primary btn-sm h-9">Match</button>
            </div>
            {error && <p className="mt-1.5 text-[12px] text-negative">{error}</p>}
            <button type="button" onClick={() => { onReset(); setOpen(false); }} className="mt-2 inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-slate-300">
                <RefreshCw size={12} />{sync.mode === "live" ? "Reset to a typical stream delay" : "Back to tipoff"}
            </button>
        </form>}
    </section>;
}

export default function PivotLive() {
    const { gameid } = useParams();
    const [searchParams] = useSearchParams();
    const onTv = searchParams.get("tv") === "1";  // The panel the TV overlay shows (tv/OverlayService).
    const shared = useSharedSync(gameid, true);
    const skew = onTv ? shared.skew : 0;  // The TV keeps time by the server's clock (the Mac is the server).
    const now = useNow(500) + skew;
    const clockNow = () => Date.now() + skew;
    // The TV's remote: holding Back hands it to this panel (tv/RemoteSwitch), which then shows the sync controls.
    const [remote, setRemote] = useState(false);
    useEffect(() => {
        if (!onTv) return undefined;
        installTvRemote();  // The arrows move between the controls, OK presses one.
        window.pivotRemote = (on) => setRemote(Boolean(on));
        return () => { delete window.pivotRemote; };
    }, [onTv]);
    // Back with the game: the feed returns to the newest plays.
    const feedBox = useRef(null);
    useEffect(() => { if (!remote && feedBox.current) feedBox.current.scrollTop = 0; }, [remote]);
    const [liveHint, setLiveHint] = useState(false);
    const [waiting, setWaiting] = useState(false);  // Before tipoff: check back for the feed.
    const { data, error } = useApi(`/games/${encodeURIComponent(gameid)}/pivot-live`, {}, { refreshInterval: liveHint ? 20000 : waiting ? 60000 : 0 });
    const pregameNow = Boolean(data && !data.feed && data.scheduled_at);
    if (pregameNow !== waiting) setWaiting(pregameNow);
    const feed = data?.feed;
    const [ownSync, setSyncState] = useState(null);
    const [changedAt, setChangedAt] = useState(0);  // When this side last changed the sync (server time).
    // Whichever side changed it last: this one, or the other (the Mac's panel or the TV's) through the server.
    const sync = shared.sync && shared.saved > changedAt ? shared.sync : ownSync;
    // On the TV, Pivot follows the video player itself; the Mac's panel follows along once the TV has locked on.
    const video = useTvPlayback(onTv || Boolean(sync?.lock));
    const followingTv = following(sync, video);
    const controls = sync ? unlockVideo(sync, video, now) : null;  // what the controls change, as a plain timer
    const share = (next) => sendData(`/pivot/sync/${encodeURIComponent(gameid)}`, { method: "PUT", body: { sync: next } }).catch(() => {});
    const setSync = (next) => {
        if (video && (onTv || sync?.lock)) next = lockToVideo(next, video, clockNow());
        setSyncState(next);
        setChangedAt(clockNow());
        share(next);
        try {
            localStorage.setItem(storageKey(gameid), JSON.stringify(next));
            // What Pivot has learned about ESPN's lag, for next time (live only: a replay runs on none).
            if (next.mode === "live") localStorage.setItem(LEAD_KEY, String(learnedLead(next)));
        } catch { /* storage blocked: sync still works */ }
    };
    const reset = () => feed && setSync(initialSync(feed, clockNow(), readLead()));
    // Neither side has synced this game yet: the first to load it starts one for both.
    useEffect(() => {
        if (ownSync && shared.loaded && !shared.sync) share(ownSync);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [ownSync, shared.loaded, shared.sync]);

    useEffect(() => {
        const classes = onTv ? ["pivot-window", "pivot-tv"] : ["pivot-window"];
        document.documentElement.classList.add(...classes);
        document.title = "Pivot";
        return () => document.documentElement.classList.remove(...classes);
    }, [onTv]);
    // When a feed arrives: keep polling while the game is live, and pick up the saved sync (or start one).
    const [seenFeed, setSeenFeed] = useState(null);
    if (feed && feed !== seenFeed) {
        setSeenFeed(feed);
        setLiveHint(Boolean(feed.live && !feed.status?.completed));
        if (!ownSync) {
            const saved = readSync(gameid);
            const start = initialSync(feed, now, readLead());
            // ?clock=2-4:14 opens at 4:14 of the 2nd half (a shared moment, or a demo).
            const [period, left] = (searchParams.get("clock") || "").split("-");
            const jump = parseClock(left);
            setSyncState(jump !== null && Number(period) >= 1 ? syncToClock(start, feed.events || [], Number(period), jump, now)
                : saved && saved.mode === start.mode ? saved : start);
        }
    }

    const events = feed?.events || [];
    const wall = sync ? playhead(sync, now, video) : null;
    const limit = sync ? revealLimit(sync, now, video) : Infinity;  // nothing past the clock on your screen
    const upto = wall === null ? -1 : indexAt(events, wall, limit);
    const event = upto >= 0 ? events[upto] : null;
    const clock = lastPlayClock(event);
    const [tab, setTab] = useState(() => (TABS.some(([key]) => key === searchParams.get("tab")) ? searchParams.get("tab") : "live"));
    const shown = useMemo(() => (wall === null ? [] : visibleComments(feed?.comments, wall, limit).slice().reverse()), [feed, wall, limit]);

    // A comment that just reached your playhead gets a short entrance.
    const fresh = new Set(shown.filter((comment) => !controls?.paused && wall - comment.w < 6000).map((comment) => comment.id));

    // The menu bar shows the score at your moment.
    const scoreText = feed && event ? `${feed.teams?.away?.abbreviation || "AWAY"} ${event.a}–${event.h} ${feed.teams?.home?.abbreviation || "HOME"}` : null;
    useEffect(() => { if (scoreText) desktopPost("pivotScore", { score: scoreText }); }, [scoreText]);

    // Team colors for every chart and dot in the panel; ESPN's game colors cover teams the catalog lacks.
    const themes = useTeamColors();
    const names = { away: feed?.teams?.away?.name, home: feed?.teams?.home?.name };
    const colorVars = vizVars(names.away, names.home, themes, Object.fromEntries(["away", "home"].filter((side) => names[side])
        .map((side) => [names[side], { primary: feed.teams[side].color, secondary: feed.teams[side].alternate_color }])));

    const close = () => { if (!desktopPost("closePivot")) window.close(); };
    // The TV's X: the Mac closes Pivot and YouTube TV and brings Courtside back where you left it (tv_app.exit_watch).
    // The Mac closes Pivot and YouTube TV both; when it can't (off, or older), the TV app closes Pivot itself and
    // brings Courtside forward (tv/PanelBridge.java).
    const exitWatching = () => {
        const closeHere = () => window.CourtsidePanel?.close();
        const slow = new Promise((_, reject) => setTimeout(() => reject(new Error("slow")), 4000));
        Promise.race([sendData("/tv/watch/exit", { body: {} }), slow]).catch(closeHere);
    };
    const game = data?.game;
    // Side by side on the TV (?split=0.32): the video sits in a window beside the panel; the page frames it.
    const split = onTv ? Number(searchParams.get("split")) : 0;
    const panel = <div className={`pivot-root flex h-screen flex-col overflow-hidden bg-canvas text-slate-200 ${remote ? "pivot-remote" : ""}`} style={colorVars}>
        <header className="pivot-titlebar flex items-center gap-2.5 border-b border-line px-4 pb-2.5">
            <span aria-hidden="true" className="pivot-badge" data-state="idle"><Sparkles size={15} strokeWidth={2.2} /></span>
            <div className="min-w-0 flex-1">
                <p className="text-[14px] font-semibold leading-tight text-slate-100">Watching with Pivot</p>
                <p className="truncate text-[12px] text-slate-500">{game ? `${game.away_team} ${game.neutral_site ? "vs" : "at"} ${game.home_team}` : "Loading the game…"}</p>
            </div>
            {!onTv && <TvButton gameid={gameid} />}
            {!isDesktop() && !onTv && <button type="button" onClick={close} className="btn btn-ghost btn-sm h-8 w-8 px-0" aria-label="Close Pivot"><X size={16} /></button>}
            {onTv && <button type="button" onClick={exitWatching} className="btn btn-ghost btn-sm h-8 w-8 px-0" aria-label="Done watching: close Pivot and YouTube TV"
                title="Close Pivot and YouTube TV, and go back to Courtside"><X size={16} /></button>}
        </header>
        {!feed && data?.keys?.length ? <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
            <p className="mb-3 text-[12.5px] leading-5 text-slate-400">{tipText(data.scheduled_at)} Plays and comments start at the tip.</p>
            <PregameKeys comments={data.keys} />
        </div> : !feed ? <div className="flex flex-1 items-center justify-center px-8 text-center text-[13px] leading-6 text-slate-400">
            {error ? `Pivot couldn't load this game: ${error.message || error}.`
                : data ? `Nothing to watch along with yet: ${data.reason}.` : "Pulling up the play-by-play…"}
        </div> : sync && <>
            <Scoreboard feed={feed} event={event} clock={clock} game={game} />
            <StatusChips feed={feed} upto={upto} />
            <Trace events={events} upto={upto} pregame={feed.pregame} />
            {onTv ? <>
                {remote
                    ? <SyncBar sync={controls} setSync={setSync} label={followingTv ? delayLabel(sync, now, feed.latest, video) : null} followingTv={followingTv} now={now} events={events} latest={feed.latest} clock={clock} onReset={reset} clockNow={clockNow} focusFirst />
                    : <p className="mx-4 mt-3 text-[11.5px] text-slate-500">Hold Back on the remote for pause, ±5s, and sync.</p>}
                {/* With the remote, down from the controls goes into the feed, and up and down scroll it. */}
                <div ref={feedBox} className={`pivot-feed mt-3 min-h-0 flex-1 px-4 pb-4 ${remote ? "overflow-y-auto" : "overflow-hidden"}`}
                    {...(remote ? { tabIndex: 0, "data-tv-scroll": "", "aria-label": "Plays and comments" } : {})}>
                    <LiveTab compact feed={feed} upto={upto} shown={shown} fresh={fresh} emptyText={controls.mode === "replay" && controls.paused && !controls.synced
                        ? "Hold Back for the controls, then press play as the game tips (or I just saw a basket at the first score)."
                        : "Plays and comments show up as the game gets to them."} />
                </div>
                {remote && <p className="border-t border-line px-4 py-2 text-[11.5px] text-slate-500">Hold Back to give the remote back to the game.</p>}
            </> : <>
            <SyncBar sync={controls} setSync={setSync} label={followingTv ? delayLabel(sync, now, feed.latest, video) : null} followingTv={followingTv} now={now} events={events} latest={feed.latest} clock={clock} onReset={reset} />
            <Segmented options={TABS} value={tab} onChange={setTab} label="Pivot views" size="sm" className="mx-4 mt-3" />
            <div className="mt-3 min-h-0 flex-1 overflow-y-auto px-4 pb-4">
                {tab === "live" && <LiveTab feed={feed} upto={upto} shown={shown} fresh={fresh} emptyText={controls.mode === "replay" && controls.paused && !controls.synced
                    ? "Press play when your video reaches the tip, or press Sync and type the clock on your screen."
                    : "Pivot is watching with you. Plays and comments show up as the game gets to them."} />}
                {tab === "analytics" && <AnalyticsTab feed={feed} upto={upto} />}
                {tab === "team" && <TeamTab feed={feed} upto={upto} />}
                {tab === "box" && <BoxTab feed={feed} upto={upto} />}
            </div>
            <p className="border-t border-line px-4 py-2 text-[11px] text-slate-600">Plays from ESPN’s feed (unofficial). Nothing past your sync point is shown.</p>
            </>}
        </>}
    </div>;
    if (!(split > 0 && split < 1)) return panel;
    const newest = shown[0];
    return <div className="pivot-frame" data-side={searchParams.get("side") === "left" ? "left" : "right"} style={{ ...colorVars, "--split": split }}>
        <div className="pivot-frame-video">
            <div className="pivot-frame-bar" />
            <div className="pivot-frame-hole" />
            <div className="pivot-frame-bar">
                {newest && <p key={newest.id} className="pivot-frame-ticker pivot-comment-fresh">
                    <Sparkles aria-hidden="true" size={15} strokeWidth={2.2} className="shrink-0 text-accent" />
                    <span>{newest.text}</span>
                </p>}
            </div>
        </div>
        {panel}
    </div>;
}
