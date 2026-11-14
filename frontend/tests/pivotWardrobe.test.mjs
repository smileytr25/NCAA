// Pivot's 3D wardrobe: every school has a hand-built look that builds cleanly.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ab from "../src/components/companion/pivot3d/looks/a-b.js";
import cf from "../src/components/companion/pivot3d/looks/c-f.js";
import gl from "../src/components/companion/pivot3d/looks/g-l.js";
import mn from "../src/components/companion/pivot3d/looks/m-n.js";
import os from "../src/components/companion/pivot3d/looks/o-s.js";
import tz from "../src/components/companion/pivot3d/looks/t-z.js";
import { KIT, buildPart } from "../src/components/companion/pivot3d/kit/index.js";

const files = [ab, cf, gl, mn, os, tz];
const LOOKS = Object.assign({}, ...files);
const teams = JSON.parse(readFileSync(new URL("../src/data/teamThemes.json", import.meta.url))).teams;
const ALL_RIDES = new Set(["horse", "camel", "wagon", "locomotive", "steamboat", "boat", "surfboard", "skateboard", "rocket", "biplane", "blimp", "balloon", "cloud", "tornado", "race_car", "motorcycle", "tractor", "dog_sled", "unicycle", "streetcar"]);
// Nicknames naming Native peoples or religious figures: fan gear only, no costume.
const RESPECT = new Set(["Seminoles", "Braves", "Utes", "Chippewas", "Fighting Illini", "Tribe", "Warriors", "Rainbow Warriors", "Aztecs", "Fighting Irish", "Ragin' Cajuns", "Quakers", "Friars", "Saints", "Crusaders", "Gaels", "Dons", "Toreros", "Matadors", "Vaqueros", "Gauchos", "Rebels", "Colonels", "Tommies", "Bonnies"]);
// Schools whose official mascot is an animal unrelated to the nickname's identity.
const OFFICIAL_ANIMAL = {
    71: ["wings", "horns"],                       // Bradley: Kaboom! the gargoyle
    145: ["fin"],                                 // Ole Miss: Tony the Landshark
    254: ["crest", "beak", "wings"],              // Utah: Swoop the red-tailed hawk
    2900: ["ears", "whiskers"],                   // St. Thomas: Tommie the Tomcat
    2729: ["crest", "beak", "wings"],              // William & Mary: the Griffin
};
const COSTUME = new Set(["ears", "horns", "muzzle", "beak", "crest", "mane", "tail", "wings", "markings", "plumage", "fin", "shell", "stinger", "antennae", "frogEyes", "hump", "bisonHump", "beard", "mustache"]);

test("every school has exactly one look", () => {
    const seen = files.flatMap((f) => Object.keys(f));
    assert.equal(seen.length, new Set(seen).size, "a school appears in two files");
    assert.deepEqual(new Set(Object.keys(LOOKS)), new Set(teams.map((t) => t.id)));
});

test("every look tells its story and uses real kit parts", () => {
    for (const [id, look] of Object.entries(LOOKS)) {
        assert.ok(look.story?.length > 10, `${id} needs a story`);
        assert.ok(look.parts.length >= 2, `${id} needs at least two pieces`);
        for (const part of look.parts) assert.ok(KIT[part.kind], `${id}: unknown part ${part.kind}`);
        assert.ok(look.parts.filter((p) => ALL_RIDES.has(p.kind)).length <= 1, `${id}: one ride at most`);
    }
});

test("no two schools wear the same outfit", () => {
    const strip = ({ label, ...rest }) => JSON.stringify(rest);
    const sig = (look) => JSON.stringify(look.parts.map(strip).sort()) + JSON.stringify(look.colors || {});
    const seen = new Map();
    for (const [id, look] of Object.entries(LOOKS)) {
        const team = teams.find((t) => t.id === id);
        const key = sig(look) + team.primary + team.secondary;
        assert.ok(!seen.has(key), `${id} duplicates ${seen.get(key)}`);
        seen.set(key, id);
    }
});

test("identity nicknames get fan gear, not costumes", () => {
    for (const team of teams.filter((t) => RESPECT.has(t.nickname))) {
        const costume = LOOKS[team.id].parts.filter((p) => COSTUME.has(p.kind) && !(OFFICIAL_ANIMAL[team.id] || []).includes(p.kind));
        assert.deepEqual(costume.map((p) => p.kind), [], `${team.name} ${team.nickname}`);
    }
});

test("every part builds into 3D geometry", () => {
    const warn = console.warn; console.warn = () => { throw new Error("warning while building"); };
    try {
        for (const [id, look] of Object.entries(LOOKS)) for (const spec of look.parts) {
            const part = buildPart(spec, { p: "#336699", s: "#ffcc00", t: "#99bbdd", ...look.colors });
            assert.ok(part?.object?.isObject3D, `${id} ${spec.kind}`);
        }
    } finally { console.warn = warn; }
});
