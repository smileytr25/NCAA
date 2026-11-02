import DateSelector from "../components/DateSelector";
import { DataState, GameSummary, PageHeading, PageShell, SectionHeading } from "../components/ui";
import { formatDate } from "../lib/api";
import { useGameCalendar } from "../hooks/useGameCalendar";
import { sortGames } from "../lib/gameSort";
import { useState } from "react";

function Schedule() {
    const calendar = useGameCalendar({ initialDate: "max_date" });
    const games = calendar.day ? [...calendar.day.scheduled, ...(calendar.day.in_progress || []), ...calendar.day.games] : [];
    const [sort, setSort] = useState("time");
    const sortedGames = sortGames(games, sort);
    return <PageShell>
        <PageHeading eyebrow="Season calendar" title="Schedule" description="Browse the slate by date. Completed games link to full box scores." />
        <DateSelector {...calendar} onSubmit={() => calendar.selectDate(calendar.pendingDate)} submitLabel="Show games" />
        <DataState loading={calendar.loading} error={calendar.error} empty={calendar.day && games.length === 0 ? `No games listed for ${formatDate(calendar.selectedDate)}.` : null}>
            {calendar.day && <><div className="flex flex-wrap items-end justify-between gap-3"><SectionHeading title={formatDate(calendar.selectedDate)} caption={`${calendar.day.scheduled.length} scheduled · ${calendar.day.in_progress?.length || 0} live · ${calendar.day.games.length} final`} /><div className="flex items-center gap-1 rounded-lg border border-white/10 bg-[#141c2a] p-1" aria-label="Sort schedule"><button type="button" onClick={() => setSort("time")} className={`rounded-md px-3 py-1.5 text-xs font-semibold ${sort === "time" ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-400 hover:text-white"}`}>By time</button><button type="button" onClick={() => setSort("marquee")} className={`rounded-md px-3 py-1.5 text-xs font-semibold ${sort === "marquee" ? "bg-[#e4ba73] text-[#0c111b]" : "text-slate-400 hover:text-white"}`}>Marquee</button></div></div><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{sortedGames.map((game) => <GameSummary key={game.gameid} game={game} />)}</div></>}
        </DataState>
    </PageShell>;
}

export default Schedule;
