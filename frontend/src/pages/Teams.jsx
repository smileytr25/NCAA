import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeftRight, ChevronRight } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { DataState, PageHeading, PageShell, SearchField, Select, SkeletonRows, TeamMark } from "../components/ui";

function Teams() {
    const { data, loading, error } = useApi("/teams");
    const [search, setSearch] = useState("");
    const [conference, setConference] = useState("");
    const conferences = useMemo(() => [...new Set((data || []).map((row) => row.conference).filter(Boolean))].sort(), [data]);
    const filtered = (data || []).filter((row) => row.team.toLowerCase().includes(search.toLowerCase()) && (!conference || row.conference === conference));

    return (
        <PageShell>
            <PageHeading title="Teams" description="Every Division I program: form, production, results, and what’s next." action={<Link to="/matchup" className="btn btn-secondary"><ArrowLeftRight aria-hidden="true" size={16} strokeWidth={2} />Compare teams</Link>} />
            <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center">
                <SearchField aria-label="Search teams" placeholder="Search teams" value={search} onChange={setSearch} className="sm:max-w-sm sm:flex-1" />
                <Select aria-label="Filter by conference" value={conference} onChange={(event) => setConference(event.target.value)} wrapClassName="sm:w-60"><option value="">All conferences</option>{conferences.map((name) => <option key={name}>{name}</option>)}</Select>
                {data && <p className="text-[13px] tabular-nums text-slate-500 sm:ml-auto">{filtered.length} {filtered.length === 1 ? "team" : "teams"}</p>}
            </div>
            <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={10} />} empty={filtered.length === 0 ? "No teams match those filters." : null}>
                <div className="stat-grid sm:grid-cols-2 lg:grid-cols-3">
                    {filtered.map((row) => <Link key={row.team} to={`/teams/${encodeURIComponent(row.team)}`} className="group flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:!bg-raised">
                        <TeamMark name={row.team} src={row.logo_url} size="h-9 w-9" />
                        <span className="min-w-0 flex-1"><span className="block truncate text-[15px] font-semibold text-slate-100">{row.team}</span><span className="block truncate text-[13px] text-slate-500">{row.conference}</span></span>
                        <ChevronRight aria-hidden="true" size={17} strokeWidth={2} className="shrink-0 text-slate-600 transition-transform group-hover:translate-x-0.5 group-hover:text-slate-300" />
                    </Link>)}
                </div>
            </DataState>
        </PageShell>
    );
}

export default Teams;
