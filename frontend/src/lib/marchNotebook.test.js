// Run with `npm test` (Node's built-in test runner; no extra framework).
import { test } from "node:test";
import assert from "node:assert/strict";
import { applyTvChoices, attachAssessment, watchedGames, gameId, refreshNotebook, saveAssessmentToNotebook, storedSeasons, updateNotebookEntry } from "./marchNotebook.js";

const game = { gameid: "g1", date: "2026-11-10", away_team: "Away U", home_team: "Home State" };
const record = { job_id: "j1", headline: "Home State won", ai_generated: true, team_assessments: [] };

function storage(initial = {}) {
    const data = new Map(Object.entries(initial));
    return { getItem: (key) => (data.has(key) ? data.get(key) : null), setItem: (key, value) => data.set(key, value), data };
}

test("attaching keeps handwritten notes, confidence, watched status and team notes", () => {
    const id = gameId(game);
    const entries = { [id]: { id, kind: "game", title: "Away U vs Home State", notes: "mine", confidence: "Matchup dependent",
        watched: true, team_notes: { "Away U": "zone looks", "Home State": "" }, study_prompts: [{ id: "p" }] } };
    const next = attachAssessment(entries, game, record);
    assert.deepEqual({ ...next[id], ai_assessment: undefined }, { ...entries[id], ai_assessment: undefined });
    assert.equal(next[id].ai_assessment.job_id, "j1");
});

test("a missing game gets a fresh entry with empty personal notes", () => {
    const next = attachAssessment({}, game, record);
    const entry = next[gameId(game)];
    assert.equal(entry.notes, "");
    assert.equal(entry.watched, false);
    assert.deepEqual(entry.team_notes, { "Away U": "", "Home State": "" });
});

test("saving preserves unrelated entries and refuses corrupt storage", () => {
    const key = "courtside-march-notebook:2026-27";
    const store = storage({ [key]: JSON.stringify({ "team:X": { kind: "team", title: "X", notes: "keep" } }) });
    assert.equal(saveAssessmentToNotebook("2026-27", game, record, store).ok, true);
    const saved = JSON.parse(store.data.get(key));
    assert.equal(saved["team:X"].notes, "keep");
    assert.equal(saved[gameId(game)].ai_assessment.job_id, "j1");
    const broken = storage({ [key]: "{not json" });
    assert.equal(saveAssessmentToNotebook("2026-27", game, record, broken).ok, false);
    assert.equal(broken.data.get(key), "{not json");
});

test("watched games keep their record through refresh and removal of an old assessment", () => {
    const id = gameId(game);
    let entries = attachAssessment({}, game, record);
    assert.equal(watchedGames(entries).length, 0);
    entries = updateNotebookEntry(entries, id, { watched: true });
    assert.deepEqual(watchedGames(entries).map((entry) => entry.id), [id]);
    const refreshed = refreshNotebook(entries, [{ ...game, brief: { summary: "new" } }]);
    assert.equal(refreshed[id].ai_assessment.job_id, "j1");
    const removed = JSON.parse(JSON.stringify(updateNotebookEntry(entries, id, { ai_assessment: undefined })));
    assert.equal(removed[id].ai_assessment, undefined);
    assert.equal(removed[id].watched, true);
});

test("the seasons with a saved notebook in this browser", () => {
    const keys = ["courtside-march-notebook:2026-27", "courtside-march-discarded:2026-27", "other", "courtside-march-notebook:2025-26", "courtside-march-notebook:bad"];
    const storage = { length: keys.length, key: (i) => keys[i] };
    assert.deepEqual(storedSeasons(storage), ["2025-26", "2026-27"]);
});

test("the TV's choices join this browser's notebook without replacing anything", () => {
    const mine = { "game:1": { id: "game:1", kind: "game", notes: "mine" } };
    const { entries, discarded } = applyTvChoices(mine, ["game:9"], [
        { action: "save", entry: { id: "game:1", kind: "game", notes: "" } },
        { action: "save", entry: { id: "game:2", kind: "game" } },
        { action: "discard", id: "game:9" },
        { action: "discard", id: "game:3" },
    ]);
    assert.equal(entries["game:1"].notes, "mine");
    assert.ok(entries["game:2"]);
    assert.deepEqual(discarded, ["game:9", "game:3"]);
});

test("the TV can move a saved game to Watched and back, keeping your notes", () => {
    const mine = { "game:1": { id: "game:1", kind: "game", notes: "mine", watched: false } };
    const watched = applyTvChoices(mine, [], [{ action: "watched", id: "game:1", watched: true, at: "2026-11-29T04:00:00+00:00" }]).entries["game:1"];
    assert.equal(watched.watched, true);
    assert.equal(watched.watched_at, "2026-11-29T04:00:00+00:00");
    assert.equal(watched.notes, "mine");
    const back = applyTvChoices({ "game:1": watched }, [], [{ action: "watched", id: "game:1", watched: false }]).entries["game:1"];
    assert.equal(back.watched, false);
    assert.equal("watched_at" in back, false);
    assert.deepEqual(applyTvChoices({}, [], [{ action: "watched", id: "game:2", watched: true }]).entries, {});  // Not saved here: nothing to mark.
});
