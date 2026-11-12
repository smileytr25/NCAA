import { useState } from "react";
import { useApi } from "../hooks/useApi";
import { useTimepoint } from "../hooks/useTimepoint";
import { DataState, Disclosure, Metric, PageHeading, PageShell, SectionHeading, Segmented, SkeletonRows, StatGrid } from "../components/ui";
import EvaluationTrend from "../components/analytics/EvaluationTrend";
import { formatDate, formatNumber } from "../lib/api";

const percent = (value) => value == null ? "—" : `${(value * 100).toFixed(1)}%`;

export default function ModelEvaluation() {
    const { season } = useTimepoint();
    const [cohort, setCohort] = useState("all");
    const { data, loading, error } = useApi("/model/evaluation", { season, cohort }, { refreshInterval: 120000 });
    const summary = data?.summary || {};
    return <PageShell>
        <PageHeading title="Model evaluation" description="How well do the pregame forecasts describe what happens on the court? Scoring error, winner picks, and upset detection, tracked all season." />
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <Segmented label="Evaluation sample" value={cohort} onChange={setCohort} options={[["all", "All saved forecasts"], ["pregame", "Verified pregame"]]} />
            <p className="text-[13px] text-slate-500">{season} · through {formatDate(data?.through_date)}</p>
        </div>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={6} />}>
            <p className="mb-6 text-[14px] leading-6 text-slate-400"><span className="font-semibold tabular-nums text-slate-100">{summary.games || 0}</span> of {data?.completed_games || 0} finals evaluated · {data?.verified_games || 0} verified pregame · {data?.retrospective_games || 0} retrospective · {data?.uncovered_games || 0} without an eligible forecast. <span className="text-slate-500">{cohort === "all" ? "Saved forecasts can include historical reconstructions: useful for backtesting, but not proof of live performance." : "Only immutable forecasts captured before tipoff. Coverage grows as pregame predictions are opened."}</span></p>
            <StatGrid className="mb-10 grid-cols-2 xl:grid-cols-4">
                <Metric label="Winner accuracy" value={percent(summary.winner_accuracy)} detail={`${summary.winner_correct || 0} of ${summary.winner_picks || 0} decisive picks`} />
                <Metric label="Score error (MAE)" value={summary.score_mae == null ? "—" : `${formatNumber(summary.score_mae)} pts`} detail="Average distance from each pregame median" />
                <Metric label="Upset accuracy" value={percent(summary.upset_accuracy)} detail={`${summary.upset_games || 0} games with unequal AP ranks`} />
                <Metric label="80% range coverage" value={percent(summary.coverage80)} detail="Target: 80% of scores inside the range" />
            </StatGrid>
            <EvaluationTrend cumulative={data?.trend || []} daily={data?.daily_trend || []} />
            <div className="mt-14 grid gap-10 lg:grid-cols-2">
                <section>
                    <SectionHeading title="Catching the upset" caption="A lower-ranked AP team winning is the positive class." />
                    <StatGrid className="grid-cols-3">{[["Precision", summary.upset_precision], ["Recall", summary.upset_recall], ["F1 score", summary.upset_f1]].map(([label, value]) => <Metric key={label} label={label} value={percent(value)} />)}</StatGrid>
                    <div className="stat-grid mt-3 grid-cols-2">{[["Called and happened", summary.true_positive], ["Called, didn’t happen", summary.false_positive], ["Missed upset", summary.false_negative], ["Correct non-upset", summary.true_negative]].map(([label, value]) => <div key={label} className="stat py-3.5"><p className="stat-label">{label}</p><p className="mt-1 text-xl font-semibold tabular-nums text-slate-100">{value ?? 0}</p></div>)}</div>
                    <p className="mt-3 text-[12px] leading-5 text-slate-500">Precision: of the upsets called, how many happened? Recall: of the upsets that happened, how many were called? A dash means the denominator is zero.</p>
                </section>
                <section>
                    <SectionHeading title="Inside the distribution" caption="Scoring accuracy, interval calibration, and sharpness." />
                    <div className="card list overflow-hidden">{[["Root mean squared error", summary.score_rmse, "pts"], ["Bias (forecast − final)", summary.score_bias, "pts"], ["Average quantile loss", summary.pinball_loss, "pts"], ["80% interval score", summary.interval_score80, "pts"], ["Average 80% range width", summary.interval_width80, "pts"]].map(([label, value, unit]) => <div key={label} className="list-row min-h-11 justify-between text-[14px]"><span className="text-slate-400">{label}</span><span className="font-semibold tabular-nums text-slate-100">{value == null ? "—" : `${formatNumber(value)} ${unit}`}</span></div>)}</div>
                    <StatGrid className="mt-3 grid-cols-3">{[["50% range", summary.coverage50], ["80% range", summary.coverage80], ["90% range", summary.coverage90]].map(([label, value]) => <Metric key={label} label={label} value={percent(value)} />)}</StatGrid>
                </section>
            </div>
            <section className="mt-14">
                <SectionHeading title="Recent forecast checks" caption="Final scores beside their original pregame medians." />
                <div className="table-wrap"><table className="data-table min-w-[680px]">
                    <thead><tr>{["Date", "Matchup", "Forecast", "Final", "Winner pick", "Sample"].map((label) => <th key={label}>{label}</th>)}</tr></thead>
                    <tbody>{(data?.recent_games || []).map((game) => <tr key={`${game.date}-${game.gameid}`}>
                        <td className="muted whitespace-nowrap">{formatDate(game.date)}</td>
                        <td className="font-medium text-slate-100">{game.away_team}<span className="px-1.5 font-normal text-slate-500">vs</span>{game.home_team}</td>
                        <td className="whitespace-nowrap muted">{formatNumber(game.away_median, 0)}–{formatNumber(game.home_median, 0)}</td>
                        <td className="whitespace-nowrap strong">{game.away_points}–{game.home_points}</td>
                        <td>{game.winner_correct == null ? <span className="muted">No pick</span> : game.winner_correct ? <span className="badge badge-positive">Correct</span> : <span className="badge badge-negative">Missed</span>}</td>
                        <td className="muted">{game.verified_pregame ? "Pregame" : "Retrospective"}</td>
                    </tr>)}</tbody>
                </table>{!summary.games && <p className="px-5 py-8 text-sm text-slate-400">No eligible final-game forecasts in this sample yet. Predictions are scored here as games finish.</p>}</div>
            </section>
            <Disclosure summary="Definitions, coverage, and methodology" className="mt-14 border-t border-line pt-6">
                <p>Winner picks use the higher pregame median. Equal medians are excluded from winner and upset accuracy. Upsets use game-date AP ranks; an unranked team is below a ranked team. Games with neither team ranked or equal ranks are excluded from upset metrics.</p>
                <p>MAE and RMSE use both teams’ final scores. Positive bias means overprediction. Quantile loss averages pinball loss over the 5th, 10th, 25th, 50th, 75th, 90th and 95th percentiles; lower is better. The 80% interval score penalizes wide intervals and misses outside them; lower is better. Coverage compares observed scores with forecast intervals.</p>
                <p>Only stored pregame distributions are evaluated. Live posterior forecasts are excluded. Sports Reference finals supersede ESPN finals. Forecasts with a recorded training-data cutoff on or after the game are excluded. Existing cache timestamps do not prove the prediction preceded tipoff; the verified cohort uses a new immutable archive. Missing forecasts are not silently replaced with new fits.</p>
                <p>Forecast methods in this sample: {Object.entries(data?.methods || {}).map(([name, count]) => `${name.replaceAll("_", " ")}: ${count}`).join(" · ") || "None yet"}. Small early-season samples are unstable; accuracy alone can conceal poor upset recall.</p>
            </Disclosure>
        </DataState>
    </PageShell>;
}
