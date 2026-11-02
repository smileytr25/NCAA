import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import SearchPicker from "../components/SearchPicker";
import { DataState, PageHeading, PageShell, TeamMark } from "../components/ui";
import { formatDate, formatNumber, getData } from "../lib/api";
import { useApi } from "../hooks/useApi";

const statRows = [
    ["points", "Points / game", true], ["points_allowed", "Points allowed", false],
    ["rebounds", "Rebounds", true], ["assists", "Assists", true],
    ["offensive_rating", "Offensive rating", true], ["defensive_rating", "Defensive rating", false],
    ["net_rating", "Net rating", true],
];

function TeamIdentity({ profile, stats }) {
    return <div className="flex min-w-0 items-center gap-4">
        <TeamMark name={profile.team} src={profile.logo_url} size="h-14 w-14 sm:h-16 sm:w-16" />
        <div className="min-w-0"><Link to={`/teams/${encodeURIComponent(profile.team)}`} className="block truncate text-lg font-semibold text-white hover:text-[#e4ba73]">{profile.team}</Link><p className="mt-1 text-xs text-slate-400">{profile.conference} · {stats.wins}–{stats.losses}</p><p className="mt-1 text-xs text-[#e4ba73]">{profile.net_rank ? `NET #${profile.net_rank}` : "NET unranked"}</p></div>
    </div>;
}

function ScoreProjection({ team, result }) {
    return <div className="rounded-xl border border-white/10 bg-[#0f1724] p-5">
        <p className="text-sm font-medium text-slate-300">{team}</p>
        <p className="mt-3 text-4xl font-semibold tabular-nums text-white">{formatNumber(result?.median_pts, 0)} <span className="text-sm font-normal text-slate-500">pts</span></p>
        <div className="mt-4 flex justify-between border-t border-white/10 pt-3 text-xs text-slate-400"><span>80% point range</span><span className="font-semibold tabular-nums text-[#e4ba73]">{formatNumber(result?.range_80?.[0], 0)}–{formatNumber(result?.range_80?.[1], 0)}</span></div>
    </div>;
}

export default function Matchup() {
    const [params] = useSearchParams();
    const [first, setFirst] = useState(params.get("team") || "");
    const [second, setSecond] = useState("");
    const [date, setDate] = useState("");
    const [location, setLocation] = useState("neutral");
    const [projection, setProjection] = useState(null);
    const [projectionError, setProjectionError] = useState(null);
    const [projecting, setProjecting] = useState(false);
    const { data: teams, loading: teamsLoading, error: teamsError } = useApi("/teams");
    const { data: left, loading: leftLoading, error: leftError } = useApi(first ? `/teams/${encodeURIComponent(first)}` : null);
    const { data: right, loading: rightLoading, error: rightError } = useApi(second ? `/teams/${encodeURIComponent(second)}` : null);
    const choices = useMemo(() => (teams || []).map((row) => ({ value: row.team, label: row.team, subtitle: row.conference, logo: row.logo_url })), [teams]);

    async function requestProjection(event) {
        event.preventDefault();
        setProjecting(true);
        setProjectionError(null);
        setProjection(null);
        try {
            setProjection(await getData("/matchup/predict", { team: first, opponent: second, date, location }));
        } catch (error) {
            setProjectionError(error.message);
        } finally {
            setProjecting(false);
        }
    }

    return <PageShell>
        <PageHeading eyebrow="Head to head" title="Matchup lab" description="Compare two teams, then estimate a hypothetical score from the data available before your chosen date." />
        <DataState loading={teamsLoading} error={teamsError}>
            <div className="grid items-end gap-4 rounded-2xl border border-white/10 bg-[#121a28] p-5 sm:p-7 lg:grid-cols-[1fr_auto_1fr]">
                <SearchPicker label="First team" value={first} options={choices.filter((row) => row.value !== second)} showLogo placeholder="Search for a team" onSelect={(name) => { setFirst(name); setProjection(null); }} />
                <span className="hidden pb-4 text-center text-xs font-bold tracking-[0.2em] text-[#e4ba73] lg:block">VS</span>
                <SearchPicker label="Second team" value={second} options={choices.filter((row) => row.value !== first)} showLogo placeholder="Search for an opponent" onSelect={(name) => { setSecond(name); setProjection(null); }} />
            </div>

            {first && second ? <DataState loading={leftLoading || rightLoading} error={leftError || rightError}>
                {left?.team && right?.team && <>
                    <section className="mt-8 overflow-hidden rounded-2xl border border-white/10 bg-[#141c2a]">
                        <div className="grid gap-6 border-b border-white/10 p-5 sm:grid-cols-2 sm:p-7"><TeamIdentity profile={left.team} stats={left.stats} /><TeamIdentity profile={right.team} stats={right.stats} /></div>
                        <div className="px-5 py-2 sm:px-7">{statRows.map(([key, label, higherBetter]) => {
                            const a = Number(left.stats[key]);
                            const b = Number(right.stats[key]);
                            const valid = left.stats[key] != null && right.stats[key] != null;
                            const firstLeads = valid && (higherBetter ? a > b : a < b);
                            const secondLeads = valid && (higherBetter ? b > a : b < a);
                            return <div key={key} className="grid grid-cols-[1fr_1.2fr_1fr] items-center gap-3 border-b border-white/[0.07] py-4 text-sm last:border-0"><span className={`text-right font-semibold tabular-nums ${firstLeads ? "text-[#e4ba73]" : "text-slate-200"}`}>{formatNumber(left.stats[key])}</span><span className="text-center text-xs text-slate-400 sm:text-sm">{label}</span><span className={`font-semibold tabular-nums ${secondLeads ? "text-[#e4ba73]" : "text-slate-200"}`}>{formatNumber(right.stats[key])}</span></div>;
                        })}</div>
                    </section>

                    <section className="mt-10 rounded-2xl border border-[#e4ba73]/20 bg-[linear-gradient(135deg,#192230,#111925)] p-5 sm:p-8">
                        <div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#e4ba73]">Hypothetical matchup</p><h2 className="mt-2 text-2xl font-semibold tracking-tight text-white">Score projection</h2><p className="mt-2 max-w-xl text-sm leading-6 text-slate-400">Choose a date and where the first team plays. The estimate uses results available before that date.</p></div><span className="rounded-full border border-white/10 px-3 py-1 text-[11px] text-slate-400">Experimental</span></div>
                        <form onSubmit={requestProjection} className="mt-7 grid gap-5 border-t border-white/10 pt-6 lg:grid-cols-[220px_1fr_auto] lg:items-end">
                            <label className="block text-[11px] font-semibold uppercase tracking-[0.15em] text-slate-400">Game date<input required type="date" value={date} onChange={(event) => { setDate(event.target.value); setProjection(null); }} className="mt-2 block w-full rounded-xl border border-white/15 bg-[#0c111b] px-4 py-3 text-sm font-medium text-white outline-none focus:border-[#e4ba73]" /></label>
                            <fieldset><legend className="mb-2 text-[11px] font-semibold uppercase tracking-[0.15em] text-slate-400">{first} location</legend><div className="flex flex-wrap gap-2">{[["home", "Home"], ["neutral", "Neutral"], ["away", "Away"]].map(([key, label]) => <button key={key} type="button" aria-pressed={location === key} onClick={() => { setLocation(key); setProjection(null); }} className={`rounded-xl px-4 py-3 text-sm font-medium transition ${location === key ? "bg-[#e4ba73] text-[#0c111b]" : "border border-white/15 bg-white/[0.03] text-slate-300 hover:border-white/30"}`}>{label}</button>)}</div></fieldset>
                            <button type="submit" disabled={projecting || !date} className="rounded-xl bg-[#e4ba73] px-6 py-3 text-sm font-semibold text-[#0c111b] transition hover:bg-[#f4ce91] disabled:cursor-not-allowed disabled:opacity-40">{projecting ? "Calculating…" : "Project scores →"}</button>
                        </form>
                        {projectionError && <p role="alert" className="mt-5 rounded-lg border border-rose-500/25 bg-rose-500/5 px-4 py-3 text-sm text-rose-200">{projectionError}</p>}
                        {projection && <div className="mt-7"><div className="grid gap-3 sm:grid-cols-2"><ScoreProjection team={first} result={projection[first]} /><ScoreProjection team={second} result={projection[second]} /></div><p className="mt-4 text-xs leading-5 text-slate-400">{projection.method === "opponent_adjusted" ? `Opponent-adjusted estimate from ${projection.season} games through ${formatDate(projection.data_through)}. Accounts for schedule strength, offense, defense, and the selected venue. Recent roster changes are not reflected.` : "Trained model estimate based on stored pregame data."} Point ranges describe uncertainty, not a guaranteed result.</p></div>}
                    </section>
                </>}
            </DataState> : <div className="mt-8 rounded-2xl border border-dashed border-white/15 px-6 py-14 text-center text-sm text-slate-400">Search for two teams to see their comparison.</div>}
        </DataState>
    </PageShell>;
}
