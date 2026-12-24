import { useSearchParams } from "react-router-dom";
import AnalyticStandouts from "../components/AnalyticStandouts";
import DateSelector from "../components/DateSelector";
import GamesContainer from "../components/GamesContainer";
import { useScoreSync } from "../hooks/useScoreSync";
import { DataState, EmptyState, PageHeading, PageShell, SearchField, SectionHeading, Segmented, SkeletonCards } from "../components/ui";
import { formatDate } from "../lib/api";
import { useGameCalendar } from "../hooks/useGameCalendar";
import { formatUpdateTime, scoreSyncHealth } from "../lib/freshness";
import { sortGames } from "../lib/gameSort";

function Today() {
    const calendar = useGameCalendar();
    const { status, unavailable } = useScoreSync();
    const syncHealth = scoreSyncHealth(status, Date.parse(status?.server_time), unavailable);
    const syncChecked = formatUpdateTime(status?.last_success_at ?? (status?.succeeded ? status.last_completed_at : null));
    const syncMessage = {
        failed: "ESPN refresh failed.", stale: "ESPN score updates are overdue.",
        unavailable: "ESPN refresh status is unavailable.", waiting: "Waiting for the first ESPN refresh.",
    }[syncHealth];
    const [params, setParams] = useSearchParams();
    const search = params.get("team") || "";
    const ranked = params.get("ranked") === "1";
    const layout = params.get("layout") === "rows" ? "rows" : "cards";
    const sort = params.get("sort") === "marquee" ? "marquee" : "time";
    const update = (filters) => setParams((current) => {
        const next = new URLSearchParams(current);
        for (const [key, value] of Object.entries(filters)) {
            if (value) next.set(key, value);
            else next.delete(key);
        }
        return next;
    }, { replace: true });
    const term = search.toLowerCase().trim();
    function matches(game) {
        const hasRank = [game.away_rank,game.home_rank].some(n=>Number(n)>0 && Number(n)<=25);
        return (!ranked || hasRank) && (!term || [game.away_team,game.home_team].some(name=>name?.toLowerCase().includes(term)));
    }
    const games = (calendar.day?.games || []).filter(matches);
    const inProgress = (calendar.day?.in_progress || []).filter(matches);
    const scheduled = (calendar.day?.scheduled || []).filter(matches);
    const lastScore = [calendar.day?.games, calendar.day?.in_progress, calendar.day?.scheduled]
        .flatMap((rows) => rows || []).map((game) => game.broadcast_fetched_at)
        .filter((value) => Number.isFinite(Date.parse(value))).sort((a, b) => Date.parse(b) - Date.parse(a))[0];
    const filtering = !!term || ranked;
    const boxScores = (calendar.day?.players || []).map((player) => ({ ...player, playerLogo: player.photo_url }));
    const counts = [[inProgress.length, "live"], [games.length, games.length === 1 ? "final" : "finals"], [scheduled.length, "scheduled"]].filter(([count]) => count > 0);
    const dayKey = [calendar.selectedDate,term,ranked].join("-");

    return <PageShell>
        <PageHeading title="Games" description={calendar.selectedDate ? `${formatDate(calendar.selectedDate)}${counts.length ? ` · ${counts.map(([count, label]) => `${count} ${label}`).join(" · ")}` : ""}` : "Scores, results, and the schedule, day by day."} />
        <div className="slate-toolbar">
            <DateSelector calendar={calendar.calendar} selectedDate={calendar.selectedDate} onSelect={calendar.selectDate} />
            <div className="slate-options">
                <SearchField aria-label="Filter games by team" placeholder="Find a team on this slate" value={search} onChange={(value) => update({ team: value })}/>
                <button className="chip" aria-pressed={ranked} onClick={()=>update({ ranked: ranked ? "" : "1" })}>Top 25</button>
                <Segmented label="Sort games and results" value={sort} onChange={(value) => update({ sort: value })} options={[["time", "By time"], ["marquee", "Marquee"]]} />
                <Segmented label="Game layout" value={layout} onChange={(value) => update({ layout: value })} options={[["cards","Cards"],["rows","Rows"]]}/>
            </div>
        </div>
        {(syncMessage || syncChecked) && <p role="status" className="mb-3 text-sm text-slate-300">
            {syncMessage && <span className="mr-1 text-caution">{syncMessage}</span>}
            {syncChecked && `Last successful ESPN refresh ${syncChecked}.`}
        </p>}
        {calendar.day && <p role="status" className="mb-4 text-sm text-slate-300">
            {calendar.refreshError ? "Refresh failed. Showing the previous slate." : calendar.refreshing ? "Refreshing scores…" : ""}
            {lastScore ? ` Latest ESPN data on this slate: ${formatUpdateTime(lastScore)}.` : calendar.receivedAt && ` Slate last loaded ${formatUpdateTime(calendar.receivedAt)}.`}
            {calendar.refreshError && <button className="link ml-2" onClick={calendar.refresh}>Try again</button>}
        </p>}
        <div className="slate" data-layout={layout}>
            <DataState loading={calendar.loading} loadingMessage="Loading scores and the schedule…" skeleton={<SkeletonCards count={9} />} error={calendar.error} onRetry={calendar.refresh} empty={!calendar.day ? "No game dates are available yet." : null}>
                {inProgress.length > 0 && <section className="mb-12"><SectionHeading title={<span className="inline-flex items-center gap-2.5"><span aria-hidden="true" className="live-dot" />Live</span>} caption="Scoreboard from ESPN" /><GamesContainer key={`live-${dayKey}`} slate={calendar.day.in_progress} games={sortGames(inProgress, sort)} /></section>}
                {games.length > 0 && <section className="mb-12"><SectionHeading title="Final scores" caption={`${games.length} completed ${games.length === 1 ? "game" : "games"}`} /><GamesContainer key={`final-${dayKey}-${sort}`} slate={calendar.day.games} games={sortGames(games, sort)} /></section>}
                {scheduled.length > 0 && <section className="mb-12"><SectionHeading title="Upcoming" caption="Games without a final score yet" /><GamesContainer key={`scheduled-${dayKey}`} slate={calendar.day.scheduled} games={sortGames(scheduled, sort)} /></section>}
                {calendar.day && games.length === 0 && inProgress.length === 0 && scheduled.length === 0 && (filtering ?
                    <EmptyState title="No games match these filters" action={<button type="button" className="btn btn-secondary" onClick={()=>update({ team: "", ranked: "" })}>Clear filters</button>}/> :
                    <EmptyState title="No games on this day">Try the previous or next day, or jump to the latest results.</EmptyState>)}
            </DataState>
        </div>
        {calendar.day?.games?.length > 0 && boxScores.length > 0 && <AnalyticStandouts games={calendar.day.games} boxScores={boxScores} />}
    </PageShell>;
}

export default Today;
