import { DetailBack, DetailLink } from "../components/DetailNavigation";
import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";
import { Sparkles } from "lucide-react";
import WatchOptions from "../components/WatchOptions";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, PageShell, PlayerPortrait, SectionHeading, SkeletonRows, TeamMark } from "../components/ui";
import GamePredictionDistribution from "../components/GamePredictionDistribution";
import WinProbabilityChart from "../components/WinProbabilityChart";
import AssessButton from "../components/companion/AssessButton";
import LineScore from "../components/game/LineScore";
import TeamStatsCompare from "../components/game/TeamStatsCompare";
import PlayByPlay from "../components/game/PlayByPlay";
import EspnBoxScore from "../components/game/EspnBoxScore";
import GameContext from "../components/game/GameContext";
import { liveGameStatus } from "../lib/liveGameStatus";
import { formatUpdateTime, liveProbabilityMatches } from "../lib/freshness";
import { announceWatching, openPivot, pivotAvailable } from "../lib/desktop";
import { MatchupColors } from "../context/TeamColorsContext";

function BoxTable({ team, logo, players }) {
    return <section className="mt-12">
        <SectionHeading title={<span className="flex items-center gap-3"><TeamMark name={team} src={logo} size="h-7 w-7" />{team}</span>} caption={`${players.length} players`} />
        <div className="table-wrap"><table className="data-table min-w-[860px]">
            <thead><tr><th>Player</th>{["MIN", "PTS", "REB", "AST", "STL", "BLK", "FG", "3PT", "FT"].map((name) => <th key={name} className="num">{name}</th>)}</tr></thead>
            <tbody>{players.map((row) => <tr key={row.player}>
                <td><DetailLink to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(team)}`} className="flex items-center gap-3 font-medium text-slate-100 transition-colors hover:text-accent"><PlayerPortrait name={row.player} src={row.photo_url} size="h-8 w-8" />{row.player}</DetailLink></td>
                <td className="num muted">{formatNumber(row.mp, 0)}</td>
                {["pts", "trb", "ast", "stl", "blk"].map((key) => <td key={key} className={`num ${key === "pts" ? "strong" : ""}`}>{row[key] ?? "—"}</td>)}
                <td className="num">{row.fgm}–{row.fga}</td><td className="num">{row.fg3m}–{row.fg3a}</td><td className="num">{row.ftm}–{row.fta}</td>
            </tr>)}</tbody>
        </table></div>
    </section>;
}

function Side({ team, logo, rank, record, won }) {
    return <Link to={`/teams/${encodeURIComponent(team)}`} className="group flex min-w-0 flex-col items-center gap-3 text-center">
        <TeamMark name={team} src={logo} size="h-16 w-16 sm:h-24 sm:w-24" />
        <span className={`text-[15px] font-semibold transition-colors group-hover:text-accent sm:text-xl ${won ? "text-slate-100" : "text-slate-300"}`}>{rank ? <span className="mr-1 text-[13px] text-slate-500 sm:text-[15px]">{rank}</span> : null}{team}</span>
        <span className="text-[13px] tabular-nums text-slate-500">{record?.wins ?? 0}–{record?.losses ?? 0} entering</span>
    </Link>;
}

function GameDetail() {
    const { gameid } = useParams();
    const id = encodeURIComponent(gameid);
    const { data, loading, error, refresh } = useApi(`/games/${id}`);
    const { data: prediction, loading: predictionLoading } = useApi(`/games/${id}/prediction`);
    const game = data?.game;
    const live = game?.score_status === "in_progress";
    // ESPN's live view: every 15 seconds during the game; once for a final (served from the play-by-play cache).
    const { data: espn } = useApi(game ? `/games/${id}/live` : null, {}, { refreshInterval: live ? 15000 : 0 });
    const center = espn?.center;
    // After the forecast settles (it may compute and store one the chart then reuses).
    const { data: winProbability } = useApi(predictionLoading ? null : `/games/${id}/win-probability`, {}, { refreshInterval: live ? 15000 : 0 });
    // Lines, T-Rank, travel and officials: after the forecast (the comparison reuses it); Kalshi's price every 30 seconds while live.
    const { data: context } = useApi(predictionLoading ? null : `/games/${id}/context`, {}, { refreshInterval: live ? 30000 : 0 });
    const away = center?.teams?.away, home = center?.teams?.home;
    const awayPoints = game?.away_points, homePoints = game?.home_points;
    const hasScore = awayPoints !== null && awayPoints !== undefined && homePoints !== null && homePoints !== undefined;
    const awayWon = hasScore && Number(awayPoints) > Number(homePoints);
    const homeWon = hasScore && Number(homePoints) > Number(awayPoints);
    const logos = game ? { [game.away_team]: game.away_logo || away?.logo, [game.home_team]: game.home_logo || home?.logo } : {};
    const status = game && (liveGameStatus(game) || (hasScore ? "Final" : "Scheduled"));
    const series = winProbability?.series;
    const probabilityReady = live ? liveProbabilityMatches(game, series) : series && !series.live;
    const sportsReferenceBox = data?.players?.length > 0;
    const started = Boolean(center) || live || hasScore;
    // A live game you open puts Pivot in the Mac menu bar, ready to watch along.
    useEffect(() => { if (game && live) announceWatching(game); }, [game, live]);
    return <PageShell>
        <DetailBack to="/today">Games</DetailBack>
        <DataState loading={loading} loadingMessage="Loading game detail…" error={game ? null : error} onRetry={refresh} skeleton={<div className="mt-6"><SkeletonRows rows={8} /></div>}>
            {game && <MatchupColors a={game.away_team} b={game.home_team}
                fallback={{ [game.away_team]: away && { primary: away.color, secondary: away.alternate_color }, [game.home_team]: home && { primary: home.color, secondary: home.alternate_color } }}>
                {error && <p role="status" className="mt-4 text-sm text-caution">Refresh failed. Showing the previous score. <button className="link" onClick={refresh}>Try again</button></p>}
                <h1 className="sr-only">{game.away_team} at {game.home_team} — {live ? "live" : "box score"}</h1>
                <section className="scoreboard card mt-5 px-5 pb-6 pt-7 sm:px-10 sm:pb-8 sm:pt-9">
                    <p className="flex items-center justify-center gap-2 text-center text-[13px] font-medium text-slate-400">
                        {live && <span aria-hidden="true" className="live-dot" />}
                        <span className={live ? "font-semibold tabular-nums text-[#ff8a82]" : ""}>{status}</span>
                        <span>· {formatDate(game.date)}{game.ap_poll_date ? ` · AP poll ${formatDate(game.ap_poll_date)}` : ""}</span>
                    </p>
                    {game.score_updated_at && <p className="mt-1 text-center text-sm text-slate-400">ESPN scoreboard · {formatUpdateTime(game.score_updated_at)}</p>}
                    <div className="mt-6 grid grid-cols-[1fr_auto_1fr] items-center gap-3 sm:gap-10">
                        <Side team={game.away_team} logo={game.away_logo} rank={game.away_rank} record={game.away_record} won={!homeWon} />
                        <div aria-live={live ? "polite" : undefined} className="flex items-center gap-2 text-[2.5rem] font-semibold tabular-nums tracking-[-0.03em] sm:gap-4 sm:text-6xl">
                            <span className={homeWon && !live ? "text-slate-500" : "text-slate-100"}>{awayPoints ?? "–"}</span>
                            <span className="text-2xl text-slate-600 sm:text-4xl">–</span>
                            <span className={awayWon && !live ? "text-slate-500" : "text-slate-100"}>{homePoints ?? "–"}</span>
                        </div>
                        <Side team={game.home_team} logo={game.home_logo} rank={game.home_rank} record={game.home_record} won={!awayWon} />
                    </div>
                    {center && <LineScore teams={center.teams} logos={logos} />}
                    <div className="mx-auto max-w-2xl">
                        <div className="mt-8 flex flex-wrap items-center justify-center gap-3 border-t border-line pt-5"><WatchOptions game={game} compact className="text-center" />{started && pivotAvailable(game) && <button type="button" onClick={() => openPivot(game)} className="btn btn-accent-ghost btn-sm" title="Pivot slides out beside your video, synced to where you are in the game, with stats and comments as it goes"><Sparkles aria-hidden="true" size={14} />Watch with Pivot</button>}<AssessButton game={game} /></div>
                        <GamePredictionDistribution data={prediction ? { ...prediction, game } : null} />
                    </div>
                </section>
                {probabilityReady && <section aria-label="Win probability" className="card mt-5 px-5 py-6 sm:px-8">
                    <WinProbabilityChart series={series} us={game.away_team} hero logos={logos} />
                </section>}
                <GameContext context={context} logos={logos} />
                {center && <div className="mt-5 grid items-start gap-5 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
                    <PlayByPlay center={center} logos={logos} />
                    <TeamStatsCompare teams={center.teams} logos={logos} />
                </div>}
                {sportsReferenceBox && !live ? <>
                    <BoxTable team={game.away_team} logo={game.away_logo} players={data.players.filter((row) => row.team === game.away_team)} />
                    <BoxTable team={game.home_team} logo={game.home_logo} players={data.players.filter((row) => row.team === game.home_team)} />
                </> : <EspnBoxScore center={center} />}
                {center && <p className="mt-6 text-[12px] text-slate-500">Live data from <a href={center.espn_url} target="_blank" rel="noreferrer" className="underline decoration-slate-600 underline-offset-2 hover:text-slate-300">ESPN’s game feed</a> (unofficial).{!sportsReferenceBox && !live ? " The full box score replaces it after the nightly update." : ""}</p>}
                {!center && !sportsReferenceBox && espn?.reason && <p className="mt-6 text-[13px] text-slate-500">No live data yet: {espn.reason}.</p>}
            </MatchupColors>}
        </DataState>
    </PageShell>;
}

export default GameDetail;
