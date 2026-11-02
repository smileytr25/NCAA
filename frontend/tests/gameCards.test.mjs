import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';

test('ESPN final cards show scores without a premature box-score link', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Summary } = await server.ssrLoadModule('/src/components/ui/GameSummary.jsx');
        const { default: Card } = await server.ssrLoadModule('/src/components/GameCard.jsx');
        const { TimepointContext } = await server.ssrLoadModule('/src/context/timepoint.js');
        const game = { gameid: 'schedule-id', date: '2026-11-01', away_team: 'Villanova', home_team: 'Notre Dame', away_points: 72, home_points: 74, score_source: 'espn', box_score_available: false };
        for (const child of [React.createElement(Summary, { game }), React.createElement(Card, { gamePayload: game })]) {
            const html = renderToStaticMarkup(React.createElement(TimepointContext.Provider, { value: { asOf: '2026-11-01', loading: false } }, child));
            assert.match(html, /Final · ESPN/);
            assert.match(html, /Box score pending/);
            assert.match(html, />72</);
            assert.match(html, />74</);
            assert.doesNotMatch(html, /href="\/games\//);
            assert.match(html, /Predictions &amp; metrics/);
            assert.match(html, /aria-expanded="false"/);
            assert.match(html, /aria-hidden="true" inert="" data-open="false"/);
            assert.doesNotMatch(html, /Loading prediction/);
            assert.doesNotMatch(html, /overflow-y-auto/);
        }
    } finally {
        await server.close();
    }
});
