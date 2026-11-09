import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';
import { DEFAULT_TRAPEZOID } from '../src/lib/trapezoid.js';

test('trapezoid panel attributes its reference and provides a usable empty state', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Panel } = await server.ssrLoadModule('/src/components/march/TrapezoidPanel.jsx');
        const props = { data: { season: '2026-27', kenpom_date: null }, config: DEFAULT_TRAPEZOID,
            setConfig() {}, entries: {}, onSave() {}, onFilm() {} };
        const empty = renderToStaticMarkup(React.createElement(MemoryRouter, {}, React.createElement(Panel, props)));
        assert.match(empty, /No same-season KenPom snapshot/);
        assert.match(empty, /Courtside reconstruction/);
        assert.match(empty, /Published 2025 reference chart/);
        assert.doesNotMatch(empty, /NaN|Infinity/);
        const team = { team: 'Sleeper', conference: 'OVC', kenpom_rank: 40, tempo: 67, net_rating: 30, wins: 3, losses: 0, sample_games: 3, on_radar: true };
        const full = renderToStaticMarkup(React.createElement(MemoryRouter, {}, React.createElement(Panel,
            { ...props, data: { ...props.data, kenpom_date: '2026-11-07', trapezoid: { points: [team] } } })));
        assert.match(full, /Inside study trapezoid/);
        assert.match(full, /5\.0 points above/);
        assert.match(full, /Adjusted tempo/);
        assert.match(full, /Efficiency floor/);
        assert.match(full, /Reset to reference/);
        assert.match(full, /Small sample/);
    } finally { await server.close(); }
});
