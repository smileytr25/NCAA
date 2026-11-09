import { formatGameTime } from "../lib/api";

export default function WatchOptions({ game, compact = false, completed: completedOverride }) {
    const watch = game.watch;
    const completed = completedOverride ?? (game.home_points != null && game.score_status !== "in_progress");
    const listings = watch?.broadcasts || [];
    const url = watch?.source_url;
    let safeUrl;
    try {
        const parsed = new URL(url);
        if (parsed.protocol === "https:" && ["www.espn.com", "espn.com"].includes(parsed.hostname)) safeUrl = parsed.href;
    } catch { /* No source link for unlisted games. */ }
    return <div className={`mt-3 border-t border-white/10 pt-3 text-xs leading-5 ${compact ? "min-h-[5.5rem]" : "min-h-[8rem]"}`}>
        <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-500">{completed ? "Listed broadcast" : "Where to watch"}{game.espn_scheduled_at ? ` · ${formatGameTime(game.espn_scheduled_at)}` : ""}</p>
        {listings.length ? <div className="mt-2 flex flex-wrap gap-1.5">{listings.map((item) => <span key={`${item.name}-${item.type}`} title={`${item.type} · ${item.market} · US listing`} className="rounded-md border border-accent/20 bg-accent/5 px-2 py-1 font-medium text-accent">{item.name}</span>)}</div> : <p className="mt-1 text-slate-500">TV / stream not listed</p>}
        {safeUrl && <a href={safeUrl} target="_blank" rel="noopener noreferrer" title={`ESPN US listing · checked ${watch.updated_at || "date unavailable"}`} className="mt-2 inline-block text-slate-400 underline decoration-white/20 underline-offset-4 hover:text-accent">ESPN broadcast details ↗</a>}
        {(!compact || completedOverride) && listings.length > 0 && <p className="mt-1 text-[10px] leading-4 text-slate-500">{completed ? "Original listing; replay availability varies." : "US listings · subscriptions and regional restrictions may apply."}</p>}
    </div>;
}
