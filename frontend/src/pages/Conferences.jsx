import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { DataState, PageHeading, PageShell, Select, SkeletonRows, TeamMark } from "../components/ui";

function Conferences() {
    const [selected, setSelected] = useState("");
    const { data: conferences, loading: namesLoading, error: namesError } = useApi("/conferences");
    const conference = selected || conferences?.[0]?.conference || "";
    const { data, loading, error } = useApi(conference ? `/conferences/${encodeURIComponent(conference)}/standings` : "/conferences", {});
    return <PageShell>
        <PageHeading title="Conferences" description="Every league race, by conference and overall record." action={conferences?.length ? <Select aria-label="Select conference" value={conference} onChange={(event) => setSelected(event.target.value)} wrapClassName="w-full sm:w-72">{conferences.map((row) => <option key={row.conference} value={row.conference}>{row.conference}</option>)}</Select> : null} />
        <DataState loading={namesLoading} error={namesError} skeleton={<SkeletonRows rows={10} />}>
            <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={10} />} empty={data?.rows?.length === 0 ? "No conference games are available yet." : null}>
                <h2 className="mb-4 text-xl font-semibold tracking-[-0.015em] text-slate-100">{conference}</h2>
                <p className="mb-4 text-sm text-slate-300">Sorted by conference win percentage, fewer conference losses, overall win percentage, more overall wins, then team name. Official tournament tiebreakers may differ.</p>
                <div className="table-wrap"><table className="data-table min-w-[560px]">
                    <thead><tr><th className="w-12 num">#</th><th>Team</th><th className="num">Conference</th><th className="num">Overall</th><th className="num">AP</th></tr></thead>
                    <tbody>{data?.rows?.map((row, index) => <tr key={row.team}>
                        <td className="num muted">{index + 1}</td>
                        <td><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex items-center gap-3 font-medium text-slate-100 transition-colors hover:text-accent"><TeamMark name={row.team} src={row.logo_url} size="h-7 w-7" />{row.team}</Link></td>
                        <td className="num strong">{row.conference_wins ?? 0}–{row.conference_losses ?? 0}</td>
                        <td className="num">{row.wins}–{row.losses}</td>
                        <td className="num">{row.ap_rank ? <span className="badge badge-accent">{row.ap_rank}</span> : <span className="muted">—</span>}</td>
                    </tr>)}</tbody>
                </table></div>
            </DataState>
        </DataState>
    </PageShell>;
}

export default Conferences;
