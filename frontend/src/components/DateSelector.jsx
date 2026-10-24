import { formatDate } from "../lib/api";

export default function DateSelector({ calendar, pendingDate, selectedDate, setPendingDate, onSubmit, submitLabel = "Load date", showCurrent = true }) {
    return <form className="mb-8 flex flex-wrap items-end gap-3 rounded-xl border border-white/10 bg-[#141c2a] p-4" onSubmit={(event) => { event.preventDefault(); onSubmit(); }}>
        <label className="flex flex-1 flex-col gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400" htmlFor="game-date">Date
            <input id="game-date" type="date" min={calendar?.min_date || undefined} max={calendar?.max_date || undefined} value={pendingDate} onChange={(event) => setPendingDate(event.target.value)} className="w-full min-w-44 rounded-lg border border-white/15 bg-[#0c111b] px-3 py-2.5 text-sm font-medium text-white outline-none focus:border-[#e4ba73]" />
        </label>
        <button type="submit" disabled={!pendingDate || pendingDate === selectedDate} className="rounded-lg bg-[#e4ba73] px-5 py-2.5 text-sm font-semibold text-[#0c111b] disabled:cursor-not-allowed disabled:opacity-40">{submitLabel}</button>
        {showCurrent && <p className="w-full text-xs text-slate-500">Showing {formatDate(selectedDate)}</p>}
    </form>;
}
