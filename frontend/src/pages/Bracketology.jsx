import TeamsToWatch from "../components/bracket/TeamsToWatch";
import { useState } from "react";
import { Link } from "react-router-dom";
import { DataState, PageHeading, PageShell, TeamMark } from "../components/ui";
import TournamentBracket from "../components/bracket/TournamentBracket";
import { formatDate } from "../lib/api";
import { useApi } from "../hooks/useApi";

export default function Bracketology() {
    const [mode, setMode] = useState("projection");
    const [view, setView] = useState("bracket");
    const [selectedRegion, setSelectedRegion] = useState("East");
    const { data, loading, error } = useApi(mode === "watch" ? null : "/bracket/tournament");
    const bracket = data?.[mode];
    const projected = mode === "projection";
    const regions = bracket ? (projected ? bracket.region_names : bracket.regions) : [];
    const region = regions.includes(selectedRegion) ? selectedRegion : regions[0];
    const field = bracket?.field || [];

    return <PageShell>
        <PageHeading eyebrow="Tournament picture" title="The road to a championship" description="Compare the final pre-tournament field projection with the actual NCAA tournament. Every view follows the selected season and date." />
        <div role="tablist" aria-label="Tournament perspective" className="mb-7 inline-flex max-w-full flex-wrap gap-1 rounded-xl border border-white/10 bg-[#141c2a] p-1">{[["projection", "Projected bracket"], ["actual", "Actual tournament"], ["watch", "Teams to watch"]].map(([key, label]) => <button key={key} id={`${key}-tab`} role="tab" aria-selected={mode === key} aria-controls="bracket-panel" onClick={() => setMode(key)} className={`rounded-lg px-4 py-3 text-sm font-semibold transition-colors sm:px-6 ${mode === key ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-400 hover:text-white"}`}>{label}</button>)}</div>
        {mode === "watch" ? <div role="tabpanel" id="bracket-panel" aria-labelledby="watch-tab"><TeamsToWatch /></div> : <DataState loading={loading} error={error}>{data && <div role="tabpanel" id="bracket-panel" aria-labelledby={`${mode}-tab`}>
            {!bracket ? <div className="rounded-xl border border-white/10 bg-[#141c2a] p-7"><p className="text-xs uppercase tracking-wider text-[#e4ba73]">{data.season}</p><h2 className="mt-3 text-xl font-semibold text-white">{projected ? "Projection not available yet" : "Tournament field not available yet"}</h2><p className="mt-3 text-sm leading-6 text-slate-400">{projected ? data.projection_message : data.actual_message}</p><p className="mt-3 text-xs text-slate-500">Choose a later point in this season or switch to a completed season.</p></div> : <>
                <div className="mb-6 grid gap-3 sm:grid-cols-3">{[["Season", data.season], [projected ? "NET snapshot" : "Results through", formatDate(projected ? bracket.through_date : data.as_of)], [projected ? "Model data frozen" : "Completed NCAA games", projected ? formatDate(bracket.cutoff_date) : `${bracket.completed_games} / ${bracket.games.length}`]].map(([label, value]) => <div key={label} className="rounded-xl border border-white/10 bg-[#141c2a] p-4"><p className="text-[10px] uppercase tracking-widest text-slate-500">{label}</p><p className="mt-2 text-xl font-semibold text-white">{value}</p></div>)}</div>
                <div className="mb-7 border-l-2 border-[#e4ba73]/40 pl-4 text-sm leading-6 text-slate-400">{projected ? <><p>{bracket.model_method} · Neutral-site scores and winners simulated through the championship.</p><p className="mt-1 text-xs text-slate-500">Reconstructed from the last available NET snapshot before the tournament. Field, seeding, regional assignments, and national pairings are estimates. Predictions stay frozen as actual results come in.</p></> : <p>Official NCAA tournament matchups and scores. Click a completed matchup to open its box score.</p>}</div>
                <div className="mb-5 flex flex-wrap items-center justify-between gap-4"><div className="flex flex-wrap gap-2" aria-label="Bracket region">{regions.map((name) => <button key={name} aria-pressed={name === region} onClick={() => setSelectedRegion(name)} className={`rounded-full border px-4 py-2 text-xs transition-colors ${name === region ? "border-[#e4ba73]/60 bg-[#e4ba73]/10 text-[#e4ba73]" : "border-white/10 text-slate-400 hover:text-white"}`}>{name}</button>)}</div><div className="flex gap-3 text-xs">{[["bracket", "Bracket"], ["field", "Full field"]].map(([key, label]) => <button key={key} onClick={() => setView(key)} aria-pressed={view === key} className={view === key ? "text-[#e4ba73]" : "text-slate-500 hover:text-white"}>{label}</button>)}</div></div>
                {view === "bracket" ? <TournamentBracket data={bracket} region={region} projected={projected} /> : <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{field.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="flex min-w-0 items-center gap-3 rounded-xl border border-white/10 bg-[#141c2a] p-4 hover:border-[#e4ba73]/40"><span className="w-4 text-xs text-[#e4ba73]">{team.seed}</span><TeamMark name={team.team} src={team.logo_url} size="h-8 w-8" /><span className="min-w-0 truncate text-sm text-white">{team.team}</span></Link>)}</div>}
                <details className="mt-10 border-t border-white/10 pt-5 text-xs leading-6 text-slate-500"><summary className="cursor-pointer text-slate-400">Sources & methodology</summary>{projected ? <><p className="mt-3">{bracket.method}</p><p className="mt-2">{bracket.model_note}</p><p className="mt-2">{bracket.auto_count} automatic places · {bracket.at_large_count} at-large places · {bracket.proxy_count} conference-leader placeholders.</p>{bracket.source_url && <a href={bracket.source_url} className="mt-2 inline-block text-[#e4ba73] underline">Historical NET source</a>}</> : <><p className="mt-3">Tournament membership, seeds, rounds, and regions come from the season’s tournament bracket, not from AP ranks or a March date filter. Source games are matched to stored box scores using their date and both teams with name mappings applied.</p><a href={bracket.source_url} className="mt-2 inline-block text-[#e4ba73] underline">Tournament source</a></>}</details>
            </>}
        </div>}</DataState>}
    </PageShell>;
}
