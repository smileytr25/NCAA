import CourtHero from "../components/CourtHero";
import { Link } from "react-router-dom";
import { ArrowUpRight, ArrowLeftRight, BarChart3, ChevronRight, LayoutGrid } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { formatDate } from "../lib/api";
import { DataState, GameSummary, PageShell, SectionHeading, SkeletonCards, SkeletonRows, TeamMark } from "../components/ui";

const EXPLORE = [
    [ArrowLeftRight, "Compare two teams", "Form, efficiency, and a projected score.", "/matchup"],
    [BarChart3, "Season leaders", "The best individual and team numbers.", "/stats"],
    [LayoutGrid, "Conference standings", "How every league race is shaping up.", "/conferences"],
];

function Home() {
    const { data, loading, error, refresh } = useApi("/overview", {}, { refreshInterval: 120000 });
    const games = data?.recent_games?.length ? data.recent_games : data?.upcoming_games || [];
    const preseason = !data?.recent_games?.length && data?.upcoming_games?.length;

    return (
        <PageShell>
            <section className="court-hero">
                <CourtHero game={games[0]} />
                <div className="hero-copy">
                    <p className="eyebrow mb-4">{data?.season ? `${data.season} season` : "College basketball"}</p>
                    <h1 className="max-w-2xl text-[2.75rem] font-semibold leading-[1.02] tracking-[-0.035em] text-slate-100 sm:text-6xl lg:text-[4.25rem]">Every game, <em>in context.</em></h1>
                    <p className="mt-5 max-w-lg text-[17px] leading-7 text-slate-400">Scores, ratings, forecasts, and player production in one place. Rewind to any day of the season and see what was known then.</p>
                    <div className="mt-8 flex flex-wrap gap-3">
                        <Link to="/today" className="btn btn-primary btn-lg">Today’s games <ArrowUpRight size={18} aria-hidden="true" /></Link>
                        <Link to="/rankings" className="btn btn-secondary btn-lg"><BarChart3 size={17} aria-hidden="true"/> Rankings</Link>
                    </div>
                </div>
            </section>

            <DataState loading={loading} loadingMessage="Loading the latest results and rankings…" error={error} onRetry={refresh} skeleton={<SkeletonCards count={4} className="grid gap-3 md:grid-cols-2" />}>
                <div className="home-feed">
                    <section className="min-w-0">
                        <SectionHeading title={preseason ? "Preseason schedule" : "Around the country"} caption={preseason ? `Upcoming ${data.season} games` : "Latest final scores"} link="/today" linkText="All games" />
                        {games.length > 0 && <div className="home-games stagger grid gap-3 md:grid-cols-2">
                            <div className="latest-score"><p>{preseason ? "Next on the calendar" : "Latest result"}</p><GameSummary game={games[0]} /></div>
                            {games.slice(1, 7).map((game) => <GameSummary key={game.gameid} game={game} />)}</div>}
                        {!games.length && <DataState empty="No games are available at this date. Open the daily slate to choose another day." />}
                        {games.length === 1 && <p className="text-sm text-slate-400">More scores are available in the daily slate. <Link to="/today" className="link">Browse games</Link></p>}
                    </section>
                    <section className="min-w-0">
                        <SectionHeading title={data?.ranking_label || "Rankings"} caption={data?.ranking_through_date ? `AP poll · ${formatDate(data.ranking_through_date)}` : "Latest available rankings"} link="/rankings" />
                        {loading ? <SkeletonRows rows={8} /> : <div className="home-ranks card list overflow-hidden">
                            {!data?.top_25?.length && <p className="p-5 text-sm leading-6 text-slate-400">Rankings appear when a snapshot is available for this season and date.</p>}
                            {data?.top_25?.map((team) => <Link to={`/teams/${encodeURIComponent(team.team)}`} key={team.team} className="list-row min-h-12 py-2">
                                <span className="w-6 text-right text-sm font-semibold tabular-nums text-slate-300">{team.rank}</span>
                                <TeamMark name={team.team} src={team.logo_url} size="h-6 w-6" />
                                <span className="min-w-0 flex-1 truncate text-[14px] font-medium text-slate-100">{team.team}</span>
                                <span className="text-sm tabular-nums text-slate-300">{team.wins}–{team.losses}</span>
                            </Link>)}
                        </div>}
                    </section>
                </div>
            </DataState>

            <section className="mt-20">
                <SectionHeading title="Keep exploring" />
                <div className="stagger grid gap-3 md:grid-cols-3">
                    {EXPLORE.map(([Icon, title, copy, href]) => <Link key={href} to={href} className="card card-interactive group flex items-start gap-4 p-5">
                        <Icon aria-hidden="true" size={22} strokeWidth={1.8} className="mt-0.5 shrink-0 text-accent" />
                        <span className="min-w-0 flex-1"><span className="block text-[15px] font-semibold text-slate-100">{title}</span><span className="mt-1 block text-[14px] leading-5 text-slate-400">{copy}</span></span>
                        <ChevronRight aria-hidden="true" size={18} strokeWidth={2} className="mt-0.5 shrink-0 text-slate-600 transition-transform group-hover:translate-x-0.5 group-hover:text-slate-300" />
                    </Link>)}
                </div>
            </section>
        </PageShell>
    );
}

export default Home;
