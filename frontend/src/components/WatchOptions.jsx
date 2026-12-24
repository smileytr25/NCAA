import { useState } from "react";
import { ArrowUpRight, MonitorPlay, Play, Tv } from "lucide-react";
import { sendData } from "../services/apiClient";
import { formatGameTime } from "../lib/api";
import { announceWatching } from "../lib/desktop";
import { gameSearchQuery, streamingLinks, useStreamingServices, useTv } from "../lib/streaming";

/** Opens the service's app on the chosen TV; reports in its label and tooltip. */
export function TvButton({ tv, service, query, replay = false }) {
    const [state, setState] = useState(null);
    const open = async () => {
        setState({ busy: true });
        try { await sendData(`/tv/${tv.kind}/launch`, { body: { host: tv.host, service: service.id, query, replay } }); setState({ done: true }); }
        catch (reason) { setState({ error: reason.message }); }
    };
    const label = state?.busy ? "Starting on TV…" : state?.done ? "Opened on TV" : state?.error ? "Retry on TV" : `${service.name} on TV`;
    return <button type="button" onClick={open} disabled={state?.busy}
        title={state?.error || `Open ${service.name} on ${tv.name}`} aria-label={`Open ${service.name} on ${tv.name}`}
        className={`btn btn-ghost btn-sm gap-1 px-2 text-[12px] ${state?.error ? "text-negative" : ""}`}>
        <MonitorPlay aria-hidden="true" size={12} strokeWidth={2.2} />{label}
    </button>;
}

export default function WatchOptions({ game, compact = false, completed: completedOverride, showTime = true, serviceButtons = true, className = "" }) {
    const watch = game.watch;
    const completed = completedOverride ?? (game.home_points != null && game.score_status !== "in_progress");
    const listings = watch?.broadcasts || [];
    const { selected } = useStreamingServices();
    const services = serviceButtons ? streamingLinks(game, selected) : [];
    const { tv } = useTv();
    const url = watch?.source_url;
    let safeUrl;
    try {
        const parsed = new URL(url);
        if (parsed.protocol === "https:" && ["www.espn.com", "espn.com"].includes(parsed.hostname)) safeUrl = parsed.href;
    } catch { /* No source link for unlisted games. */ }
    const note = !compact && !completed && listings.length > 0
        ? "US listings · subscriptions and regional restrictions may apply."
        : null;
    return <div className={`min-w-0 ${compact ? "" : "mt-6"} ${className}`}>
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1.5">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-slate-500"><Tv aria-hidden="true" size={13} strokeWidth={2} />{completed ? (listings.length ? "Aired on" : "Broadcast") : "Where to watch"}{showTime && game.espn_scheduled_at ? ` · ${formatGameTime(game.espn_scheduled_at)}` : ""}</span>
            {listings.length
                ? listings.map((item) => <span key={`${item.name}-${item.type}`} title={`${item.type} · ${item.market} · US listing`} className="tag">{item.name}</span>)
                : <span className="text-[12px] text-slate-500">{completed ? "Not listed" : "TV / stream not listed"}</span>}
            {services.map((service, index) => <span key={service.id} className="inline-flex items-center">
                <a href={service.url} target="_blank" rel="noopener noreferrer" onClick={() => announceWatching(game)} title={`Opens ${service.name} searching for this game`} className="btn btn-accent-ghost btn-sm gap-1 px-2 text-[12px]"><Play aria-hidden="true" size={12} strokeWidth={2.4} />{completed ? `Recording on ${service.name}` : `Watch on ${service.name}`}</a>
                {tv && index === 0 && <TvButton tv={tv} service={service} query={gameSearchQuery(game)} replay={completed} />}
            </span>)}
            {safeUrl && <a href={safeUrl} target="_blank" rel="noopener noreferrer" title={`ESPN US listing · checked ${watch.updated_at || "date unavailable"}`} aria-label="ESPN broadcast details" className="link-quiet inline-flex items-center gap-0.5 text-[12px]">ESPN<ArrowUpRight aria-hidden="true" size={12} strokeWidth={2} /></a>}
        </div>
        {note && <p className="mt-1.5 text-[12px] leading-5 text-slate-500">{note}</p>}
    </div>;
}
