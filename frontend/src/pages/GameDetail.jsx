import WatchOptions from "../components/WatchOptions";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, PageShell, PlayerPortrait, SectionHeading, TeamMark } from "../components/ui";
import GamePredictionDistribution from "../components/GamePredictionDistribution";

function BoxTable({ team, players }) {
    return <section className="mt-9"><SectionHeading title={team} caption={`${players.length} players`} /><div className="overflow-x-auto rounded-xl border border-white/10"><table className="w-full min-w-[880px] text-left text-sm"><thead className="bg-[#141c2a] text-xs uppercase tracking-wider text-slate-500"><tr><th className="px-4 py-3">Player</th>{["MIN", "PTS", "REB", "AST", "STL", "BLK", "FG", "3PT", "FT"].map((name) => <th key={name} className="px-3 py-3 text-right">{name}</th>)}</tr></thead><tbody>{players.map((row) => <tr key={row.player} className="border-t border-white/5"><td className="px-4 py-3"><Link to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(team)}`} className="flex items-center gap-3 font-medium text-white hover:text-[#e4ba73]"><PlayerPortrait name={row.player} src={row.photo_url} size="h-8 w-8" />{row.player}</Link></td><td className="px-3 py-3 text-right tabular-nums">{formatNumber(row.mp, 0)}</td>{["pts", "trb", "ast", "stl", "blk"].map((key) => <td key={key} className="px-3 py-3 text-right tabular-nums">{row[key] ?? "—"}</td>)}<td className="px-3 py-3 text-right tabular-nums">{row.fgm}–{row.fga}</td><td className="px-3 py-3 text-right tabular-nums">{row.fg3m}–{row.fg3a}</td><td className="px-3 py-3 text-right tabular-nums">{row.ftm}–{row.fta}</td></tr>)}</tbody></table></div></section>;
}

function GameDetail() {
    const { gameid } = useParams();
    const { data, loading, error } = useApi(`/games/${encodeURIComponent(gameid)}`);
    const { data: prediction } = useApi(`/games/${encodeURIComponent(gameid)}/prediction`);
    const game = data?.game;
    return <PageShell>
        <Link to="/today" className="text-sm text-[#e4ba73]">← Games</Link>
        <DataState loading={loading} error={error}>
            {game && <>
                <h1 className="sr-only">{game.away_team} at {game.home_team} — box score</h1>
                <div className="mt-7 rounded-2xl border border-white/10 bg-[#141c2a] px-5 py-8 sm:px-10"><p className="text-center text-xs font-semibold uppercase tracking-[0.2em] text-[#e4ba73]">Final · {formatDate(game.date)}{game.ap_poll_date ? ` · AP poll ${formatDate(game.ap_poll_date)}` : ""}</p><div className="mt-7 grid grid-cols-[1fr_auto_1fr] items-center gap-3 sm:gap-8"><Link to={`/teams/${encodeURIComponent(game.away_team)}`} className="flex min-w-0 flex-col items-center gap-3 text-center hover:text-[#e4ba73]"><TeamMark name={game.away_team} src={game.away_logo} size="h-16 w-16 sm:h-20 sm:w-20" /><span className="text-sm font-semibold sm:text-xl">{game.away_rank ? `#${game.away_rank} ` : ""}{game.away_team}</span><span className="text-xs font-medium text-slate-400">{game.away_record?.wins ?? 0}–{game.away_record?.losses ?? 0} entering game</span></Link><div className="flex items-center gap-3 text-3xl font-semibold tabular-nums text-white sm:text-5xl"><span>{game.away_points}</span><span className="text-slate-600">–</span><span>{game.home_points}</span></div><Link to={`/teams/${encodeURIComponent(game.home_team)}`} className="flex min-w-0 flex-col items-center gap-3 text-center hover:text-[#e4ba73]"><TeamMark name={game.home_team} src={game.home_logo} size="h-16 w-16 sm:h-20 sm:w-20" /><span className="text-sm font-semibold sm:text-xl">{game.home_rank ? `#${game.home_rank} ` : ""}{game.home_team}</span><span className="text-xs font-medium text-slate-400">{game.home_record?.wins ?? 0}–{game.home_record?.losses ?? 0} entering game</span></Link></div><WatchOptions game={game} /><GamePredictionDistribution data={prediction ? { ...prediction, game } : null} /></div>
                <BoxTable team={game.away_team} players={data.players.filter((row) => row.team === game.away_team)} />
                <BoxTable team={game.home_team} players={data.players.filter((row) => row.team === game.home_team)} />
            </>}
        </DataState>
    </PageShell>;
}

export default GameDetail;
