import assert from 'node:assert/strict';
import { test } from 'node:test';
import { gameEntry, readNotebook, refreshNotebook, teamEntry } from '../src/lib/marchNotebook.js';

test('notebook keeps saved observations isolated by season and survives malformed storage', () => {
    const values = new Map();
    globalThis.localStorage = { getItem: (key) => values.get(key) ?? null };
    const team = teamEntry({ team: 'VCU', conference: 'Atlantic 10', question: 'Does pressure travel?' });
    values.set('2026-27', JSON.stringify({ [team.id]: { ...team, notes: 'Pressure caused live-ball turnovers.' } }));
    assert.equal(readNotebook('2026-27')[team.id].notes, 'Pressure caused live-ball turnovers.');
    assert.deepEqual(readNotebook('2025-26'), {});
    values.set('broken', '{no');
    assert.deepEqual(readNotebook('broken'), {});
    values.set('wrong-shape', JSON.stringify([team]));
    assert.deepEqual(readNotebook('wrong-shape'), {});
    values.set('null-entry', JSON.stringify({ broken: null }));
    assert.deepEqual(readNotebook('null-entry'), {});
    delete globalThis.localStorage;
});

test('the same replay keeps one notebook identity when canonical scores replace ESPN', () => {
    const game = { date: '2026-11-04', gameid: 'espn', away_team: 'VCU', home_team: 'Duke',
        prompts: ['What breaks the press?'], replay_search_url: 'https://www.youtube.com/results?search_query=VCU', box_score_available: false };
    const first = gameEntry(game);
    const replaced = gameEntry({ ...game, gameid: 'canonical', away_team: 'Duke', home_team: 'VCU', box_score_available: true });
    assert.equal(first.id, replaced.id);
    assert.equal(first.question, 'What breaks the press?');
    assert.equal(first.watched, false);
    const refreshed = refreshNotebook({ [first.id]: { ...first, notes: 'Repeatedly broke the press.', watched: true } },
        [{ ...game, gameid: 'canonical', box_score_available: true }]);
    assert.equal(refreshed[first.id].gameid, 'canonical');
    assert.equal(refreshed[first.id].box_score_available, true);
    assert.equal(refreshed[first.id].notes, 'Repeatedly broke the press.');
    assert.equal(refreshed[first.id].watched, true);
});

test('entries use factual observations and matchup summaries', () => {
    assert.equal(teamEntry({ team: 'VCU', brief: { observations: [{ text: 'VCU shoots 38.2% from three.' }] } }).question, 'VCU shoots 38.2% from three.');
    assert.equal(gameEntry({ date: '2026-11-04', away_team: 'VCU', home_team: 'Duke', brief: { summary: 'VCU (KP #40) vs Duke (#3).' } }).question, 'VCU (KP #40) vs Duke (#3).');
});

test('saved games keep broadcasts and refresh outside the curated queue without changing notes', () => {
    const game = { date: '2026-11-04', away_team: 'VCU', home_team: 'Duke',
        watch: { broadcasts: [{ name: 'ESPN+' }] } };
    const entry = gameEntry(game);
    assert.equal(entry.watch.broadcasts[0].name, 'ESPN+');
    const saved = { [entry.id]: { ...entry, watch: undefined, notes: 'Keep this read.', watched: true } };
    const refreshed = refreshNotebook(saved, [], [game]);
    assert.equal(refreshed[entry.id].watch.broadcasts[0].name, 'ESPN+');
    assert.equal(refreshed[entry.id].notes, 'Keep this read.');
    assert.equal(refreshed[entry.id].watched, true);
    assert.equal(saved[entry.id].watch, undefined);
});

test('saving a film removes it before the visible limit and brings in the next find', async () => {
    const { availableFilm } = await import('../src/lib/marchNotebook.js');
    const games = Array.from({ length: 10 }, (_, index) => ({ date: '2026-11-04', away_team: `Team ${index}`, home_team: 'Duke', away_kenpom_rank: 90, home_kenpom_rank: 5 }));
    const saved = gameEntry(games[0]);
    const entries = { [saved.id]: saved };
    const visible = availableFilm(games, entries).slice(0, 8);
    assert.equal(visible.length, 8);
    assert.equal(visible[0], games[1]);
    assert.equal(visible[7], games[8]);
    assert.ok(!visible.includes(games[0]));
    // Saved but unwatched games also leave the queue; removing a note restores it.
    assert.equal(saved.watched, false);
    assert.equal(availableFilm(games, {})[0], games[0]);
    assert.deepEqual(availableFilm([games[0]], entries), []);
});

test('complete film context survives storage and refresh preserves the observer work', () => {
    const game = { date: '2026-11-04', away_team: 'VCU', home_team: 'Duke', away_points: 70,
        home_points: 75, neutral_site: true, away_kenpom_rank: 40,
        team_profiles: { VCU: { off_rating_rank: 30, style: { labels: ['Fast pace'] } } },
        brief: { summary: 'A style clash.', observations: [{ id: 'pace', text: '77 tempo', source: 'KenPom' }] } };
    const entry = JSON.parse(JSON.stringify(gameEntry(game)));
    assert.deepEqual(entry.team_profiles, game.team_profiles);
    assert.deepEqual(entry.brief, game.brief);
    assert.equal(entry.home_points, 75);
    assert.equal(entry.neutral_site, true);
    const old = { id: entry.id, kind: 'game', title: entry.title, notes: 'My read', watched: true,
        confidence: 'Matchup dependent', study_prompts: [{ id: 'saved-question' }] };
    const refreshed = refreshNotebook({ [entry.id]: old }, [game])[entry.id];
    assert.deepEqual(refreshed.brief, game.brief);
    assert.deepEqual(refreshed.team_profiles, game.team_profiles);
    assert.equal(refreshed.notes, old.notes);
    assert.equal(refreshed.watched, old.watched);
    assert.equal(refreshed.confidence, old.confidence);
    assert.deepEqual(refreshed.study_prompts, old.study_prompts);
});

test('discarded films stay hidden after reload and the remaining cards shift up', async () => {
    const { availableFilm, readDiscardedFilms } = await import('../src/lib/marchNotebook.js');
    const games = Array.from({ length: 10 }, (_, index) => ({ date: '2026-11-04', away_team: `Team ${index}`, home_team: 'Duke', away_kenpom_rank: 90, home_kenpom_rank: 5 }));
    const values = new Map();
    globalThis.localStorage = { getItem: (key) => values.get(key) ?? null };
    try {
        const discardedId = gameEntry(games[2]).id;
        values.set('discarded:2026-27', JSON.stringify([discardedId, discardedId, null, 3, 'team:Duke']));
        const discarded = readDiscardedFilms('discarded:2026-27');
        assert.deepEqual(discarded, [discardedId]);
        const entries = { [gameEntry(games[0]).id]: gameEntry(games[0]) };
        const visible = availableFilm(games, entries, discarded).slice(0, 8);
        assert.deepEqual(visible, [games[1], ...games.slice(3)]);
        assert.equal(Object.keys(entries).length, 1);
        assert.deepEqual(readDiscardedFilms('discarded:2025-26'), []);
        // Canonical IDs or reversed home/away listings cannot revive a discard.
        assert.deepEqual(availableFilm([{ ...games[2], gameid: 'canonical', away_team: 'Duke', home_team: 'Team 2' }], {}, discarded), []);
        values.set('broken', '{no');
        values.set('wrong-shape', '{}');
        assert.deepEqual(readDiscardedFilms('broken'), []);
        assert.deepEqual(readDiscardedFilms('wrong-shape'), []);
    } finally { delete globalThis.localStorage; }
});

test('film only includes games with both teams in the KenPom top 150', async () => {
    const { availableFilm } = await import('../src/lib/marchNotebook.js');
    const game = (away, home) => ({ date: '2026-11-04', away_team: `A${away}`, home_team: `H${home}`, away_kenpom_rank: away, home_kenpom_rank: home });
    const qualifying = [game(1, 150), game(40, 99)];
    const outside = [game(151, 10), game(10, 200), game(null, 10), { ...game(10, 10), home_kenpom_rank: undefined }];
    assert.deepEqual(availableFilm([...outside, ...qualifying], {}), qualifying);
});

test('notebook search ignores case, punctuation and accents and checks both teams in a game', async () => {
    const { notebookEntryMatches, matchesNotebookSearch } = await import('../src/lib/marchNotebook.js');
    const team = teamEntry({ team: "St. John's (NY)", conference: 'Big East' });
    assert.ok(notebookEntryMatches(team, 'st johns'));
    assert.ok(notebookEntryMatches(team, 'BIG east'));
    assert.ok(!notebookEntryMatches(team, 'duke'));
    const game = gameEntry({ date: '2026-11-04', away_team: 'VCU', home_team: 'Duke' });
    assert.ok(notebookEntryMatches(game, 'duke'));
    assert.ok(notebookEntryMatches(game, 'vcu'));
    assert.ok(notebookEntryMatches(game, '   '));
    assert.ok(matchesNotebookSearch('san jose', 'San José State'));
});

test("Film room search includes unranked matchups and excludes saved, watched and discarded games", async () => {
    const { availableFilm, gameId } = await import("../src/lib/marchNotebook.js");
    const games = ["Auburn", "Cal Poly", "Tennessee Tech", "Northern Illinois"].map(home_team => ({
        date: "2026-12-12", away_team: "Arizona", home_team, away_kenpom_rank: 7, home_kenpom_rank: 250,
    }));
    const entries = { [gameId(games[0])]: { watched: false }, [gameId(games[1])]: { watched: true } };
    assert.deepEqual(availableFilm(games, entries, [gameId(games[2])], { curated: false }), [games[3]]);
    assert.deepEqual(availableFilm(games, entries, [gameId(games[2])]), []);
});
