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

const SITE_ROUNDS = ["Opening Round", "Round of 64", "Round of 32", "Sweet 16", "Elite Eight", "Final Four", "Championship"];

/**
 * The projected tournament by host city, in the order they play: ``[{ city, venue, host, days: [{ date, round, games }] }]``.
 * Empty when the projection has no site assignments.
 */
export function tournamentSites(projection) {
    if (!projection?.placement?.sites_assigned) return [];
    const games = (projection.games || []).filter((game) => game.site)
        .sort((a, b) => a.site.date.localeCompare(b.site.date) || a.site.city.localeCompare(b.site.city) || a.slot - b.slot);
    const cities = new Map();
    for (const game of games) {
        const { city, venue, host, date } = game.site;
        if (!cities.has(city)) cities.set(city, { city, venue, host, days: [] });
        const { days } = cities.get(city);
        const round = SITE_ROUNDS[game.round];
        const day = days.find((item) => item.date === date && item.round === round);
        if (day) day.games.push(game);
        else days.push({ date, round, games: [game] });
    }
    return [...cities.values()];
}

/** Where each team plays first (its Opening Round game, when it has one): ``{ [team]: site }``. */
export function firstSites(projection) {
    if (!projection?.placement?.sites_assigned) return {};
    const sites = {};
    for (const game of [...(projection.games || [])].sort((a, b) => a.round - b.round)) {
        for (const { team } of game.teams) if (game.site && !sites[team]) sites[team] = game.site;
    }
    return sites;
}
