import { useState } from "react";
import AnalyticStandouts from "../components/AnalyticStandouts";
import DateSelector from "../components/DateSelector";
import GamesContainer from "../components/GamesContainer";
import { DataState, EmptyState, PageHeading, PageShell, SectionHeading, Segmented, SkeletonCards } from "../components/ui";
import { formatDate } from "../lib/api";
import { useGameCalendar } from "../hooks/useGameCalendar";
import { sortGames } from "../lib/gameSort";

function Today() {
    const calendar = useGameCalendar();
    const games = calendar.day?.games || [];
    const inProgress = calendar.day?.in_progress || [];
    const scheduled = calendar.day?.scheduled || [];
    const [sort, setSort] = useState("time");
    const boxScores = (calendar.day?.players || []).map((player) => ({ ...player, playerLogo: player.photo_url }));
    const counts = [[inProgress.length, "live"], [games.length, games.length === 1 ? "final" : "finals"], [scheduled.length, "scheduled"]].filter(([count]) => count > 0);
    const dayKey = calendar.selectedDate;

    return <PageShell>
        <PageHeading title="Games" description={calendar.selectedDate ? `${formatDate(calendar.selectedDate)}${counts.length ? ` · ${counts.map(([count, label]) => `${count} ${label}`).join(" · ")}` : ""}` : "Scores, results, and the schedule, day by day."} />
        <div className="mb-10 flex flex-wrap items-center justify-between gap-3">
            <DateSelector calendar={calendar.calendar} selectedDate={calendar.selectedDate} onSelect={calendar.selectDate} />
            <Segmented label="Sort games and results" value={sort} onChange={setSort} options={[["time", "By time"], ["marquee", "Marquee"]]} />
        </div>
        {calendar.loading ? <div role="status" aria-label="Loading the slate"><SkeletonCards count={9} /></div> : <DataState error={calendar.error} empty={!calendar.day ? "No game dates are available yet." : null}>
            {inProgress.length > 0 && <section className="mb-12"><SectionHeading title={<span className="inline-flex items-center gap-2.5"><span aria-hidden="true" className="live-dot" />Live</span>} caption="Scores refresh from ESPN every two minutes" /><GamesContainer key={`live-${dayKey}`} games={sortGames(inProgress, sort)} /></section>}
            {games.length > 0 && <section className="mb-12"><SectionHeading title="Final scores" caption={`${games.length} completed ${games.length === 1 ? "game" : "games"}`} /><GamesContainer key={`final-${dayKey}-${sort}`} games={sortGames(games, sort)} /></section>}
            {scheduled.length > 0 && <section className="mb-12"><SectionHeading title="Upcoming" caption="Games without a final score yet" /><GamesContainer key={`scheduled-${dayKey}`} games={sortGames(scheduled, sort)} /></section>}
            {calendar.day && games.length === 0 && inProgress.length === 0 && scheduled.length === 0 && <EmptyState title="No games on this day">Try the previous or next day, or jump to the latest results.</EmptyState>}
            {games.length > 0 && boxScores.length > 0 && <AnalyticStandouts games={games} boxScores={boxScores} />}
        </DataState>}
    </PageShell>;
}

export default Today;
