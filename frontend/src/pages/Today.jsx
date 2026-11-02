import AnalyticStandouts from "../components/AnalyticStandouts";
import DateSelector from "../components/DateSelector";
import GamesContainer from "../components/GamesContainer";
import LoadingOverlay from "../components/LoadingOverlay";
import { DataState, GameSummary, PageHeading, PageShell, SectionHeading } from "../components/ui";
import { formatDate } from "../lib/api";
import { useGameCalendar } from "../hooks/useGameCalendar";
import { sortGames } from "../lib/gameSort";
import { useState } from "react";

function Today() {
    const calendar = useGameCalendar();
    const games = calendar.day?.games || [];
    const scheduled = calendar.day?.scheduled || [];
    const [sort, setSort] = useState("time");
    const sortedGames = sortGames(games, sort);
    const sortedScheduled = sortGames(scheduled, sort);
    const boxScores = (calendar.day?.players || []).map((player) => ({ ...player, playerLogo: player.photo_url }));

    return <PageShell>
        <PageHeading eyebrow="The daily slate" title="Games & results" description="Pick a date to explore final scores, standout performances, and scheduled matchups." />
        <DateSelector {...calendar} onSubmit={() => calendar.selectDate(calendar.pendingDate)} />
        <div className="mb-8 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/10 bg-[#141c2a] px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Sort this day</p>
            <div className="flex items-center gap-1 rounded-lg border border-white/10 bg-[#0c111b] p-1" aria-label="Sort games and results">
                <button type="button" onClick={() => setSort("time")} className={`rounded-md px-3 py-1.5 text-xs font-semibold ${sort === "time" ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-400 hover:text-white"}`}>By time</button>
                <button type="button" onClick={() => setSort("marquee")} className={`rounded-md px-3 py-1.5 text-xs font-semibold ${sort === "marquee" ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-400 hover:text-white"}`}>Marquee</button>
            </div>
        </div>
        <DataState loading={false} error={calendar.error} empty={!calendar.day && !calendar.loading ? "No game dates are available yet." : null}>
            {games.length > 0 && <section className="mb-10"><SectionHeading title="Scores & live games" caption={`${games.length} completed or in-progress games`} /><GamesContainer games={sortedGames} /></section>}
            {scheduled.length > 0 && <section className="mb-10"><SectionHeading title="On the calendar" caption="Games without a stored final score" /><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{sortedScheduled.map((game) => <GameSummary key={game.gameid} game={game} />)}</div></section>}
            {calendar.day && games.length === 0 && calendar.day.scheduled.length === 0 && <p className="rounded-xl border border-white/10 p-8 text-center text-sm text-slate-400">No games found for {formatDate(calendar.selectedDate)}.</p>}
            {games.length > 0 && boxScores.length > 0 && <AnalyticStandouts games={games} boxScores={boxScores} />}
        </DataState>
        {calendar.loading && <LoadingOverlay />}
    </PageShell>;
}

export default Today;
