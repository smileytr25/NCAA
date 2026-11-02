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

function DistributionRow({ name, prediction, actual, liveScore, delta, min, max, accent, projected, compact }) {
    if (!prediction || prediction.q5 === undefined) return null;
    const actualPosition = clamp(actual, min, max);
    const medianPosition = clamp(prediction.median_pts, min, max);
    const range80Left = clamp(prediction.q10, min, max);
    const range80Right = clamp(prediction.q90, min, max);
    const range50Left = clamp(prediction.q25, min, max);
    const range50Right = clamp(prediction.q75, min, max);
    const outsideRange = actual < prediction.q5 || actual > prediction.q95;

    return <div className={compact ? "mt-3" : "mt-4"}>
        <div className={`mb-2 flex flex-col justify-end gap-1 text-xs ${compact ? "min-h-[2rem]" : "min-h-[3rem]"}`}>
            <span className="break-words font-semibold text-slate-200">{name}</span>
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] tabular-nums text-slate-400">{actual == null ? "Projected points" : <><span>{projected ? "Projected final" : "Actual"} <strong className="text-white">{actual}</strong></span>{projected && liveScore != null && <span>Live {liveScore}</span>}{delta != null && delta !== 0 && <span key={`${name}-${delta}-${actual}`} className="score-delta font-bold text-[#e4ba73]">{delta > 0 ? `+${delta}` : delta}</span>}<span>{outsideRange ? "Outside 90% range" : `${actualBand(actual, prediction)} percentile`}</span></>}</span>
        </div>
        <div className="relative h-8 rounded-full border border-white/10 bg-[#0a1019]">
            <span className="absolute inset-y-1 rounded-full bg-white/[0.03]" style={{ left: `${clamp(prediction.q5, min, max)}%`, right: `${100 - clamp(prediction.q95, min, max)}%` }} />
            <span className="absolute inset-y-1 rounded-full" style={{ left: `${range80Left}%`, width: `${Math.max(0, range80Right - range80Left)}%`, backgroundColor: `${accent}33` }} />
            <span className="absolute inset-y-1 rounded-full" style={{ left: `${range50Left}%`, width: `${Math.max(0, range50Right - range50Left)}%`, backgroundColor: `${accent}66` }} />
            <span className="absolute inset-y-0 w-px bg-white/50 transition-[left] duration-1000 ease-out" style={{ left: `${medianPosition}%` }} />
            {actual != null && <><span className="absolute -top-1 h-10 w-0.5 bg-[#e4ba73] shadow-[0_0_8px_rgba(228,186,115,0.8)] transition-[left] duration-1000 ease-out" style={{ left: `${actualPosition}%` }} />
            <span className="absolute -top-1 h-2 w-2 -translate-x-1/2 rounded-full bg-[#e4ba73] transition-[left] duration-1000 ease-out" style={{ left: `${actualPosition}%` }} /></>}
        </div>
        <div className="mt-1 flex justify-between text-[10px] tabular-nums text-slate-600"><span>{Math.round(prediction.q5)}</span><span className="text-slate-400">median {formatNumber(prediction.median_pts, 0)}</span><span>{Math.round(prediction.q95)}</span></div>
    </div>;
}

export default function GamePredictionDistribution({ data, compact = false }) {
    const prediction = data?.prediction || {};
    const names = Object.keys(prediction).filter((key) => prediction[key]?.median_pts !== undefined);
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

    const min = Math.max(0, Math.floor(Math.min(first.q5, second.q5) - 5));
    const max = Math.ceil(Math.max(first.q95, second.q95) + 5);
    const favoriteWin = actual.winner === actual.favorite;
    const upsetChance = data.metrics?.upset_risk?.median;
    const blowoutChance = data.metrics?.blowout_probability?.median;

    return <div className={compact ? "pt-1" : "mt-5 border-t border-white/10 pt-4"}>
        <DistributionRow name={firstName} prediction={first} actual={firstName === data.game?.away_team ? awayScore : homeScore} liveScore={firstName === data.game?.away_team ? liveAwayScore : liveHomeScore} delta={scoreDeltas[firstName]} min={min} max={max} accent="#7dd3fc" projected={projected} compact={compact} />
        <DistributionRow name={secondName} prediction={second} actual={secondName === data.game?.away_team ? awayScore : homeScore} liveScore={secondName === data.game?.away_team ? liveAwayScore : liveHomeScore} delta={scoreDeltas[secondName]} min={min} max={max} accent="#c4b5fd" projected={projected} compact={compact} />
        <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-slate-500">{awayScore != null && <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-[#e4ba73]" />{projected ? "projected final" : "actual score"}</span>}<span><i className="mr-1 inline-block h-2 w-2 rounded-sm bg-white/30" />50% range</span><span><i className="mr-1 inline-block h-2 w-2 rounded-sm bg-white/15" />80% range</span></div>
        <p className="mt-4 text-xs text-slate-400">{favoriteWin || !data.actual.winner ? `Favorite: ${data.actual.favorite}` : `${projected ? "Projected winner" : "Winner"}: ${data.actual.winner}`}</p>
        <dl className="mt-3 grid grid-cols-2 gap-3">
            {[["Upset chance", upsetChance], ["Blowout chance", blowoutChance]].map(([label, value]) => <div key={label} className="rounded-lg border border-white/10 bg-[#0c111b] px-3 py-3"><dt className="text-[11px] text-slate-400">{label}</dt><dd className="mt-1 text-xl font-semibold tabular-nums text-[#e4ba73]">{value == null ? "—" : `${Math.round(value * 100)}%`}</dd></div>)}
        </dl>
    </div>;
}
