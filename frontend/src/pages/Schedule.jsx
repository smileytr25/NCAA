import DateSelector from "../components/DateSelector";
import { DataState, GameSummary, PageHeading, PageShell, SectionHeading } from "../components/ui";
import { formatDate } from "../lib/api";
import { useGameCalendar } from "../hooks/useGameCalendar";

function Schedule() {
    const calendar = useGameCalendar({ initialDate: "max_date" });
    const games = calendar.day ? [...calendar.day.scheduled, ...calendar.day.games] : [];
    return <PageShell>
        <PageHeading eyebrow="Season calendar" title="Schedule" description="Browse the slate by date. Completed games link to full box scores." />
        <DateSelector {...calendar} onSubmit={() => calendar.selectDate(calendar.pendingDate)} submitLabel="Show games" />
        <DataState loading={calendar.loading} error={calendar.error} empty={calendar.day && games.length === 0 ? `No games listed for ${formatDate(calendar.selectedDate)}.` : null}>
            {calendar.day && <><SectionHeading title={formatDate(calendar.selectedDate)} caption={`${calendar.day.scheduled.length} without stored final · ${calendar.day.games.length} final`} /><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{games.map((game) => <GameSummary key={game.gameid} game={game} />)}</div></>}
        </DataState>
    </PageShell>;
}

export default Schedule;
