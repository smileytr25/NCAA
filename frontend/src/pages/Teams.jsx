import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../lib/useApi";
import { DataState, PageHeading, PageShell, TeamMark } from "../components/PlatformUI";

function Teams() {
    const { data, loading, error } = useApi("/teams");
    const [search, setSearch] = useState("");
    const [conference, setConference] = useState("");
    const conferences = useMemo(() => [...new Set((data || []).map((row) => row.conference).filter(Boolean))].sort(), [data]);
    const filtered = (data || []).filter((row) => row.team.toLowerCase().includes(search.toLowerCase()) && (!conference || row.conference === conference));

    return (
        <PageShell>
            <PageHeading eyebrow="Team directory" title="Every program, one view" description="Find a team for its form, player production, results, and upcoming games." action={<Link to="/matchup" className="text-sm font-medium text-[#e4ba73]">Compare two teams →</Link>} />
            <div className="mb-6 grid gap-3 sm:grid-cols-[1fr_220px]">
                <input aria-label="Search teams" placeholder="Search teams…" value={search} onChange={(event) => setSearch(event.target.value)} className="rounded-lg border border-white/15 bg-[#141c2a] px-4 py-3 text-sm text-white outline-none focus:border-[#e4ba73]" />
                <select aria-label="Filter by conference" value={conference} onChange={(event) => setConference(event.target.value)} className="rounded-lg border border-white/15 bg-[#141c2a] px-4 py-3 text-sm text-white outline-none focus:border-[#e4ba73]"><option value="">All conferences</option>{conferences.map((name) => <option key={name}>{name}</option>)}</select>
            </div>
            <DataState loading={loading} error={error} empty={filtered.length === 0 ? "No teams match those filters." : null}>
                <p className="mb-4 text-xs uppercase tracking-wider text-slate-500">{filtered.length} teams</p>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {filtered.map((row) => <Link key={row.team} to={`/teams/${encodeURIComponent(row.team)}`} className="flex items-center gap-4 rounded-xl border border-white/10 bg-[#141c2a] p-4 hover:border-[#e4ba73]/50"><TeamMark name={row.team} src={row.logo_url} /><span className="min-w-0 flex-1"><span className="block truncate text-sm font-semibold text-white">{row.team}</span><span className="mt-1 block truncate text-xs text-slate-500">{row.conference}</span></span><span className="text-slate-500">→</span></Link>)}
                </div>
            </DataState>
        </PageShell>
    );
}

export default Teams;
