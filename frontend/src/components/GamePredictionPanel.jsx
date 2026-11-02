import { useEffect, useRef, useState } from "react";
import { useApi } from "../hooks/useApi";
import GamePredictionDistribution from "./GamePredictionDistribution";

export default function GamePredictionPanel({ game, className = "" }) {
    const container = useRef(null);
    const [active, setActive] = useState(false);
    useEffect(() => {
        if (typeof window === "undefined" || !container.current) return undefined;
        const observer = new IntersectionObserver((entries) => {
            if (entries.some((entry) => entry.isIntersecting)) {
                setActive(true);
                observer.disconnect();
            }
        }, { rootMargin: "600px" });
        observer.observe(container.current);
        return () => observer.disconnect();
    }, []);
    const { data, loading, error } = useApi(active && game.gameid ? `/games/${encodeURIComponent(game.gameid)}/prediction` : null);
    return <div ref={container} className={className}>{loading && <p className="mt-4 text-xs text-slate-500">Loading prediction…</p>}{error && <p className="mt-4 text-xs text-slate-500">{error}</p>}{data && <GamePredictionDistribution data={{ ...data, game }} />}</div>;
}
