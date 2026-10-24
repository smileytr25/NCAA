import AnalyticStandouts from "../components/AnalyticStandouts";
import DateSelector from "../components/DateSelector";
import GamesContainer from "../components/GamesContainer";
import LoadingOverlay from "../components/LoadingOverlay";
import { DataState, GameSummary, PageHeading, PageShell, SectionHeading } from "../components/ui";
import { formatDate } from "../lib/api";
import { useGameCalendar } from "../hooks/useGameCalendar";

function Today() {
    const calendar = useGameCalendar();
    const games = calendar.day?.games || [];
    const boxScores = (calendar.day?.players || []).map((player) => ({ ...player, playerLogo: player.photo_url }));

    return <PageShell>
        <PageHeading eyebrow="The daily slate" title="Games & results" description="Pick a date to explore final scores, standout performances, and scheduled matchups." />
        <DateSelector {...calendar} onSubmit={() => calendar.selectDate(calendar.pendingDate)} />
        <DataState loading={false} error={calendar.error} empty={!calendar.day && !calendar.loading ? "No game dates are available yet." : null}>
            {games.length > 0 && <section className="mb-10"><SectionHeading title="Final scores" caption={`${games.length} completed games`} /><GamesContainer games={games} /></section>}
            {calendar.day?.scheduled?.length > 0 && <section className="mb-10"><SectionHeading title="On the calendar" caption="Games without a stored final score" /><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{calendar.day.scheduled.map((game) => <GameSummary key={game.gameid} game={game} />)}</div></section>}
            {calendar.day && games.length === 0 && calendar.day.scheduled.length === 0 && <p className="rounded-xl border border-white/10 p-8 text-center text-sm text-slate-400">No games found for {formatDate(calendar.selectedDate)}.</p>}
            {games.length > 0 && boxScores.length > 0 && <AnalyticStandouts games={games} boxScores={boxScores} />}
        </DataState>
        {calendar.loading && <LoadingOverlay />}
    </PageShell>;
}

export default Today;
