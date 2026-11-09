import assert from 'node:assert/strict';
import { test } from 'node:test';
import { DEFAULT_TRAPEZOID, trapezoidOutline, trapezoidPosition } from '../src/lib/trapezoid.js';

test('reference corners and sloped edges match the inspected chart reconstruction', () => {
    for (const [tempo, margin] of [[62, 25], [70, 25], [59.5, 41], [72.5, 41]]) {
        const position = trapezoidPosition({ tempo, net_rating: margin });
        assert.equal(position.status, 'inside');
        assert.ok(Math.abs(position.gap) < 1e-9);
    }
    assert.deepEqual(trapezoidOutline(DEFAULT_TRAPEZOID, 41), [[62, 25], [70, 25], [72.5, 41], [59.5, 41]]);
    assert.equal(trapezoidPosition({ tempo: 59.5, net_rating: 30 }).status, 'outside');
    assert.equal(trapezoidPosition({ tempo: 67, net_rating: 30 }).status, 'inside');
});

test('near band is inclusive and higher efficiency never triggers a ceiling exclusion', () => {
    assert.equal(trapezoidPosition({ tempo: 67, net_rating: 23 }).status, 'near');
    assert.equal(trapezoidPosition({ tempo: 67, net_rating: 22.99 }).status, 'outside');
    assert.equal(trapezoidPosition({ tempo: 58, net_rating: 55 }).status, 'inside');
    assert.equal(trapezoidPosition({ tempo: 73, net_rating: 50 }).status, 'inside');
});

test('custom settings update the same rule without mutating the reference', () => {
    const point = { tempo: 67, net_rating: 24 };
    assert.equal(trapezoidPosition(point).status, 'near');
    assert.equal(trapezoidPosition(point, { ...DEFAULT_TRAPEZOID, floor: 22 }).status, 'inside');
    assert.equal(DEFAULT_TRAPEZOID.floor, 25);
    const fast = { tempo: 72, net_rating: 28 };
    assert.equal(trapezoidPosition(fast).status, 'outside');
    assert.equal(trapezoidPosition(fast, { ...DEFAULT_TRAPEZOID, fast: 72 }).status, 'inside');
});

test('missing and nonfinite ratings remain unclassified', () => {
    for (const point of [null, {}, { tempo: null, net_rating: 30 }, { tempo: 67, net_rating: NaN }, { tempo: Infinity, net_rating: 30 }]) {
        assert.equal(trapezoidPosition(point), null);
    }
});

test('trapezoid study questions respond to the actual pace, gap, and weaker unit', async () => {
    const { trapezoidStudyQuestion } = await import('../src/lib/trapezoid.js');
    const fast = { team: 'VCU', tempo: 74, net_rating: 22, off_rating_rank: 100, def_rating_rank: 20 };
    const fastQuestion = trapezoidStudyQuestion(fast, trapezoidPosition(fast));
    assert.match(fastQuestion, /74\.0 tempo/);
    assert.match(fastQuestion, /50\.6 margin/);
    assert.match(fastQuestion, /shot creation/);
    const slow = { ...fast, tempo: 60, off_rating_rank: 20, def_rating_rank: 100 };
    assert.match(trapezoidStudyQuestion(slow, trapezoidPosition(slow)), /defensive stops/);
    const central = { ...fast, tempo: 67, net_rating: 30 };
    assert.match(trapezoidStudyQuestion(central, trapezoidPosition(central)), /clears this reference by 5\.0/);
});
