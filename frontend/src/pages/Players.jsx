import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../lib/useApi";
import { formatNumber } from "../lib/api";
import { DataState, PageHeading, PageShell, PlayerPortrait } from "../components/PlatformUI";

function Players() {
    const [input, setInput] = useState("");
    const [query, setQuery] = useState("");
    const { data, loading, error } = useApi("/players", { q: query });
    return <PageShell>
        <PageHeading eyebrow="Player directory" title="The players behind the numbers" description="Search by player or team to see season averages and game by game production." />
        <form onSubmit={(event) => { event.preventDefault(); setQuery(input.trim()); }} className="mb-7 flex gap-3"><input value={input} onChange={(event) => setInput(event.target.value)} placeholder="Search player or team…" aria-label="Search player or team" className="min-w-0 flex-1 rounded-lg border border-white/15 bg-[#141c2a] px-4 py-3 text-sm text-white outline-none focus:border-[#e4ba73]" /><button className="rounded-lg bg-[#e4ba73] px-5 text-sm font-semibold text-[#0c111b]" type="submit">Search</button></form>
        <DataState loading={loading} error={error} empty={data?.length === 0 ? "No players found. Try a different name or team." : null}>
            <p className="mb-4 text-xs text-slate-500">Showing up to 80 matches{query ? ` for “${query}”` : ""}</p>
            <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">{data?.map((row) => <Link key={`${row.player}-${row.team}`} to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(row.team)}`} className="flex items-center gap-4 rounded-xl border border-white/10 bg-[#141c2a] p-4 hover:border-[#e4ba73]/50"><PlayerPortrait name={row.player} src={row.photo_url} /><div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-white">{row.player}</p><p className="truncate text-xs text-slate-500">{row.team} · {row.conference || "Independent"}</p><p className="mt-2 text-xs text-slate-400">{formatNumber(row.pts)} PPG · {formatNumber(row.trb)} RPG · {formatNumber(row.ast)} APG</p></div></Link>)}</div>
        </DataState>
    </PageShell>;
}

export default Players;
