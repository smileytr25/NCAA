const hasRank = (rank) => rank !== null && rank !== undefined && rank !== "" && rank !== "NR" && Number.isFinite(Number(rank));

function TeamLine({ name, logo, rank, score }) {
    return (
        <div className="flex items-center gap-2">
            {logo ? <img src={logo} alt={`${name} logo`} className="h-7 w-7 object-contain" /> : <div className="h-7 w-7 rounded-full bg-slate-700" />}
            <span className="truncate text-sm font-medium text-slate-200">{name}</span>
            {hasRank(rank) && (
                <span className="rounded-full border border-white/10 bg-[#0c111b] px-1.5 py-0.5 text-[9px] font-bold text-[#e4ba73]">#{rank}</span>
            )}
            <span className="ml-auto text-sm font-semibold text-white">{score}</span>
        </div>
    );
}

function GameHighlight({ title, game, accent = "text-[#9fe2bf]" }) {
    if (!game) return null;

    return (
        <article className="rounded-xl border border-white/10 bg-[#141c2a] p-5">
            <p className={`text-xs font-semibold uppercase tracking-[0.16em] ${accent}`}>{title}</p>
            <div className="mt-4 flex items-center justify-between gap-4">
                <div className="min-w-0 flex-1 space-y-2">
                    <TeamLine name={game.away_team} logo={game.away_logo} rank={game.away_rank} score={game.away_points} />
                    <TeamLine name={game.home_team} logo={game.home_logo} rank={game.home_rank} score={game.home_points} />
                </div>
            </div>
        </article>
    );
}

function PlayerStatCard({ label, stat, player }) {
    if (!player) return null;

    return (
        <article className="flex items-center gap-4 rounded-xl border border-white/10 bg-[#141c2a] p-4">
            {player.playerLogo ? (
                <img src={player.playerLogo} alt={`${player.player} photo`} className="h-12 w-12 rounded-full object-cover" />
            ) : (
                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-slate-700 text-sm font-bold text-slate-300">
                    {player.player?.slice(0, 2).toUpperCase()}
                </div>
            )}
            <div className="min-w-0 flex-1">
                <p className="text-xs uppercase tracking-[0.14em] text-slate-500">{label}</p>
                <p className="truncate font-medium text-slate-100">{player.player}</p>
                <p className="truncate text-xs text-slate-500">{player.team}</p>
            </div>
            <p className="text-2xl font-semibold text-[#e4ba73]">{player[stat]}</p>
        </article>
    );
}

function AnalyticStandouts({ games, boxScores }) {
    if (!games.length || !boxScores.length) return null;

    const biggestMarginOfVictory = games.reduce((best, game) => {
        const gameMargin = Math.abs(game.away_points - game.home_points);
        const bestMargin = Math.abs(best.away_points - best.home_points);
        return gameMargin > bestMargin ? game : best;
    }, games[0]);

    const smallestMarginOfVictory = games.reduce((best, game) => {
        const gameMargin = Math.abs(game.away_points - game.home_points);
        const bestMargin = Math.abs(best.away_points - best.home_points);
        return gameMargin < bestMargin ? game : best;
    }, games[0]);

    const rankValue = (rank) => {
        if (rank === null || rank === undefined || rank === "" || rank === "NR") {
            return 100;
        }

        const value = Number(rank);
        return Number.isFinite(value) ? value : 100;
    };

    const marqueeMatchup = games.reduce((best, game) => {
        const gameMarquee = rankValue(game.away_rank) + rankValue(game.home_rank);
        const bestMarquee = rankValue(best.away_rank) + rankValue(best.home_rank);
        return gameMarquee < bestMarquee ? game : best;
    }, games[0]);

    const mosts = { pts: null, ast: null, trb: null, fg3m: null, stl: null, blk: null };
    Object.keys(mosts).forEach((key) => {
        mosts[key] = boxScores.reduce((best, boxScore) => (
            Number(boxScore[key]) > Number(best[key]) ? boxScore : best
        ), boxScores[0]);
    });

    return (
        <div className="mt-12 border-t border-white/10 pt-10">
            <div className="mb-8">
                <p className="text-xs font-semibold uppercase tracking-[0.2em] text-[#e4ba73]">Selected slate</p>
                <h2 className="mt-2 text-3xl font-semibold text-white">Game notes</h2>
            </div>

            <div className="grid gap-5 md:grid-cols-3">
                <GameHighlight title="Biggest margin" game={biggestMarginOfVictory} accent="text-amber-300" />
                <GameHighlight title="Closest finish" game={smallestMarginOfVictory} accent="text-sky-300" />
                <GameHighlight title="Marquee matchup" game={marqueeMatchup} accent="text-fuchsia-300" />
            </div>

            <div className="mt-10">
                <h3 className="mb-4 text-lg font-semibold text-white">Individual leaders</h3>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    <PlayerStatCard label="Points" stat="pts" player={mosts.pts} />
                    <PlayerStatCard label="Assists" stat="ast" player={mosts.ast} />
                    <PlayerStatCard label="Rebounds" stat="trb" player={mosts.trb} />
                    <PlayerStatCard label="Three-pointers" stat="fg3m" player={mosts.fg3m} />
                    <PlayerStatCard label="Steals" stat="stl" player={mosts.stl} />
                    <PlayerStatCard label="Blocks" stat="blk" player={mosts.blk} />
                </div>
            </div>

        </div>
    );
}

export default AnalyticStandouts;
