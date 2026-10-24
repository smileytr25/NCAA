import { useState } from "react";
import { Link } from "react-router-dom";
import SearchPicker from "../components/SearchPicker";
import { DataState, PageHeading, PageShell, PlayerPortrait, TeamMark } from "../components/PlatformUI";
import { formatNumber } from "../lib/api";
import { useApi } from "../lib/useApi";

const playerStats = [["pts", "Points"], ["trb", "Rebounds"], ["ast", "Assists"], ["fg3m", "Three-pointers"], ["stl", "Steals"], ["blk", "Blocks"]];
const teamStats = [["team_pts", "Points"], ["team_trb", "Rebounds"], ["team_ast", "Assists"], ["team_netrtg", "Net rating"]];

export default function Stats() {
    const [scope, setScope] = useState("players");
    const [stat, setStat] = useState("pts");
    const [conference, setConference] = useState("");
    const { data: conferences } = useApi("/conferences");
    const { data, loading, error } = useApi("/leaders", { scope, stat, conference });
    const stats = scope === "players" ? playerStats : teamStats;
    const conferenceChoices = [{ value: "", label: "National", subtitle: "All conferences" }, ...(conferences || []).map((row) => ({ value: row.conference, label: row.conference }))];

    return <PageShell>
        <PageHeading eyebrow="Season leaders" title="The numbers that stand out" description="Per game production across Division I. Players and teams qualify after three stored games." />
        <div className="mb-8 rounded-2xl border border-white/10 bg-[#121a28] p-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-5 border-b border-white/10 pb-5"><div className="flex gap-1 rounded-xl border border-white/10 bg-[#0c111b] p-1" aria-label="Leaderboard type">{[["players", "Players"], ["teams", "Teams"]].map(([key, label]) => <button type="button" key={key} aria-pressed={scope === key} onClick={() => { setScope(key); setStat(key === "players" ? "pts" : "team_pts"); }} className={`rounded-lg px-5 py-2.5 text-sm font-semibold transition ${scope === key ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-400 hover:text-white"}`}>{label}</button>)}</div><div className="w-full sm:w-64"><SearchPicker label="Conference" value={conference} options={conferenceChoices} onSelect={setConference} placeholder="Search conferences" /></div></div>
            <div className="flex flex-wrap gap-2 pt-5" aria-label="Statistic">{stats.map(([key, label]) => <button type="button" key={key} aria-pressed={stat === key} onClick={() => setStat(key)} className={`rounded-full border px-4 py-2 text-sm font-medium transition ${stat === key ? "border-[#e4ba73] bg-[#e4ba73]/15 text-[#e4ba73]" : "border-white/10 text-slate-400 hover:border-white/30 hover:text-white"}`}>{label}</button>)}</div>
        </div>
        <DataState loading={loading} error={error} empty={data?.rows?.length === 0 ? "No qualified leaders yet for this selection." : null}>
            <div className="overflow-hidden rounded-xl border border-white/10"><div className="grid grid-cols-[44px_1fr_70px] gap-3 bg-white/5 px-5 py-3 text-xs font-semibold uppercase tracking-wider text-slate-500"><span>Rank</span><span>{scope === "players" ? "Player" : "Team"}</span><span className="text-right">{stats.find(([key]) => key === stat)?.[1]}</span></div>{data?.rows?.map((row, index) => <Link key={`${row.name}-${row.team || ""}`} to={scope === "players" ? `/players/${encodeURIComponent(row.name)}?team=${encodeURIComponent(row.team)}` : `/teams/${encodeURIComponent(row.name)}`} className="grid grid-cols-[44px_1fr_70px] items-center gap-3 border-t border-white/5 px-5 py-3 hover:bg-white/[0.03]"><span className="font-semibold tabular-nums text-[#e4ba73]">{index + 1}</span><span className="flex min-w-0 items-center gap-3">{scope === "players" ? <PlayerPortrait name={row.name} src={row.image_url} size="h-9 w-9" /> : <TeamMark name={row.name} src={row.image_url} size="h-9 w-9" />}<span className="min-w-0"><span className="block truncate text-sm font-semibold text-white">{row.name}</span><span className="block truncate text-xs text-slate-500">{row.team ? `${row.team} · ` : ""}{row.conference || "Independent"} · {row.games} GP</span></span></span><span className="text-right text-lg font-semibold tabular-nums text-white">{formatNumber(row.value)}</span></Link>)}</div>
        </DataState>
    </PageShell>;
}
