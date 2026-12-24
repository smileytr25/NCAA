import { useSearchParams } from "react-router-dom";
import { DetailLink } from "../components/DetailNavigation";
import { DataState, PageHeading, PageShell, PlayerPortrait, Segmented, Select, SkeletonRows, TeamMark } from "../components/ui";
import { formatNumber } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { PLAYER_STATS, TEAM_STATS } from "../config/stats";

export default function Stats() {
    const [params, setParams] = useSearchParams();
    const scope = params.get("scope") === "teams" ? "teams" : "players";
    const stats = scope === "players" ? PLAYER_STATS : TEAM_STATS;
    const stat = stats.find(([key]) => key === params.get("stat"))?.[0] || stats[0][0];
    const conference = params.get("conference") || "";
    const setFilters = (filters) => setParams((current) => {
        const next = new URLSearchParams(current);
        for (const [key, value] of Object.entries(filters)) {
            if (value) next.set(key, value);
            else next.delete(key);
        }
        return next;
    }, { replace: true });
    const { data: conferences } = useApi("/conferences");
    const { data, loading, error } = useApi("/leaders", { scope, stat, conference });
    const statLabel = stats.find(([key]) => key === stat)?.[1];
    const top = data?.rows?.[0]?.value;

    return <PageShell>
        <PageHeading title="Leaders" description="Per-game production across Division I. Players and teams qualify after three games." />
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <Segmented label="Leaderboard type" value={scope} onChange={(key) => setFilters({ scope: key, stat: "" })} options={[["players", "Players"], ["teams", "Teams"]]} />
            <Select aria-label="Conference" value={conference} onChange={(event) => setFilters({ conference: event.target.value })} wrapClassName="w-full sm:w-60"><option value="">All conferences</option>{(conferences || []).map((row) => <option key={row.conference} value={row.conference}>{row.conference}</option>)}</Select>
        </div>
        <div role="group" aria-label="Statistic" className="edge-fade -mx-4 mb-6 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:px-0">{stats.map(([key, label]) => <button type="button" key={key} aria-pressed={stat === key} onClick={() => setFilters({ stat: key })} className="chip">{label}</button>)}</div>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={12} />} empty={data?.rows?.length === 0 ? "No qualified leaders yet for this selection." : null}>
            {data?.rows?.length >= 3 && <div className="leader-podium" key={scope+stat+conference}>
                {data.rows.slice(0,3).map((row,i)=><DetailLink className="card card-interactive" key={row.name+row.team}
                    to={scope === "players" ? "/players/"+encodeURIComponent(row.name)+"?team="+encodeURIComponent(row.team) : "/teams/"+encodeURIComponent(row.name)}>
                    <span className="podium-rank" aria-hidden="true">0{i+1}</span>
                    {scope==="players" ? <PlayerPortrait name={row.name} src={row.image_url} size="h-14 w-14"/> : <TeamMark name={row.name} src={row.image_url} size="h-14 w-14"/>}
                    <div className="min-w-0"><small>#{i+1} · {statLabel}</small>
                        <b>{formatNumber(row.value)}</b>
                        <strong className="truncate">{row.name}</strong>
                        <span>{row.team ? row.team+" · " : ""}{row.conference || "Independent"} · {row.games} GP</span>
                    </div>
                </DetailLink>)}
            </div>}
            {data?.rows?.length !== 3 && <div className="card list overflow-hidden">
                <div className="grid grid-cols-[2rem_minmax(0,1fr)_4.5rem] items-center gap-3 px-4 py-2.5 text-[12px] font-medium text-slate-500 sm:grid-cols-[2.5rem_minmax(0,1fr)_10rem_5rem]"><span className="text-right">#</span><span>{scope === "players" ? "Player" : "Team"}</span><span className="hidden sm:block" /><span className="text-right">{statLabel}</span></div>
                {data?.rows?.map((row, index) => data.rows.length >= 3 && index<3 ? null : <DetailLink key={`${row.name}-${row.team || ""}`} to={scope === "players" ? `/players/${encodeURIComponent(row.name)}?team=${encodeURIComponent(row.team)}` : `/teams/${encodeURIComponent(row.name)}`} className="list-row grid grid-cols-[2rem_minmax(0,1fr)_4.5rem] gap-3 sm:grid-cols-[2.5rem_minmax(0,1fr)_10rem_5rem]">
                    <span className={`text-right text-[14px] font-semibold tabular-nums ${index < 3 ? "text-accent" : "text-slate-500"}`}>{index + 1}</span>
                    <span className="flex min-w-0 items-center gap-3">{scope === "players" ? <PlayerPortrait name={row.name} src={row.image_url} size="h-9 w-9" /> : <TeamMark name={row.name} src={row.image_url} size="h-8 w-8" />}<span className="min-w-0"><span className="block truncate text-[15px] font-semibold text-slate-100">{row.name}</span><span className="block truncate text-[13px] text-slate-500">{row.team ? `${row.team} · ` : ""}{row.conference || "Independent"} · {row.games} GP</span></span></span>
                    <span aria-hidden="true" className="meter hidden sm:block"><span style={{ width: `${top ? Math.max(4, Math.min(100, (Number(row.value) / Number(top)) * 100)) : 0}%`, animationDelay: `${Math.min(index, 12) * 30}ms` }} /></span>
                    <span className="text-right text-[17px] font-semibold tabular-nums text-slate-100">{formatNumber(row.value)}</span>
                </DetailLink>)}
            </div>}
        </DataState>
    </PageShell>;
}
