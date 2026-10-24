import { useState } from "react";
import { Link } from "react-router-dom";
import { DataState, PageHeading, PageShell, SectionHeading, TeamMark } from "../components/PlatformUI";
import { formatDate } from "../lib/api";
import { useApi } from "../lib/useApi";

function TeamLine({ team, compact = false }) {
    return <Link to={`/teams/${encodeURIComponent(team.team)}`} className={`flex min-w-0 items-center gap-2 hover:text-[#e4ba73] ${compact ? "py-1" : "py-2"}`}>
        <TeamMark name={team.team} src={team.logo_url} size={compact ? "h-5 w-5" : "h-7 w-7"} />
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{team.team}</span>
        <span className="shrink-0 text-[11px] tabular-nums text-slate-500">NET {team.net_rank}</span>
    </Link>;
}

function SeedSlot({ slot }) {
    return <div className="flex min-w-0 gap-3 px-3 py-2">
        <span className="w-5 shrink-0 pt-1 text-xs font-bold tabular-nums text-[#e4ba73]">{slot.seed}</span>
        <div className="min-w-0 flex-1">{slot.play_in ? <><p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-500">First Four winner</p>{slot.teams.map((team) => <TeamLine key={team.team} team={team} compact />)}</> : <TeamLine team={slot.teams[0]} />}</div>
    </div>;
}

function Region({ region }) {
    const later = [["Second round", 4, 2], ["Sweet 16", 2, 4], ["Elite Eight", 1, 8]];
    return <section className="rounded-2xl border border-white/10 bg-[#121a28] p-4 sm:p-6">
        <div className="mb-5 flex items-center justify-between border-b border-white/10 pb-4"><h2 className="text-xl font-semibold text-white">{region.name} region</h2><span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">Path to the Final Four</span></div>
        <div className="overflow-x-auto pb-2"><div className="grid min-w-[1070px] grid-cols-[340px_240px_220px_200px] gap-4">
            <div><p className="mb-4 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#e4ba73]">First round · 8 games</p><div className="space-y-3">{region.games.map((game) => <div key={game.top.seed} className="overflow-hidden rounded-xl border border-white/10 bg-[#0c111b]"><SeedSlot slot={game.top} /><div className="border-t border-white/10" /><SeedSlot slot={game.bottom} /></div>)}</div></div>
            {later.map(([label, count, groupSize]) => <div key={label} className="flex flex-col"><p className="mb-4 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">{label} · {count} {count === 1 ? "game" : "games"}</p><div className="flex flex-1 flex-col justify-around gap-3 border-l border-[#e4ba73]/15 pl-4">{Array.from({ length: count }, (_, index) => <div key={index} className="rounded-xl border border-dashed border-white/15 bg-[#0c111b]/60 p-4"><p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Matchup {index + 1}</p><p className="mt-3 text-sm font-medium text-slate-300">Winner of games {index * groupSize + 1}–{(index + 1) * groupSize}</p><p className="mt-2 text-xs text-slate-600">To be decided</p></div>)}</div></div>)}
        </div></div>
    </section>;
}

function TeamChip({ team, note }) {
    return <Link to={`/teams/${encodeURIComponent(team.team)}`} className="flex items-center gap-3 rounded-xl border border-white/10 bg-[#141c2a] p-3 transition hover:border-[#e4ba73]/50"><TeamMark name={team.team} src={team.logo_url} size="h-9 w-9" /><span className="min-w-0 flex-1"><span className="block truncate text-sm font-semibold text-white">{team.team}</span><span className="block text-xs text-slate-500">{team.conference} · NET {team.net_rank}</span></span>{note && <span className="text-xs text-[#e4ba73]">{note}</span>}</Link>;
}

export default function Bracketology() {
    const [view, setView] = useState("bracket");
    const [selectedRegion, setSelectedRegion] = useState("West");
    const { data, loading, error } = useApi("/bracket/projection");

    return <PageShell>
        <PageHeading eyebrow="Tournament picture" title="Projected bracket" description="A field estimate assembled from the latest stored NET rankings. Explore the regions, First Four, and bubble." />
        <DataState loading={loading} error={error}>
            {data && <>
                <div className="mb-8 grid gap-3 sm:grid-cols-3"><div className="rounded-xl border border-white/10 bg-[#141c2a] p-4"><p className="text-[11px] uppercase tracking-widest text-slate-500">NET through</p><p className="mt-2 text-xl font-semibold text-white">{formatDate(data.through_date)}</p></div><div className="rounded-xl border border-white/10 bg-[#141c2a] p-4"><p className="text-[11px] uppercase tracking-widest text-slate-500">Projected field</p><p className="mt-2 text-xl font-semibold text-white">{data.auto_count} automatic <span className="text-slate-500">/</span> {data.at_large_count} at-large</p></div><div className="rounded-xl border border-white/10 bg-[#141c2a] p-4"><p className="text-[11px] uppercase tracking-widest text-slate-500">Automatic bid placeholders</p><p className="mt-2 text-xl font-semibold text-white">{data.proxy_count}</p></div></div>
                <div className="mb-7 flex flex-wrap items-center justify-between gap-4"><div className="flex rounded-xl border border-white/10 bg-[#141c2a] p-1" aria-label="Bracket view">{[["bracket", "Bracket"], ["field", "Full field"]].map(([key, label]) => <button type="button" key={key} aria-pressed={view === key} onClick={() => setView(key)} className={`rounded-lg px-5 py-2.5 text-sm font-semibold ${view === key ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-400 hover:text-white"}`}>{label}</button>)}</div><p className="max-w-xl text-xs leading-5 text-slate-500">{data.method}</p></div>
                {view === "bracket" ? <><div className="mb-4 flex flex-wrap gap-2" aria-label="Bracket region">{data.regions.map((region) => <button type="button" key={region.name} aria-pressed={selectedRegion === region.name} onClick={() => setSelectedRegion(region.name)} className={`rounded-full border px-4 py-2 text-sm font-medium ${selectedRegion === region.name ? "border-[#e4ba73] bg-[#e4ba73]/15 text-[#e4ba73]" : "border-white/10 text-slate-400 hover:border-white/30 hover:text-white"}`}>{region.name}</button>)}</div><Region region={data.regions.find((region) => region.name === selectedRegion) || data.regions[0]} /></> : <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{data.field.map((team) => <TeamChip key={team.team} team={team} note={`${team.seed} line`} />)}</div>}
                <section className="mt-12"><SectionHeading title="First Four" caption="Four play-in games for the final four bracket places" /><div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{data.first_four.map((game) => <div key={`${game.seed}-${game.region}`} className="rounded-xl border border-[#e4ba73]/20 bg-[#141c2a] p-4"><p className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#e4ba73]">{game.region} · {game.seed} seed</p><TeamLine team={game.teams[0]} /><p className="my-1 pl-9 text-[11px] font-semibold uppercase text-slate-600">vs</p><TeamLine team={game.teams[1]} /></div>)}</div></section>
                <div className="mt-12 grid gap-8 lg:grid-cols-2"><section><SectionHeading title="Last four in" caption="At-large teams in the First Four" /><div className="grid gap-2 sm:grid-cols-2">{data.last_four_in.map((team) => <TeamChip key={team.team} team={team} />)}</div></section><section><SectionHeading title="First four out" caption="Highest NET teams outside this projected field" /><div className="grid gap-2 sm:grid-cols-2">{data.first_four_out.map((team) => <TeamChip key={team.team} team={team} />)}</div></section></div>
                <p className="mt-10 border-t border-white/10 pt-6 text-xs leading-6 text-slate-500">This is a model of the field, not the selection committee's bracket. Conference tournament winners are used when recorded; otherwise the conference's highest NET team fills its automatic place. NET order supplies at-large choices and seeding. Records and rankings may have different update dates.</p>
            </>}
        </DataState>
    </PageShell>;
}
