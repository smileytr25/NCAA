import { useEffect, useState } from "react";
import AnalyticStandouts from "../components/AnalyticStandouts";
import GamesContainer from "../components/GamesContainer";
import LoadingOverlay from "../components/LoadingOverlay";
import { DataState, GameSummary, PageHeading, PageShell, SectionHeading } from "../components/PlatformUI";
import { formatDate, getData } from "../lib/api";

function Today() {
    const [calendar, setCalendar] = useState(null);
    const [pendingDate, setPendingDate] = useState("");
    const [selectedDate, setSelectedDate] = useState("");
    const [day, setDay] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        const controller = new AbortController();
        getData("/games/calendar", {}, controller.signal)
            .then((result) => {
                setCalendar(result);
                const initial = result.latest_result_date || result.max_date || "";
                setPendingDate(initial);
                setSelectedDate(initial);
                if (!initial) setLoading(false);
            })
            .catch((issue) => {
                if (issue.name !== "AbortError") { setError(issue.message); setLoading(false); }
            });
        return () => controller.abort();
    }, []);

    useEffect(() => {
        if (!selectedDate) return;
        const controller = new AbortController();
        getData("/games/day", { date: selectedDate }, controller.signal)
            .then((result) => { setDay(result); setError(null); setLoading(false); })
            .catch((issue) => {
                if (issue.name !== "AbortError") { setError(issue.message); setLoading(false); }
            });
        return () => controller.abort();
    }, [selectedDate]);

    const games = day?.games || [];
    const boxScores = (day?.players || []).map((player) => ({ ...player, playerLogo: player.photo_url }));

    return (
        <PageShell>
            <PageHeading eyebrow="The daily slate" title="Games & results" description="Pick a date to explore final scores, standout performances, and scheduled matchups." />
            <form className="mb-8 flex flex-wrap items-end gap-3 rounded-xl border border-white/10 bg-[#141c2a] p-4" onSubmit={(event) => { event.preventDefault(); if (pendingDate && pendingDate !== selectedDate) { setLoading(true); setSelectedDate(pendingDate); } }}>
                <label className="flex flex-1 flex-col gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400" htmlFor="game-date">Date
                    <input id="game-date" type="date" min={calendar?.min_date || undefined} max={calendar?.max_date || undefined} value={pendingDate} onChange={(event) => setPendingDate(event.target.value)} className="w-full min-w-44 rounded-lg border border-white/15 bg-[#0c111b] px-3 py-2.5 text-sm font-medium text-white outline-none focus:border-[#e4ba73]" />
                </label>
                <button type="submit" disabled={!pendingDate || pendingDate === selectedDate || loading} className="rounded-lg bg-[#e4ba73] px-5 py-2.5 text-sm font-semibold text-[#0c111b] disabled:cursor-not-allowed disabled:opacity-40">Load date</button>
                <p className="w-full text-xs text-slate-500">Showing {formatDate(selectedDate)}</p>
            </form>
            <DataState loading={false} error={error} empty={!day && !loading ? "No game dates are available yet." : null}>
                {games.length > 0 && <section className="mb-10"><SectionHeading title="Final scores" caption={`${games.length} completed games`} /><GamesContainer games={games} /></section>}
                {day?.scheduled?.length > 0 && <section className="mb-10"><SectionHeading title="On the calendar" caption="Games without a stored final score" /><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{day.scheduled.map((game) => <GameSummary key={game.gameid} game={game} />)}</div></section>}
                {day && games.length === 0 && day.scheduled.length === 0 && <p className="rounded-xl border border-white/10 p-8 text-center text-sm text-slate-400">No games found for this date.</p>}
                {games.length > 0 && boxScores.length > 0 && <AnalyticStandouts games={games} boxScores={boxScores} />}
            </DataState>
            {loading && <LoadingOverlay />}
        </PageShell>
    );
}

export default Today;
