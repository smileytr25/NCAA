/** Helpers for the TV's Season Forecast screen (the projection from ``/api/bracket/tournament``). */

/** "24%", "99%+", "<1%", or "—". */
export function pct(value) {
    if (value == null) return "—";
    if (value >= 0.995) return "99%+";
    if (value < 0.005) return "<1%";
    return `${Math.round(value * 100)}%`;
}

/**
 * A projected record from expected wins and losses ([14.5, 3.5] -> "15-3"). Rounding each side alone can show a
 * game too many, so the games and the wins are rounded and the losses are what's left.
 */
export function projectedRecord(pair) {
    if (!pair) return "";
    const [wins, losses] = pair;
    const games = Math.round(wins + losses);
    const won = Math.min(games, Math.round(wins));
    return `${won}–${games - won}`;
}

const ROUNDS = [[1, "First round"], [2, "Second round"], [3, "Sweet 16"], [4, "Elite Eight"]];

/** A region's bracket as columns: ``[{ round, name, games }]``, each column's games in bracket order. */
export function regionRounds(games, region) {
    return ROUNDS.map(([round, name]) => ({
        round, name,
        games: (games || []).filter((game) => game.region === region && game.round === round).sort((a, b) => a.slot - b.slot),
    })).filter((column) => column.games.length);
}

/** The national semifinals and title game, and the projected champion. */
export function finalRounds(games) {
    const national = (games || []).filter((game) => game.round >= 5).sort((a, b) => a.round - b.round || a.slot - b.slot);
    const final = national.find((game) => game.round === 6) || null;
    return { semis: national.filter((game) => game.round === 5), final, champion: final?.winner || null };
}

/** The field by seed line: ``[{ seed, teams }]`` from 1 to 16, each line's teams best first. */
export function seedLines(field) {
    const lines = new Map();
    for (const team of field || []) {
        if (!lines.has(team.seed)) lines.set(team.seed, []);
        lines.get(team.seed).push(team);
    }
    return [...lines.entries()].sort(([a], [b]) => a - b)
        .map(([seed, teams]) => ({ seed, teams: teams.sort((a, b) => (a.seed_list ?? 999) - (b.seed_list ?? 999)) }));
}
