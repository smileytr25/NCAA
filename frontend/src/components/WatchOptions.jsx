import { ArrowUpRight, Play, Tv } from "lucide-react";
import { formatGameTime } from "../lib/api";
import { streamingLinks, useStreamingServices } from "../lib/streaming";

export default function WatchOptions({ game, compact = false, completed: completedOverride, showTime = true, serviceButtons = true, className = "" }) {
    const watch = game.watch;
    const completed = completedOverride ?? (game.home_points != null && game.score_status !== "in_progress");
    const listings = watch?.broadcasts || [];
    const { selected } = useStreamingServices();
    const services = serviceButtons ? streamingLinks(game, selected) : [];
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
            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-slate-500"><Tv aria-hidden="true" size={13} strokeWidth={2} />{completed ? "Listed broadcast" : "Where to watch"}{showTime && game.espn_scheduled_at ? ` · ${formatGameTime(game.espn_scheduled_at)}` : ""}</span>
            {listings.length
                ? listings.map((item) => <span key={`${item.name}-${item.type}`} title={`${item.type} · ${item.market} · US listing`} className="tag">{item.name}</span>)
                : <span className="text-[12px] text-slate-500">TV / stream not listed</span>}
            {services.map((service) => <a key={service.id} href={service.url} target="_blank" rel="noopener noreferrer" title={`Opens ${service.name} searching for this game`} className="btn btn-accent-ghost btn-sm gap-1 px-2 text-[12px]"><Play aria-hidden="true" size={12} strokeWidth={2.4} />{completed ? `Recording on ${service.name}` : `Watch on ${service.name}`}</a>)}
            {safeUrl && <a href={safeUrl} target="_blank" rel="noopener noreferrer" title={`ESPN US listing · checked ${watch.updated_at || "date unavailable"}`} aria-label="ESPN broadcast details" className="link-quiet inline-flex items-center gap-0.5 text-[12px]">ESPN<ArrowUpRight aria-hidden="true" size={12} strokeWidth={2} /></a>}
        </div>
        {note && <p className="mt-1.5 text-[12px] leading-5 text-slate-500">{note}</p>}
    </div>;
}
