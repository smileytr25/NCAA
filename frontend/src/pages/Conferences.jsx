import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../lib/useApi";
import { DataState, PageHeading, PageShell, TeamMark } from "../components/PlatformUI";

function Conferences() {
    const [selected, setSelected] = useState("");
    const { data: conferences, loading: namesLoading, error: namesError } = useApi("/conferences");
    const conference = selected || conferences?.[0]?.conference || "";
    const { data, loading, error } = useApi(conference ? `/conferences/${encodeURIComponent(conference)}/standings` : "/conferences", {});
    return <PageShell>
        <PageHeading eyebrow="Conference races" title="Standings" description="Follow every league through conference and overall records." />
        <DataState loading={namesLoading} error={namesError}>
            <select aria-label="Select conference" value={conference} onChange={(event) => setSelected(event.target.value)} className="mb-7 w-full max-w-sm rounded-lg border border-white/15 bg-[#141c2a] px-4 py-3 text-sm text-white">{conferences?.map((row) => <option key={row.conference} value={row.conference}>{row.conference}</option>)}</select>
            <DataState loading={loading} error={error} empty={data?.rows?.length === 0 ? "No conference games are available yet." : null}>
                <div className="overflow-x-auto rounded-xl border border-white/10"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-[#141c2a] text-xs uppercase tracking-wider text-slate-500"><tr><th className="px-4 py-3">Team</th><th className="px-4 py-3 text-right">Conference</th><th className="px-4 py-3 text-right">Overall</th><th className="px-4 py-3 text-right">AP</th></tr></thead><tbody>{data?.rows?.map((row) => <tr key={row.team} className="border-t border-white/5"><td className="px-4 py-3"><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex items-center gap-3 font-medium text-white hover:text-[#e4ba73]"><TeamMark name={row.team} src={row.logo_url} size="h-8 w-8" />{row.team}</Link></td><td className="px-4 py-3 text-right tabular-nums">{row.conference_wins ?? 0}–{row.conference_losses ?? 0}</td><td className="px-4 py-3 text-right tabular-nums">{row.wins}–{row.losses}</td><td className="px-4 py-3 text-right text-[#e4ba73]">{row.ap_rank ? `#${row.ap_rank}` : "—"}</td></tr>)}</tbody></table></div>
            </DataState>
        </DataState>
    </PageShell>;
}

export default Conferences;
