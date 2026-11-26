import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useApi } from "../../hooks/useApi";
import { percent, signed } from "../../lib/transition";
import TransitionConcentration from "./TransitionConcentration";
import { Skeleton } from "../ui/Skeleton";

export function TransitionMetrics({ data }) {
    const retained = (stat) => data.retention.find((row) => row.stat === stat)?.percent;
    const recruiting = data.recruiting_class;
    const tiles = [["Returning minutes", percent(retained("mp"))], ["Returning points", percent(retained("pts"))],
        ["Roster continuity", percent(data.roster_retention_percent)], ["Experience change", signed(data.experience.change)]];
    if (recruiting) tiles.push([`${recruiting.class_year} recruiting class`, recruiting.rank ? `No. ${recruiting.rank}` : "Unranked",
        recruiting.rank ? [`${recruiting.points.toFixed(1)} pts`, recruiting.conference_rank ? `No. ${recruiting.conference_rank} in ${recruiting.conference}` : null].filter(Boolean).join(" · ") : "No graded commits yet"]);
    return <div className={`stat-grid grid-cols-2 ${tiles.length > 4 ? "sm:grid-cols-3 lg:grid-cols-5" : "sm:grid-cols-4"}`}>
        {tiles.map(([label, value, detail]) =>
            <div key={label} className="stat"><p className="stat-label">{label}</p><p className="stat-value">{value}</p>{detail && <p className="mt-1 text-[12px] text-slate-500">{detail}</p>}</div>)}
    </div>;
}

export default function TransitionSummary({ team }) {
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}/transition`);
    return <section>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div><p className="eyebrow mb-1">Preseason</p><h2 className="text-xl font-semibold tracking-[-0.015em] text-slate-100">Roster outlook</h2></div>
            <Link to={`/teams/${encodeURIComponent(team)}/transition`} className="inline-flex h-8 items-center gap-0.5 text-sm font-medium text-accent hover:text-accent-hover">Full roster comparison<ChevronRight aria-hidden="true" size={16} strokeWidth={2} /></Link>
        </div>
        {loading ? <div className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-hidden="true">{[0, 1, 2, 3].map((key) => <Skeleton key={key} className="h-20 rounded-2xl" />)}</div> : error ? <p role="alert" className="text-sm text-negative">{error}</p> : data && <>
            <TransitionMetrics data={data} />
            <TransitionConcentration data={data} compact />
            <p className="mt-5 text-[14px] text-slate-400">{data.coverage.current_roster
                ? `${data.counts.returning} returning · ${data.counts.transfers} incoming transfer${data.counts.transfers === 1 ? "" : "s"} · ${data.counts.freshmen} freshmen · ${data.counts.departed ?? "—"} departures`
                : `The ${data.season} roster has not been imported yet.`}</p>
            {!!data.notes.length && <p className="mt-1.5 text-[12px] leading-5 text-slate-500">{data.notes[0]}</p>}
        </>}
    </section>;
}
