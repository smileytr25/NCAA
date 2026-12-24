/** Today on the phone: the game to watch now, then live, up next, and final games, and the Top 25. */
import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useApi } from "../../hooks/useApi";
import { MatchupColors } from "../../context/TeamColorsContext";
import ScoreDigits from "../../components/ui/ScoreDigits";
import { scorePlaces } from "../../lib/scorePlaces";
import { sortGames } from "../../lib/gameSort";
import { formatDate } from "../../lib/formatters";
import { featuredGame, gamePhase, networks, statusText, steadyFeatured, stillToCome } from "../../tv/tvGames";
import { useChance } from "../../tv/useChance";
import BallMark from "../../tv/BallMark";
import { ChanceBar, Empty, GameList, Logo, ScoreStatus, Section, Skeleton } from "../ui";

const percent = (value) => `${Math.round(value * 100)}%`;

function Hero({ game }) {
    const phase = gamePhase(game);
    const chance = useChance(game);
    const label = { live: "Live now", upcoming: "Up next", final: "Final" }[phase];
    const favored = chance == null ? null : chance >= 0.5 ? [game.away_team, chance] : [game.home_team, 1 - chance];
    const detail = [phase === "upcoming" ? (game.espn_scheduled_at ? formatDate(game.date) : null) : statusText(game), networks(game)].filter(Boolean).join(" · ");
    return <MatchupColors a={game.away_team} b={game.home_team} className="block">
        <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="ph-hero court-matchup block">
            <p className={`court-label text-[12px] ${phase === "live" ? "ph-live" : "text-[var(--color-accent)]"}`}>{phase === "live" && <span aria-hidden="true" className="ph-live-dot" />}{label}</p>
            <div className="mt-3 grid grid-cols-[1fr_auto_1fr] items-center gap-2">
                <div className="flex min-w-0 flex-col items-center gap-2 text-center"><Logo name={game.away_team} src={game.away_logo} size={58} plate /><span className="line-clamp-2 text-[14.5px] font-semibold leading-tight">{game.away_team}</span></div>
                <div className="text-center">
                    {phase === "upcoming"
                        ? <p className="court-display text-[38px]">{statusText(game).replace(/ [A-Z]{3}$/, "") || formatDate(game.date)}</p>
                        : <p className="ph-board court-board" data-places={scorePlaces(game.away_points, game.home_points)}>
                              <ScoreDigits value={game.away_points} places={scorePlaces(game.away_points, game.home_points)} />
                              <span aria-hidden="true" className="court-colon" />
                              <ScoreDigits value={game.home_points} places={scorePlaces(game.away_points, game.home_points)} />
                          </p>}
                    {detail && <p className={`mt-1.5 text-[12.5px] font-semibold ${phase === "live" ? "ph-live" : "text-[var(--ph-muted)]"}`}>{detail}</p>}
                </div>
                <div className="flex min-w-0 flex-col items-center gap-2 text-center"><Logo name={game.home_team} src={game.home_logo} size={58} plate /><span className="line-clamp-2 text-[14.5px] font-semibold leading-tight">{game.home_team}</span></div>
            </div>
            {favored && <div className="mt-4">
                <ChanceBar away={chance} />
                <p className="mt-2 text-center text-[12.5px] text-[var(--ph-muted)]">{phase === "upcoming" ? "Forecast" : phase === "live" ? "Win probability" : "Odds at tipoff"}: <b className="text-[var(--ph-text)]">{favored[0]} {percent(favored[1])}</b></p>
            </div>}
        </Link>
    </MatchupColors>;
}

export default function Home({ today }) {
    const { data: day, error, refresh } = useApi("/games/day", { date: today }, { refreshInterval: 60000 });
    const { data: overview } = useApi("/overview", {}, { refreshInterval: 120000 });
    const live = sortGames(day?.in_progress || [], "marquee");
    const upcoming = sortGames(stillToCome(day?.scheduled, { date: today, today }), "time");
    const finals = sortGames(day?.games || [], "marquee");
    const quiet = day && !live.length && !upcoming.length && !finals.length;
    const [pinned, setPinned] = useState(null);
    const featured = !day ? null : steadyFeatured(pinned, { live, upcoming, finals }) || (quiet ? featuredGame({ upcoming: overview?.upcoming_games, finals: overview?.recent_games }) : null);
    if (featured && featured.gameid !== pinned) setPinned(featured.gameid);

    return <>
        <header className="mb-4 flex items-center gap-2.5 pt-1">
            <BallMark size={34} />
            <h1 className="court-display text-[36px] uppercase">Courtside</h1>
            <p className="ml-auto text-[13.5px] text-[var(--ph-muted)]">{formatDate(today)}</p>
        </header>
        {error && !day ? <Empty title="Couldn’t load today’s games" onRetry={refresh}>{error}</Empty> : !day ? <><Skeleton height={210} /><Skeleton height={260} className="mt-6" /></> : <>
            {featured && <Hero game={featured} />}
            <ScoreStatus className="mt-3 px-0.5" />
            {live.length > 0 && <Section title={<span className="ph-live inline-flex items-center"><span aria-hidden="true" className="ph-live-dot" />Live</span>} caption={`${live.length}`}><GameList games={live} /></Section>}
            {upcoming.length > 0 && <Section title="Up next" caption="Today"><GameList games={upcoming.slice(0, 8)} /></Section>}
            {finals.length > 0 && <Section title="Final" action={<Link to="/games" className="text-[14px] font-semibold text-[var(--color-accent)]">All games</Link>}><GameList games={finals.slice(0, 6)} /></Section>}
            {quiet && overview?.upcoming_games?.length > 0 && <Section title="Coming up"><GameList games={overview.upcoming_games} /></Section>}
        </>}
        <Link to="/timeline" className="ph-card ph-press relative mt-6 flex items-center gap-3 overflow-hidden px-4 py-4">
            <svg aria-hidden="true" viewBox="0 0 120 60" fill="none" className="absolute right-10 top-0 h-full w-[104px] opacity-50"><path d="M2 58Q44 -18 116 22" stroke="#8ab0d9" strokeWidth="1.2" strokeDasharray="3 5" /><path d="M2 58Q30 8 68 8" stroke="var(--color-accent)" strokeWidth="2" /><circle cx="68" cy="8" r="4" fill="var(--color-accent)" /></svg>
            <span className="relative min-w-0 flex-1"><span className="court-display block text-[25px] uppercase">Season Timeline</span><span className="mt-1 block max-w-[176px] text-[13px] leading-[1.4] text-[var(--ph-muted)]">Fly through the season so far, and what’s ahead</span></span>
            <ChevronRight aria-hidden="true" size={20} className="relative flex-none text-[var(--color-accent)]" />
        </Link>
        {overview?.top_25?.length > 0 && <Section title={overview.ranking_label || "Top 25"} action={<Link to="/rankings" className="text-[14px] font-semibold text-[var(--color-accent)]">Rankings</Link>}>
            <div className="ph-scroller">{overview.top_25.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="ph-card ph-press flex w-[150px] items-center gap-2.5 px-3 py-3">
                <span className={`court-display w-6 text-right text-[22px] ${team.rank <= 3 ? "text-[var(--color-accent)]" : "text-[var(--ph-dim)]"}`}>{team.rank}</span>
                <Logo name={team.team} src={team.logo_url} size={28} />
                <span className="min-w-0"><span className="block truncate text-[14px] font-semibold">{team.team}</span><span className="block text-[12px] ph-num text-[var(--ph-dim)]">{team.wins}–{team.losses}</span></span>
            </Link>)}</div>
        </Section>}
    </>;
}
