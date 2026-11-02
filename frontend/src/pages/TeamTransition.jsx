import { Link, useParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, PageShell, PlayerPortrait, SectionHeading, TeamMark } from "../components/ui";
import { TransitionMetrics } from "../components/transition/TransitionSummary";
import { percent, signed } from "../lib/transition";
import RosterDiff from "../components/transition/RosterDiff";
import TeamSections from "../components/TeamSections";
import TransitionConcentration from "../components/transition/TransitionConcentration";

function PlayerChanges({ title, rows, caption, showOrigin = false }) {
    return <section className="mt-10">
        <SectionHeading title={title} caption={caption} />
        {!rows.length ? <p className="rounded-xl border border-white/10 p-5 text-sm text-slate-500">No {title.toLowerCase()} identified from the available rosters.</p> :
            <div className="overflow-x-auto rounded-xl border border-white/10"><table className="w-full min-w-[660px] text-left text-sm">
                <thead className="bg-[#141c2a] text-[10px] uppercase tracking-wider text-slate-500"><tr><th className="px-4 py-3">Player{showOrigin ? " / previous team" : ""}</th>{["GP", "MIN", "PTS", "REB", "AST", "3PM", "eFG%", "TS%", "AST/TO"].map((stat) => <th key={stat} className="px-3 py-3 text-right">{stat}</th>)}</tr></thead>
                <tbody>{rows.map((row) => <tr key={row.player_id || row.player} className="border-t border-white/5">
                    <td className="px-4 py-3"><div className="flex items-center gap-3"><PlayerPortrait name={row.player} src={row.photo_url} size="h-9 w-9" /><div><p className="font-medium text-white">{row.player}</p><p className="mt-1 text-xs text-slate-500">{showOrigin ? row.previous_teams.join(" · ") : row.class_year || "Class unknown"}</p></div></div></td>
                    <td className="px-3 py-3 text-right tabular-nums text-slate-400">{row.previous_stats?.gp ?? "—"}</td>
                    {["mp", "pts", "trb", "ast", "fg3m"].map((stat) => <td key={stat} className="px-3 py-3 text-right tabular-nums text-slate-300">{formatNumber(row.previous_stats?.per_game[stat])}</td>)}
                    {["efg_pct", "ts_pct"].map((stat) => <td key={stat} className="px-3 py-3 text-right tabular-nums text-slate-300">{percent(row.previous_stats?.[stat] == null ? null : row.previous_stats[stat] * 100)}</td>)}<td className="px-3 py-3 text-right tabular-nums text-slate-300">{formatNumber(row.previous_stats?.assist_turnover_ratio, 2)}</td>
                </tr>)}</tbody>
            </table></div>}
    </section>;
}

export default function TeamTransition() {
    const { team } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}/transition`);
    return <PageShell>
        <Link to={`/teams/${encodeURIComponent(team)}`} className="text-sm text-[#e4ba73]">← {team} overview</Link>
        <DataState loading={loading} error={error}>{data && <>
            <div className="mt-7 flex flex-col items-start gap-4 border-b sm:flex-row sm:items-center border-white/10 pb-7"><TeamMark name={team} src={data.profile.logo_url} size="h-16 w-16" /><div><p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#e4ba73]">{data.previous_season} → {data.season}</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-white sm:text-4xl">{team} season transition</h1><p className="mt-2 text-sm text-slate-400">Who returns, who moves on, and what comes next.</p></div></div>
            <TeamSections team={team} />
            <div className="mt-7 rounded-xl border border-white/10 bg-[#141c2a] p-6"><TransitionMetrics data={data} /></div>
            <TransitionConcentration data={data} />
            {!!data.notes.length && <div className="mt-5 border-l-2 border-amber-300/40 pl-4 text-xs leading-6 text-slate-400">{data.notes.map((note) => <p key={note}>{note}</p>)}</div>}
            <section className="mt-10"><SectionHeading title="Roster changes" caption="Red: departures · Green: additions · Neutral: returning players" />
                <div className="mb-4 flex flex-wrap gap-x-5 gap-y-2 text-xs text-slate-400"><span>{data.counts.returning} returning</span><span className="text-rose-300">− {data.counts.departed ?? "—"} departures</span><span className="text-emerald-300">+ {data.counts.transfers} transfers</span><span className="text-emerald-300">+ {data.counts.freshmen} freshmen</span>{data.counts.unclassified > 0 && <span>{data.counts.unclassified} additions with unknown history</span>}</div>
                <RosterDiff data={data} />
            </section>
            <section className="mt-10"><SectionHeading title="Returning production" caption={`Share of ${data.previous_season} totals retained by players on this roster`} />
                <div className="grid gap-x-10 gap-y-5 rounded-xl border border-white/10 bg-[#141c2a] p-6 sm:grid-cols-2 lg:grid-cols-4">{data.retention.map((stat) => <div key={stat.stat}><div className="mb-2 flex justify-between gap-3 text-xs"><span className="text-slate-400">{stat.label}</span><span className="font-semibold tabular-nums text-white">{percent(stat.percent)}</span></div><div className="h-1.5 overflow-hidden rounded-full bg-white/5"><div className="h-full rounded-full bg-[#e4ba73]" style={{ width: `${Math.min(100, Math.max(0, stat.percent || 0))}%` }} /></div></div>)}</div>
            </section>
            <section className="mt-10"><SectionHeading title="Class & experience" caption="Average class standing: FR = 0, SO = 1, JR = 2, SR = 3, graduate = 4. Unknown classes are excluded." />
                <div className="grid gap-5 sm:grid-cols-2">{[[data.previous_season, data.experience.previous], [data.season, data.experience.current]].map(([season, experience]) => <div key={season} className="rounded-xl border border-white/10 bg-[#141c2a] p-5"><div className="mb-5 flex justify-between gap-3"><p className="text-sm font-semibold text-white">{season}</p><p className="text-xs text-slate-400">{formatNumber(experience.average, 2)} average · {experience.known}/{experience.total} known</p></div><div className="flex items-end gap-3">{experience.distribution.map((group) => <div key={group.class_year} className="flex-1 text-center"><p className="mb-1 text-xs text-slate-300">{group.count}</p><div className="flex h-16 items-end rounded-sm bg-white/[0.03]"><div className="w-full rounded-sm bg-[#e4ba73]/60" style={{ height: `${experience.total ? group.count / experience.total * 100 : 0}%` }} /></div><p className="mt-2 text-[10px] text-slate-500">{group.class_year}</p></div>)}</div></div>)}</div>
                <p className="mt-3 text-xs text-slate-500">Change: {signed(data.experience.change)} class years per player. Class standing is a proxy for experience, not age or remaining eligibility.</p>
            </section>
            <PlayerChanges title="Incoming transfers" rows={data.transfers} showOrigin caption={`${data.previous_season} per-game production at previous teams; roster-only matches may have no statistics.`} />
            <PlayerChanges title="Returning core" rows={data.returning} caption={`${data.previous_season} per-game production for ${team}`} />
            <PlayerChanges title="Departures" rows={data.departures} caption="No longer on the current roster; departure does not imply a transfer." />
            {data.freshmen.length > 0 && <section className="mt-10"><SectionHeading title="Freshmen" caption="First-year players with no previous-season college roster or box-score match" /><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{data.freshmen.map((row) => <div key={row.player_id} className="flex items-center gap-3 rounded-xl border border-white/10 bg-[#141c2a] p-4"><PlayerPortrait name={row.player} src={row.photo_url} size="h-10 w-10" /><div><p className="text-sm font-medium text-white">{row.player}</p><p className="mt-1 text-xs text-slate-500">{[row.class_year, row.height, row.weight != null ? `${row.weight} lb` : null].filter(Boolean).join(" · ")}</p></div></div>)}</div></section>}
            <p className="mt-10 border-t border-white/10 pt-5 text-xs leading-6 text-slate-500">Statistics use stored box scores{data.previous_stats_through ? ` through ${formatDate(data.previous_stats_through)}` : ""}. Returning percentages divide returning-player totals by all stored player totals for the previous team. Rosters are season snapshots; transfer matches prefer player IDs, then unambiguous name-and-team evidence. eFG% adds half the value of made threes to field goals; shooting percentages use total makes and attempts.</p>
        </>}</DataState>
    </PageShell>;
}
