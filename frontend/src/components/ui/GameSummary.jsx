import KenPomBadge from "../KenPomBadge";
import WatchOptions from "../WatchOptions";
import WatchlistControl from "../WatchlistControl";
import GamePredictionPanel from "../GamePredictionPanel";
import { Link } from "react-router-dom";
import { formatDate, formatGameTime } from "../../lib/api";
import { TeamMark } from "./Media";

export default function GameSummary({ game, watchlistAction }) {
    const played = game.home_points !== null && game.home_points !== undefined;
    const pendingBox = game.box_score_available === false;
    const live = game.score_source === "espn" && game.score_status === "in_progress";
    const liveStatus = live ? `In progress${game.espn_status_period ? ` · Period ${game.espn_status_period}` : ""}${game.espn_status_display_clock ? ` · ${game.espn_status_display_clock}` : ""}` : null;
    const pastWithoutResult = !played && game.date && String(game.date).slice(0, 10) < new Date().toISOString().slice(0, 10);
    const summary = <>
        <div className="mb-4 flex justify-between gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500"><span>{liveStatus || (played ? (pendingBox ? "Final · ESPN" : "Final") : pastWithoutResult ? "Result unavailable" : "On calendar")}</span><span>{formatDate(game.date)}{game.espn_scheduled_at ? ` · ${formatGameTime(game.espn_scheduled_at)}` : ""}</span></div>
        <div className="mb-3 flex min-h-[2rem] items-start"><KenPomBadge game={game} /></div>
        {[["away", game.away_team], ["home", game.home_team]].map(([side, team]) => <div key={side} className="mt-2 flex min-w-0 items-center gap-3"><TeamMark name={team} src={game[`${side}_logo`]} size="h-8 w-8" /><span className="min-w-0 flex-1 break-words text-sm font-medium text-slate-200">{game[`${side}_rank`] ? <span className="mr-1 text-[#e4ba73]">#{game[`${side}_rank`]}</span> : null}{team?.trim() || "Team not yet listed"}</span><span className="shrink-0 text-lg font-semibold tabular-nums text-white">{game[`${side}_points`] ?? "—"}</span></div>)}
    </>;
    return <div className="flex h-full min-w-0 flex-col rounded-xl border border-white/10 bg-[#141c2a] p-4 transition hover:border-[#e4ba73]/50">
        {played && !pendingBox && game.gameid ? <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="block min-w-0" aria-label={`${game.away_team} at ${game.home_team} box score`}>{summary}</Link> : summary}
        <div className="min-h-[2rem]">{pendingBox && !live && <p className="mt-3 text-xs text-[#e4ba73]">Box score pending</p>}</div>
        <div className="min-h-[7.5rem]"><WatchOptions game={game} /></div>
        <div className="min-h-[3.5rem]">{watchlistAction ?? <WatchlistControl game={game} />}</div>
        <GamePredictionPanel className="min-h-[14rem]" game={game} />
    </div>;
}
