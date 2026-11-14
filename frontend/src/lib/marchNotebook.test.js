// Run with `npm test` (Node's built-in test runner; no extra framework).
import { test } from "node:test";
import assert from "node:assert/strict";
import { aggregateTeamNotes, attachAssessment, gameId, refreshNotebook, saveAssessmentToNotebook, updateNotebookEntry } from "./marchNotebook.js";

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

test("studied games expose the assessment under both teams; refresh and removal behave", () => {
    const id = gameId(game);
    let entries = attachAssessment({}, game, record);
    assert.equal(aggregateTeamNotes(entries).length, 0);
    entries = updateNotebookEntry(entries, id, { watched: true });
    const teams = aggregateTeamNotes(entries);
    assert.deepEqual(teams.map((row) => row.team), ["Away U", "Home State"]);
    assert.ok(teams.every((row) => row.games[0].aiAssessment.job_id === "j1"));
    const refreshed = refreshNotebook(entries, [{ ...game, brief: { summary: "new" } }]);
    assert.equal(refreshed[id].ai_assessment.job_id, "j1");
    const removed = JSON.parse(JSON.stringify(updateNotebookEntry(entries, id, { ai_assessment: undefined })));
    assert.equal(removed[id].ai_assessment, undefined);
    assert.equal(removed[id].watched, true);
});
