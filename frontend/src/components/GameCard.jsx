import { useTeamColors } from "../context/TeamColorsContext";
import { vizVars } from "../lib/matchupColors";
import { useEffect, useId, useRef, useState } from "react";
import { DetailLink } from "./DetailNavigation";
import { ChartNoAxesColumn, ChevronRight, X } from "lucide-react";
import WatchOptions from "./WatchOptions";
import WatchlistControl from "./WatchlistControl";
import KenPomBadge from "./KenPomBadge";
import GamePredictionPanel from "./GamePredictionPanel";
import LiveWinProbability from "./LiveWinProbability";
import { formatGameDate, formatGameTime, formatShortDate } from "../lib/api";
import { TeamMark } from "./ui/Media";
import { liveGameStatus } from "../lib/liveGameStatus";

function hasValue(value) {
    return value !== null && value !== undefined;
}

function TeamRow({ name, logo, score, rank, dim }) {
    const hasRank = rank !== null && rank !== undefined && rank !== "" && rank !== "NR" && Number.isFinite(Number(rank));
    const label = name?.trim() || "Team not yet listed";
    return <div className="flex min-h-8 items-center gap-3">
        <TeamMark name={name} src={logo} size="h-7 w-7" />
        <div className="flex min-w-0 flex-1 items-baseline gap-1.5">
            {hasRank && <span className="shrink-0 text-[12px] font-semibold tabular-nums text-slate-500">{rank}</span>}
            <span title={label} className={`min-w-0 truncate text-[15px] leading-6 transition-colors ${dim ? "text-slate-400" : "font-semibold text-slate-100"}`}>{label}</span>
        </div>
        {hasValue(score) && <span className={`shrink-0 text-xl font-semibold tabular-nums tracking-[-0.01em] ${dim ? "text-slate-500" : "text-slate-100"}`}>{score}</span>}
    </div>;
}

function GameCard({ gamePayload, isUpset, isMarquee, watchlistAction }) {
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
            const previous = document.body.style.overflow;
            document.body.style.overflow = "hidden";
            const onKey = (event) => { if (event.key === "Escape") setPredictionOpen(false); };
            document.addEventListener("keydown", onKey);
            return () => { document.body.style.overflow = previous; document.removeEventListener("keydown", onKey); };
        }
        if (drawerWasOpen.current) {
            drawerWasOpen.current = false;
            toggleRef.current?.focus({ preventScroll: true });
        }
        return undefined;
    }, [predictionOpen]);
    const closePrediction = () => setPredictionOpen(false);

    const { away_team, home_team, away_points, home_points } = gamePayload;
    const themes = useTeamColors();
    const pendingBox = gamePayload.box_score_available === false;
    const hasScore = hasValue(away_points) && hasValue(home_points);
    const scheduled = !hasScore && !gamePayload.score_source;
    const live = gamePayload.score_source === "espn" && gamePayload.score_status === "in_progress";
    const liveStatus = liveGameStatus(gamePayload);
    const final = hasScore && !live;
    const matchupWord = gamePayload.neutral_site ? "vs" : "at";
    // Live and just-finished games open on ESPN's feed before the next-day box score arrives.
    const linked = !scheduled;
    const CardLink = linked ? DetailLink : "div";
    const cardLinkProps = linked ? { to: `/games/${encodeURIComponent(gamePayload.gameid)}`, "aria-label": `${away_team} ${matchupWord} ${home_team} ${live ? "live game" : "box score"}` } : {};
    const status = liveStatus || (scheduled ? "On calendar" : pendingBox ? "Final · ESPN" : "Final");
    const awayDim = final && Number(away_points) < Number(home_points);
    const homeDim = final && Number(home_points) < Number(away_points);
    const time = gamePayload.espn_scheduled_at ? formatGameTime(gamePayload.espn_scheduled_at) : null;
    // The schedule files late West Coast and Hawaii tips under the Eastern date; take the date from the tip-off itself.
    const day = formatGameDate(gamePayload.espn_scheduled_at) || formatShortDate(gamePayload.date);
    // During a game the pills sit in the bottom band (there is no box score link yet); otherwise beside the status.
    const pills = isUpset || isMarquee ? <>
        {isUpset && <span className="badge badge-accent">Upset</span>}
        {isMarquee && <span className="badge">Marquee</span>}
    </> : null;

    return (
        <article style={vizVars(away_team,home_team,themes)} data-live={live} className="game-card card card-interactive flex min-w-0 flex-col">
            <div inert={predictionOpen} className="flex min-w-0 flex-1 flex-col">
                <CardLink {...cardLinkProps} className="game-top block rounded-t-2xl px-4 pb-3 pt-3.5">
                    <div className="flex min-h-6 items-center gap-2 text-[13px]">
                        {live && <span aria-hidden="true" className="live-dot" />}
                        <span className={live ? "font-semibold tabular-nums text-[#ff8a82]" : "font-medium text-slate-400"}>{status}</span>
                        {!live && pills}
                        <span className="ml-auto truncate text-[12px] tabular-nums text-slate-500">{day}{time ? ` · ${time}` : ""}</span>
                    </div>
                    <div className="score-lines mt-2.5 space-y-1.5">
                        <TeamRow name={away_team} logo={gamePayload.away_logo} rank={gamePayload.away_rank} score={away_points} dim={awayDim} />
                        <TeamRow name={home_team} logo={gamePayload.home_logo} rank={gamePayload.home_rank} score={home_points} dim={homeDim} />
                    </div>
                    <KenPomBadge game={gamePayload} className="mt-2.5" />
                    {live && <LiveWinProbability game={gamePayload} />}
                </CardLink>
                <WatchOptions game={gamePayload} compact showTime={false} className="px-4 pb-3.5" />
                <div className="mt-auto flex min-h-11 items-center gap-1 border-t border-line px-2">
                    {live && pills && <div className="flex items-center gap-1.5 px-2">{pills}</div>}
                    {!scheduled && <DetailLink to={`/games/${encodeURIComponent(gamePayload.gameid)}`} className="btn btn-accent-ghost btn-sm gap-0.5 pr-2">{live ? "Live game" : "Box score"}<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></DetailLink>}
                    <div className="ml-auto flex items-center gap-0.5">
                        {watchlistAction ?? <WatchlistControl game={gamePayload} />}
                        <button ref={toggleRef} inert={predictionOpen} type="button" aria-expanded={predictionOpen} aria-controls={drawerId} onClick={() => { setPredictionLoaded(true); setPredictionOpen(true); }} className="btn btn-ghost btn-sm">
                            <ChartNoAxesColumn aria-hidden="true" size={15} strokeWidth={2} />Forecast
                        </button>
                    </div>
                </div>
            </div>
            <section id={drawerId} role="dialog" aria-modal="true" aria-label={`${away_team} ${matchupWord} ${home_team} predictions and metrics`} aria-hidden={!predictionOpen} inert={!predictionOpen} data-open={predictionOpen} className="prediction-drawer" onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); closePrediction(); } }}>
                <div className="sheet-backdrop" onClick={closePrediction} />
                <div className="sheet-panel">
                    <div aria-hidden="true" className="sheet-grabber" />
                    <div className="flex shrink-0 items-start gap-3 px-5 pb-3 pt-4">
                        <div className="min-w-0 flex-1">
                            <h3 className="text-[17px] font-semibold tracking-[-0.01em] text-slate-100">Predictions & metrics</h3>
                            <p title={`${away_team} ${matchupWord} ${home_team}`} className="mt-0.5 truncate text-[13px] text-slate-400">{away_team} {matchupWord} {home_team} · <span className={liveStatus ? "font-medium text-[#ff8a82]" : ""}>{liveStatus || (scheduled ? "Pregame" : "Final")}</span></p>
                        </div>
                        <button ref={closeRef} type="button" onClick={closePrediction} aria-label="Close predictions" className="icon-btn icon-btn-filled h-8 w-8"><X aria-hidden="true" size={16} strokeWidth={2.2} /></button>
                    </div>
                    <div className="sheet-body px-5 pb-6">
                        {predictionLoaded && <GamePredictionPanel game={gamePayload} enabled={predictionOpen} compact />}
                    </div>
                </div>
            </section>
        </article>
    );
}

export default GameCard;
