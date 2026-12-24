import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeftRight } from "lucide-react";
import { MatchupColors } from "../context/TeamColorsContext";
import { Link, useSearchParams } from "react-router-dom";
import SearchPicker from "../components/SearchPicker";
import { DataState, EmptyState, ErrorState, PageHeading, PageShell, Segmented, SkeletonRows, TeamMark } from "../components/ui";
import { formatDate, formatNumber, getData } from "../lib/api";
import { useTimepoint } from "../hooks/useTimepoint";
import { useApi } from "../hooks/useApi";

const statRows = [
    ["points", "Points per game", true], ["points_allowed", "Points allowed", false],
    ["rebounds", "Rebounds", true], ["assists", "Assists", true],
    ["offensive_rating", "Offensive rating", true], ["defensive_rating", "Defensive rating", false],
    ["net_rating", "Net rating", true],
];

function TeamIdentity({ profile, record, align = "left" }) {
    return <Link to={`/teams/${encodeURIComponent(profile.team)}`} className={`group flex min-w-0 items-center gap-4 ${align === "right" ? "flex-row-reverse text-right" : ""}`}>
        <TeamMark name={profile.team} src={profile.logo_url} size="h-12 w-12 sm:h-16 sm:w-16" />
        <div className="min-w-0"><p className="truncate text-[17px] font-semibold text-slate-100 transition-colors group-hover:text-accent sm:text-xl">{profile.team}</p><p className="mt-0.5 truncate text-[13px] text-slate-400">{profile.conference} · <span className="tabular-nums">{record.wins}–{record.losses}</span></p>{profile.net_rank && <p className="mt-0.5 text-[13px] tabular-nums text-slate-500">NET #{profile.net_rank}</p>}</div>
    </Link>;
}

function ScoreProjection({ team, result, leads }) {
    const range = result?.range_80 ?? [result?.q10, result?.q90];
    return <div className="stat">
        <p className="stat-label">{team}</p>
        <p className={`mt-2 text-5xl font-semibold tabular-nums tracking-[-0.03em] ${leads ? "text-slate-100" : "text-slate-400"}`}>{formatNumber(result?.median_pts, 0)}</p>
        <p className="stat-detail">80% range <span className="font-semibold tabular-nums text-slate-300">{formatNumber(range[0], 0)}–{formatNumber(range[1], 0)}</span></p>
    </div>;
}

export default function Matchup() {
    const [params] = useSearchParams();
    const [first, setFirst] = useState(params.get("team") || "");
    const [second, setSecond] = useState(params.get("opponent") === first ? "" : params.get("opponent") || "");
    // The game date starts at the date being viewed, so a projection is one click away.
    const { asOf } = useTimepoint();
    const [pickedDate, setDate] = useState("");
    const date = pickedDate || asOf || "";
    const [location, setLocation] = useState("neutral");
    const [projection, setProjection] = useState(null);
    const [projectionError, setProjectionError] = useState(null);
    const [projecting, setProjecting] = useState(false);
    const results = useRef(null);
    useEffect(() => {
        if (projection) results.current?.focus();
    }, [projection]);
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
            setProjection({ result: await getData("/matchup/predict", { team: first, opponent: second, date, location }), first, second, date, location });
        } catch (error) {
            setProjectionError(error.message);
        } finally {
            setProjecting(false);
        }
    }

    const result = projection?.first === first && projection.second === second
        && projection.date === date && projection.location === location ? projection.result : null;
    const firstMedian = result?.[first]?.median_pts;
    const secondMedian = result?.[second]?.median_pts;

    return <PageShell>
        <PageHeading title="Matchup lab" description="Put two teams side by side, then project a hypothetical score from the data available before a date you choose." />
        <DataState loading={teamsLoading} error={teamsError} skeleton={<SkeletonRows rows={2} />}>
            <div className="card grid items-end gap-4 p-5 sm:p-6 lg:grid-cols-[1fr_auto_1fr]">
                <SearchPicker label="First team" value={first} options={choices.filter((row) => row.value !== second)} showLogo placeholder="Search for a team" onSelect={(name) => { setFirst(name); setProjection(null); }} />
                <button type="button" className="icon-btn swap-teams" aria-label="Swap teams" title="Swap teams" disabled={projecting || (!first && !second)}
                    onClick={()=>{setFirst(second);setSecond(first);setProjection(null);setProjectionError(null);setLocation(location==="home"?"away":location==="away"?"home":"neutral");}}>
                    <ArrowLeftRight size={18}/>
                </button>
                <SearchPicker label="Second team" value={second} options={choices.filter((row) => row.value !== first)} showLogo placeholder="Search for an opponent" onSelect={(name) => { setSecond(name); setProjection(null); }} />
            </div>

            {first && second ? <DataState loading={leftLoading || rightLoading} error={leftError || rightError} skeleton={<div className="mt-6"><SkeletonRows rows={7} /></div>}>
                {left?.team && right?.team && <>
                    <MatchupColors a={first} b={second}>
                    <section className="comparison card mt-6 overflow-hidden">
                        <div className="scoreboard grid grid-cols-2 gap-4 p-5 sm:p-7" style={{ boxShadow: "inset 0 -1px 0 var(--color-line)" }}><TeamIdentity profile={left.team} record={left.record || left.stats} /><TeamIdentity profile={right.team} record={right.record || right.stats} align="right" /></div>
                        <div className="px-5 py-1 sm:px-7">{statRows.map(([key, label, higherBetter], index) => {
                            const a = Number(left.stats[key]);
                            const b = Number(right.stats[key]);
                            const valid = left.stats[key] != null && right.stats[key] != null;
                            const firstLeads = valid && (higherBetter ? a > b : a < b);
                            const secondLeads = valid && (higherBetter ? b > a : b < a);
                            const scale = Math.max(Math.abs(a), Math.abs(b),1);
                            const bar = n => valid && a>=0 && b>=0 && <span className="comparison-track" aria-hidden="true"><i style={{width:(n/scale*100)+"%"}}/></span>;
                            return <div key={key} className="comparison-row grid grid-cols-[1fr_auto_1fr] items-center gap-4 py-3.5 text-[15px]" style={{ boxShadow: index ? "inset 0 1px 0 var(--color-line)" : undefined }}>
                                <span className={`flex items-center gap-2 font-semibold tabular-nums ${firstLeads ? "text-slate-100" : "text-slate-500"}`}>{firstLeads && <i aria-label="Leads" className="h-1.5 w-1.5 rounded-full bg-accent" />}{formatNumber(left.stats[key])}{bar(a)}</span>
                                <span className="text-center text-[13px] text-slate-400">{label}</span>
                                <span className={`flex items-center justify-end gap-2 font-semibold tabular-nums ${secondLeads ? "text-slate-100" : "text-slate-500"}`}>{bar(b)}{formatNumber(right.stats[key])}{secondLeads && <i aria-label="Leads" className="h-1.5 w-1.5 rounded-full bg-accent" />}</span>
                            </div>;
                        })}</div>
                    </section>
                    </MatchupColors>

                    <section className="mt-14">
                        <div className="mb-5 flex flex-wrap items-end justify-between gap-3"><div><h2 className="text-xl font-semibold tracking-[-0.015em] text-slate-100">Score projection</h2><p className="mt-1 max-w-xl text-sm leading-6 text-slate-400">Pick a date and where {first} plays. The estimate only uses results from before that date.</p></div><span className="badge">Experimental</span></div>
                        <form onSubmit={requestProjection} className="card flex flex-col gap-5 p-5 sm:p-6 lg:flex-row lg:items-end">
                            <label className="block lg:w-56"><span className="field-label">Game date</span><input required type="date" value={date} onChange={(event) => { setDate(event.target.value); setProjection(null); }} className="field" /></label>
                            <fieldset><legend className="field-label">{first} plays</legend><Segmented label={`${first} location`} value={location} onChange={(key) => { setLocation(key); setProjection(null); }} options={[["home", "Home"], ["neutral", "Neutral"], ["away", "Away"]]} /></fieldset>
                            <button type="submit" disabled={projecting || !date} className="btn btn-primary lg:ml-auto">{projecting ? "Calculating…" : "Project score"}</button>
                        </form>
                        {projectionError && <div className="mt-4"><ErrorState>{projectionError}</ErrorState></div>}
                        {result && <div className="mt-4 scroll-mt-16" tabIndex={-1} ref={results} role="region" aria-label="Score projection results">
                            <div className="stat-grid sm:grid-cols-2"><ScoreProjection team={first} result={result[first]} leads={firstMedian >= secondMedian} /><ScoreProjection team={second} result={result[second]} leads={secondMedian >= firstMedian} /></div>
                            <p className="mt-3 text-[13px] leading-5 text-slate-500">{result.method === "opponent_adjusted" ? `Opponent-adjusted estimate from ${result.season} games through ${formatDate(result.data_through)}. Accounts for schedule strength, offense, defense, and venue. Recent roster changes are not reflected.` : "Trained model estimate based on stored pregame data."} Ranges describe uncertainty, not a guaranteed result.</p>
                        </div>}
                    </section>
                </>}
            </DataState> : <EmptyState className="mt-6" title="Choose two teams">Search above to compare their season numbers and project a score.</EmptyState>}
        </DataState>
    </PageShell>;
}
