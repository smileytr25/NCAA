import { useParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { BackLink, DataState, PageShell, PlayerPortrait, SectionHeading, SkeletonRows, TeamMark } from "../components/ui";
import EntityHeader from "../components/ui/EntityHeader";
import { TransitionMetrics } from "../components/transition/TransitionSummary";
import { percent, signed } from "../lib/transition";
import RosterDiff from "../components/transition/RosterDiff";
import TeamSections from "../components/TeamSections";
import TransitionConcentration from "../components/transition/TransitionConcentration";

function recruitingLine(recruit) {
    return [recruit.national_rank && `No. ${recruit.national_rank} nationally`,
        recruit.position_rank && `No. ${recruit.position_rank} ${recruit.position || "at position"}`,
        recruit.state_rank && `No. ${recruit.state_rank} in ${recruit.state || "state"}`].filter(Boolean).join(" · ");
}

function PlayerChanges({ title, rows, caption, showOrigin = false }) {
    return <section className="mt-14">
        <SectionHeading title={title} caption={caption} />
        {!rows.length ? <p className="text-sm text-slate-500">No {title.toLowerCase()} identified from the available rosters.</p> :
            <div className="table-wrap"><table className="data-table min-w-[680px]">
                <thead><tr><th>Player{showOrigin ? " · previous team" : ""}</th>{["GP", "MIN", "PTS", "REB", "AST", "3PM", "eFG%", "TS%", "AST/TO"].map((stat) => <th key={stat} className="num">{stat}</th>)}</tr></thead>
                <tbody>{rows.map((row) => <tr key={row.player_id || row.player}>
                    <td><div className="flex items-center gap-3"><PlayerPortrait name={row.player} src={row.photo_url} size="h-8 w-8" /><div className="min-w-0"><p className="truncate font-medium text-slate-100">{row.player}</p><p className="truncate text-[12px] text-slate-500">{showOrigin ? row.previous_teams.join(" · ") : row.class_year || "Class unknown"}</p></div></div></td>
                    <td className="num muted">{row.previous_stats?.gp ?? "—"}</td>
                    {["mp", "pts", "trb", "ast", "fg3m"].map((stat) => <td key={stat} className={`num ${stat === "pts" ? "strong" : ""}`}>{formatNumber(row.previous_stats?.per_game[stat])}</td>)}
                    {["efg_pct", "ts_pct"].map((stat) => <td key={stat} className="num">{percent(row.previous_stats?.[stat] == null ? null : row.previous_stats[stat] * 100)}</td>)}<td className="num">{formatNumber(row.previous_stats?.assist_turnover_ratio, 2)}</td>
                </tr>)}</tbody>
            </table></div>}
    </section>;
}

export default function TeamTransition() {
    const { team } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}/transition`);
    return <PageShell>
        <BackLink to={`/teams/${encodeURIComponent(team)}`}>{team}</BackLink>
        <DataState loading={loading} error={error} skeleton={<div className="mt-6"><SkeletonRows rows={6} /></div>}>{data && <>
            <EntityHeader media={<TeamMark name={team} src={data.profile.logo_url} size="h-16 w-16 sm:h-20 sm:w-20" />} eyebrow={`${data.previous_season} → ${data.season}`} title={team} meta={<span>Who returns, who moves on, and what comes next.</span>} />
            <TeamSections team={team} />
            <TransitionMetrics data={data} />
            <TransitionConcentration data={data} />
            {!!data.notes.length && <div className="callout callout-caution mt-6 flex-col gap-1 text-[13px]">{data.notes.map((note) => <p key={note}>{note}</p>)}</div>}
            <section className="mt-14"><SectionHeading title="Roster changes" caption="Departures, additions, and returning players side by side" />
                <div className="mb-4 flex flex-wrap gap-2 text-[13px]"><span className="badge">{data.counts.returning} returning</span><span className="badge badge-negative">{data.counts.departed ?? "—"} departures</span><span className="badge badge-positive">{data.counts.transfers} transfers</span><span className="badge badge-positive">{data.counts.freshmen} freshmen</span>{data.counts.unclassified > 0 && <span className="badge">{data.counts.unclassified} unknown history</span>}</div>
                <RosterDiff data={data} />
            </section>
            <section className="mt-14"><SectionHeading title="Returning production" caption={`Share of ${data.previous_season} totals retained by players on this roster`} />
                <div className="card grid gap-x-10 gap-y-6 p-6 sm:grid-cols-2 lg:grid-cols-4">{data.retention.map((stat, index) => <div key={stat.stat}><div className="mb-2 flex justify-between gap-3 text-[13px]"><span className="text-slate-400">{stat.label}</span><span className="font-semibold tabular-nums text-slate-100">{percent(stat.percent)}</span></div><div className="meter"><span style={{ width: `${Math.min(100, Math.max(0, stat.percent || 0))}%`, animationDelay: `${index * 40}ms` }} /></div></div>)}</div>
            </section>
            <section className="mt-14"><SectionHeading title="Class and experience" caption="Average class standing: FR 0, SO 1, JR 2, SR 3, graduate 4. Unknown classes are excluded." />
                <div className="grid gap-3 sm:grid-cols-2">{[[data.previous_season, data.experience.previous], [data.season, data.experience.current]].map(([season, experience]) => <div key={season} className="card p-5">
                    <div className="mb-5 flex justify-between gap-3"><p className="text-[15px] font-semibold text-slate-100">{season}</p><p className="text-[13px] tabular-nums text-slate-400">{formatNumber(experience.average, 2)} avg · {experience.known}/{experience.total} known</p></div>
                    <div className="flex items-end gap-3">{experience.distribution.map((group) => <div key={group.class_year} className="flex-1 text-center"><p className="mb-1.5 text-[13px] font-medium tabular-nums text-slate-300">{group.count}</p><div className="flex h-20 items-end overflow-hidden rounded-md bg-white/[0.04]"><div className="w-full origin-bottom rounded-md bg-accent/70" style={{ height: `${experience.total ? group.count / experience.total * 100 : 0}%`, animation: "bar-grow 800ms var(--ease-arrive) both" }} /></div><p className="mt-2 text-[12px] text-slate-500">{group.class_year}</p></div>)}</div>
                </div>)}</div>
                <p className="mt-3 text-[13px] text-slate-500">Change: {signed(data.experience.change)} class years per player. Class standing is a proxy for experience, not age or remaining eligibility.</p>
            </section>
            <PlayerChanges title="Incoming transfers" rows={data.transfers} showOrigin caption={`${data.previous_season} per-game production at previous teams`} />
            <PlayerChanges title="Returning core" rows={data.returning} caption={`${data.previous_season} per-game production for ${team}`} />
            <PlayerChanges title="Departures" rows={data.departures} caption="No longer on the current roster; departure does not imply a transfer." />
            {data.freshmen.length > 0 && <section className="mt-14"><SectionHeading title="Freshmen" caption="First-year players with no previous college roster or box-score match" /><div className="stat-grid sm:grid-cols-2 lg:grid-cols-3">{data.freshmen.map((row) => <div key={row.player_id} className="flex items-center gap-3 px-4 py-3.5"><PlayerPortrait name={row.player} src={row.photo_url} size="h-10 w-10" /><div className="min-w-0"><p className="truncate text-[14px] font-semibold text-slate-100">{row.player}</p><p className="mt-0.5 truncate text-[12px] text-slate-500">{[row.class_year, row.height, row.weight != null ? `${row.weight} lb` : null].filter(Boolean).join(" · ")}</p>{row.recruiting && <p className="mt-1 truncate text-[12px] tabular-nums text-slate-300">{recruitingLine(row.recruiting)}</p>}</div></div>)}</div></section>}
            <p className="prose-note mt-14 border-t border-line pt-6">Statistics use stored box scores{data.previous_stats_through ? ` through ${formatDate(data.previous_stats_through)}` : ""}. Returning percentages divide returning-player totals by all stored player totals for the previous team. Rosters are season snapshots; transfer matches prefer player IDs, then unambiguous name-and-team evidence. eFG% adds half the value of made threes to field goals; shooting percentages use total makes and attempts.</p>
        </>}</DataState>
    </PageShell>;
}
