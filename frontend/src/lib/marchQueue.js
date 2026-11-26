import { availableFilm, gameId } from './marchNotebook.js';

export const FILM_QUEUE_SIZE = 36;

function unique(items, identity) {
    const seen = new Set();
    return items.filter((item) => {
        const id = identity(item);
        if (seen.has(id)) return false;
        seen.add(id);
        return true;
    });
}

// Put the initial recommendations first, then draw from the rest of the pool.
// Selection is entirely local: a decision never starts a data request.
export function selectFilmQueue(data, entries, discardedIds = []) {
    const candidates = unique([...(data.games || []), ...(data.film_candidates || [])], gameId);
    const appearances = new Map();
    const selected = [];
    const available = availableFilm(candidates, entries, discardedIds);
    for (const game of available) {
        const names = [game.away_team, game.home_team];
        if (names.some((name) => (appearances.get(name) || 0) >= 4)) continue;
        selected.push(game);
        names.forEach((name) => appearances.set(name, (appearances.get(name) || 0) + 1));
        if (selected.length === FILM_QUEUE_SIZE) break;
    }
    // Diversity is a preference; it must not leave empty slots when games exist.
    const selectedIds = new Set(selected.map(gameId));
    for (const game of available) {
        if (selected.length >= FILM_QUEUE_SIZE) break;
        if (!selectedIds.has(gameId(game))) {
            selected.push(game);
            selectedIds.add(gameId(game));
        }
    }
    return selected;
}

export function hydrateFilm(game, data) {
    return game.team_profiles ? game : { ...game, team_profiles: Object.fromEntries([game.away_team, game.home_team].map((name) => [name, data.film_profiles?.[name]])) };
}
