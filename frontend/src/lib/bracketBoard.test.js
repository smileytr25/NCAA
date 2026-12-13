import { test } from "node:test";
import assert from "node:assert/strict";
import { readBracket } from "./bracketBoard.js";

test("missing simulation odds leave the rest of the desktop forecast usable", async () => {
    const response = new Response(String.raw`{"team":"A \"NaN\" B","odds":[NaN,0,0.345,null],"champion":NaN}`);
    assert.deepEqual(await readBracket(response), {team:'A "NaN" B', odds:[null,0,.345,null], champion:null});
});

test("desktop forecast keeps valid JSON intact and rejects unrelated corruption", async () => {
    const valid = {games:[{winner:{team:"Michigan"}, win_prob:.68}]};
    assert.deepEqual(await readBracket(new Response(JSON.stringify(valid))),valid);
    await assert.rejects(readBracket(new Response('{"games":oops}')),SyntaxError);
});
