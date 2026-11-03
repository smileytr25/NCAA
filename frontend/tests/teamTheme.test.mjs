import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createServer } from 'vite';
import { fileURLToPath } from 'node:url';

test('every team palette keeps accents and body text readable', async () => {
    const server = await createServer({ root: fileURLToPath(new URL('..', import.meta.url)), server: { middlewareMode: true, ws: false }, appType: 'custom' });
    try {
        const { TEAM_THEMES, paletteForTeam, contrast } = await server.ssrLoadModule('/src/lib/teamTheme.js');
        assert.ok(TEAM_THEMES.length > 350);
        assert.equal(paletteForTeam(null), null);
        for (const team of TEAM_THEMES) {
            const p = paletteForTeam(team);
            for (const key of ['accent', 'chart-1', 'chart-2', 'chart-3', 'text-400', 'text-500', 'text-600']) {
                assert.ok(contrast(p[key], p.surface) >= 4.5, `${team.name} ${key} contrast`);
            }
            assert.ok(contrast(p.accent, p['on-accent']) >= 4.5, `${team.name} button contrast`);
        }
        const duke = TEAM_THEMES.find((t) => t.name === 'Duke');
        const miami = TEAM_THEMES.find((t) => t.name === 'Miami');
        assert.notEqual(paletteForTeam(duke).canvas, paletteForTeam(miami).canvas);
    } finally { await server.close(); }
});
