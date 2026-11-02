import { useEffect, useRef, useState } from "react";
import { formatDate } from "../lib/api";
import { useTimepoint } from "../hooks/useTimepoint";

export default function TimepointSelector({ stacked = false }) {
    const { asOf, season, seasons, seasonDates, loading, setAsOf, setSeason } = useTimepoint();
    const [open, setOpen] = useState(false);
    const seasonMenuRef = useRef(null);
    const seasonMin = seasonDates[seasonDates.length - 1] || "";
    const seasonMax = seasonDates[0] || "";

    useEffect(() => {
        const closeMenu = (event) => {
            if (!seasonMenuRef.current?.contains(event.target)) setOpen(false);
        };
        document.addEventListener("mousedown", closeMenu);
        return () => document.removeEventListener("mousedown", closeMenu);
    }, []);

    return <div onKeyDown={(event) => { if (event.key === "Escape") setOpen(false); }} className={`flex gap-3 text-xs text-slate-400 ${stacked ? "flex-col" : "items-center"}`}>
        <div ref={seasonMenuRef} className={`relative flex gap-2 ${stacked ? "flex-col" : "shrink-0 items-center"}`}>
            <span className={`${stacked ? "" : "hidden xl:inline"} uppercase tracking-[0.16em]`}>Season</span>
            <button type="button" aria-label="Season" aria-expanded={open} onClick={() => setOpen((current) => !current)} disabled={loading || !seasons.length} className="flex w-[6.75rem] shrink-0 items-center justify-between gap-2 rounded-lg border border-white/15 bg-[#141c2a] px-2.5 py-2 text-xs font-semibold text-white outline-none transition hover:border-[#e4ba73]/60 disabled:opacity-50">
                <span className="truncate">{season || "Season"}</span><span className={`text-[10px] text-slate-500 transition ${open ? "rotate-180" : ""}`}>⌄</span>
            </button>
            {open && <div className={`absolute top-[calc(100%+0.4rem)] z-50 max-h-48 w-40 overflow-y-auto rounded-lg border border-white/15 bg-[#141c2a] p-1 shadow-2xl shadow-black/40 ${stacked ? "left-0" : "right-0"}`}>
                {seasons.map((option) => <button key={option} type="button" onClick={() => { setSeason(option); setOpen(false); }} className={`block w-full rounded-md px-3 py-2 text-left text-xs font-semibold transition ${season === option ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-300 hover:bg-white/10 hover:text-white"}`}>{option}</button>)}
            </div>}
        </div>
        <label className={`flex gap-2 ${stacked ? "flex-col items-start" : "items-center"}`}>
            <span className={`${stacked ? "" : "hidden sm:inline"} uppercase tracking-[0.16em]`}>Through</span>
            <input aria-label="Point in time" type="date" min={seasonMin} max={seasonMax} value={asOf} onChange={(event) => setAsOf(event.target.value)} disabled={loading || !seasonDates.length} className="w-[9.5rem] shrink-0 rounded-lg border border-white/15 bg-[#141c2a] px-3 py-2 text-xs font-semibold text-white outline-none transition hover:border-[#e4ba73]/60 disabled:opacity-50" title={asOf ? `Viewing through ${formatDate(asOf)}` : "Choose a point in time"} />
        </label>
    </div>;
}
