import { useState } from "react";
import AnalyticStandouts from "../components/AnalyticStandouts";
import DateSelector from "../components/DateSelector";
import GamesContainer from "../components/GamesContainer";
import { DataState, EmptyState, PageHeading, PageShell, SearchField, SectionHeading, Segmented, SkeletonCards } from "../components/ui";
import { formatDate } from "../lib/api";
import { useGameCalendar } from "../hooks/useGameCalendar";
import { sortGames } from "../lib/gameSort";

function Today() {
    const calendar = useGameCalendar();
    const [search,setSearch] = useState("");
    const [ranked,setRanked] = useState(false);
    const [layout,setLayout] = useState("cards");
    const term = search.toLowerCase().trim();
    function matches(game) {
        const hasRank = [game.away_rank,game.home_rank].some(n=>Number(n)>0 && Number(n)<=25);
        return (!ranked || hasRank) && (!term || [game.away_team,game.home_team].some(name=>name?.toLowerCase().includes(term)));
    }
    const games = (calendar.day?.games || []).filter(matches);
    const inProgress = (calendar.day?.in_progress || []).filter(matches);
    const scheduled = (calendar.day?.scheduled || []).filter(matches);
    const filtering = !!term || ranked;
    const [sort, setSort] = useState("time");
    const boxScores = (calendar.day?.players || []).map((player) => ({ ...player, playerLogo: player.photo_url }));
    const counts = [[inProgress.length, "live"], [games.length, games.length === 1 ? "final" : "finals"], [scheduled.length, "scheduled"]].filter(([count]) => count > 0);
    const dayKey = [calendar.selectedDate,term,ranked].join("-");

    return <PageShell>
        <PageHeading title="Games" description={calendar.selectedDate ? `${formatDate(calendar.selectedDate)}${counts.length ? ` · ${counts.map(([count, label]) => `${count} ${label}`).join(" · ")}` : ""}` : "Scores, results, and the schedule, day by day."} />
        <div className="slate-toolbar">
            <DateSelector calendar={calendar.calendar} selectedDate={calendar.selectedDate} onSelect={calendar.selectDate} />
            <div className="slate-options">
                <SearchField aria-label="Filter games by team" placeholder="Find a team on this slate" value={search} onChange={setSearch}/>
                <button className="chip" aria-pressed={ranked} onClick={()=>setRanked(!ranked)}>Top 25</button>
                <Segmented label="Sort games and results" value={sort} onChange={setSort} options={[["time", "By time"], ["marquee", "Marquee"]]} />
                <Segmented label="Game layout" value={layout} onChange={setLayout} options={[["cards","Cards"],["rows","Rows"]]}/>
            </div>
        </div>
        <div className="slate" data-layout={layout}>
            {calendar.loading ? <div role="status" aria-label="Loading the slate"><SkeletonCards count={9} /></div> : <DataState error={calendar.error} empty={!calendar.day ? "No game dates are available yet." : null}>
                {inProgress.length > 0 && <section className="mb-12"><SectionHeading title={<span className="inline-flex items-center gap-2.5"><span aria-hidden="true" className="live-dot" />Live</span>} caption="Scores refresh from ESPN every two minutes" /><GamesContainer key={`live-${dayKey}`} slate={calendar.day.in_progress} games={sortGames(inProgress, sort)} /></section>}
                {games.length > 0 && <section className="mb-12"><SectionHeading title="Final scores" caption={`${games.length} completed ${games.length === 1 ? "game" : "games"}`} /><GamesContainer key={`final-${dayKey}-${sort}`} slate={calendar.day.games} games={sortGames(games, sort)} /></section>}
                {scheduled.length > 0 && <section className="mb-12"><SectionHeading title="Upcoming" caption="Games without a final score yet" /><GamesContainer key={`scheduled-${dayKey}`} slate={calendar.day.scheduled} games={sortGames(scheduled, sort)} /></section>}
                {calendar.day && games.length === 0 && inProgress.length === 0 && scheduled.length === 0 && (filtering ?
                    <EmptyState title="No games match these filters" action={<button type="button" className="btn btn-secondary" onClick={()=>{setSearch("");setRanked(false);}}>Clear filters</button>}/> :
                    <EmptyState title="No games on this day">Try the previous or next day, or jump to the latest results.</EmptyState>)}
            </DataState>}
        </div>
        {calendar.day?.games?.length > 0 && boxScores.length > 0 && <AnalyticStandouts games={calendar.day.games} boxScores={boxScores} />}
    </PageShell>;
}

export default Today;
