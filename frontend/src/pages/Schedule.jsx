import { useEffect, useState } from "react";
import { DataState, GameSummary, PageHeading, PageShell, SectionHeading } from "../components/PlatformUI";
import { formatDate, getData } from "../lib/api";

function Schedule() {
    const [calendar, setCalendar] = useState(null);
    const [inputDate, setInputDate] = useState("");
    const [date, setDate] = useState("");
    const [day, setDay] = useState(null);
    const [error, setError] = useState(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        const controller = new AbortController();
        getData("/games/calendar", {}, controller.signal).then((result) => {
            setCalendar(result);
            const initial = result.max_date || result.latest_result_date || "";
            setInputDate(initial);
            setDate(initial);
            if (!initial) setLoading(false);
        }).catch((issue) => { if (issue.name !== "AbortError") { setError(issue.message); setLoading(false); } });
        return () => controller.abort();
    }, []);

    useEffect(() => {
        if (!date) return;
        const controller = new AbortController();
        getData("/games/day", { date }, controller.signal).then((result) => { setDay(result); setLoading(false); setError(null); }).catch((issue) => { if (issue.name !== "AbortError") { setError(issue.message); setLoading(false); } });
        return () => controller.abort();
    }, [date]);

    return <PageShell>
        <PageHeading eyebrow="Season calendar" title="Schedule" description="Browse the slate by date. Completed games link to full box scores." />
        <form onSubmit={(event) => { event.preventDefault(); if (inputDate && inputDate !== date) { setLoading(true); setDate(inputDate); } }} className="mb-8 flex flex-wrap gap-3"><input aria-label="Choose date" type="date" value={inputDate} min={calendar?.min_date || undefined} max={calendar?.max_date || undefined} onChange={(event) => setInputDate(event.target.value)} className="rounded-lg border border-white/15 bg-[#141c2a] px-4 py-2.5 text-sm text-white" /><button type="submit" disabled={!inputDate || inputDate === date} className="rounded-lg bg-[#e4ba73] px-5 py-2.5 text-sm font-semibold text-[#0c111b] disabled:opacity-40">Show games</button></form>
        <DataState loading={loading} error={error} empty={day && !day.games.length && !day.scheduled.length ? `No games listed for ${formatDate(date)}.` : null}>
            {day && <><SectionHeading title={formatDate(date)} caption={`${day.scheduled.length} without stored final · ${day.games.length} final`} /><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{[...day.scheduled, ...day.games].map((game) => <GameSummary key={game.gameid} game={game} />)}</div></>}
        </DataState>
    </PageShell>;
}

export default Schedule;
