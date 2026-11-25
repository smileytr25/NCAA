import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';
import { gameStory, marginLedger } from '../src/lib/gameStory.js';

const EVENTS = ['401909771', '401921691', '401921811'];
const store = (event) => JSON.parse(readFileSync(new URL(`../../tests/fixtures/analytics/${event}.store.json`, import.meta.url), 'utf8'));
const decode = (html) => html.replaceAll('&#x27;', "'").replaceAll('&amp;', '&').replaceAll('&quot;', '"').replaceAll('&#x2F;', '/');

test('the margin ledger adds up to the final margin exactly, from either side', () => {
    for (const event of EVENTS) {
        const data = store(event);
        for (const us of [data.teams.away, data.teams.home]) {
            const them = us === data.teams.away ? data.teams.home : data.teams.away;
            const ledger = marginLedger(data.tables.teams[us], data.tables.teams[them]);
            const total = ledger.parts.reduce((sum, part) => sum + part.points, 0);
            assert.ok(Math.abs(total - ledger.margin) <= 0.25, `${event} ${us}: parts ${total} vs margin ${ledger.margin}`);
            assert.equal(ledger.margin, data.tables.teams[us].points - data.tables.teams[them].points);
        }
    }
});

test('the story ranks keys by points, mirrors between the two sides and reads as one sentence', () => {
    for (const event of EVENTS) {
        const data = store(event);
        const away = gameStory(data, data.teams.away), home = gameStory(data, data.teams.home);
        assert.equal(away.margin, -home.margin);
        for (const story of [away, home]) {
            assert.ok(story.keys.length >= 1 && story.keys.length <= 4, `${event} has 1-4 keys`);
            story.keys.forEach((key, at) => { if (at) assert.ok(story.keys[at - 1].size >= key.size, `${event} keys sorted`); });
            assert.ok(new RegExp(`^ (won|lost) by \\d+`).test(story.headline.slice(story.us.length)), story.headline);
            assert.ok(story.headline.startsWith(story.us));
            assert.ok(story.headline.endsWith('.'));
            assert.deepEqual([...story.modules].sort(), ['factors', 'shots', story.close ? 'late' : 'runs'].sort());
        }
        // The same storyline is worth the same points to one side and the opposite to the other.
        const turnovers = (story) => story.allKeys.find((key) => key.key === 'turnovers')?.points;
        if (turnovers(away) != null && turnovers(home) != null) assert.ok(Math.abs(turnovers(away) + turnovers(home)) < 0.11);
    }
});

test('the game sheet leads with the story and the profile page renders with and without data', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom', logLevel: 'error' });
    try {
        const { default: GameSheet } = await server.ssrLoadModule('/src/components/booklet/GameSheet.jsx');
        const { default: TeamProfile } = await server.ssrLoadModule('/src/components/booklet/TeamProfile.jsx');
        for (const event of EVENTS) {
            const data = store(event);
            const html = decode(renderToStaticMarkup(React.createElement(GameSheet, { store: data, us: data.teams.home, title: 'test', result: 'W 1-0' })));
            assert.ok(html.includes('Margin ledger'), `${event} ledger`);
            assert.ok(html.includes(gameStory(data, data.teams.home).headline), `${event} headline`);
            assert.ok(html.includes('Possession battles') && html.includes('Shot profile'), `${event} sections`);
        }
        const empty = renderToStaticMarkup(React.createElement(TeamProfile, { chapter: { team: 'Duke', wins: 0, losses: 0 }, data: { profile: { games: 0 } }, season: '2026-27' }));
        assert.match(empty, /No saved game pages for Duke yet/);
        const profile = {
            team: 'Duke', season: '2026-27', games: 4, ranked: true, min_games: 3, population: 365, record: [3, 1],
            measures: { ortg: { label: 'Offensive efficiency', value: 115, pct: 90, rank: 30, of: 365, direction: 1 }, pace: { label: 'Pace', value: 70, pct: 60, rank: 100, of: 365, direction: 0 } },
            tags: ['Two-way contender', 'Up-tempo'], thesis: 'Duke is a two-way contender.', strengths: [], concerns: [],
            checklist: [{ key: 'tov', label: 'Ball security', status: 'strength', value: '12.0 TO%', note: 'n' }],
            formula: null, resume: { record: [3, 1], venues: { home: [2, 0], away: [1, 1], neutral: [0, 0] }, tiers: {}, close: [1, 0] },
            players: [{ player: 'A B', games: 4, starts: 4, minutes: 30, points: 15, rebounds: 5, assists: 3, game_score: 12, ts: 60, usage: 25, on_off_40: 10, late_points: 8, roles: ['Closer'] }],
            units: [], log: [{ date: '2026-11-02', opponent: 'Army', venue: 'home', won: true, score: '84-50', margin: 34, rank: 300 }],
            late: {}, halves: {}, line: {},
        };
        const html = decode(renderToStaticMarkup(React.createElement(TeamProfile, { chapter: { team: 'Duke', wins: 3, losses: 1 }, data: { profile, kenpom: { rank: 9, off_rank: 20, def_rank: 7, net: 27.6, off: 121, defense: 93.5, tempo: 71.9 } }, season: '2026-27' })));
        for (const text of ['Season profile', 'Two-way contender', 'Against Division I', 'March checklist', 'Season arc', 'Winning formula', 'Résumé', 'Who carries it', 'Closer']) {
            assert.ok(html.includes(text), text);
        }
    } finally {
        await server.close();
    }
});
