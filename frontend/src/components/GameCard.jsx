import WatchOptions from "./WatchOptions";
import WatchlistControl from "./WatchlistControl";
import { Link } from "react-router-dom";
import KenPomBadge from "./KenPomBadge";
import GamePredictionPanel from "./GamePredictionPanel";
import { formatGameTime } from "../lib/api";

function TeamRow({ name, logo, score, rank }) {
    const hasRank = rank !== null && rank !== undefined && rank !== "" && rank !== "NR" && Number.isFinite(Number(rank));

    return (
        <div className="flex items-center justify-between gap-4">
            <div className="flex min-w-0 flex-1 items-center gap-3">
                <div className="relative shrink-0">
                    {logo ? (
                        <img className="h-10 w-10 object-contain" src={logo} alt={`${name} logo`} />
                    ) : (
                        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-700 text-xs font-bold text-slate-300">
                            {name?.slice(0, 2).toUpperCase()}
                        </div>
                    )}
                    {hasRank && (
                        <span className="absolute -right-3 -top-2 rounded-full border border-white/10 bg-[#0c111b] px-1.5 py-0.5 text-[9px] font-bold text-[#e4ba73]">
                            #{rank}
                        </span>
                    )}
                </div>
                <span className="min-w-0 break-words text-sm font-medium text-slate-200">{name?.trim() || "Team not yet listed"}</span>
            </div>
            <span className="shrink-0 text-2xl font-semibold text-white">{score ?? "-"}</span>
        </div>
    );
}

function GameCard({ gamePayload, isUpset, isMarquee, watchlistAction }) {
    const { away_team, home_team, away_points, home_points } = gamePayload;
    const pendingBox = gamePayload.box_score_available === false;
    const live = gamePayload.score_source === "espn" && gamePayload.score_status === "in_progress";
    const liveStatus = live ? `In progress${gamePayload.espn_status_period ? ` · Period ${gamePayload.espn_status_period}` : ""}${gamePayload.espn_status_display_clock ? ` · ${gamePayload.espn_status_display_clock}` : ""}` : null;
    const CardLink = pendingBox ? "div" : Link;
    const cardLinkProps = pendingBox ? {} : { to: `/games/${encodeURIComponent(gamePayload.gameid)}`, "aria-label": `${away_team} at ${home_team} box score` };

    return (
        <div className="flex h-full w-[min(84vw,22rem)] shrink-0 snap-center flex-col rounded-xl border border-white/10 bg-[#141c2a] p-5 transition hover:border-[#e4ba73]/50">
            <CardLink {...cardLinkProps} className="block">
            <div className="mb-6 flex min-h-[2rem] items-start gap-3 text-xs uppercase tracking-[0.16em] text-slate-500">
                <div className="flex items-center gap-2">
                    <span>{liveStatus || (pendingBox ? "Final · ESPN" : "Final")}{gamePayload.espn_scheduled_at ? ` · ${formatGameTime(gamePayload.espn_scheduled_at)}` : ""}</span>
                    {isUpset && <span className="rounded-full bg-rose-400/15 px-2 py-1 text-[9px] font-bold tracking-[0.12em] text-rose-300">Upset</span>}
                    {isMarquee && <span className="rounded-full bg-fuchsia-400/15 px-2 py-1 text-[9px] font-bold tracking-[0.12em] text-fuchsia-300">Marquee</span>}
                </div>
            </div>
            <div className="mb-4 flex min-h-[2rem] items-start"><KenPomBadge game={gamePayload} /></div>
            <div className="space-y-5">
                <TeamRow name={away_team} logo={gamePayload.away_logo} rank={gamePayload.away_rank} score={away_points} />
                <TeamRow name={home_team} logo={gamePayload.home_logo} rank={gamePayload.home_rank} score={home_points} />
            </div>
            </CardLink>
            <div className="min-h-[7.5rem]"><WatchOptions game={gamePayload} /></div>
            <div className="min-h-[3.5rem]">{watchlistAction ?? <WatchlistControl game={gamePayload} />}</div>
            <GamePredictionPanel className="min-h-[14rem]" game={gamePayload} />
            {pendingBox && !live ? <p className="mt-6 border-t border-white/10 pt-4 text-xs text-[#e4ba73]">Box score pending</p> : !live && <Link to={`/games/${encodeURIComponent(gamePayload.gameid)}`} className="mt-6 block border-t border-white/10 pt-4 text-xs text-[#e4ba73]">View box score →</Link>}
        </div>
    );
}

export default GameCard;
