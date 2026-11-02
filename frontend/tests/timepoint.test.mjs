import assert from 'node:assert/strict';
import { test } from 'node:test';
import { arizonaToday, seasonForDate, resolveTimepoint } from '../src/lib/timepoint.js';

const metadata = { today: '2026-11-01', dates: ['2027-03-06', '2026-10-20', '2026-04-06'], seasons: ['2026-27', '2025-26'], defaults: { '2026-27': '2026-10-20', '2025-26': '2026-04-06' } };
test('bare website load defaults to today despite older results and future schedule dates', () => {
    const result = resolveTimepoint(metadata);
    assert.equal(result.asOf, '2026-11-01');
    assert.equal(result.season, '2026-27');
    assert.ok(result.seasonDates.includes('2026-11-01'));
});
test('explicit historical dates and season-only links remain supported', () => {
    assert.equal(resolveTimepoint({ ...metadata, requestedDate: '2026-02-02' }).asOf, '2026-02-02');
    assert.equal(resolveTimepoint({ ...metadata, requestedSeason: '2025-26' }).asOf, '2026-04-06');
    assert.equal(resolveTimepoint({ ...metadata, requestedSeason: '2026-27' }).asOf, metadata.today);
});
test('today works when the database has no current-season coverage', () => {
    const result = resolveTimepoint({ ...metadata, dates: ['2026-04-06'], seasons: ['2025-26'] });
    assert.equal(result.season, '2026-27');
    assert.equal(result.asOf, metadata.today);
});
test('Arizona timezone and October season rollover are used', () => {
    assert.equal(arizonaToday(new Date('2026-11-02T02:00:00Z')), '2026-11-01');
    assert.equal(seasonForDate('2026-09-30'), '2025-26');
    assert.equal(seasonForDate('2026-10-01'), '2026-27');
    assert.equal(seasonForDate('2026-02-31'), '');
});
