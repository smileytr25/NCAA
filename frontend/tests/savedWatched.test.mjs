import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';
import { activeNotebook, gameEntry, refreshNotebook, updateNotebookEntry, watchedGames } from '../src/lib/marchNotebook.js';

const game = { date: '2026-11-04', away_team: 'VCU', home_team: 'Duke', away_points: 70, home_points: 75, gameid: 'g1' };

test('marking a saved game watched moves it to the watched list and back', () => {
    const entry = gameEntry(game);
    let entries = { [entry.id]: entry };
    assert.equal(Object.keys(activeNotebook(entries)).length, 1);
    entries = updateNotebookEntry(entries, entry.id, { watched: true, watched_at: '2026-11-06T12:00:00Z' });
    assert.deepEqual(activeNotebook(entries), {});
    const reloaded = refreshNotebook(JSON.parse(JSON.stringify(entries)), [{ ...game, gameid: 'canonical' }]);
    assert.deepEqual(watchedGames(reloaded).map((item) => item.id), [entry.id]);
    entries = updateNotebookEntry(reloaded, entry.id, { watched: false, watched_at: undefined });
    assert.equal(Object.keys(activeNotebook(entries)).length, 1);
    assert.deepEqual(watchedGames(entries), []);
});

test('watched games list newest first by when they were watched', () => {
    const first = { ...gameEntry(game), watched: true, watched_at: '2026-11-05T00:00:00Z' };
    const second = { ...gameEntry({ ...game, date: '2026-11-02', home_team: 'UNC' }), watched: true, watched_at: '2026-11-07T00:00:00Z' };
    assert.deepEqual(watchedGames({ a: first, b: second }).map((item) => item.id), [second.id, first.id]);
});

test('saved games and the watched list render with no notes to fill in', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: SavedGames } = await server.ssrLoadModule('/src/components/march/SavedGames.jsx');
        const { default: WatchedGames } = await server.ssrLoadModule('/src/components/march/WatchedGames.jsx');
        // An entry from before the change still carries notes; they stay stored but are no longer shown.
        const entry = { ...gameEntry(game), watched: true, team_notes: { VCU: 'VCU-only note.' }, notes: 'Old shared note.' };
        const props = { entries: { [entry.id]: entry }, update() {}, remove() {} };
        const render = (Component) => renderToStaticMarkup(React.createElement(MemoryRouter, null, React.createElement(Component, props)));
        const saved = render(SavedGames), watched = render(WatchedGames);
        assert.doesNotMatch(saved, /<article|VCU-only note/);
        assert.match(saved, /No saved games right now/);
        assert.match(watched, /VCU vs Duke/);
        assert.match(watched, /Back to saved/);
        assert.match(watched, /href="\/booklet\?team=Duke"/);
        assert.doesNotMatch(watched, /<textarea|VCU-only note|Old shared note|>70<|>75</);
    } finally { await server.close(); }
});
