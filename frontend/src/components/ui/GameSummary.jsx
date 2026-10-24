import { Link } from "react-router-dom";
import { formatDate } from "../../lib/api";
import { TeamMark } from "./Media";

export default function GameSummary({ game }) {
    const played = game.home_points !== null && game.home_points !== undefined;
    const pastWithoutResult = !played && game.date && String(game.date).slice(0, 10) < new Date().toISOString().slice(0, 10);
    const inner = <div className="rounded-xl border border-white/10 bg-[#141c2a] p-4 transition hover:border-[#e4ba73]/50"><div className="mb-4 flex justify-between text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500"><span>{played ? "Final" : pastWithoutResult ? "Result unavailable" : "On calendar"}</span><span>{formatDate(game.date)}</span></div>{[["away", game.away_team], ["home", game.home_team]].map(([side, team]) => <div key={side} className="mt-2 flex min-w-0 items-center gap-3"><TeamMark name={team} src={game[`${side}_logo`]} size="h-8 w-8" /><span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-200">{game[`${side}_rank`] ? <span className="mr-1 text-[#e4ba73]">#{game[`${side}_rank`]}</span> : null}{team}</span><span className="text-lg font-semibold tabular-nums text-white">{game[`${side}_points`] ?? "—"}</span></div>)}</div>;
    return played && game.gameid ? <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="block">{inner}</Link> : inner;
}
