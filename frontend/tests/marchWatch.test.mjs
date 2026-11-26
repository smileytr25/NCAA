import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';
import { gameEntry } from '../src/lib/marchNotebook.js';

test('film and saved games show original streaming listing and the shared source link', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { FilmStudyCard, TeamStudyCard } = await server.ssrLoadModule('/src/components/march/StudyCards.jsx');
        const { default: Notebook } = await server.ssrLoadModule('/src/components/march/SavedGames.jsx');
        const game = { date: '2026-11-04', away_team: 'VCU', home_team: 'Duke', away_points: 70, home_points: 75,
            away_kenpom_rank: 40, home_kenpom_rank: 3, neutral_site: true,
            team_profiles: { VCU: { off_rating_rank: 30, def_rating_rank: 45, style: { labels: ['Fast pace'], description: 'Pushes the tempo.' } } },
            brief: { summary: 'A test of contrasting styles.', coverage: 'Three-game sample.', observations: [
                { id: 'pace', text: 'VCU plays at 77 tempo.', source: 'KenPom 2026-11-07' },
                { id: 'shooting', text: 'Duke shot 48% from three.', source: 'Game box score', baseline: ['Duke: 35% earlier'], result_sensitive: true }
            ] },
            watch: { broadcasts: [{ name: 'ESPN+', type: 'Streaming', market: 'National' }], source_url: 'https://www.espn.com/game/123' } };
        const entry = gameEntry(game);
        const filmHtml = renderToStaticMarkup(React.createElement(MemoryRouter, null,
            React.createElement(FilmStudyCard, { game, index: 0, onDiscard() {} })));
        assert.match(filmHtml, /aria-label="Discard VCU vs Duke from film room"/);
        const teamHtml = renderToStaticMarkup(React.createElement(MemoryRouter, null,
            React.createElement(TeamStudyCard, { team: { team: 'VCU', conference: 'Atlantic 10' }, onDiscard() {} })));
        assert.match(teamHtml, /aria-label="Discard VCU from team radar"/);
        assert.match(teamHtml, />Discard<\/button>/);
        assert.match(filmHtml, />Discard<\/button>/);
        const notebookHtml = renderToStaticMarkup(React.createElement(MemoryRouter, null,
            React.createElement(Notebook, { entries: { [entry.id]: entry } })));
        assert.doesNotMatch(notebookHtml, />Discard<\/button>/);
        assert.doesNotMatch(notebookHtml, />70<|>75<|Duke shot 48%|Duke: 35% earlier/);
        // Saved games: a Watched button, and no notes to fill in or "My read".
        assert.match(notebookHtml, />Watched<\/button>/);
        assert.doesNotMatch(notebookHtml, /<textarea|My read|notes for/);
        const revealedFilm = renderToStaticMarkup(React.createElement(MemoryRouter, null,
            React.createElement(FilmStudyCard, { game, index: 0, showScores: true })));
        assert.match(revealedFilm, />70</);
        assert.match(revealedFilm, />75</);
        assert.match(revealedFilm, /Duke shot 48% from three/);
        for (const component of [React.createElement(FilmStudyCard, { game, index: 0, showScores: true, onDiscard() {} }),
            React.createElement(Notebook, { entries: { [entry.id]: entry } })]) {
            const html = renderToStaticMarkup(React.createElement(MemoryRouter, null, component));
            assert.match(html, /KenPom #40/);
            assert.match(html, /Off #30/);
            assert.match(html, /Def #45/);
            assert.match(html, /Fast pace/);
            assert.match(html, /Pushes the tempo/);
            assert.match(html, /Neutral floor/);

            assert.match(html, /A test of contrasting styles/);
            assert.match(html, /VCU plays at 77 tempo/);

            assert.match(html, /KenPom 2026-11-07/);

            assert.match(html, /Three-game sample/);
            assert.match(html, /Listed broadcast/);
            assert.match(html, /ESPN\+/);
            assert.match(html, /href="https:\/\/www.espn.com\/game\/123"/);
            assert.match(html, /Original listing; replay availability varies/);
        }
    } finally { await server.close(); }
});
