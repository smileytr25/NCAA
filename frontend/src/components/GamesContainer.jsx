import { useId, useRef } from "react";
import GameCard from "./GameCard";

function GamesContainer({ games }) {
    const track = useRef(null);
    const trackId = useId();
    const move = (direction) => {
        const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        track.current?.scrollBy({ left: direction * track.current.clientWidth * 0.85, behavior: reducedMotion ? "instant" : "smooth" });
    };
    const rankValue = (rank) => {
        if (rank === null || rank === undefined || rank === "" || rank === "NR") return 101;
        const value = Number(rank);
        return Number.isFinite(value) ? value : 100;
    };

    const marqueeRank = games.length
        ? Math.min(...games.map((game) => rankValue(game.away_kenpom_rank) + rankValue(game.home_kenpom_rank)))
        : null;

    return (
        <div className="mx-auto min-w-0 max-w-7xl">
            <div className="mb-3 flex items-center justify-between gap-3 text-xs text-slate-400">
                <span>{games.length} {games.length === 1 ? "game" : "games"} · Swipe or scroll to browse</span>
                <div className="flex gap-2">
                    <button type="button" onClick={() => move(-1)} aria-label="Previous games" aria-controls={trackId} className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/15 bg-[#141c2a] text-base text-white hover:border-[#e4ba73]/50">←</button>
                    <button type="button" onClick={() => move(1)} aria-label="Next games" aria-controls={trackId} className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/15 bg-[#141c2a] text-base text-white hover:border-[#e4ba73]/50">→</button>
                </div>
            </div>
            <div ref={track} id={trackId} tabIndex={0} role="region" aria-label="Game cards, scroll horizontally" className="game-carousel grid snap-x snap-proximity grid-flow-col auto-cols-[min(84vw,22rem)] gap-x-4 overflow-x-auto overscroll-x-contain pb-4">
                {games.map((game) => {
                    const awayRank = rankValue(game.away_rank);
                    const homeRank = rankValue(game.home_rank);
                    const awayKenPom = rankValue(game.away_kenpom_rank);
                    const homeKenPom = rankValue(game.home_kenpom_rank);
                    const isUpset = (awayRank < homeRank && game.home_points > game.away_points) ||
                        (homeRank < awayRank && game.away_points > game.home_points);
                    const isMarquee = marqueeRank < 202 && awayKenPom + homeKenPom === marqueeRank;

                    return (
                        <GameCard
                            key={game.gameid}
                            gamePayload={game}
                            isUpset={isUpset}
                            isMarquee={isMarquee}
                        />
                    );
                })}
            </div>
        </div>
    );
}

export default GamesContainer;
