import { useState } from "react";
import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import { useTimepoint } from "../../hooks/useTimepoint";
import { useApi } from "../../hooks/useApi";
import { DataState, Disclosure, EmptyState, Metric, SearchField, Segmented, SkeletonRows, StatGrid, TeamMark } from "../ui";
import { formatDate } from "../../lib/api";

const criteria = "https://www.ncaa.org/news/march-basketball/breaking-down-the-ncaa-division-i-mens-and-womens-basketball-committees-selection-criteria/";
const expansion = "https://www.ncaa.org/news/media-center-ncaa-reveals-new-76-team-bracket-for-di-mens-and-womens-basketball-championships/";

function statusTone(status = "") {
    if (/four in|automatic|at-large|field/i.test(status)) return "badge-accent";
    if (/four out|next/i.test(status)) return "badge-caution";
    return "";
}

export default function TeamsToWatch() {
    const { setAsOf } = useTimepoint();
    const { data, loading, error } = useApi("/bracket/watchlist");
    const [filter, setFilter] = useState("All teams");
    const [search, setSearch] = useState("");
    const rows = (data?.rows || []).filter((r) => (filter === "All teams" || (filter === "Projected field" ? r.in_field : filter === "Bubble" ? /four (in|out)/.test(r.status) : r.status === "KenPom watch")) && `${r.team} ${r.conference || ""}`.toLowerCase().includes(search.toLowerCase()));
    return <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={8} />}>{data && <>
        <StatGrid className="mb-6 grid-cols-1 sm:grid-cols-3">
            <Metric label={`Field of ${data.field_size}`} value={`${data.automatic_slots} + ${data.at_large_slots}`} detail="Automatic + at-large places" />
            <Metric label="Date lock" value={formatDate(data.as_of)} />
            <Metric label="Ranking snapshots" value={<span className="text-[17px]">AP and KenPom {data.ranking_date ? formatDate(data.ranking_date) : "—"}</span>} detail={`KenPom ${data.kenpom_date ? formatDate(data.kenpom_date) : "unavailable"} · NET ${data.net_date ? formatDate(data.net_date) : "not published"}`} />
        </StatGrid>
        {!data.has_kenpom && data.available_kenpom && <div className="callout callout-accent mb-6"><Info aria-hidden="true" size={17} strokeWidth={2} /><div><p>Stored KenPom rankings are available for {data.available_kenpom.season}, through {formatDate(data.available_kenpom.ranking_date)}. The current date lock has no same-season KenPom snapshot.</p><button type="button" onClick={() => setAsOf(data.available_kenpom.ranking_date)} className="btn btn-primary btn-sm mt-3">View that KenPom watchlist</button><p className="mt-2 text-[12px] text-slate-500">Moves the site’s viewing date to this snapshot.</p></div></div>}
        <p className="max-w-3xl text-[15px] leading-7 text-slate-400">A committee-informed estimate at the date lock. Conference contenders hold provisional automatic places; the last four in and first eight out mark the at-large bubble. KenPom top-100 teams outside those groups stay on the watchlist.</p>
        {(!data.has_kenpom || data.projected_count !== data.field_size || data.conference_count !== data.automatic_slots) && <div className="callout callout-caution mt-4"><Info aria-hidden="true" size={17} strokeWidth={2} /><p>{!data.has_net ? "NET is not published at this date lock; the field is ordered by KenPom and the AP poll. " : `Coverage: ${data.projected_count}/${data.field_size} projected teams across ${data.conference_count}/${data.automatic_slots} automatic-bid conferences. `}{!data.has_kenpom && "KenPom is unavailable at this date; the estimate uses the remaining résumé and results data."}</p></div>}
        <div className="my-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <Segmented label="Filter teams" value={filter} onChange={setFilter} options={["All teams", "Projected field", "Bubble", "KenPom watch"].map((label) => [label, label])} />
            <SearchField aria-label="Search teams or conferences" placeholder="Find a team or conference" value={search} onChange={setSearch} className="sm:w-72" />
        </div>
        <p className="mb-3 text-[13px] text-slate-500">{rows.length} teams · rankings and records use the snapshots above</p>
        {rows.length ? <div className="stagger grid gap-3 md:grid-cols-2 xl:grid-cols-3">{rows.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="card card-interactive block p-4">
            <div className="flex items-center gap-3"><TeamMark name={team.team} src={team.logo_url} size="h-10 w-10" /><div className="min-w-0 flex-1"><h3 className="truncate text-[15px] font-semibold text-slate-100">{team.team}</h3><p className="truncate text-[13px] text-slate-500">{team.conference || "Conference unavailable"}</p></div><span className={`badge ${statusTone(team.status)}`}>{team.status}</span></div>
            <dl className="mt-4 grid grid-cols-4 gap-2">{[["AP", team.ap_rank ?? "—"], ["KenPom", team.kenpom_rank ?? "—"], ["NET", team.net_rank ?? "—"], ["Record", team.wins != null ? `${team.wins}–${team.losses}` : "—"]].map(([label, value]) => <div key={label}><dt className="text-[12px] text-slate-500">{label}</dt><dd className="text-[15px] font-semibold tabular-nums text-slate-100">{value}</dd></div>)}</dl>
            <p className="mt-3 border-t border-line pt-3 text-[12px] tabular-nums text-slate-500">Q1 {team.quad1_wins != null ? `${team.quad1_wins}–${team.quad1_losses}` : "—"} · Q2 {team.quad2_wins != null ? `${team.quad2_wins}–${team.quad2_losses}` : "—"} · Road {team.road_wins != null ? `${team.road_wins}–${team.road_losses}` : "—"}</p>
        </Link>)}</div> : <EmptyState>No teams available for this date and filter.</EmptyState>}
        <Disclosure summary="Selection rules and how this estimate works" className="mt-14 border-t border-line pt-6">
            <p>From 2027 the field has 76 teams, with one automatic qualifier per conference and 44 at-large places for 32 conferences. The lowest 12 automatic qualifiers and lowest 12 at-large teams play 12 Opening Round games. Earlier seasons retain the 68-team format here.</p>
            <p>The committee evaluates the full résumé, using NET, location-adjusted quadrants, schedule strength, results-based metrics and predictive metrics including KenPom. It deliberates and votes; there is no official weighted formula or guaranteed KenPom cutoff.</p>
            <p>Our editorial ordering leads with KenPom (65%) and the AP poll (35%); an unranked team is treated as just outside the poll. Record and schedule strength only break ties, since early in a season they mostly reflect who has played soft opponents. Once NET is published it joins the blend, and quality wins, bad losses, and road results adjust the order. Recorded conference winners known by the lock receive automatic places; otherwise each conference’s best-ranked team is a provisional contender. At-large slots stay reserved even when conference coverage is incomplete.</p>
            <p>This is an estimate, not a committee decision or a berth guarantee. WAB, KPI, SOR, complete schedule strength, head-to-head review, injuries and eligibility certification are not available in this model. Preseason KenPom alone does not project a field. Snapshot dates may lag the lock; no later or previous-season rankings are substituted.</p>
            <p className="flex flex-wrap gap-4"><a className="link" href={expansion}>NCAA expansion rules</a><a className="link" href={criteria}>NCAA selection criteria</a></p>
        </Disclosure>
    </>}</DataState>;
}
