import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { DetailLink } from "../components/DetailNavigation";
import { useApi } from "../hooks/useApi";
import { formatNumber } from "../lib/api";
import { DataState, PageHeading, PageShell, PlayerPortrait, SearchField, Segmented, SkeletonRows } from "../components/ui";

function Players() {
    const [params, setParams] = useSearchParams();
    const order = params.get("sort") || "pts";
    const input = params.get("q") || "";
    const [query, setQuery] = useState(input.trim());
    const update = (key, value) => setParams((current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
    }, { replace: true });
    useEffect(() => {
        const timer = setTimeout(() => setQuery(input.trim()), 300);
        return () => clearTimeout(timer);
    }, [input]);
    const { data, loading, error } = useApi("/players", { q: query });
    const rows = [...(data || [])].sort((a,b)=>(b[order]??-Infinity)-(a[order]??-Infinity));
    return <PageShell>
        <PageHeading title="Players" description="Search by player or team for season averages and game-by-game production." />
        <form role="search" onSubmit={(event) => { event.preventDefault(); setQuery(input.trim()); }} className="mb-6 flex flex-wrap gap-3 sm:flex-row sm:items-center">
            <SearchField value={input} onChange={(value) => update("q", value)} placeholder="Search players or teams" aria-label="Search player or team" className="sm:max-w-md sm:flex-1" />
            <Segmented size="sm" label="Sort displayed players by" options={[["pts","Points"],["trb","Rebounds"],["ast","Assists"]]} value={order} onChange={(value) => update("sort", value)}/>
            {data && <p className="text-[13px] text-slate-500 sm:ml-auto">{data.length >= 80 ? (query ? "Top 80 matches by points" : "Top 80 scorers this season") : `${data.length} ${data.length === 1 ? "player" : "players"}`}{query ? ` for “${query}”` : ""}</p>}
        </form>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={10} />} empty={data?.length === 0 ? "No players found. Try a different name or team." : null}>
            <div className="player-directory stat-grid" data-order={order}>{rows.map((row) => <DetailLink key={`${row.player}-${row.team}`} to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(row.team)}`} className="flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:!bg-raised">
                <PlayerPortrait name={row.player} src={row.photo_url} size="h-11 w-11" />
                <div className="min-w-0 flex-1">
                    <p className="truncate text-[15px] font-semibold text-slate-100">{row.player}</p>
                    <p className="truncate text-[13px] text-slate-500">{row.team} · {row.conference || "Independent"}</p>
                </div>
                <dl className="flex shrink-0 gap-3 text-right">{[["PTS", row.pts], ["REB", row.trb], ["AST", row.ast]].map(([label, value]) => <div key={label} className="flex flex-col-reverse"><dt className="text-xs font-medium text-slate-400">{label}</dt><dd className="text-[14px] font-semibold tabular-nums text-slate-100">{formatNumber(value)}</dd></div>)}</dl>
            </DetailLink>)}</div>
        </DataState>
    </PageShell>;
}

export default Players;
