import { ChevronLeft, ChevronRight } from "lucide-react";
import { IconButton } from "./ui/Button";

function shiftDate(value, days) {
    const date = new Date(`${value}T12:00:00`);
    date.setDate(date.getDate() + days);
    return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-");
}

const weekday = (value) => {
    const date = new Date(`${value}T12:00:00`);
    return Number.isFinite(date.getTime()) ? new Intl.DateTimeFormat("en-US", { weekday: "long" }).format(date) : "";
};

/** Step through the schedule a day at a time, or jump to any date. */
export default function DateSelector({ calendar, selectedDate, onSelect }) {
    const min = calendar?.min_date || "";
    const max = calendar?.max_date || "";
    const latest = calendar?.latest_result_date;
    const inRange = (value) => value && (!min || value >= min) && (!max || value <= max);
    const go = (value) => { if (inRange(value)) onSelect(value); };
    const previous = selectedDate ? shiftDate(selectedDate, -1) : "";
    const next = selectedDate ? shiftDate(selectedDate, 1) : "";
    const days = selectedDate ? Array.from({length:7},(_,i)=>shiftDate(selectedDate,i-3)) : [];
    return <div className="schedule-picker">
        <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1 rounded-full bg-white/[0.06] p-1" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>
                <IconButton icon={ChevronLeft} label="Previous day" onClick={() => go(previous)} disabled={!inRange(previous)} className="h-8 w-8" />
                <label className="relative">
                    <span className="sr-only">Game date</span>
                    <input id="game-date" type="date" min={min || undefined} max={max || undefined} value={selectedDate || ""} onChange={(event) => go(event.target.value)} className="h-8 w-[10.5rem] rounded-full bg-transparent px-2 text-center text-[14px] font-semibold tabular-nums text-slate-100 outline-none [color-scheme:dark] hover:bg-white/[0.06] focus-visible:bg-white/[0.08] [&::-webkit-calendar-picker-indicator]:cursor-pointer [&::-webkit-calendar-picker-indicator]:opacity-50 [&::-webkit-calendar-picker-indicator]:invert" />
                </label>
                <IconButton icon={ChevronRight} label="Next day" onClick={() => go(next)} disabled={!inRange(next)} className="h-8 w-8" />
            </div>
            {selectedDate && <span className="hidden text-[13px] text-slate-500 sm:inline">{weekday(selectedDate)}</span>}
            {latest && selectedDate !== latest && <button type="button" onClick={() => go(latest)} className="btn btn-ghost btn-sm">Latest results</button>}
        </div>
        {days.length > 0 && <div className="week-strip" role="group" aria-label="Game days">
            {days.map(day => <button type="button" key={day} disabled={!inRange(day)} onClick={()=>go(day)}
                aria-label={weekday(day)+" "+day} aria-pressed={day===selectedDate}>
                <span>{weekday(day).slice(0,3)}</span>
                <strong>{Number(day.slice(-2))}</strong>
            </button>)}
        </div>}
    </div>;
}
