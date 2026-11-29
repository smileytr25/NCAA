import { useEffect, useRef, useState } from "react";
import { useApi } from "../hooks/useApi";
import GamePredictionDistribution from "./GamePredictionDistribution";
import WinProbabilityChart from "./WinProbabilityChart";
import { Skeleton } from "./ui/Skeleton";

export default function GamePredictionPanel({ game, className = "", enabled = true, compact = false }) {
    const container = useRef(null);
    const [active, setActive] = useState(false);
    const live = game.score_source === "espn" && game.score_status === "in_progress";
    useEffect(() => {
        if (!enabled || typeof window === "undefined" || !container.current) return undefined;
        const observer = new IntersectionObserver((entries) => {
            if (entries.some((entry) => entry.isIntersecting)) {
                setActive(true);
                observer.disconnect();
            }
        }, { rootMargin: "600px" });
        observer.observe(container.current);
        return () => observer.disconnect();
    }, [enabled]);
    // A score/status change must fetch a matching forecast, including the
    // live-to-final transition, even while the prior response is cached.
    const scoreRevision = [game.score_source, game.score_status, game.away_points, game.home_points, game.espn_status_period, game.espn_status_display_clock].join(":");
    const { data, loading, error } = useApi(active && enabled && game.gameid ? `/games/${encodeURIComponent(game.gameid)}/prediction` : null, { score_revision: scoreRevision }, { refreshInterval: live && enabled ? 120000 : 0 });
    // Win probability once the game has a score: after the forecast settles (the chart reuses it), every 30 seconds while live.
    const started = game.away_points != null && game.home_points != null;
    const { data: winProbability } = useApi(data && started && enabled ? `/games/${encodeURIComponent(game.gameid)}/win-probability` : null, { score_revision: scoreRevision }, { refreshInterval: live && enabled ? 30000 : 0 });
    return <div ref={container} className={className}>
        {loading && !data && <div role="status" className="space-y-5 pt-2"><span className="sr-only">Loading prediction…</span>{[0, 1].map((row) => <div key={row} className="space-y-2"><Skeleton className="h-3.5 w-1/3" /><Skeleton className="h-7 w-full rounded-full" /></div>)}<Skeleton className="h-20 w-full rounded-2xl" /></div>}
        {error && <p className="pt-2 text-[13px] text-slate-500">{error}</p>}
        {winProbability?.series && <div className="mb-6"><WinProbabilityChart series={winProbability.series} us={game.away_team} /></div>}
        {data && <GamePredictionDistribution data={{ ...data, game }} compact={compact} />}
    </div>;
}
