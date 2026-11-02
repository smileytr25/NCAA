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

function DistributionRow({ name, prediction, actual, min, max, accent }) {
    if (!prediction || prediction.q5 === undefined) return null;
    const actualPosition = clamp(actual, min, max);
    const medianPosition = clamp(prediction.median_pts, min, max);
    const range80Left = clamp(prediction.q10, min, max);
    const range80Right = clamp(prediction.q90, min, max);
    const range50Left = clamp(prediction.q25, min, max);
    const range50Right = clamp(prediction.q75, min, max);
    const outsideRange = actual < prediction.q5 || actual > prediction.q95;

    return <div className="mt-4">
        <div className="mb-2 flex items-center justify-between gap-3 text-xs">
            <span className="truncate font-semibold text-slate-200">{name}</span>
            <span className="shrink-0 tabular-nums text-slate-400">{actual == null ? "Projected points" : <>actual <strong className="text-white">{actual}</strong> · {outsideRange ? "outside 90%" : actualBand(actual, prediction)}</>}</span>
        </div>
        <div className="relative h-8 rounded-full border border-white/10 bg-[#0a1019]">
            <span className="absolute inset-y-1 rounded-full bg-white/[0.03]" style={{ left: `${clamp(prediction.q5, min, max)}%`, right: `${100 - clamp(prediction.q95, min, max)}%` }} />
            <span className="absolute inset-y-1 rounded-full" style={{ left: `${range80Left}%`, width: `${Math.max(0, range80Right - range80Left)}%`, backgroundColor: `${accent}33` }} />
            <span className="absolute inset-y-1 rounded-full" style={{ left: `${range50Left}%`, width: `${Math.max(0, range50Right - range50Left)}%`, backgroundColor: `${accent}66` }} />
            <span className="absolute inset-y-0 w-px bg-white/50" style={{ left: `${medianPosition}%` }} />
            {actual != null && <><span className="absolute -top-1 h-10 w-0.5 bg-[#e4ba73] shadow-[0_0_8px_rgba(228,186,115,0.8)]" style={{ left: `${actualPosition}%` }} />
            <span className="absolute -top-1 h-2 w-2 -translate-x-1/2 rounded-full bg-[#e4ba73]" style={{ left: `${actualPosition}%` }} /></>}
        </div>
        <div className="mt-1 flex justify-between text-[10px] tabular-nums text-slate-600"><span>{Math.round(prediction.q5)}</span><span className="text-slate-400">median {formatNumber(prediction.median_pts, 0)}</span><span>{Math.round(prediction.q95)}</span></div>
    </div>;
}

export default function GamePredictionDistribution({ data }) {
    const prediction = data?.prediction || {};
    const names = Object.keys(prediction).filter((key) => prediction[key]?.median_pts !== undefined);
    const [firstName, secondName] = names;
    const first = prediction[firstName];
    const second = prediction[secondName];
    if (!first || !second || !data?.actual) return null;

    const min = Math.max(0, Math.floor(Math.min(first.q5, second.q5) - 5));
    const max = Math.ceil(Math.max(first.q95, second.q95) + 5);
    const awayScore = data.actual.away_points;
    const homeScore = data.actual.home_points;
    const favoriteWin = data.actual.winner === data.actual.favorite;
    const upsetChance = data.metrics?.upset_risk?.median;
    const blowoutChance = data.metrics?.blowout_probability?.median;

    return <div className="mt-5 border-t border-white/10 pt-4">
        <DistributionRow name={firstName} prediction={first} actual={firstName === data.game?.away_team ? awayScore : homeScore} min={min} max={max} accent="#7dd3fc" />
        <DistributionRow name={secondName} prediction={second} actual={secondName === data.game?.away_team ? awayScore : homeScore} min={min} max={max} accent="#c4b5fd" />
        <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-slate-500">{awayScore != null && <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-[#e4ba73]" />actual score</span>}<span><i className="mr-1 inline-block h-2 w-2 rounded-sm bg-white/30" />50% range</span><span><i className="mr-1 inline-block h-2 w-2 rounded-sm bg-white/15" />80% range</span></div>
        <p className="mt-3 text-[11px] text-slate-500">{favoriteWin || !data.actual.winner ? `Favorite: ${data.actual.favorite}` : `Winner: ${data.actual.winner}`} · upset chance {upsetChance == null ? "—" : `${Math.round(upsetChance * 100)}%`} · blowout chance {blowoutChance == null ? "—" : `${Math.round(blowoutChance * 100)}%`}</p>
    </div>;
}
