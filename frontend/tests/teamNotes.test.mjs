import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';
import { activeNotebook, aggregateTeamNotes, gameEntry, refreshNotebook, updateNotebookEntry } from '../src/lib/marchNotebook.js';

const game = { date: '2026-11-04', away_team: 'VCU', home_team: 'Duke', away_points: 70, home_points: 75 };

test('team notes stay separate through editing, refresh, studying, reload, and returning to notebook', () => {
    const entry = gameEntry(game);
    let entries = { [entry.id]: entry };
    entries = updateNotebookEntry(entries, entry.id, { team_notes: { VCU: 'Pressure traveled.' } });
    entries = updateNotebookEntry(entries, entry.id, { team_notes: { Duke: 'Handled the traps.' } });
    entries = updateNotebookEntry(entries, entry.id, { notes: 'A shared timestamp: 12:00.', watched: true });
    assert.deepEqual(activeNotebook(entries), {});
    const reloaded = JSON.parse(JSON.stringify(entries));
    const refreshed = refreshNotebook(reloaded, [{ ...game, gameid: 'canonical' }]);
    const groups = aggregateTeamNotes(refreshed);
    assert.deepEqual(groups.map((group) => group.team), ['Duke', 'VCU']);
    assert.equal(groups[0].games[0].notes, 'Handled the traps.');
    assert.equal(groups[1].games[0].notes, 'Pressure traveled.');
    assert.equal(groups[0].games[0].sharedNotes, 'A shared timestamp: 12:00.');
    assert.equal(groups[0].games[0].opponent, 'VCU');
    assert.equal(groups[1].games[0].opponent, 'Duke');
    entries = updateNotebookEntry(refreshed, entry.id, { watched: false });
    assert.equal(Object.keys(activeNotebook(entries)).length, 1);
    assert.deepEqual(aggregateTeamNotes(entries), []);
    assert.equal(entries[entry.id].team_notes.VCU, 'Pressure traveled.');
    assert.equal(entries[entry.id].team_notes.Duke, 'Handled the traps.');
});

test('existing studied games preserve legacy shared notes and group each team by game date', () => {
    const older = { id: 'old', kind: 'game', title: 'VCU vs Duke', date: '2026-11-02', watched: true, notes: 'Original notes.' };
    const newer = { ...gameEntry({ ...game, date: '2026-11-05' }), watched: true, team_notes: { VCU: 'New observation.' } };
    const groups = aggregateTeamNotes({ old: older, newer });
    assert.equal(groups.find((group) => group.team === 'VCU').games.length, 2);
    assert.equal(groups.find((group) => group.team === 'VCU').games[0].notes, 'New observation.');
    assert.equal(groups.find((group) => group.team === 'Duke').games[1].sharedNotes, 'Original notes.');
});

test('studied games leave notebook and appear in the editable team archive without scores', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Notebook } = await server.ssrLoadModule('/src/components/march/StudyNotebook.jsx');
        const { default: TeamNotes } = await server.ssrLoadModule('/src/components/march/TeamNotes.jsx');
        const entry = { ...gameEntry(game), watched: true, team_notes: { VCU: 'VCU-only note.', Duke: 'Duke-only note.' } };
        const props = { entries: { [entry.id]: entry }, update() {} };
        const render = (Component) => renderToStaticMarkup(React.createElement(MemoryRouter, null, React.createElement(Component, props)));
        const notebook = render(Notebook), archive = render(TeamNotes);
        assert.doesNotMatch(notebook, /<article|VCU-only note|Duke-only note/);
        assert.match(notebook, /active notebook is clear/);
        assert.match(archive, /VCU-only note/);
        assert.match(archive, /Duke-only note/);
        assert.match(archive, /Return game to notebook/);
        assert.doesNotMatch(archive, />70<|>75</);
    } finally { await server.close(); }
});
