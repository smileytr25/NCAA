import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';

test('ESPN final cards show scores and open the game before the next-day box score', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Summary } = await server.ssrLoadModule('/src/components/ui/GameSummary.jsx');
        const { default: Card } = await server.ssrLoadModule('/src/components/GameCard.jsx');
        const { TimepointContext } = await server.ssrLoadModule('/src/context/timepoint.js');
        const game = { gameid: 'schedule-id', date: '2026-11-01', away_team: 'Villanova', home_team: 'Notre Dame', away_points: 72, home_points: 74, score_source: 'espn', box_score_available: false };
        for (const child of [React.createElement(Summary, { game }), React.createElement(Card, { gamePayload: game })]) {
            const html = renderToStaticMarkup(React.createElement(TimepointContext.Provider, { value: { asOf: '2026-11-01', loading: false } }, React.createElement(MemoryRouter, null, child)));
            assert.match(html, /Final · ESPN/);
            assert.doesNotMatch(html, /Box score pending/);
            assert.match(html, />72</);
            assert.match(html, />74</);
            assert.match(html, /href="\/games\/schedule-id"/);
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

test('upset and marquee pills move to the bottom band during a game', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Card } = await server.ssrLoadModule('/src/components/GameCard.jsx');
        const { TimepointContext } = await server.ssrLoadModule('/src/context/timepoint.js');
        const render = (game) => renderToStaticMarkup(React.createElement(TimepointContext.Provider, { value: { asOf: '2026-11-03', loading: false } },
            React.createElement(MemoryRouter, null, React.createElement(Card, { gamePayload: game, isUpset: true, isMarquee: true }))));
        const base = { gameid: 'g1', date: '2026-11-03', away_team: 'Clemson', home_team: 'Duke', away_points: 50, home_points: 44, away_rank: null, home_rank: 5 };
        const live = render({ ...base, score_source: 'espn', score_status: 'in_progress' });
        const band = live.slice(live.indexOf('border-t border-line'));
        const top = live.slice(0, live.indexOf('border-t border-line'));
        assert.match(band, />Upset</); assert.match(band, />Marquee</);
        assert.doesNotMatch(top, />Upset</);
        assert.match(band, />Live game</);
        const final = render({ ...base, box_score_available: true });
        assert.match(final.slice(0, final.indexOf('border-t border-line')), />Upset</);
    } finally {
        await server.close();
    }
});

test('neutral venue metadata adds no card row and live bars show the median shift', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { default: Card } = await server.ssrLoadModule('/src/components/GameCard.jsx');
        const { default: Distribution } = await server.ssrLoadModule('/src/components/GamePredictionDistribution.jsx');
        const { TimepointContext } = await server.ssrLoadModule('/src/context/timepoint.js');
        const game = { gameid: 'neutral-id', date: '2026-11-02', away_team: 'Miami', home_team: 'Florida', neutral_site: true, venue_name: 'Benchmark International Arena' };
        const html = renderToStaticMarkup(React.createElement(TimepointContext.Provider, { value: { asOf: '2026-11-02', loading: false } }, React.createElement(Card, { gamePayload: game })));
        assert.doesNotMatch(html, /Neutral site/);
        assert.match(html, /Miami vs Florida predictions/);
        assert.match(html, /On calendar/);
        assert.doesNotMatch(html, /Box score pending/);
        const prior = { median_pts: 70, q5: 50, q10: 55, q25: 62, q75: 78, q90: 85, q95: 90 };
        const forecast = { ...prior, median_pts: 82 };
        const bars = renderToStaticMarkup(React.createElement(Distribution, { data: {
            game, prediction: { Miami: prior, Florida: prior },
            live_prediction: { Miami: forecast, Florida: forecast },
            actual: { projected: true, away_points: 82, home_points: 82, live_away_points: 36, live_home_points: 46 },
        } }));
        assert.match(bars, /Projected final/);
        assert.match(bars, /median 82/);
        assert.match(bars, /\+12/);
        assert.match(bars, /vs pregame/);
        assert.match(bars, /Live odds/);
        assert.doesNotMatch(bars, /percentile/);
        const finalBars = renderToStaticMarkup(React.createElement(Distribution, { compact: true, data: {
            game, prediction: { Miami: prior, Florida: prior },
            actual: { projected: false, away_points: 76, home_points: 64, favorite: 'Miami', winner: 'Miami' },
        } }));
        assert.match(finalBars, /\+6/);
        assert.match(finalBars, /−6/);
        assert.match(finalBars, /median 70/);
        assert.match(finalBars, /Pregame odds/);
        assert.match(finalBars, /Final score against the original pregame forecast/);
        assert.doesNotMatch(finalBars, /Projected final|Live odds/);
    } finally {
        await server.close();
    }
});
