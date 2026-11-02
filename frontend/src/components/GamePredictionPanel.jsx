import { useEffect, useRef, useState } from "react";
import { useApi } from "../hooks/useApi";
import GamePredictionDistribution from "./GamePredictionDistribution";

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
    const { data, loading, error } = useApi(active && enabled && game.gameid ? `/games/${encodeURIComponent(game.gameid)}/prediction` : null, {}, { refreshInterval: live && enabled ? 120000 : 0 });
    return <div ref={container} className={className}>{loading && <p role="status" className="mt-4 text-xs text-slate-500">Loading prediction…</p>}{error && <p className="mt-4 text-xs text-slate-500">{error}</p>}{data && <GamePredictionDistribution data={{ ...data, game }} compact={compact} />}</div>;
}
