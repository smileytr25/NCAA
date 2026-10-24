import { formatDate } from "../lib/api";
import { useTimepoint } from "../hooks/useTimepoint";

export default function TimepointSelector() {
    const { asOf, dates, loading, setAsOf } = useTimepoint();
    return <label className="flex items-center gap-2 text-xs text-slate-400">
        <span className="hidden uppercase tracking-[0.16em] sm:inline">Viewing through</span>
        <input aria-label="Point in time" type="date" disabled={loading || !dates.length} min={dates[dates.length - 1]} max={dates[0]} value={asOf} onChange={(event) => setAsOf(event.target.value)} className="w-[9.5rem] rounded-lg border border-white/15 bg-[#141c2a] px-3 py-2 text-xs font-semibold text-white outline-none transition hover:border-[#e4ba73]/60 disabled:opacity-50" title={asOf ? `Viewing through ${formatDate(asOf)}` : "Choose a point in time"} />
    </label>;
}
