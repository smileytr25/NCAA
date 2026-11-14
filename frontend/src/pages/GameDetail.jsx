import { Link, useParams } from "react-router-dom";
import WatchOptions from "../components/WatchOptions";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { BackLink, DataState, PageShell, PlayerPortrait, SectionHeading, SkeletonRows, TeamMark } from "../components/ui";
import GamePredictionDistribution from "../components/GamePredictionDistribution";
import AssessButton from "../components/companion/AssessButton";

function BoxTable({ team, logo, players }) {
    return <section className="mt-12">
        <SectionHeading title={<span className="flex items-center gap-3"><TeamMark name={team} src={logo} size="h-7 w-7" />{team}</span>} caption={`${players.length} players`} />
        <div className="table-wrap"><table className="data-table min-w-[860px]">
            <thead><tr><th>Player</th>{["MIN", "PTS", "REB", "AST", "STL", "BLK", "FG", "3PT", "FT"].map((name) => <th key={name} className="num">{name}</th>)}</tr></thead>
            <tbody>{players.map((row) => <tr key={row.player}>
                <td><Link to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(team)}`} className="flex items-center gap-3 font-medium text-slate-100 transition-colors hover:text-accent"><PlayerPortrait name={row.player} src={row.photo_url} size="h-8 w-8" />{row.player}</Link></td>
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
    const { data, loading, error } = useApi(`/games/${encodeURIComponent(gameid)}`);
    const { data: prediction } = useApi(`/games/${encodeURIComponent(gameid)}/prediction`);
    const game = data?.game;
    const awayWon = game && Number(game.away_points) > Number(game.home_points);
    return <PageShell>
        <BackLink to="/today">Games</BackLink>
        <DataState loading={loading} error={error} skeleton={<div className="mt-6"><SkeletonRows rows={8} /></div>}>
            {game && <>
                <h1 className="sr-only">{game.away_team} at {game.home_team} — box score</h1>
                <section className="card mt-5 px-5 pb-6 pt-7 sm:px-10 sm:pb-8 sm:pt-9">
                    <p className="text-center text-[13px] font-medium text-slate-400">Final · {formatDate(game.date)}{game.ap_poll_date ? ` · AP poll ${formatDate(game.ap_poll_date)}` : ""}</p>
                    <div className="mt-6 grid grid-cols-[1fr_auto_1fr] items-center gap-3 sm:gap-10">
                        <Side team={game.away_team} logo={game.away_logo} rank={game.away_rank} record={game.away_record} won={awayWon} />
                        <div className="flex items-center gap-2 text-[2.5rem] font-semibold tabular-nums tracking-[-0.03em] sm:gap-4 sm:text-6xl">
                            <span className={awayWon ? "text-slate-100" : "text-slate-500"}>{game.away_points}</span>
                            <span className="text-2xl text-slate-600 sm:text-4xl">–</span>
                            <span className={!awayWon ? "text-slate-100" : "text-slate-500"}>{game.home_points}</span>
                        </div>
                        <Side team={game.home_team} logo={game.home_logo} rank={game.home_rank} record={game.home_record} won={!awayWon} />
                    </div>
                    <div className="mx-auto max-w-2xl">
                        <div className="mt-8 flex flex-wrap items-center justify-center gap-3 border-t border-line pt-5"><WatchOptions game={game} compact className="text-center" /><AssessButton game={game} /></div>
                        <GamePredictionDistribution data={prediction ? { ...prediction, game } : null} />
                    </div>
                </section>
                <BoxTable team={game.away_team} logo={game.away_logo} players={data.players.filter((row) => row.team === game.away_team)} />
                <BoxTable team={game.home_team} logo={game.home_logo} players={data.players.filter((row) => row.team === game.home_team)} />
            </>}
        </DataState>
    </PageShell>;
}

export default GameDetail;
