import { useApi } from "../hooks/useApi";
import { gamePhase, latestAwayChance } from "./tvGames";

/**
 * The away team's chance to win: from the live win-probability line once a game starts, else the forecast.
 * Live data refetches whenever the server finishes an ESPN pull (TvApp's sync).
 */
export function useChance(game) {
    const id = game ? encodeURIComponent(game.gameid) : null;
    const started = game && gamePhase(game) !== "upcoming";
    const { data: series } = useApi(started ? `/games/${id}/win-probability` : null);
    const { data: prediction } = useApi(!started && game ? `/games/${id}/prediction` : null);
    if (started) return latestAwayChance(series?.series);
    const chance = prediction?.metrics?.win_probability?.[game?.away_team]?.p50;
    return Number.isFinite(chance) ? chance : null;
}
