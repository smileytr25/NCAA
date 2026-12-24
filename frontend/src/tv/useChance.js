import { useApi } from "../hooks/useApi";
import { gamePhase, latestAwayChance, tipoffAwayChance } from "./tvGames";

/**
 * The away team's chance to win: from the live win-probability line during a game, else the forecast. A finished
 * game gives its tipoff chance: the line ends at 0 or 100%, which says nothing once the score is final.
 * Live data refetches whenever the server finishes an ESPN pull (TvApp's sync).
 */
export function useChance(game) {
    const id = game ? encodeURIComponent(game.gameid) : null;
    const started = game && gamePhase(game) !== "upcoming";
    const { data: series } = useApi(started ? `/games/${id}/win-probability` : null);
    const { data: prediction } = useApi(!started && game ? `/games/${id}/prediction` : null);
    if (started) return gamePhase(game) === "final" ? tipoffAwayChance(series?.series) : latestAwayChance(series?.series);
    const chance = prediction?.metrics?.win_probability?.[game?.away_team]?.p50;
    return Number.isFinite(chance) ? chance : null;
}
