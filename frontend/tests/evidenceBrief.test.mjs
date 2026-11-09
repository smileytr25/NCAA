import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';

test('brief presents plain numbers and sources while respecting hidden results', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Brief } = await server.ssrLoadModule('/src/components/march/EvidenceBrief.jsx');
        const brief = { summary: 'A (KP #40) vs B (#3).', coverage: 'Early sample.', observations: [
            { id: 'tempo', text: 'A plays at 77.0 adjusted tempo.', source: 'KenPom 2026-11-07' },
            { id: 'shooting', text: 'A shoots 48.0% from three.', source: 'Game box score', baseline: ['A: 20.0 across 3 earlier games'], result_sensitive: true },
        ] };
        const render = (showResults) => renderToStaticMarkup(React.createElement(Brief, { brief, showResults, limit: 1 }));
        const hidden = render(false);
        assert.match(hidden, /77\.0 adjusted tempo/);
        assert.match(hidden, /KenPom 2026-11-07/);
        assert.doesNotMatch(hidden, /48\.0%|20\.0|Challenge|Film tests|role="tab"/);
        const revealed = render(true);
        assert.match(revealed, /48\.0%/);
        assert.match(revealed, /More numbers &amp; sources \(1 more\)/);
        assert.match(revealed, /3 earlier games/);
    } finally { await server.close(); }
});
