import WatchOptions from "./WatchOptions";
import WatchlistControl from "./WatchlistControl";
import { Link } from "react-router-dom";
import KenPomBadge from "./KenPomBadge";
import GamePredictionPanel from "./GamePredictionPanel";
import { formatDate, formatGameTime } from "../lib/api";
import { TeamMark } from "./ui/Media";
import { useEffect, useId, useRef, useState } from "react";
import { liveGameStatus } from "../lib/liveGameStatus";

function TeamRow({ name, logo, score, rank }) {
    const hasRank = rank !== null && rank !== undefined && rank !== "" && rank !== "NR" && Number.isFinite(Number(rank));

    return (
        <div className="flex items-center justify-between gap-4">
            <div className="flex min-w-0 flex-1 items-center gap-3">
                <div className="relative shrink-0">
                    <TeamMark name={name} src={logo} />
                    {hasRank && (
                        <span className="absolute -right-3 -top-2 rounded-full border border-white/10 bg-canvas px-1.5 py-0.5 text-[9px] font-bold text-accent">
                            #{rank}
                        </span>
                    )}
                </div>
                <span className="min-w-0 break-words text-sm font-medium text-slate-200">{name?.trim() || "Team not yet listed"}</span>
            </div>
            {score !== null && score !== undefined && <span className="shrink-0 text-2xl font-semibold text-white">{score}</span>}
        </div>
    );
}

function GameCard({ gamePayload, isUpset, isMarquee, watchlistAction, fluid = false }) {
    const [predictionOpen, setPredictionOpen] = useState(false);
    const [predictionLoaded, setPredictionLoaded] = useState(false);
    const drawerId = useId();
    const toggleRef = useRef(null);
    const closeRef = useRef(null);
    const drawerWasOpen = useRef(false);
    useEffect(() => {
        if (predictionOpen) {
            drawerWasOpen.current = true;
            closeRef.current?.focus({ preventScroll: true });
        } else if (drawerWasOpen.current) {
            drawerWasOpen.current = false;
            toggleRef.current?.focus({ preventScroll: true });
        }
    }, [predictionOpen]);
    const closePrediction = () => {
        setPredictionOpen(false);
    };
    const { away_team, home_team, away_points, home_points } = gamePayload;
    const pendingBox = gamePayload.box_score_available === false;
    const hasScore = away_points !== null && away_points !== undefined && home_points !== null && home_points !== undefined;
    const scheduled = !hasScore && !gamePayload.score_source;
    const live = gamePayload.score_source === "espn" && gamePayload.score_status === "in_progress";
    const liveStatus = liveGameStatus(gamePayload);
    const matchupWord = gamePayload.neutral_site ? 'vs' : 'at';
    const CardLink = pendingBox || scheduled ? "div" : Link;
    const cardLinkProps = pendingBox || scheduled ? {} : { to: `/games/${encodeURIComponent(gamePayload.gameid)}`, "aria-label": `${away_team} ${matchupWord} ${home_team} box score` };

    return (
        <article className={`game-card relative grid min-h-[29rem] min-w-0 overflow-hidden rounded-xl border border-white/10 bg-surface transition-colors hover:border-accent/40 ${fluid ? "w-full" : "w-[min(84vw,22rem)] shrink-0 snap-start"}`}>
            <div inert={predictionOpen} className="col-start-1 row-start-1 flex min-w-0 flex-col">
            <div className="flex-1 px-4 pt-4 sm:px-5 sm:pt-5">
            <CardLink {...cardLinkProps} className="block">
            <div className="mb-3 flex min-h-[3rem] items-start gap-3 text-[11px] uppercase tracking-[0.12em] text-slate-400">
                <div className="flex flex-wrap items-center gap-2">
                    <span className={live ? "text-emerald-300" : ""}>{liveStatus || (scheduled ? "On calendar" : pendingBox ? "Final · ESPN" : "Final")}</span>
                    {isUpset && <span className="rounded-full bg-rose-400/15 px-2 py-1 text-[9px] font-bold tracking-[0.12em] text-rose-300">Upset</span>}
                    {isMarquee && <span className="rounded-full bg-fuchsia-400/15 px-2 py-1 text-[9px] font-bold tracking-[0.12em] text-fuchsia-300">Marquee</span>}
                    <span className="w-full text-[10px] tracking-wide text-slate-400">{formatDate(gamePayload.date)}{gamePayload.espn_scheduled_at ? ` · ${formatGameTime(gamePayload.espn_scheduled_at)}` : ""}</span>
                </div>
            </div>
            <div className="mb-2 flex min-h-[1.75rem] items-start"><KenPomBadge game={gamePayload} /></div>
            <div className="flex min-h-[6.5rem] flex-col justify-center space-y-4">
                <TeamRow name={away_team} logo={gamePayload.away_logo} rank={gamePayload.away_rank} score={away_points} />
                <TeamRow name={home_team} logo={gamePayload.home_logo} rank={gamePayload.home_rank} score={home_points} />
            </div>
            </CardLink>
            <div className="min-h-[7rem]"><WatchOptions game={gamePayload} compact /></div>
            <div className="min-h-[3rem]">{watchlistAction ?? <WatchlistControl game={gamePayload} />}</div>
            <div className="min-h-[2rem] pb-2">{pendingBox && !live && !scheduled ? <p className="text-xs text-accent">Box score pending</p> : !live && !scheduled && <Link to={`/games/${encodeURIComponent(gamePayload.gameid)}`} className="block text-xs text-accent">View box score →</Link>}</div>
            </div>
            <button ref={toggleRef} inert={predictionOpen} type="button" aria-expanded={predictionOpen} aria-controls={drawerId} onClick={() => { setPredictionLoaded(true); setPredictionOpen(true); }} className="flex min-h-12 shrink-0 items-center justify-between gap-3 border-t border-white/10 bg-raised px-4 text-xs font-semibold text-accent transition-colors hover:bg-surface-hover sm:px-5">
                Predictions & metrics
                <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="m6 15 6-6 6 6" /></svg>
            </button>
            </div>
            <section id={drawerId} aria-label={`${away_team} ${matchupWord} ${home_team} predictions and metrics`} aria-hidden={!predictionOpen} inert={!predictionOpen} data-open={predictionOpen} className="prediction-drawer absolute inset-0 z-20 flex min-w-0 flex-col bg-surface" onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); closePrediction(); } }}>
                <div className="flex shrink-0 items-start justify-between gap-3 border-b border-white/10 px-4 py-3 sm:px-5">
                    <div className="min-w-0"><h3 className="text-sm font-semibold text-accent">Predictions & metrics</h3><p title={`${away_team} ${matchupWord} ${home_team}`} className="mt-1 truncate text-xs leading-5 text-slate-400">{away_team} {matchupWord} {home_team}</p><p className={`mt-1 text-xs font-semibold tabular-nums ${liveStatus ? "text-emerald-300" : "text-slate-500"}`}>{liveStatus || (scheduled ? "Pregame" : "Final")}</p></div>
                    <button ref={closeRef} type="button" onClick={closePrediction} aria-label="Close predictions" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/10 text-slate-300 hover:bg-white/5 hover:text-white"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="m6 9 6 6 6-6" /></svg></button>
                </div>
                <div className="min-h-0 flex-1 px-4 pb-3 sm:px-5">
                    {predictionLoaded && <GamePredictionPanel game={gamePayload} enabled={predictionOpen} compact />}
                </div>
            </section>
        </article>
    );
}

export default GameCard;
