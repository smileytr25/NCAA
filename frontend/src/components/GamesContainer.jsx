import { useState } from "react";
import GameCard from "./GameCard";

const rankValue = (rank) => {
    if (rank === null || rank === undefined || rank === "" || rank === "NR") return 101;
    const value = Number(rank);
    return Number.isFinite(value) ? value : 100;
};

/** A responsive grid of game cards that reveals long slates in pages. */
function GamesContainer({ games, pageSize = 12, slate = games }) {
    const [limit, setLimit] = useState(pageSize);
    const marqueeRank = slate.length
        ? Math.min(...slate.map((game) => rankValue(game.away_kenpom_rank) + rankValue(game.home_kenpom_rank)))
        : null;
    const remaining = games.length - limit;

    return <div className="min-w-0">
        <div className="stagger grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {games.slice(0, limit).map((game) => {
                const awayRank = rankValue(game.away_rank);
                const homeRank = rankValue(game.home_rank);
                const isUpset = (awayRank < homeRank && game.home_points > game.away_points) ||
                    (homeRank < awayRank && game.away_points > game.home_points);
                const isMarquee = marqueeRank < 202 && rankValue(game.away_kenpom_rank) + rankValue(game.home_kenpom_rank) === marqueeRank;
                return <GameCard key={game.gameid} gamePayload={game} isUpset={isUpset} isMarquee={isMarquee} />;
            })}
        </div>
        {remaining > 0 && <div className="mt-5 flex justify-center">
            <button type="button" onClick={() => setLimit((value) => value + pageSize * 2)} className="btn btn-secondary">Show {Math.min(remaining, pageSize * 2)} more <span className="font-normal text-slate-400">· {remaining} left</span></button>
        </div>}
    </div>;
}

export default GamesContainer;
