import { useApi } from "../hooks/useApi";
import GamePredictionDistribution from "./GamePredictionDistribution";

function TeamRow({ name, logo, score, rank }) {
    const hasRank = rank !== null && rank !== undefined && rank !== "" && rank !== "NR" && Number.isFinite(Number(rank));

    return (
        <div className="flex items-center justify-between gap-4">
            <div className="flex min-w-0 items-center gap-3">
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
                <span className="truncate text-sm font-medium text-slate-200">{name}</span>
            </div>
            <span className="text-2xl font-semibold text-white">{score ?? "-"}</span>
        </div>
    );
}

function GameCard({ gamePayload, isUpset, isMarquee }) {
    const { away_team, home_team, away_points, home_points } = gamePayload;
    const { data: prediction } = useApi(`/games/${encodeURIComponent(gamePayload.gameid)}/prediction`);

    return (
        <Link to={`/games/${encodeURIComponent(gamePayload.gameid)}`} className="block w-[min(84vw,22rem)] shrink-0 snap-center rounded-xl border border-white/10 bg-[#141c2a] p-5 transition hover:border-[#e4ba73]/50">
            <div className="mb-6 flex items-center gap-3 text-xs uppercase tracking-[0.16em] text-slate-500">
                <div className="flex items-center gap-2">
                    <span>Final</span>
                    {(isUpset || prediction?.actual?.upset) && <span className="rounded-full bg-rose-400/15 px-2 py-1 text-[9px] font-bold tracking-[0.12em] text-rose-300">Upset</span>}
                    {prediction?.actual?.blowout && <span className="rounded-full bg-amber-300/15 px-2 py-1 text-[9px] font-bold tracking-[0.12em] text-amber-300">Blowout</span>}
                    {isMarquee && <span className="rounded-full bg-fuchsia-400/15 px-2 py-1 text-[9px] font-bold tracking-[0.12em] text-fuchsia-300">Marquee</span>}
                </div>
            </div>
            <div className="space-y-5">
                <TeamRow name={away_team} logo={gamePayload.away_logo} rank={gamePayload.away_rank} score={away_points} />
                <TeamRow name={home_team} logo={gamePayload.home_logo} rank={gamePayload.home_rank} score={home_points} />
            </div>
            {prediction && <GamePredictionDistribution data={{ ...prediction, game: gamePayload }} />}
            <div className="mt-6 border-t border-white/10 pt-4 text-xs text-[#e4ba73]">
                View box score →
            </div>
        </Link>
    );
}

export default GameCard;
import { Link } from "react-router-dom";

