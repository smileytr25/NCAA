import GameCard from "./GameCard"

function GamesContainer({ games }) {
    const rankValue = (rank) => {
        if (rank === null || rank === undefined || rank === "" || rank === "NR") return 101;
        const value = Number(rank);
        return Number.isFinite(value) ? value : 100;
    };

    const marqueeRank = games.length
        ? Math.min(...games.map((game) => rankValue(game.away_kenpom_rank) + rankValue(game.home_kenpom_rank)))
        : null;

    return (
        <div className="relative mx-auto max-w-7xl">
            <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-10 bg-gradient-to-r from-[#0c111b] to-transparent"></div>
            <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-10 bg-gradient-to-l from-[#0c111b] to-transparent"></div>
            <div className="flex snap-x snap-mandatory gap-5 overflow-x-auto px-2 py-6 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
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
