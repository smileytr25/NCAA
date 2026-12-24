/**
 * The TV's home screen: the game to watch right now as a big team-colored hero, then rows of today's games (live,
 * up next, final) and the Top 25. On a day without games it falls back to the latest results and what's next.
 */
import { useState } from "react";
import { Play } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { MatchupColors } from "../../context/TeamColorsContext";
import ScoreDigits from "../../components/ui/ScoreDigits";
import { scorePlaces } from "../../lib/scorePlaces";
import { sortGames } from "../../lib/gameSort";
import { formatDate } from "../../lib/formatters";
import { featuredGame, gamePhase, networks, statusText, steadyFeatured, stillToCome } from "../tvGames";
import { useChance } from "../useChance";
import { useWatch } from "../useWatch";
import { ChanceBar, GameTile, LiveDot, Logo, MacPrompt, Message, Row, ScoreStatus, Skeleton, SkeletonRow, TvButton, TvLink } from "../ui";

const percent = (value) => `${Math.round(value * 100)}%`;

function HeroSide({ name, logo, rank, record }) {
    return <div className="tv-hero-team">
        <Logo name={name} src={logo} size={76} plate />
        <span className="tv-name">{rank ? <span className="mr-1.5 text-[15px] font-semibold opacity-70">{rank}</span> : null}{name}</span>
        {record && <span className="text-[13px] text-[var(--tv-muted)] tv-num">{record}</span>}
    </div>;
}

function Hero({ game }) {
    const navigate = useNavigate();
    const phase = gamePhase(game);
    const chance = useChance(game);
    const { canWatch, busy, watch, note, prompt, cancel } = useWatch(game, phase);
    const label = { live: "Live now", upcoming: "Up next", final: "Final" }[phase];
    const network = networks(game);
    const favored = chance == null ? null : chance >= 0.5 ? [game.away_team, chance] : [game.home_team, 1 - chance];
    return <MatchupColors a={game.away_team} b={game.home_team} className="block">
        <section className="tv-hero court-matchup px-10 pb-5 pt-5" aria-label={`${label}: ${game.away_team} at ${game.home_team}`}>
            <p className={`tv-eyebrow flex items-center gap-2 ${phase === "live" ? "!text-[var(--tv-live)]" : ""}`}>{phase === "live" && <LiveDot />}{label}</p>
            <div className="mt-1 grid grid-cols-[1fr_auto_1fr] items-center gap-6">
                <HeroSide name={game.away_team} logo={game.away_logo} rank={game.away_rank} />
                <div className="flex min-w-[220px] flex-col items-center gap-2 text-center">
                    {phase === "upcoming"
                        ? <span className="court-display text-[58px]">{statusText(game).replace(/ [A-Z]{3}$/, "") || formatDate(game.date)}</span>
                        : <p className="tv-board court-board" data-places={scorePlaces(game.away_points, game.home_points)}>
                              <ScoreDigits value={game.away_points} places={scorePlaces(game.away_points, game.home_points)} />
                              <span aria-hidden="true" className="court-colon" />
                              <ScoreDigits value={game.home_points} places={scorePlaces(game.away_points, game.home_points)} />
                          </p>}
                    <span className={`text-[14px] font-semibold ${phase === "live" ? "text-[var(--tv-live)]" : "text-[var(--tv-muted)]"}`}>
                        {[phase !== "upcoming" ? statusText(game) : game.espn_scheduled_at ? formatDate(game.date) : null, network].filter(Boolean).join(" · ")}
                    </span>
                </div>
                <HeroSide name={game.home_team} logo={game.home_logo} rank={game.home_rank} />
            </div>
            {favored && <div className="mx-auto mt-3 max-w-[520px]">
                <ChanceBar away={chance} />
                <p className="mt-2 text-center text-[13px] text-[var(--tv-muted)]">
                    {phase === "final" ? "Odds at tipoff" : phase === "live" ? "Win probability now" : "Forecast"}: <span className="font-semibold text-[var(--tv-text)]">{favored[0]} {percent(favored[1])}</span>
                </p>
            </div>}
            <div className="mt-4 flex justify-center gap-3">
                <TvButton primary autoFocus focusKey={`hero:${game.gameid}`} onClick={() => navigate(`/games/${encodeURIComponent(game.gameid)}`)}>Open game</TvButton>
                {canWatch && <TvButton focusKey="hero-watch" onClick={watch} disabled={busy}><Play aria-hidden="true" size={17} fill="currentColor" />{phase === "final" ? "Replay" : "Watch"} with Pivot</TvButton>}
            </div>
        </section>
        {note && <div role="status" className="tv-toast">{note}</div>}
        <MacPrompt prompt={prompt} onCancel={cancel} />
    </MatchupColors>;
}

function TeamTile({ team }) {
    return <TvLink to={`/teams/${encodeURIComponent(team.team)}`} focusKey={`top:${team.team}`} className="tv-card flex w-[200px] flex-none items-center gap-3 px-4 py-3.5">
        <span className={`court-display w-7 text-right text-[24px] ${team.rank <= 3 ? "text-[var(--color-accent)]" : "text-[var(--tv-dim)]"}`}>{team.rank}</span>
        <Logo name={team.team} src={team.logo_url} size={34} />
        <span className="min-w-0 flex-1">
            <span className="block truncate text-[15px] font-semibold">{team.team}</span>
            <span className="block text-[12.5px] tv-num text-[var(--tv-dim)]">{team.wins}–{team.losses}</span>
        </span>
    </TvLink>;
}

export default function Home({ today }) {
    const { data: day, loading, error, refresh } = useApi("/games/day", { date: today }, { refreshInterval: 60000 });
    const { data: overview } = useApi("/overview", {}, { refreshInterval: 120000 });
    const live = sortGames(day?.in_progress || [], "marquee");
    const upcoming = sortGames(stillToCome(day?.scheduled, { date: today, today }), "time");
    const finals = sortGames(day?.games || [], "marquee");
    const quiet = day && !live.length && !upcoming.length && !finals.length;
    const recent = overview?.recent_games || [];
    const next = overview?.upcoming_games || [];
    // Chosen from today's slate once it's in (never from the summary first, which would swap a moment later), and
    // kept while it's live so a score refresh doesn't swap it either.
    const [pinned, setPinned] = useState(null);
    const featured = !day ? null : steadyFeatured(pinned, { live, upcoming, finals }) || (quiet ? featuredGame({ upcoming: next, finals: recent }) : null);
    const featuredId = featured?.gameid ?? null;
    if (featuredId && featuredId !== pinned) setPinned(featuredId);

    if (error && !day) return <Message title="Couldn’t load today’s games" onRetry={refresh}>{error}</Message>;
    return <>
        {featured ? <Hero game={featured} /> : !day ? <Skeleton height={300} /> : null}
        <ScoreStatus className="mt-4" />
        {loading && !day && <div className="tv-row"><SkeletonRow /></div>}
        {live.length > 0 && <Row title={<span className="inline-flex items-center gap-2.5"><LiveDot />Live now</span>} caption={`${live.length} ${live.length === 1 ? "game" : "games"}`}>{live.map((game) => <GameTile key={game.gameid} game={game} />)}</Row>}
        {upcoming.length > 0 && <Row title="Up next" caption="Today">{upcoming.map((game) => <GameTile key={game.gameid} game={game} />)}</Row>}
        {finals.length > 0 && <Row title="Final scores" caption="Today, best matchups first">{finals.map((game) => <GameTile key={game.gameid} game={game} />)}</Row>}
        {quiet && recent.length > 0 && <Row title="Latest results">{recent.map((game) => <GameTile key={game.gameid} game={game} />)}</Row>}
        {quiet && next.length > 0 && <Row title="Coming up">{next.map((game) => <GameTile key={game.gameid} game={game} />)}</Row>}
        {overview?.top_25?.length > 0 && <Row title={overview.ranking_label || "Top 25"} caption={overview.ranking_through_date ? `Through ${formatDate(overview.ranking_through_date)}` : null}>
            {overview.top_25.map((team) => <TeamTile key={team.team} team={team} />)}
        </Row>}
    </>;
}
