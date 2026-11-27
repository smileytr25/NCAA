import test from "node:test";
import assert from "node:assert/strict";
import { gameSearchQuery, readStreamingServices, streamingLinks } from "./streaming.js";

const game = { away_team: "Duke", home_team: "North Carolina", watch: { broadcasts: [{ name: "ESPN", type: "TV" }] } };

test("links only the selected services that carry a listed network", () => {
    const links = streamingLinks(game, ["youtube_tv", "peacock"]);
    assert.deepEqual(links.map((link) => link.id), ["youtube_tv"]);
    assert.equal(links[0].url, "https://tv.youtube.com/search/Duke%20vs%20North%20Carolina");
});

test("streaming-only listings go to their own service", () => {
    const espnPlus = { ...game, watch: { broadcasts: [{ name: "ESPN+", type: "Streaming" }] } };
    assert.deepEqual(streamingLinks(espnPlus, ["youtube_tv", "espn"]).map((link) => link.id), ["espn"]);
});

test("no listing or no services means no buttons", () => {
    assert.deepEqual(streamingLinks({ ...game, watch: null }, ["youtube_tv"]), []);
    assert.deepEqual(streamingLinks(game, []), []);
});

test("search query names both teams", () => {
    assert.equal(gameSearchQuery(game), "Duke vs North Carolina");
});

test("saved selection drops unknown ids and survives bad storage", () => {
    assert.deepEqual(readStreamingServices({ getItem: () => '["youtube_tv","gone"]' }), ["youtube_tv"]);
    assert.deepEqual(readStreamingServices({ getItem: () => "{bad" }), []);
});

test("YouTube TV drops out once its recording would have expired", () => {
    const old = { ...game, date: "2025-01-10" };
    assert.deepEqual(streamingLinks(old, ["youtube_tv", "espn"], Date.parse("2026-11-26")).map((link) => link.id), ["espn"]);
    assert.deepEqual(streamingLinks(old, ["youtube_tv"], Date.parse("2025-03-01")).map((link) => link.id), ["youtube_tv"]);
});
