import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';

// Built by `python -m utility.analytics stores`; tests/test_analytics.py keeps them current.
const EVENTS = ['401909771', '401921691', '401921811'];
const store = (event) => JSON.parse(readFileSync(new URL(`../../tests/fixtures/analytics/${event}.store.json`, import.meta.url), 'utf8'));
const decode = (html) => html.replaceAll('&#x27;', "'").replaceAll('&amp;', '&').replaceAll('&quot;', '"');

test('the Analytics tab is one continuous report: charts and tables, few sentences, nothing repeated', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: AnalyticsView } = await server.ssrLoadModule('/src/components/companion/AnalyticsView.jsx');
        for (const event of EVENTS) {
            const data = store(event);
            const html = decode(renderToStaticMarkup(React.createElement(AnalyticsView, { store: data })));
            for (const chapter of ['The game', 'How it was won', 'Pace and style', 'Players', 'Lineups and impact', 'Roles and possessions', 'Context']) {
                assert.match(html, new RegExp(`data-chapter="${chapter}"`), `${event} ${chapter}`);
            }
            assert.ok((html.match(/role="img"/g) || []).length >= 5, `${event} draws its charts`);
            for (const team of [data.teams.away, data.teams.home]) {
                assert.ok(html.includes(`${team} players, game against season`), `${event} player table for ${team}`);
                assert.ok(html.includes(`${team} units`) || html.includes(`Lineups for ${team} did not pass`), `${event} lineups for ${team}`);
            }
            assert.doesNotMatch(html, /class="tag/);
            assert.doesNotMatch(html, /data-section="quality"|Data quality/);
            // Sentences are the exception, never a repeat of what a chart or table shows.
            const listItems = [...html.matchAll(/<li class="py-2[^"]*">([\s\S]*?)<\/li>/g)].map((m) => m[1]);
            assert.ok(listItems.length <= 18, `${event} shows ${listItems.length} sentences`);
            assert.equal(new Set(listItems).size, listItems.length, `${event} repeats a sentence`);
        }
    } finally { await server.close(); }
});

test('the card shows Scout notes, plus an Analytics tab only when a store is attached', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Card } = await server.ssrLoadModule('/src/components/companion/AiAssessmentCard.jsx');
        const record = { headline: 'Seton Hall won in overtime', summary: { text: 'Seton Hall won 87-81.', evidence_ids: [] },
            team_assessments: [], film_questions: [], limitations: [], evidence: [], provenance: { kind: 'verified_archive' } };
        const without = renderToStaticMarkup(React.createElement(Card, { record }));
        assert.doesNotMatch(without, />Analytics</);
        const withStore = renderToStaticMarkup(React.createElement(Card, { record: { ...record, analytics: store('401921691') } }));
        assert.match(withStore, /role="tab"[^>]*>Analytics</);
        assert.match(withStore, /role="tab"[^>]*>Scout notes</);
        assert.doesNotMatch(withStore, /Game flow/);  // Reports are notes only.
        const teamNotes = renderToStaticMarkup(React.createElement(Card, { record: { ...record, analytics: store('401921691') }, team: 'Seton Hall' }));
        assert.doesNotMatch(teamNotes, />Analytics</);
        const notes = { game: [{ key: 'decided', title: 'Where it was decided', paragraphs: [{ text: 'Seton Hall won the glass.', evidence_ids: [] }] }],
            teams: [{ team: 'Seton Hall', sections: [{ key: 'march', title: 'Keep in mind for March', paragraphs: [{ text: 'Closed well.', evidence_ids: [] }] }] }] };
        const html = renderToStaticMarkup(React.createElement(Card, { record: { ...record, scout_notes: notes } }));
        assert.match(html, /Where it was decided/);
        assert.match(html, /Keep in mind for March/);
        assert.doesNotMatch(html, /role="tablist"/);  // No Analytics store: notes show without tabs.
    } finally { await server.close(); }
});

test('unreliable lineups show a note instead of lineup tables', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: AnalyticsView } = await server.ssrLoadModule('/src/components/companion/AnalyticsView.jsx');
        const data = store('401909771');
        const broken = { ...data, flags: ['lineups_unreliable:Memphis'], tables: { ...data.tables, lineups: { 'Iowa State': data.tables.lineups['Iowa State'] } } };
        const html = decode(renderToStaticMarkup(React.createElement(AnalyticsView, { store: broken })));
        assert.match(html, /Lineups for Memphis did not pass the integrity check/);
        assert.doesNotMatch(html, /class="tag/);  // No flag tags anywhere in the report.
        assert.ok(html.includes('Iowa State units'));
    } finally { await server.close(); }
});
