import { useApi } from "../hooks/useApi";
import { liveProbabilityMatches } from "../lib/freshness";
import { fromSide } from "../lib/winProbability";

const percent = (p) => `${Math.round(p * 100)}%`;

/** One line on a live game card: who the model favors right now, and a small trace of the game so far. */
export default function LiveWinProbability({ game }) {
    // The score in the request makes a new basket refetch at once; the interval covers quiet stretches.
    const revision = [game.away_points, game.home_points, game.espn_status_period, game.espn_status_display_clock].join(":");
    const { data } = useApi(typeof window === "undefined" ? null : `/games/${encodeURIComponent(game.gameid)}/win-probability`, { score_revision: revision }, { refreshInterval: 30000 });
    const series = data?.series;
    if (!liveProbabilityMatches(game, series)) return null;
    const points = fromSide(series, series.away);
    const last = points.at(-1);
    const leader = last.p >= 0.5 ? series.away : series.home;
    const share = last.p >= 0.5 ? last.p : 1 - last.p;
    const W = 120, H = 22, total = series.game_seconds || 2400;
    const x = (t) => (Math.min(t, total) / total) * W;
    const y = (p) => 2 + (1 - p) * (H - 4);
    const line = points.flatMap((point, i) => (i ? [[point.t, points[i - 1].p], [point.t, point.p]] : [[point.t, point.p]]))
        .map(([t, p], i) => `${i ? "L" : "M"}${x(t).toFixed(1)},${y(p).toFixed(1)}`).join(" ");
    return <div className="mt-2.5 flex items-center gap-2.5 text-[12px]" title={`Win probability from ${series.prior === "market" ? "the pregame betting line" : "Courtside's pregame forecast"} and the score. ${series.away} ${percent(points[0].p)} at tipoff.`}>
        <span className="text-slate-500">Win prob</span>
        <span className="font-semibold tabular-nums text-slate-200">{leader} {percent(share)}</span>
        <svg viewBox={`0 0 ${W} ${H}`} className="ml-auto h-[22px] w-[120px] shrink-0" role="img" aria-label={`${leader} ${percent(share)} to win`}>
            <line x1="0" x2={W} y1={y(0.5)} y2={y(0.5)} stroke="var(--color-line)" strokeWidth="1" />
            <line x1={x(1200)} x2={x(1200)} y1="0" y2={H} stroke="var(--color-line)" strokeWidth="1" strokeDasharray="2 2" />
            <path d={line} fill="none" stroke="var(--color-slate-100)" strokeWidth="1.5" strokeLinejoin="round" />
            <circle cx={x(last.t)} cy={y(last.p)} r="2.5" fill="var(--color-slate-100)" />
        </svg>
    </div>;
}
