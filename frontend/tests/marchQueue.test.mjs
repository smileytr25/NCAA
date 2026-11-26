import assert from 'node:assert/strict';
import { test } from 'node:test';
import { gameEntry, readDiscardedFilms, readNotebook } from '../src/lib/marchNotebook.js';
import { hydrateFilm, selectFilmQueue } from '../src/lib/marchQueue.js';

const games = Array.from({ length: 120 }, (_, index) => ({ date: '2026-11-04', gameid: `g${index}`, away_team: `Away ${index}`, home_team: `Home ${index}`, away_kenpom_rank: 50, home_kenpom_rank: 60 }));
const data = { games: games.slice(0, 36), film_candidates: games };

test('rapid film decisions refill locally without network requests or duplicates', () => {
    const fetch = globalThis.fetch;
    globalThis.fetch = () => { throw new Error('A card decision must never use the network'); };
    try {
        const entries = {}, filmDiscards = [];
        for (let index = 0; index < 50; index++) {
            const film = selectFilmQueue(data, entries, filmDiscards);
            assert.equal(film.length, 36);
            assert.equal(new Set(film.map((game) => gameEntry(game).id)).size, film.length);
            const game = gameEntry(film[0]);
            if (index % 2) entries[game.id] = game;
            else filmDiscards.push(game.id);
            assert.ok(!selectFilmQueue(data, entries, filmDiscards).some((row) => gameEntry(row).id === game.id));
        }
        const stored = new Map([
            ['notebook:2026-27', JSON.stringify(entries)],
            ['films:2026-27', JSON.stringify(filmDiscards)],
        ]);
        globalThis.localStorage = { getItem: (key) => stored.get(key) ?? null };
        assert.deepEqual(selectFilmQueue(data, readNotebook('notebook:2026-27'), readDiscardedFilms('films:2026-27')),
            selectFilmQueue(data, entries, filmDiscards));
    } finally { globalThis.fetch = fetch; delete globalThis.localStorage; }
});

test('discard shifts remaining film cards up in order and exhausted pools stay empty', () => {
    const discarded = [gameEntry(games[4]).id];
    assert.deepEqual(selectFilmQueue(data, {}, discarded), [...games.slice(0, 4), ...games.slice(5, 37)]);
    assert.deepEqual(selectFilmQueue(data, {}, games.map((game) => gameEntry(game).id)), []);
});

test('local replacement prefers diversity and relaxes game repeats to avoid empty slots', () => {
    const repeats = games.slice(0, 20).map((game) => ({ ...game, home_team: 'Frequent team' }));
    assert.equal(selectFilmQueue({ film_candidates: repeats }, {}).length, 20);
});

test('reserved film cards regain full profiles without copying every team into a saved game', () => {
    const profile = { off_rating_rank: 10, style: { labels: ['Quick pace'] } };
    const film = hydrateFilm(games[50], { film_profiles: { [games[50].away_team]: profile, [games[50].home_team]: { def_rating_rank: 5 }, Unrelated: profile } });
    assert.equal(film.team_profiles[film.away_team], profile);
    assert.equal(Object.keys(gameEntry(film).team_profiles).length, 2);
    assert.equal(hydrateFilm(film, {}), film);
});
