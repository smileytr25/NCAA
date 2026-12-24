import { useEffect, useRef, useState } from "react";
import { formatNumber } from "../lib/api";

function clamp(value, min, max) {
    return Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100));
}

function actualBand(actual, prediction) {
    if (actual < prediction.q10) return "below 10th";
    if (actual < prediction.q25) return "10th–25th";
    if (actual < prediction.median_pts) return "25th–50th";
    if (actual < prediction.q75) return "50th–75th";
    if (actual < prediction.q90) return "75th–90th";
    return "above 90th";
}

function PregameShift({ baseline, value, projected }) {
    if (!Number.isFinite(baseline) || !Number.isFinite(value)) return null;
    const shift = Math.round((value - baseline) * 10) / 10;
    const label = `${shift < 0 ? "−" : "+"}${Math.abs(shift)}`;
    const description = `${projected ? "Forecast median" : "Final score"} ${value}; pregame median ${baseline}; ${Math.abs(shift)} points ${shift < 0 ? "below" : "above"} pregame`;
    return <span title={description} aria-label={description} className="badge badge-accent h-5 px-1.5 text-[11px] tabular-nums">{label} <span className="font-medium opacity-75">vs pregame</span></span>;
}

function DistributionRow({ name, prediction, pregame, actual, liveScore, delta, min, max, accent, projected, compact }) {
    if (!prediction || prediction.q5 === undefined) return null;
    const actualPosition = clamp(projected ? prediction.median_pts : actual, min, max);
    const medianPosition = clamp(prediction.median_pts, min, max);
    const range80Left = clamp(prediction.q10, min, max);
    const range80Right = clamp(prediction.q90, min, max);
    const range50Left = clamp(prediction.q25, min, max);
    const range50Right = clamp(prediction.q75, min, max);
    const outsideRange = actual < prediction.q5 || actual > prediction.q95;

    return <div className={compact ? "mt-4 first:mt-1" : "mt-5"}>
        <div className="mb-2.5 text-[13px]">
            <div className="flex min-w-0 items-center justify-between gap-2 leading-4">
                <span title={name} className="flex min-w-0 items-center gap-2 font-semibold text-slate-100"><i aria-hidden="true" className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: accent }} /><span className="truncate">{name}</span></span>
                {projected && <span className="shrink-0 text-[12px] tabular-nums text-slate-400">Projected final <strong className="font-semibold text-slate-100">{formatNumber(prediction.median_pts, 0)}</strong></span>}
            </div>
            <div className="mt-1.5 flex min-h-5 items-center gap-2 pl-[18px] text-[12px] tabular-nums text-slate-400">
                {actual == null ? <span>Projected points</span> : <>
                    <span className="shrink-0">{projected ? "Live" : "Final"} <strong className="font-semibold text-slate-100">{projected ? liveScore : actual}</strong></span>
                    <PregameShift baseline={pregame?.median_pts} value={projected ? prediction.median_pts : actual} projected={projected} />
                    {delta != null && delta !== 0 && <span title="Score change since the previous update" key={`${name}-${delta}-${actual}`} className="score-delta text-[12px] font-bold text-accent">{delta > 0 ? `+${delta}` : delta}</span>}
                </>}
            </div>
        </div>
        <div className={`relative rounded-full bg-white/[0.05] ${compact ? "h-6" : "h-7"}`}>
            <span className="absolute inset-y-1 rounded-full bg-white/[0.04]" style={{ left: `${clamp(prediction.q5, min, max)}%`, right: `${100 - clamp(prediction.q95, min, max)}%` }} />
            <span className="absolute inset-y-1 rounded-full transition-[left,width] duration-1000 ease-travel" style={{ left: `${range80Left}%`, width: `${Math.max(0, range80Right - range80Left)}%`, backgroundColor: `color-mix(in srgb, ${accent} 24%, transparent)` }} />
            <span className="absolute inset-y-1 rounded-full transition-[left,width] duration-1000 ease-travel" style={{ left: `${range50Left}%`, width: `${Math.max(0, range50Right - range50Left)}%`, backgroundColor: `color-mix(in srgb, ${accent} 50%, transparent)` }} />
            {projected && Number.isFinite(pregame?.median_pts) && <span title={`Pregame median ${pregame.median_pts}`} className="absolute -inset-y-1 border-l border-dashed border-white/35 transition-[left] duration-1000 ease-travel" style={{ left: `${clamp(pregame.median_pts, min, max)}%` }} />}
            <span className="absolute inset-y-0.5 w-0.5 -translate-x-1/2 rounded-full bg-white/70 transition-[left] duration-1000 ease-travel" style={{ left: `${medianPosition}%` }} />
            {actual != null && <span className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-slate-100 shadow-[0_0_0_1px_rgba(0,0,0,0.4)] transition-[left] duration-1000 ease-travel" style={{ left: `${actualPosition}%` }} />}
        </div>
        <div className="mt-1.5 flex justify-between text-[11px] tabular-nums text-slate-500"><span>{Math.round(prediction.q5)}</span><span className="text-slate-400">median {formatNumber(prediction.median_pts, 0)}{projected && Number.isFinite(pregame?.median_pts) && <span className="text-slate-500"> · pregame {formatNumber(pregame.median_pts, 0)}</span>}</span><span>{Math.round(prediction.q95)}</span></div>
        {!compact && actual != null && !projected && <p className="mt-1 text-[12px] text-slate-500">{outsideRange ? "Outside pregame 90% range" : `${actualBand(actual, prediction)} pregame percentile`}</p>}
    </div>;
}

export default function GamePredictionDistribution({ data, compact = false }) {
    const prediction = data?.live_prediction || data?.prediction || {};
    // Away first, as on the scoreboard above.
    const names = Object.keys(prediction).filter((key) => prediction[key]?.median_pts !== undefined)
        .sort((a, b) => (b === data?.game?.away_team) - (a === data?.game?.away_team));
    const [firstName, secondName] = names;
    const first = prediction[firstName];
    const second = prediction[secondName];
    const actual = data?.actual;
    const awayScore = actual?.away_points;
    const homeScore = actual?.home_points;
    const liveAwayScore = actual?.live_away_points;
    const liveHomeScore = actual?.live_home_points;
    const projected = actual?.projected === true;
    const awayTeam = data?.game?.away_team;
    const previousScores = useRef({});
    const [scoreDeltas, setScoreDeltas] = useState({});

    useEffect(() => {
        const currentScores = {
            [firstName]: firstName === awayTeam ? (projected ? liveAwayScore : awayScore) : (projected ? liveHomeScore : homeScore),
            [secondName]: secondName === awayTeam ? (projected ? liveAwayScore : awayScore) : (projected ? liveHomeScore : homeScore),
        };
        const nextDeltas = {};
        Object.entries(currentScores).forEach(([name, score]) => {
            const previous = previousScores.current[name];
            if (Number.isFinite(score) && Number.isFinite(previous) && score !== previous) {
                nextDeltas[name] = score - previous;
            }
        });
        previousScores.current = currentScores;
        if (Object.keys(nextDeltas).length === 0) return undefined;
        setScoreDeltas(nextDeltas);
        const timer = window.setTimeout(() => setScoreDeltas({}), 3000);
        return () => window.clearTimeout(timer);
    }, [awayScore, awayTeam, firstName, homeScore, liveAwayScore, liveHomeScore, projected, secondName]);

    if (!first || !second || !actual) return null;

    const pregame = data.prediction || {};
    const min = Math.max(0, Math.floor(Math.min(first.q5, second.q5, pregame[firstName]?.median_pts ?? first.q5, pregame[secondName]?.median_pts ?? second.q5, awayScore ?? first.q5, homeScore ?? second.q5) - 5));
    const max = Math.ceil(Math.max(first.q95, second.q95, pregame[firstName]?.median_pts ?? first.q95, pregame[secondName]?.median_pts ?? second.q95, awayScore ?? first.q95, homeScore ?? second.q95) + 5);
    const completed = !projected && awayScore != null && homeScore != null;
    const upsetChance = data.metrics?.upset_risk?.median;
    const blowoutChance = data.metrics?.blowout_probability?.median;

    return <div className={compact ? "" : "mt-6 border-t border-line pt-5"}>
        <DistributionRow name={firstName} prediction={first} pregame={pregame[firstName]} actual={firstName === data.game?.away_team ? awayScore : homeScore} liveScore={firstName === data.game?.away_team ? liveAwayScore : liveHomeScore} delta={scoreDeltas[firstName]} min={min} max={max} accent={firstName === data.game?.home_team ? "var(--viz-home)" : "var(--viz-away)"} projected={projected} compact={compact} />
        <DistributionRow name={secondName} prediction={second} pregame={pregame[secondName]} actual={secondName === data.game?.away_team ? awayScore : homeScore} liveScore={secondName === data.game?.away_team ? liveAwayScore : liveHomeScore} delta={scoreDeltas[secondName]} min={min} max={max} accent={secondName === data.game?.home_team ? "var(--viz-home)" : "var(--viz-away)"} projected={projected} compact={compact} />
        <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1.5 text-[12px] text-slate-500">{awayScore != null && <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full border-2 border-surface bg-slate-100 shadow-[0_0_0_1px_rgba(255,255,255,0.2)]" />{projected ? "forecast" : "final score"}</span>}{projected && <span className="inline-flex items-center gap-1.5"><i className="h-2.5 border-l border-dashed border-white/40" />pregame median</span>}<span className="inline-flex items-center gap-1.5"><i className="h-2 w-3 rounded-sm bg-white/35" />50%</span><span className="inline-flex items-center gap-1.5"><i className="h-2 w-3 rounded-sm bg-white/15" />80% range</span></div>
        <div className="mt-5 flex items-center justify-between gap-3 border-t border-line pt-4 text-[13px]"><span className="min-w-0 truncate font-medium text-slate-200" title={actual.winner || actual.favorite}>{actual.winner ? `${projected ? "Projected winner" : "Winner"}: ${actual.winner}` : `Favorite: ${actual.favorite || "—"}`}</span><span className="shrink-0 text-[12px] text-slate-500">{projected ? "Live odds" : "Pregame odds"}</span></div>
        <dl className="stat-grid mt-3 grid-cols-2">
            {[[data.metrics?.underdog ? `${data.metrics.underdog} upset chance` : "Upset chance", upsetChance], [`Blowout chance${Number.isFinite(data.metrics?.blowout_probability?.margin) ? ` (${data.metrics.blowout_probability.margin}+)` : ""}`, blowoutChance]].map(([label, value]) => <div key={label} className={`stat ${compact ? "py-3" : ""}`}><dt className="stat-label">{label}</dt><dd className="stat-value text-[22px]">{value == null ? "—" : `${Math.round(value * 100)}%`}</dd></div>)}
        </dl>
        <p className="mt-3 text-[12px] leading-5 text-slate-500">{projected ? "Shift = forecast median − pregame median." : completed ? "Final score against the original pregame forecast." : "Pregame scoring ranges and win probabilities."}</p>
    </div>;
}
