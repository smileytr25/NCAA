import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeftRight, Check, Plus, X } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { DataState, PageHeading, PageShell, SearchField, Select, SkeletonRows, TeamMark } from "../components/ui";

function Teams() {
    const { data, loading, error } = useApi("/teams");
    const [search, setSearch] = useState("");
    const [conference, setConference] = useState("");
    const [picked,setPicked] = useState([]);
    function toggle(team) {
        setPicked(current=>current.includes(team) ? current.filter(value=>value!==team) : [...current,team].slice(0,2));
    }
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
            {picked.length > 0 && <div className="team-tray" aria-label="Selected teams">
                {picked.map(team=><button key={team} className="chip" onClick={()=>toggle(team)} aria-label={"Remove "+team}>{team}<X size={14}/></button>)}
                {picked.length === 1 ? <span role="status">Choose a second team</span> :
                    <Link className="btn btn-primary btn-sm" to={"/matchup?"+new URLSearchParams({team:picked[0],opponent:picked[1]})}>Compare <ArrowLeftRight size={15}/></Link>}
                <button type="button" onClick={()=>setPicked([])} className="btn btn-ghost btn-sm">Clear</button>
            </div>}
            <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={10} />} empty={filtered.length === 0 ? "No teams match those filters." : null}>
                <div className="team-directory">
                    {filtered.map((row) => <div key={row.team} className="team-tile" data-picked={picked.includes(row.team)}><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex min-w-0 flex-1 items-center gap-3.5 px-4 py-3.5">
                        <TeamMark name={row.team} src={row.logo_url} size="h-9 w-9" />
                        <span className="min-w-0 flex-1"><span className="block truncate text-[15px] font-semibold text-slate-100">{row.team}</span><span className="block truncate text-[13px] text-slate-500">{row.conference}</span></span>
                        </Link>
                        <button className="icon-btn min-h-10 min-w-10" type="button" title={`${picked.includes(row.team) ? "Remove from" : "Add to"} Compare: ${row.team}`} aria-label={`${picked.includes(row.team) ? "Remove from" : "Add to"} Compare: ${row.team}`}
                            aria-pressed={picked.includes(row.team)} disabled={picked.length===2 && !picked.includes(row.team)} onClick={()=>toggle(row.team)}>
                            {picked.includes(row.team) ? <Check size={17}/> : <Plus size={17}/>}
                        </button>
                    </div>)}
                </div>
            </DataState>
        </PageShell>
    );
}

export default Teams;
