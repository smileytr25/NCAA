import { useEffect, useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { CircleDot, Minus, Pause, Play, Plus, RefreshCw, Sparkles, Tv, X } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { Segmented, TeamMark } from "../components/ui";
import { BoxTab, LiveTab, StatusChips, TeamTab } from "../components/pivot/PivotTabs";
import AnalyticsTab from "../components/pivot/PivotAnalytics";
import { SIDE_COLOR } from "../lib/pivotStats";
import { useTeamColors } from "../context/TeamColorsContext";
import { vizVars } from "../lib/matchupColors";
import { desktopPost, isDesktop } from "../lib/desktop";
import { useTv } from "../lib/streaming";
import { apiLink, sendData } from "../services/apiClient";
import {
    DEFAULT_LEAD, delayLabel, indexAt, initialSync, LEAD_KEY, learnedLead, nudge, parseClock, pause,
    periodName, playhead, resume, snapToBasket, storageKey, syncToClock, visibleComments,
} from "../lib/pivotSync";

const pct = (p) => (p > 0.995 ? ">99%" : p < 0.005 ? "<1%" : `${Math.round(p * 100)}%`);
const TABS = [["live", "Live"], ["analytics", "Analytics"], ["team", "Team"], ["box", "Box"]];

/** The game clock as of the last play you've reached (Pivot doesn't guess at the clock between plays). */
function lastPlayClock(event) {
    if (!event) return { text: "Before tipoff", period: 1, left: 1200 };
    const left = parseClock(event.clock) ?? 0;
    if (event.kind === "period_end") {
        return { text: event.period === 1 ? "Halftime" : `End of ${periodName(event.period)}`, period: event.period, left: 0 };
    }
    return { text: `${event.clock} · ${periodName(event.period)}`, period: event.period, left, asOf: true };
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
 * The TV panel follows the Mac's sync: it reads it from the server every couple of seconds, along with the server's
 * clock, so both show the same moment even if the TV's clock is a little off.
 */
function useSharedSync(gameid, enabled) {
    const [shared, setShared] = useState({ sync: null, skew: 0 });
    useEffect(() => {
        if (!enabled) return undefined;
        let stopped = false;
        const read = async () => {
            const sent = Date.now();
            try {
                const response = await fetch(apiLink(`/pivot/sync/${encodeURIComponent(gameid)}`), { cache: "no-store" });
                const data = await response.json();
                const back = Date.now();
                if (!stopped) setShared({ sync: data.sync || null, skew: data.now - (sent + back) / 2 });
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
            <p className="truncate text-[12px] font-medium text-slate-400">{teams[key]?.abbreviation || teams[key]?.name || game?.[`${key}_team`]}</p>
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
        {p != null && <div className="mt-3" title="Win probability from Courtside's pregame forecast and the score at this moment">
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

function SyncBar({ sync, setSync, now, events, latest, clock, onReset }) {
    const [open, setOpen] = useState(false);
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
        if (left === null) return setError("Type the clock as it reads, like 12:34.");
        setSync(syncToClock(sync, events, Number(period), left, Date.now()));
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
        const at = Date.now();
        const found = snapToBasket(sync, events, at);
        if (!found) return setSnap({ miss: true });
        setSnap({ previous: sync, event: found.event, shift: found.event.w - playhead(sync, at) });
        setSync(found.sync);
    };
    const shiftText = (ms) => (Math.abs(ms) < 1000 ? "already in step" : `${ms > 0 ? "ahead" : "back"} ${Math.round(Math.abs(ms) / 1000)}s`);
    return <section aria-label="Sync with your video" className="mx-4 mt-3 rounded-xl bg-white/[0.04] p-2">
        <div className="flex items-center gap-1">
            <button type="button" className="btn btn-ghost btn-sm h-8 w-8 px-0" onClick={() => setSync(sync.paused ? resume(sync, Date.now()) : pause(sync, Date.now()))}
                aria-label={sync.paused ? "Resume" : "Pause"} title={sync.paused ? "Resume (your video is playing)" : "Pause (your video is paused)"}>
                {sync.paused ? <Play size={15} /> : <Pause size={15} />}
            </button>
            <button type="button" className="btn btn-ghost btn-sm h-8 px-2 text-[12px]" onClick={() => setSync(nudge(sync, -5000, Date.now()))} title="Pivot is ahead of your video: back 5 seconds" aria-label="Back 5 seconds"><Minus size={13} />5s</button>
            <button type="button" className="btn btn-ghost btn-sm h-8 px-2 text-[12px]" onClick={() => setSync(nudge(sync, 5000, Date.now()))} title="Pivot is behind your video: ahead 5 seconds" aria-label="Ahead 5 seconds"><Plus size={13} />5s</button>
            <span className="ml-1 min-w-0 flex-1 truncate text-[12px] tabular-nums text-slate-400">
                {sync.mode === "live" && !sync.paused && <span aria-hidden="true" className="live-dot mr-1.5 inline-block align-middle" />}
                {delayLabel(sync, now, latest)}{sync.synced ? "" : " · not synced"}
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
            <p className="text-[12px] leading-5 text-slate-400">Type the game clock on your screen right now, then press Match.</p>
            <div className="mt-2 flex items-center gap-2">
                <div className="select-wrap"><select className="field h-9 text-[13px]" value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Period">
                    {Array.from({ length: periods }, (_, i) => <option key={i + 1} value={i + 1}>{periodName(i + 1)}</option>)}
                </select></div>
                <input className="field h-9 w-20 text-center text-[14px] tabular-nums" value={text} onChange={(e) => setText(e.target.value)} aria-label="Game clock" inputMode="numeric" autoFocus />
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
    const onTv = searchParams.get("tv") === "1";  // The panel the TV overlay shows (tv/): read-only, follows the Mac.
    const shared = useSharedSync(gameid, onTv);
    const now = useNow(500) + (onTv ? shared.skew : 0);
    const [liveHint, setLiveHint] = useState(false);
    const { data, error } = useApi(`/games/${encodeURIComponent(gameid)}/pivot-live`, {}, { refreshInterval: liveHint ? 20000 : 0 });
    const feed = data?.feed;
    const [ownSync, setSyncState] = useState(null);
    const sync = onTv && shared.sync ? shared.sync : ownSync;
    const setSync = (next) => {
        setSyncState(next);
        try {
            localStorage.setItem(storageKey(gameid), JSON.stringify(next));
            localStorage.setItem(LEAD_KEY, String(learnedLead(next)));  // what Pivot has learned about ESPN's lag, for next time
        } catch { /* storage blocked: sync still works */ }
    };
    const reset = () => feed && setSync(initialSync(feed, Date.now(), readLead()));
    // Every sync change goes to the server too, for the TV panel.
    useEffect(() => {
        if (onTv || !ownSync) return;
        sendData(`/pivot/sync/${encodeURIComponent(gameid)}`, { method: "PUT", body: { sync: ownSync } }).catch(() => {});
    }, [onTv, ownSync, gameid]);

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
    const wall = sync ? playhead(sync, now) : null;
    const upto = wall === null ? -1 : indexAt(events, wall);
    const event = upto >= 0 ? events[upto] : null;
    const clock = lastPlayClock(event);
    const [tab, setTab] = useState(() => (TABS.some(([key]) => key === searchParams.get("tab")) ? searchParams.get("tab") : "live"));
    const shown = useMemo(() => (wall === null ? [] : visibleComments(feed?.comments, wall).slice().reverse()), [feed, wall]);

    // A comment that just reached your playhead gets a short entrance.
    const fresh = new Set(shown.filter((comment) => !sync?.paused && wall - comment.w < 6000).map((comment) => comment.id));

    // The menu bar shows the score at your moment.
    const scoreText = feed && event ? `${feed.teams?.away?.abbreviation || "AWAY"} ${event.a}–${event.h} ${feed.teams?.home?.abbreviation || "HOME"}` : null;
    useEffect(() => { if (scoreText) desktopPost("pivotScore", { score: scoreText }); }, [scoreText]);

    // Team colors for every chart and dot in the panel; ESPN's game colors cover teams the catalog lacks.
    const themes = useTeamColors();
    const names = { away: feed?.teams?.away?.name, home: feed?.teams?.home?.name };
    const colorVars = vizVars(names.away, names.home, themes, Object.fromEntries(["away", "home"].filter((side) => names[side])
        .map((side) => [names[side], { primary: feed.teams[side].color, secondary: feed.teams[side].alternate_color }])));

    const close = () => { if (!desktopPost("closePivot")) window.close(); };
    const game = data?.game;
    // Side by side on the TV (?split=0.32): the video sits in a window beside the panel; the page frames it.
    const split = onTv ? Number(searchParams.get("split")) : 0;
    const panel = <div className="pivot-root flex h-screen flex-col overflow-hidden bg-canvas text-slate-200" style={colorVars}>
        <header className="pivot-titlebar flex items-center gap-2.5 border-b border-line px-4 pb-2.5">
            <span aria-hidden="true" className="pivot-badge" data-state="idle"><Sparkles size={15} strokeWidth={2.2} /></span>
            <div className="min-w-0 flex-1">
                <p className="text-[14px] font-semibold leading-tight text-slate-100">Watching with Pivot</p>
                <p className="truncate text-[12px] text-slate-500">{game ? `${game.away_team} at ${game.home_team}` : "Loading the game…"}</p>
            </div>
            {!onTv && <TvButton gameid={gameid} />}
            {!isDesktop() && !onTv && <button type="button" onClick={close} className="btn btn-ghost btn-sm h-8 w-8 px-0" aria-label="Close Pivot"><X size={16} /></button>}
        </header>
        {!feed ? <div className="flex flex-1 items-center justify-center px-8 text-center text-[13px] leading-6 text-slate-400">
            {error ? `Pivot couldn't load this game: ${error.message || error}.`
                : data ? `Nothing to watch along with yet: ${data.reason}.` : "Pulling up the play-by-play…"}
        </div> : sync && <>
            <Scoreboard feed={feed} event={event} clock={clock} game={game} />
            <StatusChips feed={feed} upto={upto} />
            <Trace events={events} upto={upto} pregame={feed.pregame} />
            {onTv ? <div className="mt-3 min-h-0 flex-1 overflow-hidden px-4 pb-4">
                <LiveTab compact feed={feed} upto={upto} shown={shown} fresh={fresh} emptyText={shared.sync ? "Plays and comments show up as the game gets to them."
                    : "Open Watch with Pivot on your Mac to sync this panel to your stream."} />
            </div> : <>
            <SyncBar sync={sync} setSync={setSync} now={now} events={events} latest={feed.latest} clock={clock} onReset={reset} />
            <Segmented options={TABS} value={tab} onChange={setTab} label="Pivot views" size="sm" className="mx-4 mt-3" />
            <div className="mt-3 min-h-0 flex-1 overflow-y-auto px-4 pb-4">
                {tab === "live" && <LiveTab feed={feed} upto={upto} shown={shown} fresh={fresh} emptyText={sync.mode === "replay" && sync.paused && !sync.synced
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
