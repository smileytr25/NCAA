import Methodology from "../components/ui/Methodology";
import { DetailLink } from "../components/DetailNavigation";
import { useState } from "react";
import { useApi } from "../hooks/useApi";
import { useTimepoint } from "../hooks/useTimepoint";
import { DataState, Metric, PageHeading, PageShell, SectionHeading, Segmented, SkeletonRows, StatGrid } from "../components/ui";
import EvaluationTrend from "../components/analytics/EvaluationTrend";
import { formatDate, formatNumber } from "../lib/api";

const percent = (value) => value == null ? "—" : `${(value * 100).toFixed(1)}%`;

export default function ModelEvaluation() {
    const { season } = useTimepoint();
    const [cohort, setCohort] = useState("all");
    const { data, loading, error } = useApi("/model/evaluation", { season, cohort }, { refreshInterval: 120000 });
    const summary = data?.summary || {};
    return <PageShell>
        <PageHeading title="Model evaluation" description="Check how closely saved forecasts matched final scores, winners, and upsets." />
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <Segmented label="Evaluation sample" value={cohort} onChange={setCohort} options={[["all", "All saved forecasts"], ["pregame", "Verified pregame"]]} />
            <p className="text-sm text-slate-300">{season} · through {formatDate(data?.through_date)}</p>
        </div>
        <Methodology><p>Verified pregame includes forecasts archived before tipoff. All saved forecasts also includes retrospective estimates. Upset precision measures how often an upset call was correct. Recall measures how many actual upsets the forecast caught.</p></Methodology>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={6} />}>
            <p className="mb-6 text-[14px] leading-6 text-slate-400"><span className="font-semibold tabular-nums text-slate-100">{summary.games || 0}</span> of {data?.completed_games || 0} finals evaluated (stored box scores and ESPN finals through this date) · {data?.verified_games || 0} verified pregame · {data?.retrospective_games || 0} retrospective · {data?.uncovered_games || 0} without an eligible forecast.</p>
            <StatGrid className="mb-10 grid-cols-2 xl:grid-cols-4">
                <Metric label="Winner accuracy" value={percent(summary.winner_accuracy)} detail={`${summary.winner_correct || 0} of ${summary.winner_picks || 0} decisive picks`} />
                <Metric label="Score error (MAE)" value={summary.score_mae == null ? "—" : `${formatNumber(summary.score_mae)} pts`} detail="Average distance from each pregame median" />
                <Metric label="Upset accuracy" value={percent(summary.upset_accuracy)} detail={`Precision ${percent(summary.upset_precision)} · Recall ${percent(summary.upset_recall)} · ${summary.upset_games || 0} games with unequal AP ranks`} />
                <Metric label="80% range coverage" value={percent(summary.coverage80)} detail="Target: 80% of scores inside the range" />
            </StatGrid>
            <EvaluationTrend cumulative={data?.trend || []} daily={data?.daily_trend || []} />
            <div className="mt-14 grid gap-10 lg:grid-cols-2">
                <section>
                    <SectionHeading title="Catching the upset" caption="A lower-ranked AP team winning is the positive class." />
                    <StatGrid className="grid-cols-3">{[["Precision", summary.upset_precision], ["Recall", summary.upset_recall], ["F1 score", summary.upset_f1]].map(([label, value]) => <Metric key={label} label={label} value={percent(value)} />)}</StatGrid>
                    <div className="stat-grid mt-3 grid-cols-2">{[["Called and happened", summary.true_positive], ["Called, didn’t happen", summary.false_positive], ["Missed upset", summary.false_negative], ["Correct non-upset", summary.true_negative]].map(([label, value]) => <div key={label} className="stat py-3.5"><p className="stat-label">{label}</p><p className="mt-1 text-xl font-semibold tabular-nums text-slate-100">{value ?? 0}</p></div>)}</div>
                </section>
                <section>
                    <SectionHeading title="Inside the distribution" caption="Scoring accuracy, interval calibration, and sharpness." />
                    <div className="card list overflow-hidden">{[["Root mean squared error", summary.score_rmse, "pts"], ["Bias (forecast − final)", summary.score_bias, "pts"], ["Average quantile loss", summary.pinball_loss, "pts"], ["80% interval score", summary.interval_score80, "pts"], ["Average 80% range width", summary.interval_width80, "pts"]].map(([label, value, unit]) => <div key={label} className="list-row min-h-11 justify-between text-[14px]"><span className="text-slate-400">{label}</span><span className="font-semibold tabular-nums text-slate-100">{value == null ? "—" : `${formatNumber(value)} ${unit}`}</span></div>)}</div>
                    <StatGrid className="mt-3 grid-cols-3">{[["50% range", summary.coverage50], ["80% range", summary.coverage80], ["90% range", summary.coverage90]].map(([label, value]) => <Metric key={label} label={label} value={percent(value)} />)}</StatGrid>
                </section>
            </div>
            <section className="mt-14">
                <SectionHeading title="Recent forecast checks" caption="Final scores beside their original pregame medians." />
                <div className="table-wrap"><table className="data-table min-w-[680px] [--row-hover:transparent]">
                    <thead><tr>{["Date", "Matchup", "Forecast", "Final", "Winner pick", "Sample"].map((label) => <th key={label}>{label}</th>)}</tr></thead>
                    <tbody>{(data?.recent_games || []).map((game) => <tr key={`${game.date}-${game.gameid}`}>
                        <td className="muted whitespace-nowrap">{formatDate(game.date)}</td>
                        <td className="font-medium text-slate-100">{game.gameid ? <DetailLink to={game.score_source === "espn" ? `/today?day=${game.date}&team=${encodeURIComponent(game.away_team)}` : `/games/${encodeURIComponent(game.gameid)}`} className="link inline-flex min-h-8 items-center">{game.away_team} vs {game.home_team}</DetailLink> : `${game.away_team} vs ${game.home_team}`}</td>
                        <td className="whitespace-nowrap muted">{formatNumber(game.away_median, 0)}–{formatNumber(game.home_median, 0)}</td>
                        <td className="whitespace-nowrap strong">{game.away_points}–{game.home_points}</td>
                        <td>{game.winner_correct == null ? <span className="muted">No pick</span> : game.winner_correct ? <span className="badge badge-positive">Correct</span> : <span className="badge badge-negative">Missed</span>}</td>
                        <td className="muted">{game.verified_pregame ? "Pregame" : "Retrospective"}</td>
                    </tr>)}</tbody>
                </table>{!summary.games && <p className="px-5 py-8 text-sm text-slate-400">No eligible final-game forecasts in this sample yet. Predictions are scored here as games finish.</p>}</div>
            </section>
        </DataState>
    </PageShell>;
}
