import test from "node:test";
import assert from "node:assert/strict";
import { pickNext, tooFar } from "./tvRemote.js";

const box = (left, top, width = 100, height = 40, name = `${left},${top}`) =>
    ({ name, rect: { left, top, width, height, right: left + width, bottom: top + height } });

test("down picks the control straight below over a nearer one off to the side", () => {
    const from = box(100, 100).rect;
    const below = box(100, 220, 100, 40, "below");
    const diagonal = box(400, 160, 100, 40, "diagonal");
    assert.equal(pickNext(from, [diagonal, below], "down").name, "below");
});

test("right walks along a row of tabs", () => {
    const tabs = [box(0, 0, 80, 30, "a"), box(90, 0, 80, 30, "b"), box(180, 0, 80, 30, "c")];
    assert.equal(pickNext(tabs[0].rect, tabs.slice(1), "right").name, "b");
    assert.equal(pickNext(tabs[2].rect, tabs.slice(0, 2), "left").name, "b");
});

test("nothing that way gives null", () => {
    assert.equal(pickNext(box(0, 0).rect, [box(0, 200)], "up"), null);
    assert.equal(pickNext(box(0, 0).rect, [box(0, 200)], "left"), null);
});

test("a wide control below still counts as straight below", () => {
    const from = box(300, 0, 60, 30).rect;
    const wide = box(0, 120, 900, 60, "wide");
    const near = box(700, 50, 60, 30, "near-side");
    assert.equal(pickNext(from, [near, wide], "down").name, "wide");
});

test("a control more than a screen away is scrolled toward, not jumped to", () => {
    assert.equal(tooFar(box(0, 2000).rect, "down", 1000), true);
    assert.equal(tooFar(box(0, 1200).rect, "down", 1000), false);
    assert.equal(tooFar(box(0, -900).rect, "up", 1000), true);
    assert.equal(tooFar(box(2000, 0).rect, "right", 1000), false);
});

test("left goes to what lines up with it (the menu), not diagonally into the row below", () => {
    const button = box(400, 250, 120, 50).rect;
    const tileBelowLeft = box(90, 330, 260, 130, "tile");
    const menu = box(10, 235, 44, 44, "menu");
    assert.equal(pickNext(button, [tileBelowLeft, menu], "left").name, "menu");
    // With nothing in line, it still moves diagonally.
    assert.equal(pickNext(button, [tileBelowLeft], "left").name, "tile");
});
