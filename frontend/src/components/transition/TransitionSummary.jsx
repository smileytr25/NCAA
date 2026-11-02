import { Link } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { percent, signed } from "../../lib/transition";
import TransitionConcentration from "./TransitionConcentration";

export function TransitionMetrics({ data }) {
    const retained = (stat) => data.retention.find((row) => row.stat === stat)?.percent;
    return <div className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
        {[["Returning minutes", percent(retained("mp"))], ["Returning points", percent(retained("pts"))],
            ["Roster continuity", percent(data.roster_retention_percent)], ["Class experience change", signed(data.experience.change)]].map(([label, value]) =>
            <div key={label}><p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">{label}</p><p className="mt-2 text-2xl font-semibold tabular-nums text-white">{value}</p></div>)}
    </div>;
}

export default function TransitionSummary({ team }) {
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}/transition`);
    return <section className="mt-8 rounded-xl border border-[#e4ba73]/20 bg-[#141c2a] p-5 sm:p-6">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <div><p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-[#e4ba73]">Preseason · Season transition</p><h2 className="mt-2 text-xl font-semibold text-white">Roster outlook</h2></div>
            <Link to={`/teams/${encodeURIComponent(team)}/transition`} className="text-sm font-medium text-[#e4ba73] hover:text-[#f8d49a]">Full roster comparison →</Link>
        </div>
        {loading ? <p className="text-sm text-slate-400">Loading roster comparison…</p> : error ? <p role="alert" className="text-sm text-rose-300">{error}</p> : data && <>
            <TransitionMetrics data={data} />
            <TransitionConcentration data={data} compact />
            <p className="mt-6 border-t border-white/10 pt-4 text-sm text-slate-400">{data.coverage.current_roster
                ? `${data.counts.returning} returning · ${data.counts.transfers} incoming transfer${data.counts.transfers === 1 ? "" : "s"} · ${data.counts.freshmen} freshmen · ${data.counts.departed ?? "—"} departures`
                : `The ${data.season} roster has not been imported yet.`}</p>
            {!!data.notes.length && <p className="mt-2 text-xs leading-5 text-slate-500">{data.notes[0]}</p>}
        </>}
    </section>;
}
