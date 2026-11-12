import { useState } from "react";
import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import TeamsToWatch from "../components/bracket/TeamsToWatch";
import TournamentBracket from "../components/bracket/TournamentBracket";
import { DataState, Disclosure, EmptyState, Metric, PageHeading, PageShell, Segmented, SkeletonRows, StatGrid, Tabs, TeamMark } from "../components/ui";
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
        <PageHeading title="Bracket" description="The pre-tournament field projection beside the actual NCAA tournament, following the season and date you’re viewing." />
        <Tabs label="Tournament perspective" panelId="bracket-panel" value={mode} onChange={setMode} className="mb-8" items={[{ key: "projection", label: "Projected bracket" }, { key: "actual", label: "Actual tournament" }, { key: "watch", label: "Teams to watch" }]} />
        {mode === "watch" ? <div role="tabpanel" id="bracket-panel" aria-labelledby="watch-tab"><TeamsToWatch /></div> : <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={8} />}>{data && <div role="tabpanel" id="bracket-panel" aria-labelledby={`${mode}-tab`}>
            {!bracket ? <EmptyState title={projected ? "Projection not available yet" : "Tournament field not available yet"}>
                <p>{projected ? data.projection_message : data.actual_message}</p>
                <p className="mt-2 text-[13px] text-slate-500">Choose a later date in {data.season} or switch to a completed season.</p>
            </EmptyState> : <>
                <StatGrid className="mb-5 grid-cols-1 sm:grid-cols-3">
                    <Metric label="Season" value={data.season} />
                    <Metric label={projected ? "NET snapshot" : "Results through"} value={formatDate(projected ? bracket.through_date : data.as_of)} />
                    <Metric label={projected ? "Model data frozen" : "Completed NCAA games"} value={projected ? formatDate(bracket.cutoff_date) : `${bracket.completed_games} / ${bracket.games.length}`} />
                </StatGrid>
                <div className="callout mb-10"><Info aria-hidden="true" size={17} strokeWidth={2} />{projected ? <div><p>{bracket.model_method} · Neutral-site scores and winners simulated through the championship.</p><p className="mt-1 text-[13px] text-slate-500">Reconstructed from the last NET snapshot before the tournament. Field, seeding, regions, and national pairings are estimates. Predictions stay frozen as results come in.</p></div> : <p>Official NCAA tournament matchups and scores. Select a completed matchup to open its box score.</p>}</div>
                <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
                    <Segmented label="Bracket region" value={region} onChange={setSelectedRegion} options={regions.map((name) => [name, name])} />
                    <Segmented size="sm" label="Bracket view" value={view} onChange={setView} options={[["bracket", "Bracket"], ["field", "Full field"]]} />
                </div>
                {view === "bracket" ? <TournamentBracket data={bracket} region={region} projected={projected} /> : <div className="stat-grid stagger sm:grid-cols-2 lg:grid-cols-4">{field.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="flex min-w-0 items-center gap-3 px-4 py-3 transition-colors hover:!bg-raised"><span className="w-5 text-right text-[13px] font-semibold tabular-nums text-slate-500">{team.seed}</span><TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" /><span className="min-w-0 truncate text-[14px] font-medium text-slate-100">{team.team}</span></Link>)}</div>}
                <Disclosure summary="Sources and methodology" className="mt-14 border-t border-line pt-6">
                    {projected ? <><p>{bracket.method}</p><p>{bracket.model_note}</p><p>{bracket.auto_count} automatic places · {bracket.at_large_count} at-large places · {bracket.proxy_count} conference-leader placeholders.</p>{bracket.source_url && <p><a href={bracket.source_url} className="link">Historical NET source</a></p>}</> : <><p>Tournament membership, seeds, rounds, and regions come from the season’s tournament bracket, not from AP ranks or a March date filter. Source games are matched to stored box scores using their date and both teams with name mappings applied.</p><p><a href={bracket.source_url} className="link">Tournament source</a></p></>}
                </Disclosure>
            </>}
        </div>}</DataState>}
    </PageShell>;
}
