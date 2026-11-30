import test from "node:test";
import assert from "node:assert/strict";

globalThis.window = globalThis;
const { checkMac, hasNative, macPrompt, nativeNotebook, nativeWatch } = await import("./native.js");

test("what each Mac state tells you to do", () => {
    assert.match(macPrompt("closed").title, /Open Courtside/);
    assert.match(macPrompt("off").title, /Turn on your Mac/);
    assert.match(macPrompt("unknown").title, /find your Mac/);
});

test("the bridge answers through a page callback", async () => {
    const asked = [];
    globalThis.CourtsideNative = {
        checkMac: (callback) => setTimeout(() => globalThis[callback](JSON.stringify({ state: "closed" })), 5),
        watch: (body, callback) => { asked.push(JSON.parse(body)); setTimeout(() => globalThis[callback](JSON.stringify({ state: "playing" })), 5); },
        notebook: () => JSON.stringify({ season: "2026-27", entries: { a: { kind: "game" } }, updated_at: "2026-11-28T20:00:00Z" }),
    };
    assert.equal(hasNative(), true);
    assert.equal(await checkMac(), "closed");
    assert.deepEqual(await nativeWatch({ gameid: "g" }), { state: "playing" });
    assert.deepEqual(asked, [{ gameid: "g" }]);
    assert.equal(nativeNotebook().season, "2026-27");
    assert.equal(Object.keys(globalThis).filter((key) => key.startsWith("__courtside")).length, 0);  // Callbacks clean up.
    globalThis.CourtsideNative = { notebook: () => "not json", checkMac: () => { throw new Error("gone"); } };
    assert.equal(nativeNotebook(), null);
    assert.equal(await checkMac(), "unknown");
    delete globalThis.CourtsideNative;
    assert.equal(hasNative(), false);
});
