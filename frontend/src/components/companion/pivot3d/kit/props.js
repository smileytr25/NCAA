// Things Pivot holds. Each prop is modeled in 3D with its grip at the origin
// of the hand socket (+Y up, +Z toward the viewer), so it turns, hops, and
// foreshortens with his arm instead of floating as a flat sticker.
import * as THREE from "three";
import { DEG, V, at, capsule, cone, cyl, extrude, extrudeShape, group, lathe, leafShape, mat, mesh, rbox, sphere, starPoints, taperTube, torus, tube } from "../geo.js";
import { named } from "./colors.js";
import { pattern } from "./patterns.js";

const M = (color, opts) => mat("Part", named(color), { rough: 0.6, ...opts });
const BRASS = () => mat("Brass", named("brass"), { rough: 0.22, metal: 0.95 });
const SILVER = () => mat("Silver", named("silver"), { rough: 0.2, metal: 0.95 });
const WOOD = (color = "wood") => mat("Wood", named(color), { rough: 0.75 });

// Cartoon scale: small things are enlarged most so they read at 50px.
const SMALL = new Set(["fruit", "corn", "potato", "cheese", "grapes", "pineapple", "nut", "snowball", "crawfish", "crab", "lobster", "fish", "shell_conch", "pretzel", "bbq", "beignet", "pizza", "bagel", "chile", "coffee", "bread", "syrup", "honey_dipper", "flower", "cactus", "cowbell", "handbell", "lantern", "whistle", "compass", "horseshoe", "binoculars", "camera", "bone", "gavel", "hourglass", "boxing_glove", "rubber_tire", "microphone", "wrench", "quill", "books", "scroll", "clipboard", "spyglass", "gold_pan", "star_wand", "boomerang", "lightning_bolt", "sparkler", "torch", "hammer"]);
const LARGE = new Set(["flag", "lance", "trident", "pitchfork", "oar", "kite", "mace", "parasol", "umbrella", "hockey_stick", "fishing_rod", "shovel", "lasso"]);
const propScale = (kind) => (SMALL.has(kind) ? 1.9 : LARGE.has(kind) ? 1.15 : 1.5);

/** Hand a prop to Pivot: which hand, plus an optional idle animation. */
function held(spec, object, tick, extra = {}) {
    object.name = `Prop_${spec.kind}`;
    const holder = group(null, object);
    holder.scale.setScalar((spec.size ?? 1) * propScale(spec.kind));
    return { object: holder, socket: spec.hand === "B" ? "Socket_Hand_B" : "Socket_Hand_A", tick, ...extra };
}
const bob = (o, k = 1) => (dt, t, state) => { o.rotation.z = Math.sin(t * (state?.moving ? 8 : 2)) * 0.08 * k; };

// ------------------------------------------------------------------ brass & band
function bell(r0, r1, len, seg = 32) {
    const prof = [];
    for (let i = 0; i <= 14; i += 1) { const t = i / 14; prof.push([r0 + (r1 - r0) * Math.pow(t, 3.2), t * len]); }
    prof.push([r1 + 0.01, len], [r1 - 0.01, len - 0.005]);
    const g = lathe(prof, seg);
    return g;
}

export function trumpet(spec) {
    const b = BRASS();
    const g = group();
    const bellM = mesh(bell(0.035, 0.2, 0.62), b); bellM.rotation.x = Math.PI / 2; bellM.position.set(0, 0.12, 0.05);
    g.add(bellM);
    g.add(mesh(tube([[0, 0.12, 0.05], [0, 0.12, -0.25], [0, 0.0, -0.32], [0, -0.04, -0.15], [0, -0.04, 0.12], [0, 0.06, 0.2], [0.0, 0.12, 0.05]], 0.028, { segments: 40, radial: 8, tension: 0.4 }), b));
    for (let i = 0; i < 3; i += 1) {
        g.add(at(mesh(cyl(0.04, 0.04, 0.22, 14), b), [0, 0.04, -0.06 + i * 0.07]));
        g.add(at(mesh(cyl(0.03, 0.03, 0.04, 12), M("cream", { rough: 0.3 })), [0, 0.18, -0.06 + i * 0.07]));
    }
    g.add(mesh(tube([[0, 0.12, -0.25], [0, 0.12, -0.45]], 0.02, { segments: 6 }), b), at(mesh(cone(0.04, 0.08, 12), b), [0, 0.12, -0.48], [-90, 0, 0]));
    g.rotation.set(-0.35, -0.25, 0);
    g.position.set(-0.05, 0.08, 0.12);
    if (spec.banner) { const f = mesh(rbox(0.3, 0.22, 0.01, 0.01), M(spec.banner)); f.position.set(0, -0.08, 0.32); g.add(f); }
    return held(spec, g, bob(g, 0.6));
}

export function trombone(spec) {
    const b = BRASS();
    const g = group();
    const bellM = mesh(bell(0.03, 0.2, 0.5), b); bellM.rotation.x = Math.PI / 2; bellM.position.set(0.1, 0.12, 0.1);
    g.add(bellM);
    g.add(mesh(tube([[0.1, 0.12, 0.1], [0.1, 0.12, -0.35], [0.0, 0.12, -0.45], [-0.1, 0.12, -0.35], [-0.1, 0.12, 0.2]], 0.022, { segments: 40, radial: 8 }), b));
    for (const x of [0.04, -0.04]) g.add(mesh(tube([[x, 0.0, -0.1], [x, 0.0, 0.85]], 0.018, { segments: 4, radial: 8 }), b));
    g.add(mesh(torus(0.04, 0.018, 8, 16, Math.PI), b).translateZ(0.85).rotateX(Math.PI / 2));
    g.rotation.set(-0.3, -0.2, 0);
    return held(spec, g, bob(g, 0.5));
}

export function sousaphone(spec, c) { // worn around the body: the HBCU marching-band icon
    const b = BRASS();
    const g = group("Sousaphone");
    g.add(at(mesh(torus(1.12, 0.07, 10, 48, Math.PI * 1.6), b), [0, -0.2, 0], [80, 0, 100]));
    const bellG = group();
    bellG.add(mesh(bell(0.08, 0.72, 0.9, 40), b));
    if (spec.cover !== false) bellG.add(at(mesh(cyl(0.72, 0.72, 0.02, 40), M(c(spec.cover, "p"), { rough: 0.8 })), [0, 0.9, 0]));
    bellG.rotation.set(Math.PI / 2 - 0.35, 0, 0.25);
    bellG.position.set(-1.05, 1.15, -0.25);
    g.add(bellG);
    g.add(mesh(tube([[0.9, -0.5, 0.4], [0.3, -0.2, -1.0], [-1.1, 0.4, -0.7], [-1.05, 1.15, -0.25]], 0.07, { segments: 30 }), b));
    for (let i = 0; i < 4; i += 1) g.add(at(mesh(cyl(0.05, 0.05, 0.28, 12), b), [0.9, -0.4, 0.2 + i * 0.08]));
    return { object: g, socket: "Socket_Body", tick: (dt, t, state) => { bellG.rotation.z = Math.sin(t * (state?.moving ? 8 : 2)) * 0.06; } };
}

export function snare_drum(spec, c) {
    const g = group("SnareDrum");
    const shell = M(c(spec.color, "p"), { rough: 0.35, metal: 0.2 });
    g.add(at(mesh(cyl(0.48, 0.48, 0.32, 32), shell), [0, 0, 0]));
    for (const y of [0.17, -0.17]) g.add(at(mesh(torus(0.48, 0.03, 8, 32), SILVER()), [0, y, 0], [90, 0, 0]));
    g.add(at(mesh(cyl(0.47, 0.47, 0.01, 32), M("white", { rough: 0.9 })), [0, 0.18, 0]));
    for (let i = 0; i < 8; i += 1) { const a = i * Math.PI / 4; g.add(mesh(tube([[Math.sin(a) * 0.49, 0.16, Math.cos(a) * 0.49], [Math.sin(a + 0.4) * 0.49, -0.16, Math.cos(a + 0.4) * 0.49]], 0.012, { segments: 2, radial: 4 }), SILVER())); }
    g.position.set(0, -0.72, 0.85);
    g.rotation.x = 0.35;
    const sticks = [1, -1].map(() => at(mesh(taperTube([[0, 0, 0], [0, 0.32, 0.18]], 0.025, 0.012), WOOD("#e6c48f")), [0, 0, 0]));
    return {
        object: g, socket: "Socket_Body",
        extraHands: { A: sticks[0], B: sticks[1] },
        tick: (dt, t, state) => sticks.forEach((st, i) => { st.rotation.x = -0.4 + Math.max(0, Math.sin(t * (state?.moving ? 14 : 6) + i * Math.PI)) * 0.8; }),
    };
}

export function bass_drum(spec, c) {
    const g = group("BassDrum");
    g.add(at(mesh(cyl(0.78, 0.78, 0.5, 40), M(c(spec.color, "p"), { rough: 0.4 })), [0, 0, 0], [90, 0, 90]));
    for (const x of [0.26, -0.26]) { g.add(at(mesh(torus(0.78, 0.04, 8, 40), M(c(spec.rim, "s"))), [x, 0, 0], [0, 90, 0])); g.add(at(mesh(cyl(0.76, 0.76, 0.01, 40), M("white", { rough: 0.9 })), [x * 1.02, 0, 0], [0, 0, 90])); }
    g.position.set(0, -0.4, 1.1);
    const mallet = group(null, mesh(tube([[0, 0, 0], [0, 0.35, 0.1]], 0.02), WOOD()), at(mesh(sphere(0.09, 12, 10), M("white", { rough: 1 })), [0, 0.38, 0.11]));
    return { object: g, socket: "Socket_Body", extraHands: { A: mallet }, tick: (dt, t) => { mallet.rotation.z = Math.sin(t * 6) * 0.5; } };
}

export function cymbals(spec) {
    const disc = () => { const d = mesh(lathe([[0.001, 0.05], [0.06, 0.05], [0.08, 0.02], [0.4, -0.02], [0.4, -0.03], [0.08, 0.01], [0.001, 0.03]], 36), BRASS()); d.rotation.z = Math.PI / 2; return d; };
    const a = disc(), b = disc();
    return { ...held({ ...spec, hand: "A" }, a, (dt, t) => { a.rotation.y = Math.sin(t * 4) * 0.3; }), extraHands: { B: b } };
}

export function mace(spec, c) { // drum major's mace
    const g = group();
    g.add(mesh(cyl(0.025, 0.025, 1.7, 10), M(c(spec.staff, "black"), { rough: 0.3 })));
    g.add(at(mesh(lathe([[0.001, 0], [0.12, 0.02], [0.15, 0.12], [0.1, 0.24], [0.04, 0.28], [0.06, 0.34], [0.001, 0.4]], 24), BRASS()), [0, 0.85, 0]));
    g.add(at(mesh(cone(0.03, 0.1, 8), BRASS()), [0, -0.9, 0], [180, 0, 0]));
    for (let i = 0; i < 3; i += 1) g.add(mesh(tube(Array.from({ length: 12 }, (_, k) => { const t = k / 11; return [Math.sin(t * 9 + i * 2) * 0.04, 0.8 - t * 1.4, Math.cos(t * 9 + i * 2) * 0.04]; }), 0.012, { segments: 40, radial: 4 }), M(c(i === 1 ? spec.cord2 ?? "s" : spec.cord ?? "p"))));
    g.position.y = 0.1;
    return held(spec, g, (dt, t, state) => { g.rotation.z = state?.moving ? Math.sin(t * 4) * 0.5 : 0.15; });
}

export function baton(spec) {
    const g = group(null, mesh(cyl(0.02, 0.02, 0.9, 8), SILVER()), at(mesh(sphere(0.06, 10, 8), M("white")), [0, 0.45, 0]), at(mesh(sphere(0.04, 10, 8), M("white")), [0, -0.45, 0]));
    g.rotation.x = Math.PI / 2;
    const spin = group(null, g);
    return held(spec, spin, (dt, t) => { spin.rotation.z = t * 9; });
}

export function saxophone(spec) {
    const b = BRASS();
    const g = group();
    const path = [[0, 0.62, -0.1], [0, 0.45, 0.0], [0, 0.0, 0.04], [0, -0.32, 0.06], [0, -0.42, 0.16], [0, -0.3, 0.26], [0, -0.05, 0.3]];
    g.add(mesh(taperTube(path, 0.035, 0.1, { segments: 48, radial: 16 }), b));
    const bl = mesh(bell(0.1, 0.18, 0.14), b); bl.position.set(0, -0.05, 0.3); bl.rotation.x = -0.25; g.add(bl);
    for (let i = 0; i < 6; i += 1) g.add(at(mesh(cyl(0.035, 0.035, 0.015, 12), M("cream", { rough: 0.3 })), [0, 0.32 - i * 0.1, 0.06], [90, 0, 0]));
    g.add(mesh(tube([[0, 0.62, -0.1], [0, 0.7, -0.22]], 0.015), M("ink")));
    g.rotation.set(0.15, 0.4, 0.15);
    return held(spec, g, bob(g, 0.5));
}

export function clarinet(spec) {
    const g = group(null, mesh(lathe([[0.03, 0], [0.03, 0.62], [0.06, 0.66], [0.08, 0.74], [0.075, 0.75], [0.001, 0.75]], 16), M("ink", { rough: 0.25 })));
    for (let i = 0; i < 5; i += 1) g.add(at(mesh(torus(0.033, 0.006, 4, 12), SILVER()), [0, 0.12 + i * 0.1, 0], [90, 0, 0]));
    g.rotation.x = Math.PI - 0.5;
    g.position.y = 0.3;
    return held(spec, g, bob(g, 0.4));
}

// ------------------------------------------------------------------ strings & folk
function guitarBody(scale = 1, waist = 0.72) {
    const s = new THREE.Shape();
    const r1 = 0.3 * scale, r2 = 0.24 * scale, y1 = -0.12 * scale, y2 = 0.26 * scale;
    s.absarc(0, y1, r1, Math.PI * 0.25, Math.PI * 2.75 - Math.PI * 0.0, false);
    const shape = new THREE.Shape();
    shape.moveTo(0, y1 - r1);
    shape.bezierCurveTo(r1 * 1.3, y1 - r1, r1 * 1.2, y1 + r1 * 0.7, r2 * waist, (y1 + y2) / 2 + 0.06 * scale);
    shape.bezierCurveTo(r2 * 1.2, y2 - r2 * 0.4, r2 * 1.1, y2 + r2, 0, y2 + r2);
    shape.bezierCurveTo(-r2 * 1.1, y2 + r2, -r2 * 1.2, y2 - r2 * 0.4, -r2 * waist, (y1 + y2) / 2 + 0.06 * scale);
    shape.bezierCurveTo(-r1 * 1.2, y1 + r1 * 0.7, -r1 * 1.3, y1 - r1, 0, y1 - r1);
    return shape;
}

export function guitar(spec, c) {
    const g = group();
    const wood = WOOD(c(spec.color, spec.electric ? "p" : "#c98b45"));
    g.add(mesh(extrudeShape(guitarBody(spec.electric ? 0.85 : 1), spec.electric ? 0.08 : 0.16, 0.025), spec.electric ? M(c(spec.color, "p"), { rough: 0.25 }) : wood));
    if (!spec.electric) g.add(at(mesh(cyl(0.08, 0.08, 0.01, 24), M("#2a1a0e")), [0, 0.18, 0.09], [90, 0, 0]));
    else g.add(at(mesh(rbox(0.22, 0.3, 0.02, 0.04), M("white", { rough: 0.3 })), [0, 0.0, 0.05]));
    g.add(at(mesh(rbox(0.07, 0.75, 0.05, 0.02), WOOD("#5a3a1c")), [0, 0.72, 0.03]));
    g.add(at(mesh(rbox(0.13, 0.2, 0.04, 0.03), WOOD("#3a2414")), [0, 1.17, 0.02], [-12, 0, 0]));
    g.add(at(mesh(rbox(0.16, 0.04, 0.03, 0.01), M("ink")), [0, -0.18, 0.1]));
    for (let i = 0; i < 6; i += 1) g.add(mesh(tube([[-0.025 + i * 0.01, -0.18, 0.11], [-0.025 + i * 0.01, 1.08, 0.065]], 0.0025, { segments: 2, radial: 3 }), SILVER()));
    g.rotation.set(0.1, -0.2, 0.75);
    g.position.set(-0.35, 0.05, 0.4);
    g.scale.setScalar(0.85);
    return held(spec, g, (dt, t, state) => { g.rotation.z = 0.75 + Math.sin(t * (state?.moving ? 8 : 2.2)) * 0.05; });
}

export function banjo(spec) {
    const g = group(at(mesh(cyl(0.3, 0.3, 0.08, 32), WOOD("#8a5a2b")), [0, 0, 0], [90, 0, 0]));
    g.add(at(mesh(cyl(0.29, 0.29, 0.01, 32), M("#f4ecd8", { rough: 0.8 })), [0, 0, 0.045], [90, 0, 0]));
    g.add(at(mesh(torus(0.3, 0.02, 6, 32), SILVER()), [0, 0, 0.04]));
    g.add(at(mesh(rbox(0.06, 0.95, 0.04, 0.02), WOOD("#4a2e18")), [0, 0.72, 0.02]));
    g.rotation.set(0.1, -0.2, 0.75); g.position.set(-0.3, 0.05, 0.4); g.scale.setScalar(0.85);
    return held(spec, g, bob(g, 0.4));
}

export function fiddle(spec) {
    const g = group(null, mesh(extrudeShape(guitarBody(0.55, 0.55), 0.09, 0.02), WOOD("#a0522d")));
    g.add(at(mesh(rbox(0.04, 0.4, 0.03, 0.01), M("ink")), [0, 0.42, 0.05]));
    g.add(at(mesh(rbox(0.05, 0.12, 0.04, 0.02), WOOD("#5a3a1c")), [0, 0.68, 0.02]));
    g.rotation.set(-0.6, 0.2, -0.4); g.position.set(-0.2, 0.3, 0.2);
    const bow = mesh(tube([[0, 0, 0], [0, 0.75, 0.1]], 0.008), WOOD());
    return { ...held(spec, g, bob(g, 0.3)), extraHands: { B: bow } };
}

export function ukulele(spec) {
    const out = guitar({ ...spec, color: "#d39a5b" }, (v, f) => v ?? f);
    out.object.scale.setScalar(0.62);
    return out;
}

export function accordion(spec, c) { // Cajun/zydeco squeezebox, pumped between both hands
    const g = group("Accordion");
    const bellows = group();
    for (let i = 0; i < 7; i += 1) bellows.add(at(mesh(rbox(0.07, 0.5, 0.36, 0.01), M(i % 2 ? "ink" : c(spec.color, "p"), { rough: 0.6 })), [-0.21 + i * 0.07, 0, 0]));
    const left = at(mesh(rbox(0.16, 0.56, 0.42, 0.04), M(c(spec.body, "red"), { rough: 0.25 })), [-0.36, 0, 0]);
    const right = at(mesh(rbox(0.16, 0.56, 0.42, 0.04), M(c(spec.body, "red"), { rough: 0.25 })), [0.36, 0, 0]);
    for (let i = 0; i < 8; i += 1) right.add(at(mesh(rbox(0.02, 0.05, 0.12, 0.005), M("white")), [0.09, -0.2 + i * 0.055, 0]));
    g.add(bellows, left, right);
    g.position.set(0, -0.62, 1.05);
    return { object: g, socket: "Socket_Body", tick: (dt, t) => { const k = 1 + Math.sin(t * 3) * 0.18; bellows.scale.x = k; left.position.x = -0.36 * k; right.position.x = 0.36 * k; } };
}

export function washboard(spec) { // zydeco frottoir
    const g = group(null, mesh(rbox(0.5, 0.6, 0.03, 0.04), SILVER()));
    for (let i = 0; i < 10; i += 1) g.add(at(mesh(cyl(0.012, 0.012, 0.46, 6), SILVER()), [0, -0.25 + i * 0.055, 0.02], [0, 0, 90]));
    g.position.set(-0.2, 0.0, 0.3); g.rotation.set(-0.2, -0.4, 0.2);
    return held(spec, g, bob(g, 0.4));
}

export function bagpipes(spec, c) {
    const g = group("Bagpipes");
    const tartan = mat("Tartan", "#fff", { rough: 0.9, map: pattern({ type: "plaid", colors: [c(spec.color, "p"), c(spec.color2, "s"), "black"], repeat: [3, 3] }) });
    g.add(at(mesh(sphere(0.42, 20, 14), tartan), [0, 0, 0], [0, 0, 0], [1, 0.8, 0.7]));
    const wood = M("ink", { rough: 0.3 });
    for (const [x, len] of [[0.15, 1.1], [0.0, 0.8], [-0.15, 0.8]]) g.add(at(mesh(cyl(0.025, 0.03, len, 10), wood), [x, len / 2 + 0.1, -0.2], [-12, 0, x * 40]), at(mesh(torus(0.035, 0.012, 4, 10), M("white")), [x + x * len * 0.35, len * 0.95, -0.38], [90, 0, 0]));
    g.add(at(mesh(cyl(0.03, 0.04, 0.6, 10), wood), [0, -0.55, 0.25], [20, 0, 0]));
    for (let i = 0; i < 3; i += 1) g.add(mesh(tube([[0.15 - i * 0.15, 0.6, -0.3], [0.2 - i * 0.2, 1.0, -0.4]], 0.006), M(c(spec.color2, "s"))));
    g.position.set(0.85, 0.0, 0.25);
    g.rotation.y = -0.5;
    return { object: g, socket: "Socket_Body", tick: (dt, t) => { g.children[0].scale.set(1 + Math.sin(t * 2) * 0.03, 0.8, 0.7); } };
}

export function microphone(spec, c) { // a broadcast stick mic with a station flag
    const g = group(null, mesh(cyl(0.035, 0.045, 0.42, 14), M("ink", { rough: 0.3 })), at(mesh(sphere(0.085, 16, 12), mat("Grille", "#ccc", { rough: 0.5, metal: 0.8 })), [0, 0.26, 0]));
    g.add(at(mesh(rbox(0.14, 0.12, 0.14, 0.02), M(c(spec.color, "p"))), [0, 0.12, 0]));
    g.rotation.x = 0.25;
    return held(spec, g, bob(g, 0.4));
}

export function megaphone(spec, c) {
    const g = group(null, mesh(lathe([[0.06, 0], [0.22, 0.62], [0.22, 0.64], [0.05, 0.02]], 32), M(c(spec.color, "p"), { rough: 0.4, side: THREE.DoubleSide })));
    g.add(at(mesh(cyl(0.03, 0.03, 0.18, 8), M(c(spec.handle, "s"))), [0, 0.2, -0.12]));
    if (spec.stripe !== false) g.add(at(mesh(cyl(0.18, 0.18, 0.06, 32, true), M(c(spec.stripe, "s"))), [0, 0.42, 0]));
    g.rotation.x = Math.PI / 2 - 0.2;
    g.position.set(0, 0.05, 0);
    return held(spec, g, bob(g, 0.6));
}

export function pom_poms(spec, c) {
    const pom = (color, color2) => {
        const p = group();
        for (let i = 0; i < 40; i += 1) {
            const dir = V(Math.random() - 0.5, Math.random() - 0.3, Math.random() - 0.5).normalize();
            const strip = mesh(rbox(0.03, 0.34, 0.005, 0.002), M(i % 2 ? color : color2, { rough: 0.4, metal: 0.4 }));
            strip.position.copy(dir.clone().multiplyScalar(0.12));
            strip.quaternion.setFromUnitVectors(V(0, 1, 0), dir);
            p.add(strip);
        }
        return p;
    };
    const a = pom(c(spec.color, "p"), c(spec.color2, "s")), b = pom(c(spec.color, "p"), c(spec.color2, "s"));
    return { ...held({ ...spec, hand: "A" }, a, (dt, t) => { a.rotation.y = t * 3; b.rotation.y = -t * 3; }), extraHands: { B: b } };
}

export function foam_finger(spec, c) {
    const s = new THREE.Shape();
    s.moveTo(-0.22, -0.3); s.lineTo(0.22, -0.3); s.lineTo(0.24, 0.22); s.quadraticCurveTo(0.24, 0.3, 0.16, 0.3); s.lineTo(0.08, 0.3); s.lineTo(0.08, 0.78); s.quadraticCurveTo(0.0, 0.88, -0.08, 0.78); s.lineTo(-0.08, 0.3); s.lineTo(-0.18, 0.3); s.quadraticCurveTo(-0.26, 0.3, -0.24, 0.16);
    const g = group(null, mesh(extrudeShape(s, 0.12, 0.04), M(c(spec.color, "p"), { rough: 0.9 })));
    g.add(at(mesh(extrude(starPoints(5, 0.1, 0.045), 0.02), M(c(spec.color2, "s"))), [0, 0.0, 0.08]));
    g.position.y = 0.05;
    return held(spec, g, (dt, t, state) => { g.rotation.z = Math.sin(t * (state?.moving ? 8 : 3)) * 0.15; });
}

// ------------------------------------------------------------------ flags & cloth
function clothPanel(w, h, segW = 16, segH = 8) { const g = new THREE.PlaneGeometry(w, h, segW, segH); g.translate(w / 2, 0, 0); return g; }

function waveCloth(m, amp = 0.06, speed = 5) {
    const pos = m.geometry.attributes.position;
    const base = Float32Array.from(pos.array);
    return (dt, t, state) => {
        const s = state?.moving ? speed * 1.8 : speed;
        for (let i = 0; i < pos.count; i += 1) { const x = base[i * 3]; pos.setZ(i, Math.sin(x * 7 - t * s) * amp * x * 1.6); }
        pos.needsUpdate = true;
        m.geometry.computeVertexNormals();
    };
}

export function flag(spec, c) {
    const g = group();
    const h = spec.height ?? 1.5;
    g.add(at(mesh(cyl(0.02, 0.02, h, 8), WOOD(spec.pole ?? "silver")), [0, h / 2 - 0.2, 0]));
    g.add(at(mesh(sphere(0.045, 10, 8), mat("Finial", named("gold"), { metal: 0.9, rough: 0.2 })), [0, h - 0.18, 0]));
    const p = spec.pattern || { type: "stripes", colors: [c(spec.color, "p"), c(spec.color2, "s")], repeat: [spec.stripes ?? 1, 1] };
    const map = spec.pattern || spec.stripes ? pattern({ ...p, colors: p.colors || [c(spec.color, "p"), c(spec.color2, "s")] }) : null;
    const cloth = mesh(clothPanel(spec.width ?? 0.8, spec.tall ?? 0.52), map ? mat("Flag", "#fff", { rough: 0.85, side: THREE.DoubleSide, map }) : M(c(spec.color, "p"), { rough: 0.85, side: THREE.DoubleSide }));
    cloth.position.set(0.02, h - 0.48, 0);
    g.add(cloth);
    if (spec.emblem) { const e = mesh(extrude(starPoints(5, 0.12, 0.05), 0.01), M(c(spec.emblem, "s"))); e.position.set(0.3, h - 0.48, 0.02); cloth.add(e); e.position.set(0.32, 0, 0.012); }
    g.rotation.z = -0.12;
    const wave = waveCloth(cloth, 0.07);
    return held(spec, g, (dt, t, state) => { wave(dt, t, state); g.rotation.z = -0.12 + Math.sin(t * 2) * 0.06; });
}

export function pennant(spec, c) {
    const g = group(at(mesh(cyl(0.018, 0.018, 0.9, 8), WOOD()), [0, 0.3, 0]));
    const geo = new THREE.BufferGeometry();
    const rows = 12, verts = [];
    for (let i = 0; i <= rows; i += 1) { const x = (i / rows) * 0.85, hh = 0.2 * (1 - i / rows); verts.push(x, hh, 0, x, -hh, 0); }
    const idx = []; for (let i = 0; i < rows; i += 1) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    geo.setAttribute("position", new THREE.Float32BufferAttribute(verts, 3)); geo.setIndex(idx); geo.computeVertexNormals();
    const cloth = mesh(geo, M(c(spec.color, "p"), { rough: 0.8, side: THREE.DoubleSide }));
    cloth.position.set(0.02, 0.58, 0);
    g.add(cloth);
    g.add(at(mesh(rbox(0.06, 0.4, 0.01, 0.005), M(c(spec.color2, "s"))), [0.05, 0.58, 0.01]));
    const wave = waveCloth(cloth, 0.05, 6);
    return held(spec, g, wave);
}

export function towel(spec, c) { // twirled over the head (Texas A&M's 12th Man, Steelers-style)
    const cloth = mesh(clothPanel(0.5, 0.3, 10, 4), M(c(spec.color, "white"), { rough: 1, side: THREE.DoubleSide }));
    const spin = group(null, cloth);
    spin.position.y = 0.05;
    const wave = waveCloth(cloth, 0.08, 8);
    return held(spec, spin, (dt, t, state) => { wave(dt, t, state); spin.rotation.y = t * (state?.moving || state?.mood === "done" ? 10 : 3); });
}

export function parasol(spec, c) { // New Orleans second-line umbrella
    const g = group(at(mesh(cyl(0.015, 0.015, 1.1, 8), WOOD("ink")), [0, 0.45, 0]));
    const canopy = mesh(new THREE.ConeGeometry(0.6, 0.28, 8, 1, true), mat("Canopy", "#fff", { rough: 0.6, side: THREE.DoubleSide, map: pattern({ type: "stripes", colors: [c(spec.color, "p"), c(spec.color2, "s")], repeat: [4, 1] }) }));
    canopy.position.y = 1.0;
    g.add(canopy);
    for (let i = 0; i < 16; i += 1) { const a = (i / 16) * Math.PI * 2; g.add(at(mesh(sphere(0.04, 6, 4), M(i % 2 ? "gold" : c(spec.color2, "s"), { rough: 0.3 })), [Math.sin(a) * 0.6, 0.83, Math.cos(a) * 0.6])); }
    return held(spec, g, (dt, t) => { g.rotation.y = t * 1.6; g.rotation.z = Math.sin(t * 2) * 0.1; });
}

export function umbrella(spec, c) {
    const g = group(at(mesh(cyl(0.015, 0.015, 1.1, 8), M("ink")), [0, 0.45, 0]), at(mesh(torus(0.08, 0.018, 6, 12, Math.PI), M("ink")), [0.08, -0.1, 0], [0, 0, 180]));
    const canopy = mesh(new THREE.SphereGeometry(0.62, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2.6), M(c(spec.color, "black"), { rough: 0.5, side: THREE.DoubleSide, flat: true }));
    canopy.position.y = 0.72;
    g.add(canopy);
    return held(spec, g, bob(g, 0.4));
}

export function cane(spec, c) {
    const g = group(at(mesh(cyl(0.022, 0.022, 0.9, 8), M(c(spec.color, "black"), { rough: 0.2 })), [0, -0.2, 0]), at(mesh(sphere(0.05, 10, 8), mat("Knob", named(c(spec.knob, "gold")), { metal: 0.9, rough: 0.2 })), [0, 0.27, 0]));
    g.position.z = 0.1;
    return held(spec, g, (dt, t, state) => { g.rotation.z = state?.moving ? Math.sin(t * 6) * 0.6 : 0.2; });
}

// ------------------------------------------------------------------ tools & frontier
export function cowbell(spec, c) {
    const g = group(mesh(lathe([[0.001, 0.3], [0.1, 0.3], [0.13, 0.2], [0.17, 0.0], [0.16, -0.01]], 4), M(c(spec.color, "#9aa3ad"), { metal: 0.7, rough: 0.35 })));
    g.children[0].rotation.y = Math.PI / 4; g.children[0].scale.set(1, 1, 0.7);
    g.add(at(mesh(cyl(0.025, 0.025, 0.35, 8), WOOD(c(spec.handle, "p"))), [0, 0.47, 0]));
    g.add(at(mesh(torus(0.05, 0.015, 6, 12), M("ink")), [0, 0.31, 0]));
    g.rotation.z = 0.4; g.position.y = -0.3;
    const out = held(spec, g, (dt, t, state) => { g.rotation.z = 0.4 + Math.sin(t * (state?.moving || state?.mood === "done" ? 18 : 3)) * 0.25; });
    g.position.y = -0.38;
    return out;
}

export function handbell(spec) {
    const g = group(mesh(lathe([[0.001, 0.32], [0.08, 0.31], [0.12, 0.2], [0.15, 0.04], [0.2, -0.02], [0.19, -0.03]], 32), BRASS()), at(mesh(cyl(0.03, 0.035, 0.24, 12), WOOD("darkwood")), [0, 0.42, 0]), at(mesh(sphere(0.04, 8, 6), BRASS()), [0, -0.02, 0]));
    g.position.y = -0.38;
    return held(spec, g, (dt, t) => { g.rotation.z = Math.sin(t * 6) * 0.35; });
}

export function lantern(spec, c) { // Revere-style punched-tin lantern
    const tin = M(c(spec.color, "#8a8f94"), { metal: 0.7, rough: 0.4 });
    const glow = mat("Glow", "#ffcf66", { emissive: "#ffb43a", rough: 0.5 });
    const g = group(at(mesh(cyl(0.16, 0.16, 0.36, 16), tin), [0, -0.38, 0]), at(mesh(cone(0.18, 0.2, 16), tin), [0, -0.1, 0]), at(mesh(torus(0.06, 0.014, 6, 12), tin), [0, 0.04, 0]));
    for (let r = 0; r < 4; r += 1) for (let i = 0; i < 8; i += 1) { const a = i * Math.PI / 4 + r * 0.4; g.add(at(mesh(sphere(0.018, 6, 4), glow), [Math.sin(a) * 0.161, -0.5 + r * 0.08, Math.cos(a) * 0.161])); }
    const flame = at(mesh(sphere(0.05, 8, 6), glow), [0, -0.38, 0]);
    g.add(flame);
    return held(spec, g, (dt, t) => { g.rotation.z = Math.sin(t * 2.4) * 0.12; flame.scale.y = 1 + Math.sin(t * 13) * 0.2; });
}

export function torch(spec, c) {
    const g = group(at(mesh(cyl(0.03, 0.045, 0.55, 10), WOOD()), [0, 0.1, 0]), at(mesh(cyl(0.07, 0.05, 0.12, 12), mat("Iron", named("iron"), { metal: 0.8, rough: 0.4 })), [0, 0.42, 0]));
    const fl = group();
    const cols = [c(spec.color, "#ff7a1a"), c(spec.color2, "#ffd23f"), "#e8381c"];
    for (let i = 0; i < 3; i += 1) fl.add(at(mesh(taperTube([[0, 0, 0], [0.02, 0.15, 0], [0, 0.32 - i * 0.06, 0]], 0.1 - i * 0.025, 0.004), mat("Flame", cols[i], { emissive: cols[i], rough: 0.5 })), [0, 0, 0.01 * i]));
    fl.position.y = 0.48;
    g.add(fl);
    return held(spec, g, (dt, t) => { fl.scale.set(1 + Math.sin(t * 11) * 0.08, 1 + Math.sin(t * 9) * 0.14, 1); });
}

export function pickaxe(spec) {
    const g = group(at(mesh(cyl(0.025, 0.03, 0.9, 8), WOOD()), [0, 0.15, 0]), at(mesh(taperTube([[-0.42, 0.42, 0], [0, 0.6, 0], [0.42, 0.42, 0]], 0.05, 0.05), mat("Iron", named("iron"), { metal: 0.85, rough: 0.35 })), [0, 0, 0]));
    g.add(at(mesh(cone(0.05, 0.12, 8), mat("Iron", named("iron"), { metal: 0.85, rough: 0.35 })), [0.47, 0.38, 0], [0, 0, -120]), at(mesh(cone(0.05, 0.12, 8), mat("Iron", named("iron"), { metal: 0.85, rough: 0.35 })), [-0.47, 0.38, 0], [0, 0, 120]));
    g.rotation.z = 0.35;
    return held(spec, g, (dt, t, state) => { g.rotation.z = 0.35 + (state?.mood === "working" ? Math.sin(t * 6) * 0.6 : 0); });
}

export function gold_pan(spec) { // 49ers' panning for gold
    const g = group(mesh(lathe([[0.001, 0], [0.22, 0.0], [0.38, 0.1], [0.4, 0.1], [0.24, 0.015], [0.001, 0.015]], 32), M("#4a4f57", { metal: 0.7, rough: 0.5 })));
    for (let i = 0; i < 6; i += 1) g.add(at(mesh(new THREE.DodecahedronGeometry(0.04 + (i % 3) * 0.01), mat("Gold", named("gold"), { metal: 1, rough: 0.2 })), [Math.cos(i * 1.7) * 0.12, 0.04, Math.sin(i * 1.7) * 0.12]));
    g.rotation.x = 0.4; g.position.set(-0.25, 0.1, 0.15);
    return held(spec, g, (dt, t) => { g.rotation.y = Math.sin(t * 3) * 0.3; });
}

export function shovel(spec) {
    const g = group(at(mesh(cyl(0.025, 0.025, 1.1, 8), WOOD()), [0, 0.2, 0]), at(mesh(extrudeShape(leafShape(0.3, 0.38, 0.3), 0.02, 0.01), mat("Iron", named("steel"), { metal: 0.8, rough: 0.4 })), [0, -0.68, 0], [0, 0, 180]), at(mesh(torus(0.07, 0.02, 6, 12, Math.PI), WOOD()), [0, 0.76, 0]));
    return held(spec, g, bob(g, 0.5));
}

export function axe(spec, c) {
    const iron = mat("Iron", named("steel"), { metal: 0.85, rough: 0.3 });
    const head = new THREE.Shape(); head.moveTo(0, 0.08); head.lineTo(0.12, 0.08); head.quadraticCurveTo(0.26, 0.2, 0.3, 0.18); head.quadraticCurveTo(0.34, 0, 0.3, -0.18); head.quadraticCurveTo(0.26, -0.2, 0.12, -0.08); head.lineTo(0, -0.08);
    const g = group(at(mesh(taperTube([[0, -0.35, 0], [0.02, 0.1, 0], [0, 0.55, 0]], 0.03, 0.035), WOOD(c(spec.handle, "#c8a06a"))), [0, 0, 0]), at(mesh(extrudeShape(head, 0.05, 0.01), iron), [0, 0.5, 0]));
    if (spec.double) g.add(at(mesh(extrudeShape(head, 0.05, 0.01), iron), [0, 0.5, 0], [0, 180, 0]));
    g.rotation.z = 0.25;
    return held(spec, g, (dt, t, state) => { g.rotation.z = 0.25 + (state?.mood === "working" ? Math.sin(t * 5) * 0.5 : 0); });
}

export function saw(spec) {
    const blade = new THREE.Shape(); blade.moveTo(0, 0.07); blade.lineTo(1.0, 0.1);
    for (let i = 20; i >= 0; i -= 1) blade.lineTo(i * 0.05, i % 2 ? -0.05 : -0.09);
    const g = group(at(mesh(extrudeShape(blade, 0.01, 0.002), mat("Steel", named("silver"), { metal: 0.9, rough: 0.25 })), [-0.5, 0, 0]), at(mesh(cyl(0.03, 0.03, 0.26, 8), WOOD()), [-0.52, 0.0, 0]), at(mesh(cyl(0.03, 0.03, 0.26, 8), WOOD()), [0.52, 0.0, 0]));
    g.rotation.set(0.2, 0.6, -0.2); g.position.set(-0.4, 0, 0.2);
    return held(spec, g, (dt, t) => { g.position.x = -0.4 + Math.sin(t * 4) * 0.08; });
}

export function oar(spec, c) {
    const g = group(at(mesh(cyl(0.025, 0.025, 1.4, 8), WOOD("#c8a06a")), [0, 0.2, 0]));
    const blade = mesh(extrudeShape(leafShape(0.18, 0.5, 0.0), 0.025, 0.01), M(c(spec.blade, "p"), { rough: 0.4 }));
    blade.position.y = 0.85;
    g.add(blade);
    if (spec.stripe !== false) g.add(at(mesh(rbox(0.12, 0.08, 0.03, 0.01), M(c(spec.stripe, "s"))), [0, 1.18, 0]));
    g.rotation.z = -0.25;
    return held(spec, g, bob(g, 0.6));
}

export function paddle(spec, c) {
    const g = group(at(mesh(cyl(0.025, 0.025, 0.9, 8), WOOD("#c8a06a")), [0, 0.15, 0]), at(mesh(extrudeShape(leafShape(0.26, 0.5, 0.0), 0.03, 0.01), WOOD(c(spec.color, "#b07a3e"))), [0, -0.78, 0], [0, 0, 180]), at(mesh(rbox(0.16, 0.05, 0.05, 0.02), WOOD()), [0, 0.62, 0]));
    return held(spec, g, (dt, t, state) => { g.rotation.x = state?.moving ? Math.sin(t * 5) * 0.4 : 0; });
}

export function anchor(spec, c) {
    const m = mat("Iron", named(c(spec.color, "#4a4f57")), { metal: 0.8, rough: 0.4 });
    const g = group(at(mesh(cyl(0.03, 0.03, 0.7, 10), m), [0, -0.2, 0]), at(mesh(torus(0.07, 0.022, 8, 16), m), [0, 0.2, 0]), at(mesh(cyl(0.02, 0.02, 0.32, 8), m), [0, 0.06, 0], [0, 0, 90]), at(mesh(torus(0.26, 0.03, 8, 24, Math.PI), m), [0, -0.3, 0], [0, 0, 180]));
    for (const s of [1, -1]) g.add(at(mesh(cone(0.06, 0.12, 4), m), [s * 0.26, -0.24, 0], [0, 0, s * -30]));
    g.position.y = -0.1;
    return held(spec, g, bob(g, 0.5));
}

export function spyglass(spec) {
    const g = group(at(mesh(cyl(0.05, 0.05, 0.3, 14), BRASS()), [0, 0, 0.1]), at(mesh(cyl(0.06, 0.06, 0.25, 14), M("leather")), [0, 0, -0.15]), at(mesh(cyl(0.07, 0.07, 0.12, 14), BRASS()), [0, 0, -0.32]));
    g.children.forEach((child) => { child.rotation.x = Math.PI / 2; });
    g.rotation.set(-0.3, -0.5, 0);
    return held(spec, g, bob(g, 0.4));
}

export function compass(spec) {
    const g = group(at(mesh(cyl(0.16, 0.16, 0.05, 24), BRASS()), [0, 0, 0], [90, 0, 0]), at(mesh(cyl(0.14, 0.14, 0.01, 24), M("cream")), [0, 0, 0.03], [90, 0, 0]));
    const needle = group(at(mesh(cone(0.025, 0.12, 4), M("red")), [0, 0.06, 0]), at(mesh(cone(0.025, 0.12, 4), M("ink")), [0, -0.06, 0], [0, 0, 180]));
    needle.position.z = 0.04;
    g.add(needle);
    g.position.set(-0.1, 0.12, 0.12); g.rotation.x = -0.6;
    return held(spec, g, (dt, t) => { needle.rotation.z = Math.sin(t * 1.5) * 0.4; });
}

export function scroll(spec, c) { // rolled document (charters, declarations, maps)
    const paper = M(c(spec.color, "cream"), { rough: 0.9 });
    const g = group(at(mesh(cyl(0.06, 0.06, 0.46, 16), paper), [0, 0, 0], [0, 0, 90]), at(mesh(cyl(0.06, 0.06, 0.46, 16), paper), [0, -0.42, 0.02], [0, 0, 90]), at(mesh(rbox(0.44, 0.4, 0.008, 0.004), paper), [0, -0.21, 0.04]));
    if (spec.seal) g.add(at(mesh(cyl(0.06, 0.06, 0.02, 14), M(c(spec.seal, "red"), { rough: 0.4 })), [0.12, -0.3, 0.05], [90, 0, 0]));
    for (let i = 0; i < 4; i += 1) g.add(at(mesh(rbox(0.3, 0.012, 0.004, 0.002), M("#7a6a50")), [0, -0.1 - i * 0.07, 0.046]));
    g.position.set(-0.15, 0.25, 0.15); g.rotation.set(-0.3, -0.3, 0);
    return held(spec, g, bob(g, 0.4));
}

export function quill(spec, c) {
    const g = group(mesh(taperTube([[0, -0.1, 0], [0.02, 0.3, 0], [0.08, 0.6, 0]], 0.06, 0.005, { segments: 20 }), M(c(spec.color, "white"), { rough: 0.9 })));
    g.children[0].scale.z = 0.25;
    g.add(at(mesh(cone(0.01, 0.12, 6), M("ink")), [0, -0.15, 0], [180, 0, 0]));
    return held(spec, g, bob(g, 0.6));
}

export function kite(spec, c) { // Franklin's kite and key
    const sail = new THREE.Shape(); sail.moveTo(0, 0.42); sail.lineTo(0.28, 0.06); sail.lineTo(0, -0.42); sail.lineTo(-0.28, 0.06);
    const k = group(mesh(extrudeShape(sail, 0.01, 0.004), M(c(spec.color, "cream"), { rough: 0.9, side: THREE.DoubleSide })), mesh(tube([[0, 0.42, 0.01], [0, -0.42, 0.01]], 0.008), WOOD()), mesh(tube([[-0.28, 0.06, 0.01], [0.28, 0.06, 0.01]], 0.008), WOOD()));
    for (let i = 0; i < 5; i += 1) k.add(at(mesh(rbox(0.06, 0.04, 0.01, 0.005), M(i % 2 ? c(spec.color2, "s") : "red")), [Math.sin(i) * 0.05, -0.5 - i * 0.12, 0]));
    k.position.set(0.6, 1.6, -0.6);
    const string = mesh(tube([[0, 0, 0], [0.3, 0.8, -0.3], [0.6, 1.2, -0.6]], 0.005, { segments: 20, radial: 3 }), M("cream"));
    const key = at(mesh(torus(0.04, 0.012, 6, 12), BRASS()), [0.2, 0.5, -0.2]);
    const g = group(k, string, key);
    return held(spec, g, (dt, t) => { k.rotation.z = Math.sin(t * 1.4) * 0.25; k.position.y = 1.6 + Math.sin(t * 1.1) * 0.08; });
}

export function books(spec, c) {
    const cols = [c(spec.color, "p"), c(spec.color2, "s"), "#3a5a40"];
    const g = group();
    cols.forEach((col, i) => g.add(at(mesh(rbox(0.36, 0.08, 0.26, 0.015), M(col, { rough: 0.7 })), [0, i * 0.085, 0], [0, i * 12 - 10, 0]), at(mesh(rbox(0.34, 0.06, 0.24, 0.01), M("cream")), [0.012, i * 0.085, 0], [0, i * 12 - 10, 0])));
    g.position.set(-0.1, -0.05, 0.12);
    return held(spec, g, bob(g, 0.3));
}

export function wrench(spec) {
    const steel = mat("Steel", named("silver"), { metal: 0.9, rough: 0.25 });
    const jaw = new THREE.Shape(); jaw.absarc(0, 0, 0.11, 0.6, Math.PI * 2 - 0.6, false); jaw.lineTo(0.03, -0.035); jaw.lineTo(0.03, 0.035);
    const g = group(at(mesh(rbox(0.06, 0.6, 0.03, 0.015), steel), [0, 0.1, 0]), at(mesh(extrudeShape(jaw, 0.03, 0.006), steel), [0, 0.45, 0], [0, 0, 90]));
    g.rotation.z = -0.3;
    return held(spec, g, (dt, t, state) => { g.rotation.z = -0.3 + (state?.mood === "working" ? Math.sin(t * 7) * 0.4 : 0); });
}

export function hammer(spec, c) {
    const g = group(at(mesh(cyl(0.028, 0.03, 0.62, 8), WOOD(c(spec.handle, "wood"))), [0, 0.1, 0]), at(mesh(rbox(spec.sledge ? 0.42 : 0.3, 0.13, 0.13, 0.03), mat("Iron", named("iron"), { metal: 0.85, rough: 0.35 })), [0, 0.44, 0]));
    g.rotation.z = 0.2;
    return held(spec, g, (dt, t, state) => { g.rotation.z = 0.2 + (state?.mood === "working" ? Math.max(0, Math.sin(t * 6)) * 0.9 : 0); });
}

export function lasso(spec) {
    const rope = M("#c8a878", { rough: 0.95 });
    const coil = group();
    for (let i = 0; i < 4; i += 1) coil.add(at(mesh(torus(0.2 - i * 0.012, 0.02, 6, 24), rope), [0, -0.05 - i * 0.02, 0], [0, 0, 0]));
    const loop = mesh(torus(0.45, 0.018, 6, 36), rope);
    const spinner = group(loop);
    spinner.position.y = 0.95;
    loop.rotation.x = Math.PI / 2;
    const line = mesh(tube([[0, 0, 0], [0.1, 0.5, 0], [0.4, 0.95, 0]], 0.015), rope);
    return { ...held(spec, group(coil, spinner, line), (dt, t) => { spinner.rotation.y = t * 6; }) };
}

export function horseshoe(spec) {
    const g = group(at(mesh(torus(0.16, 0.04, 8, 20, Math.PI * 1.4), mat("Iron", named("silver"), { metal: 0.8, rough: 0.3 })), [0, 0, 0], [0, 0, -18 + 90 + 54]));
    g.rotation.z = Math.PI; g.position.y = 0.12;
    return held(spec, g, bob(g, 0.5));
}

export function binoculars(spec) { // a scout's binoculars
    const body = M("ink", { rough: 0.4 });
    const g = group();
    for (const s of [1, -1]) g.add(at(mesh(cyl(0.07, 0.08, 0.26, 16), body), [s * 0.08, 0, 0], [90, 0, 0]), at(mesh(cyl(0.065, 0.065, 0.01, 16), mat("Lens", "#6fb3e0", { rough: 0.05, metal: 0.5 })), [s * 0.08, 0, 0.135], [90, 0, 0]));
    g.add(at(mesh(cyl(0.025, 0.025, 0.1, 8), body), [0, 0.04, 0], [0, 0, 90]));
    g.position.set(-0.05, 0.12, 0.08);
    return held(spec, g, bob(g, 0.3));
}

export function clipboard(spec, c) {
    const g = group(mesh(rbox(0.36, 0.48, 0.02, 0.02), WOOD("#b98b55")), at(mesh(rbox(0.32, 0.4, 0.005, 0.003), M("white")), [0, -0.03, 0.014]), at(mesh(rbox(0.14, 0.06, 0.03, 0.01), SILVER()), [0, 0.22, 0.02]));
    for (let i = 0; i < 5; i += 1) g.add(at(mesh(rbox(0.24, 0.012, 0.003, 0.002), M(i === 0 ? c(spec.color, "p") : "#8899aa")), [0, 0.1 - i * 0.06, 0.018]));
    g.position.set(-0.08, 0.18, 0.16); g.rotation.set(-0.3, -0.4, 0);
    return held(spec, g, bob(g, 0.3));
}

export function whistle(spec, c) {
    const g = group(at(mesh(cyl(0.06, 0.06, 0.12, 14), SILVER()), [0, 0, 0], [0, 0, 90]), at(mesh(rbox(0.12, 0.05, 0.05, 0.01), SILVER()), [0.1, 0.02, 0]), mesh(tube([[0, 0, 0], [0.0, 0.4, -0.2]], 0.01), M(c(spec.lanyard, "p"))));
    g.position.y = 0.05;
    return held(spec, g, bob(g, 0.6));
}

export function basketball(spec) { // spun on a fingertip
    const ball = mesh(sphere(0.22, 24, 16), M("#d9772f", { rough: 0.8 }));
    for (const r of [0, 90]) ball.add(at(mesh(torus(0.222, 0.006, 4, 32), M("#4a2109")), [0, 0, 0], [0, r, 0]));
    ball.add(at(mesh(torus(0.222, 0.006, 4, 32), M("#4a2109")), [0, 0, 0], [90, 0, 0]));
    const spin = group(ball);
    spin.position.y = 0.42;
    return held(spec, group(spin, at(mesh(cyl(0.02, 0.02, 0.22, 6), M("#f7f3ea")), [0, 0.18, 0])), (dt, t) => { ball.rotation.y = t * 12; });
}

export function camera(spec) {
    const g = group(mesh(rbox(0.36, 0.24, 0.16, 0.03), M("ink", { rough: 0.4 })), at(mesh(cyl(0.08, 0.09, 0.14, 18), M("#2a2d33", { rough: 0.3 })), [0, 0, 0.14], [90, 0, 0]), at(mesh(cyl(0.06, 0.06, 0.01, 18), mat("Lens", "#6fb3e0", { rough: 0.05, metal: 0.5 })), [0, 0, 0.215], [90, 0, 0]));
    g.position.set(-0.12, 0.12, 0.1);
    return held(spec, g, bob(g, 0.3));
}

// ------------------------------------------------------------------ arms & armor (ceremonial)
export function sword(spec, c) {
    const steel = mat("Steel", named("silver"), { metal: 0.95, rough: 0.15 });
    const g = group(at(mesh(extrude([[-0.035, 0], [0.035, 0], [0.03, 0.9], [0, 1.0], [-0.03, 0.9]], 0.012, { bevel: 0.004 }), steel), [0, 0.12, 0]), at(mesh(rbox(0.3, 0.04, 0.05, 0.015), mat("Guard", named(c(spec.guard, "gold")), { metal: 0.9, rough: 0.25 })), [0, 0.1, 0]), at(mesh(cyl(0.03, 0.03, 0.2, 8), M("leather")), [0, 0, 0]), at(mesh(sphere(0.045, 10, 8), mat("Guard", named(c(spec.guard, "gold")), { metal: 0.9, rough: 0.25 })), [0, -0.12, 0]));
    if (spec.saber) g.children[0].geometry = extrude([[-0.03, 0], [0.03, 0], [0.08, 0.5], [0.08, 0.9], [0.02, 1.0], [0.02, 0.9], [0.0, 0.5]], 0.012, { bevel: 0.004 });
    if (spec.basket) g.add(at(mesh(new THREE.SphereGeometry(0.1, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat("Guard", named(c(spec.guard, "gold")), { metal: 0.9, rough: 0.25, side: THREE.DoubleSide })), [0, 0.1, 0], [180, 0, 0]));
    g.rotation.z = -0.3;
    return held(spec, g, (dt, t, state) => { g.rotation.z = state?.mood === "done" ? -1.2 : -0.3 + Math.sin(t * 2) * 0.05; });
}

export function lance(spec, c) {
    const g = group(at(mesh(cone(0.06, 2.0, 12), M(c(spec.color, "s"), { rough: 0.4 })), [0, 0.9, 0]), at(mesh(cone(0.14, 0.2, 16), mat("Steel", named("silver"), { metal: 0.9, rough: 0.2 })), [0, 0.0, 0], [180, 0, 0]));
    const pennon = mesh(new THREE.PlaneGeometry(0.4, 0.18, 8, 2).translate(0.2, 0, 0), M(c(spec.pennon, "p"), { side: THREE.DoubleSide }));
    pennon.position.set(0, 1.7, 0);
    g.add(pennon);
    g.rotation.x = 0.35;
    return held(spec, g, waveCloth(pennon, 0.04, 6));
}

export function trident(spec, c) {
    const metal = mat("Gold", named(c(spec.color, "gold")), { metal: 0.9, rough: 0.25 });
    const g = group(at(mesh(cyl(0.025, 0.025, 1.6, 8), metal), [0, 0.35, 0]), at(mesh(rbox(0.4, 0.04, 0.04, 0.015), metal), [0, 1.12, 0]));
    for (const x of [-0.18, 0, 0.18]) g.add(at(mesh(cone(0.04, 0.32, 8), metal), [x, 1.3, 0]), at(mesh(cyl(0.02, 0.02, 0.12, 6), metal), [x, 1.14, 0]));
    return held(spec, g, bob(g, 0.4));
}

export function pitchfork(spec, c) {
    const metal = mat("Fork", named(c(spec.color, "s")), { metal: 0.6, rough: 0.3 });
    const g = group(at(mesh(cyl(0.025, 0.025, 1.5, 8), WOOD(c(spec.handle, "darkwood"))), [0, 0.3, 0]), at(mesh(torus(0.16, 0.025, 8, 20, Math.PI), metal), [0, 1.12, 0], [0, 0, 180]));
    for (const x of [-0.16, 0, 0.16]) g.add(at(mesh(cone(0.035, 0.36, 8), metal), [x, 1.26 + (x ? 0 : 0.02), 0]));
    return held(spec, g, (dt, t, state) => { g.rotation.z = state?.moving ? Math.sin(t * 6) * 0.2 : 0; });
}

export function shield(spec, c) {
    const g = group();
    const style = spec.style || "round";
    const face = M(c(spec.color, "p"), { rough: 0.45, metal: spec.style === "round" ? 0.4 : 0.1 });
    const rim = mat("Rim", named(c(spec.rim, "gold")), { metal: 0.8, rough: 0.3 });
    if (style === "round") { // hoplite aspis
        g.add(at(mesh(new THREE.SphereGeometry(0.55, 32, 12, 0, Math.PI * 2, 0, Math.PI * 0.32), face), [0, 0, -0.44], [90, 0, 0]));
        g.add(at(mesh(torus(0.47, 0.04, 8, 40), rim), [0, 0, 0.02]));
        if (spec.lambda) g.add(at(mesh(extrude([[-0.2, -0.22], [-0.07, 0.22], [0.07, 0.22], [0.2, -0.22], [0.1, -0.22], [0, 0.1], [-0.1, -0.22]], 0.02, { bevel: 0.006 }), M(c(spec.charge, "s"))), [0, 0, 0.1]));
        else if (spec.charge) g.add(at(mesh(extrude(starPoints(5, 0.2, 0.09), 0.02), M(c(spec.charge, "s"))), [0, 0, 0.1]));
    } else { // heater shield with a chevron or bend
        const s = new THREE.Shape(); s.moveTo(-0.38, 0.4); s.lineTo(0.38, 0.4); s.lineTo(0.38, 0.05); s.quadraticCurveTo(0.35, -0.35, 0, -0.55); s.quadraticCurveTo(-0.35, -0.35, -0.38, 0.05);
        g.add(mesh(extrudeShape(s, 0.06, 0.02), face));
        const chev = new THREE.Shape(); chev.moveTo(-0.36, -0.12); chev.lineTo(0, 0.22); chev.lineTo(0.36, -0.12); chev.lineTo(0.36, 0.04); chev.lineTo(0, 0.38); chev.lineTo(-0.36, 0.04);
        if (spec.chevron !== false) g.add(at(mesh(extrudeShape(chev, 0.02, 0.005), M(c(spec.charge, "s"))), [0, -0.1, 0.045]));
    }
    g.position.set(0.15, 0.1, 0.35);
    g.rotation.y = 0.5;
    return held({ hand: "B", ...spec }, g, bob(g, 0.2));
}

export function rapier(spec, c) { return sword({ ...spec, basket: true }, c); }

// ------------------------------------------------------------------ food & regional
const FRUIT = {
    peach: ["#f5a35c", "#e86a4a", 0.2], orange: ["#f28c1e", null, 0.2], apple: ["#c8102e", null, 0.19], lemon: ["#f5d93a", null, 0.17], grapefruit: ["#f08a5d", null, 0.22],
    tomato: ["#d23a2a", null, 0.18], blueberry: ["#3b4a8c", null, 0.12], cherry: ["#9b1b30", null, 0.1], onion: ["#e9d8a6", null, 0.2], coconut: ["#6b4a2b", null, 0.22],
};
export function fruit(spec, c) {
    const [col, blush, r] = FRUIT[spec.type || "peach"] || FRUIT.peach;
    const g = group(at(mesh(sphere(r, 24, 16), M(c(spec.color, col), { rough: spec.type === "orange" ? 0.85 : 0.5 })), [0, r * 0.7, 0], [0, 0, 0], spec.type === "lemon" ? [0.9, 1.25, 0.9] : spec.type === "onion" ? [1, 0.85, 1] : 1));
    if (blush) g.add(at(mesh(sphere(r * 0.9, 16, 12), M(blush, { rough: 0.6 })), [r * 0.15, r * 0.75, r * 0.15]));
    if (spec.type === "onion") g.add(at(mesh(cone(0.04, 0.16, 8), M("#c8b878")), [0, r * 1.6, 0]));
    else if (spec.type !== "coconut") { g.add(at(mesh(cyl(0.012, 0.012, 0.08, 6), WOOD("#5a3a1c")), [0, r * 1.7, 0])); g.add(at(mesh(extrudeShape(leafShape(0.08, 0.16, 0.6), 0.01, 0.004), M("#3f8a35")), [0.04, r * 1.7, 0], [0, 0, -50])); }
    g.position.set(-0.05, 0.08, 0.1);
    return held(spec, g, bob(g, 0.5));
}

export function corn(spec) {
    const g = group();
    const kernels = mesh(capsule(0.1, 0.36), M("#f4cf3a", { rough: 0.6 }));
    g.add(kernels);
    for (let r = 0; r < 8; r += 1) for (let i = 0; i < 9; i += 1) { const a = (r / 8) * Math.PI * 2; g.add(at(mesh(sphere(0.032, 6, 4), M("#f6d34a", { rough: 0.5 })), [Math.sin(a) * 0.1, -0.16 + i * 0.04, Math.cos(a) * 0.1])); }
    for (const s of [1, -1, 0.2]) g.add(at(mesh(extrudeShape(leafShape(0.14, 0.62, 0.7), 0.01, 0.004), M("#6aa84f", { side: THREE.DoubleSide })), [s * 0.06, -0.3, s * 0.02], [0, s * 40, s * 18]));
    g.position.y = 0.25; g.rotation.z = -0.3;
    return held(spec, g, bob(g, 0.5));
}

export function wheat(spec) {
    const g = group();
    for (let i = 0; i < 6; i += 1) {
        const stalk = group(mesh(cyl(0.008, 0.008, 0.8, 4), M("#d8b45a")));
        for (let k = 0; k < 8; k += 1) stalk.add(at(mesh(sphere(0.025, 6, 4), M("#e3c06a")), [(k % 2 ? 0.02 : -0.02), 0.42 + k * 0.035, 0], [0, 0, 0], [0.8, 1.4, 0.8]));
        stalk.rotation.z = (i - 2.5) * 0.08; stalk.rotation.x = (i % 2 ? 0.1 : -0.1);
        g.add(stalk);
    }
    g.add(at(mesh(cyl(0.05, 0.05, 0.06, 10), M("#c8102e")), [0, 0, 0]));
    g.position.y = 0.2;
    return held(spec, g, bob(g, 0.6));
}

export function potato(spec) {
    const g = group(at(mesh(sphere(0.2, 20, 14), M("#b88a52", { rough: 0.95 })), [0, 0.1, 0], [0, 0, 20], [1.4, 0.9, 1]));
    for (let i = 0; i < 5; i += 1) g.add(at(mesh(sphere(0.015, 6, 4), M("#6b4a2b")), [Math.cos(i * 1.6) * 0.24, 0.1 + Math.sin(i * 2.1) * 0.12, 0.16]));
    return held(spec, g, bob(g, 0.4));
}

export function cheese(spec) {
    const g = group(mesh(extrude([[0, 0], [0.45, 0], [0, 0.3]], 0.3, { bevel: 0.02 }), M("#f6b93b", { rough: 0.6 })));
    for (let i = 0; i < 4; i += 1) g.add(at(mesh(sphere(0.04, 8, 6), M("#c98a1c")), [0.08 + i * 0.07, 0.05 + (i % 2) * 0.06, 0.15]));
    g.position.set(-0.2, 0.02, 0);
    return held(spec, g, bob(g, 0.4));
}

export function grapes(spec, c) {
    const g = group();
    for (let i = 0; i < 16; i += 1) { const row = Math.floor(Math.sqrt(i * 2)); g.add(at(mesh(sphere(0.065, 12, 8), M(c(spec.color, "#5b2a86"), { rough: 0.35 })), [((i % (row + 1)) - row / 2) * 0.12, 0.42 - row * 0.1, (i % 2) * 0.05])); }
    g.add(at(mesh(extrudeShape(leafShape(0.24, 0.24, 0.3), 0.01, 0.004), M("#3f7a35")), [0.08, 0.52, -0.04], [0, 0, -30]));
    g.rotation.z = Math.PI; g.position.y = 0.55;
    return held(spec, g, bob(g, 0.3));
}

export function pineapple(spec) {
    const g = group(at(mesh(sphere(0.2, 16, 12), mat("Pine", "#fff", { rough: 0.7, map: pattern({ type: "diamonds", colors: ["#d9a334", "#a8761c"], repeat: [4, 3] }) })), [0, 0.2, 0], [0, 0, 0], [1, 1.35, 1]));
    for (let i = 0; i < 9; i += 1) g.add(at(mesh(extrudeShape(leafShape(0.08, 0.36, 0.9), 0.01, 0.003), M("#3f8a35", { side: THREE.DoubleSide })), [0, 0.46, 0], [0, i * 40, (i % 2 ? 20 : -20)]));
    return held(spec, g, bob(g, 0.4));
}

export function nut(spec, c) { // buckeye, acorn, pecan
    const type = spec.type || "acorn";
    const g = group();
    if (type === "buckeye") { g.add(at(mesh(sphere(0.16, 20, 14), M("#4a2511", { rough: 0.25 })), [0, 0.12, 0]), at(mesh(sphere(0.09, 12, 8), M("#c8a878", { rough: 0.8 })), [0, 0.18, 0.1], [0, 0, 0], [1, 1, 0.5])); }
    else if (type === "acorn") { g.add(at(mesh(sphere(0.14, 16, 12), M("#a0682e", { rough: 0.4 })), [0, 0.08, 0], [0, 0, 0], [1, 1.3, 1]), at(mesh(new THREE.SphereGeometry(0.16, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), M("#6b4a2b", { rough: 0.95 })), [0, 0.2, 0]), at(mesh(cyl(0.015, 0.015, 0.08, 6), M("#5a3a1c")), [0, 0.38, 0])); }
    else if (type === "pine_cone") for (let i = 0; i < 7; i += 1) g.add(at(mesh(cone(0.18 - i * 0.022, 0.12, 10), M("#7a4a26", { rough: 0.9 })), [0, 0.05 + i * 0.08, 0], [180, i * 20, 0]));
    else g.add(at(mesh(sphere(0.12, 14, 10), M(c(spec.color, "#8a5a2b"), { rough: 0.6 })), [0, 0.1, 0], [0, 0, 0], [1, 1.6, 1]));
    g.position.set(-0.04, 0.06, 0.1);
    return held(spec, g, bob(g, 0.4));
}

export function snowball(spec) {
    const g = group(at(mesh(new THREE.IcosahedronGeometry(0.2, 2), M("white", { rough: 1, flat: true })), [0, 0.18, 0]));
    return held(spec, g, (dt, t) => { g.position.y = Math.abs(Math.sin(t * 3)) * 0.12; });
}

export function crawfish(spec) { // Louisiana mudbug
    const red = M("#c43a1e", { rough: 0.4 });
    const g = group(at(mesh(capsule(0.08, 0.3), red), [0, 0, 0], [90, 0, 0]));
    for (let i = 0; i < 4; i += 1) g.add(at(mesh(cyl(0.075 - i * 0.012, 0.075 - i * 0.012, 0.05, 10), red), [0, 0, -0.24 - i * 0.05], [90, 0, 0]));
    for (const s of [1, -1]) {
        g.add(mesh(tube([[s * 0.06, 0, 0.12], [s * 0.18, 0, 0.26], [s * 0.15, 0, 0.36]], 0.025), red));
        g.add(at(mesh(sphere(0.07, 10, 8), red), [s * 0.15, 0, 0.42], [0, 0, 0], [0.7, 0.5, 1.4]));
        g.add(mesh(tube([[s * 0.03, 0.03, 0.18], [s * 0.2, 0.1, 0.5], [s * 0.3, 0.05, 0.7]], 0.006), red));
    }
    g.rotation.set(-0.8, 0.3, 0); g.position.set(-0.1, 0.12, 0.12);
    return held(spec, g, (dt, t) => { g.rotation.z = Math.sin(t * 5) * 0.2; });
}

export function crab(spec, c) { // Maryland blue crab (and its mallet)
    const shell = M(c(spec.color, "#3f6fa8"), { rough: 0.45 });
    const g = group(at(mesh(sphere(0.2, 20, 12), shell), [0, 0, 0], [0, 0, 0], [1.5, 0.45, 0.9]));
    for (const s of [1, -1]) {
        g.add(at(mesh(cone(0.04, 0.18, 6), shell), [s * 0.32, 0, 0], [0, 0, s * -90]));
        g.add(mesh(tube([[s * 0.18, 0, 0.1], [s * 0.3, 0.04, 0.24], [s * 0.24, 0.04, 0.36]], 0.025), shell));
        g.add(at(mesh(sphere(0.07, 10, 8), M("#e85a2a")), [s * 0.24, 0.04, 0.4], [0, 0, 0], [0.7, 0.6, 1.3]));
        for (let i = 0; i < 3; i += 1) g.add(mesh(tube([[s * 0.2, 0, -0.04 - i * 0.06], [s * 0.38, -0.06, -0.06 - i * 0.08], [s * 0.42, -0.16, -0.08 - i * 0.08]], 0.014), shell));
    }
    g.rotation.x = -0.9; g.position.set(-0.1, 0.18, 0.18);
    return held(spec, g, (dt, t) => { g.rotation.z = Math.sin(t * 4) * 0.15; });
}

export function lobster(spec) {
    const red = M("#c8281e", { rough: 0.35 });
    const g = group(at(mesh(capsule(0.09, 0.32), red), [0, 0, 0], [90, 0, 0]));
    for (let i = 0; i < 5; i += 1) g.add(at(mesh(cyl(0.085 - i * 0.012, 0.085 - i * 0.012, 0.05, 10), red), [0, 0, -0.26 - i * 0.05], [90, 0, 0]));
    g.add(at(mesh(extrudeShape(leafShape(0.26, 0.14, 0.2), 0.02, 0.006), red), [0, 0, -0.52], [90, 0, 0]));
    for (const s of [1, -1]) { g.add(mesh(tube([[s * 0.07, 0, 0.14], [s * 0.2, 0, 0.3]], 0.03), red)); g.add(at(mesh(sphere(0.11, 12, 8), red), [s * 0.24, 0, 0.44], [0, s * 15, 0], [0.7, 0.45, 1.5])); }
    g.rotation.set(-0.9, 0.3, 0); g.position.set(-0.1, 0.12, 0.12);
    return held(spec, g, (dt, t) => { g.rotation.z = Math.sin(t * 5) * 0.2; });
}

export function fish(spec, c) {
    const body = M(c(spec.color, "#7fa7c9"), { rough: 0.3, metal: 0.3 });
    const g = group(at(mesh(sphere(0.2, 20, 14), body), [0, 0, 0], [0, 0, 0], [0.45, 0.8, 1.7]));
    g.add(at(mesh(extrude([[0, 0], [0.2, 0.18], [0.2, -0.18]], 0.02), body), [0, 0, -0.38], [0, 90, 0]));
    for (const s of [1, -1]) g.add(at(mesh(sphere(0.035, 8, 6), M("ink")), [s * 0.07, 0.04, 0.22]));
    g.rotation.x = -Math.PI / 2 + 0.2; g.position.y = 0.3;
    return held(spec, g, (dt, t) => { g.rotation.y = Math.sin(t * 8) * 0.25; });
}

export function shell_conch(spec) {
    const g = group(mesh(taperTube(Array.from({ length: 16 }, (_, i) => { const t = i / 15, a = t * Math.PI * 3; return [Math.cos(a) * 0.12 * (1 - t), t * 0.4, Math.sin(a) * 0.12 * (1 - t)]; }), 0.14, 0.01), M("#f2c7a5", { rough: 0.4 })));
    return held(spec, g, bob(g, 0.4));
}

export function pretzel(spec) {
    const dough = M("#9a5a24", { rough: 0.5 });
    const path = [[-0.05, -0.2, 0], [-0.25, 0.0, 0], [-0.2, 0.2, 0], [0.0, 0.1, 0.03], [0.2, 0.2, 0], [0.25, 0.0, 0], [0.05, -0.2, 0], [-0.1, 0.0, 0.03], [0.1, 0.0, 0.03], [-0.05, -0.2, 0]];
    const g = group(mesh(tube(path, 0.045, { segments: 80, radial: 8 }), dough));
    for (let i = 0; i < 12; i += 1) g.add(at(mesh(new THREE.BoxGeometry(0.02, 0.02, 0.02), M("white")), [Math.cos(i * 1.7) * 0.2, Math.sin(i * 2.3) * 0.15, 0.05]));
    g.position.set(-0.05, 0.25, 0.1);
    return held(spec, g, bob(g, 0.4));
}

export function bbq(spec) { // a rack of ribs (Memphis, Kansas City)
    const meat = M("#7a2e14", { rough: 0.55 });
    const g = group(mesh(rbox(0.5, 0.06, 0.24, 0.03), meat));
    for (let i = 0; i < 5; i += 1) g.add(at(mesh(cyl(0.018, 0.018, 0.3, 6), M("#f2e6cc")), [-0.2 + i * 0.1, 0, 0], [90, 0, 0]));
    g.rotation.set(-0.3, 0.3, 0.2); g.position.set(-0.2, 0.15, 0.1);
    return held(spec, g, bob(g, 0.4));
}

export function beignet(spec) {
    const g = group(mesh(rbox(0.28, 0.12, 0.28, 0.06), M("#d9a25a", { rough: 0.7 })));
    for (let i = 0; i < 20; i += 1) g.add(at(mesh(sphere(0.012, 4, 3), M("white")), [Math.cos(i * 2.4) * 0.11, 0.065, Math.sin(i * 1.7) * 0.11]));
    g.position.set(-0.05, 0.08, 0.1);
    return held(spec, g, bob(g, 0.4));
}

export function pizza(spec) { // New Haven apizza
    const s = new THREE.Shape(); s.moveTo(0, 0); s.lineTo(0.22, 0.42); s.quadraticCurveTo(0, 0.5, -0.22, 0.42); s.lineTo(0, 0);
    const g = group(mesh(extrudeShape(s, 0.03, 0.01), M("#f2c05a", { rough: 0.7 })), at(mesh(tube([[0.22, 0.42, 0], [0, 0.5, 0], [-0.22, 0.42, 0]], 0.04), M("#b8762e", { rough: 0.8 })), [0, 0, 0]));
    for (let i = 0; i < 4; i += 1) g.add(at(mesh(cyl(0.04, 0.04, 0.01, 10), M("#b5281e")), [Math.cos(i * 2) * 0.07, 0.2 + i * 0.05, 0.02], [90, 0, 0]));
    g.rotation.x = -0.6; g.position.set(-0.05, 0.05, 0.1);
    return held(spec, g, bob(g, 0.4));
}

export function bagel(spec) {
    const g = group(at(mesh(torus(0.13, 0.07, 12, 24), M("#c88a3e", { rough: 0.6 })), [0, 0.15, 0]));
    for (let i = 0; i < 18; i += 1) { const a = i * 0.35; g.add(at(mesh(sphere(0.01, 4, 3), M(i % 2 ? "white" : "ink")), [Math.cos(a) * 0.13, 0.15 + Math.sin(a) * 0.13, 0.07])); }
    return held(spec, g, bob(g, 0.4));
}

export function chile(spec, c) { // New Mexico green or red chile
    const g = group(mesh(taperTube([[0, 0.3, 0], [0.04, 0.12, 0.02], [0.0, -0.1, 0.04], [-0.08, -0.22, 0.02]], 0.07, 0.01), M(c(spec.color, "#3f8a2f"), { rough: 0.3 })), at(mesh(cyl(0.035, 0.05, 0.08, 10), M("#2f6a20")), [0, 0.34, 0]));
    g.position.y = 0.1;
    return held(spec, g, bob(g, 0.4));
}

export function coffee(spec, c) { // Seattle coffee cup
    const g = group(mesh(lathe([[0.001, 0], [0.1, 0], [0.13, 0.3], [0.001, 0.3]], 20), M("white", { rough: 0.6 })), at(mesh(cyl(0.135, 0.135, 0.05, 20), M(c(spec.color, "p"))), [0, 0.32, 0]), at(mesh(cyl(0.115, 0.11, 0.07, 20, true), M("#8a5a2b")), [0, 0.14, 0]));
    g.position.y = -0.05;
    return held(spec, g, bob(g, 0.3));
}

export function bread(spec) { // San Francisco sourdough
    const g = group(at(mesh(sphere(0.2, 18, 12), M("#c8904a", { rough: 0.8 })), [0, 0.12, 0], [0, 0, 0], [1.3, 0.75, 1]));
    for (let i = 0; i < 3; i += 1) g.add(at(mesh(rbox(0.04, 0.02, 0.3, 0.01), M("#f0d8a8")), [-0.12 + i * 0.12, 0.27, 0], [0, 30, 0]));
    return held(spec, g, bob(g, 0.4));
}

export function syrup(spec) { // Vermont maple syrup jug
    const g = group(mesh(lathe([[0.001, 0], [0.16, 0], [0.18, 0.06], [0.18, 0.3], [0.08, 0.38], [0.05, 0.44], [0.05, 0.5], [0.001, 0.5]], 20), M("#f2e6cc", { rough: 0.5 })), at(mesh(cyl(0.055, 0.055, 0.06, 12), M("#c8102e")), [0, 0.5, 0]), at(mesh(cyl(0.183, 0.183, 0.14, 20, true), M("#7a3d14", { rough: 0.3 })), [0, 0.16, 0]));
    g.add(at(mesh(torus(0.06, 0.02, 6, 12, Math.PI), M("#f2e6cc")), [0.14, 0.36, 0], [0, 0, -40]));
    g.position.y = -0.1;
    return held(spec, g, bob(g, 0.4));
}

export function honey_dipper(spec) {
    const wood = WOOD("#d8a65a");
    const g = group(at(mesh(cyl(0.02, 0.02, 0.5, 8), wood), [0, 0.1, 0]));
    for (let i = 0; i < 4; i += 1) g.add(at(mesh(cyl(0.07 - (i % 2) * 0.02, 0.07 - (i % 2) * 0.02, 0.04, 12), wood), [0, 0.4 + i * 0.04, 0]));
    g.add(at(mesh(sphere(0.07, 10, 8), mat("Honey", "#f2a81d", { rough: 0.1, opacity: 0.85 })), [0, 0.32, 0], [0, 0, 0], [1, 1.5, 1]));
    return held(spec, g, bob(g, 0.4));
}

export function flower(spec, c) { // rose, magnolia, sunflower, bluebonnet, dogwood, cotton boll
    const type = spec.type || "rose";
    const g = group(mesh(tube([[0, -0.1, 0], [0.02, 0.25, 0], [0, 0.5, 0]], 0.012), M("#3f7a35")));
    g.add(at(mesh(extrudeShape(leafShape(0.1, 0.2, 0.6), 0.01, 0.003), M("#3f7a35")), [0.02, 0.18, 0], [0, 0, -50]));
    const head = group();
    if (type === "rose") for (let i = 0; i < 9; i += 1) head.add(at(mesh(new THREE.SphereGeometry(0.06 + i * 0.008, 10, 6, 0, Math.PI), M(c(spec.color, "red"), { rough: 0.5, side: THREE.DoubleSide })), [0, 0, 0], [0, i * 80, 0]));
    else if (type === "sunflower") { head.add(at(mesh(cyl(0.1, 0.1, 0.04, 20), M("#5a3a1c")), [0, 0, 0], [90, 0, 0])); for (let i = 0; i < 14; i += 1) head.add(at(mesh(extrudeShape(leafShape(0.06, 0.16, 0.6), 0.01, 0.003), M("#f4c430")), [Math.sin(i * 0.449) * 0.1, Math.cos(i * 0.449) * 0.1, 0], [0, 0, -i * 25.7])); }
    else if (type === "cotton") for (let i = 0; i < 4; i += 1) head.add(at(mesh(sphere(0.07, 10, 8), M("white", { rough: 1 })), [Math.cos(i * 1.57) * 0.06, 0.02, Math.sin(i * 1.57) * 0.06]));
    else if (type === "bluebonnet") for (let i = 0; i < 12; i += 1) head.add(at(mesh(sphere(0.03, 6, 4), M(i > 9 ? "white" : "#3a5fcd")), [Math.cos(i) * 0.03, -0.12 + i * 0.025, Math.sin(i) * 0.03]));
    else for (let i = 0; i < 5; i += 1) head.add(at(mesh(extrudeShape(leafShape(0.12, 0.16, 0.2), 0.01, 0.004), M(c(spec.color, type === "magnolia" ? "white" : "#f5e6f0"), { side: THREE.DoubleSide })), [0, 0, 0], [20, 0, i * 72]));
    head.position.y = 0.55;
    g.add(head);
    return held(spec, g, bob(g, 0.5));
}

export function cactus(spec) {
    const green = M("#4f8a3a", { rough: 0.7 });
    const g = group(at(mesh(capsule(0.08, 0.4), green), [0, 0.3, 0]), at(mesh(lathe([[0.001, 0], [0.16, 0], [0.18, 0.16], [0.001, 0.16]], 16), M("#b8622e")), [0, -0.05, 0]));
    for (const s of [1, -1]) g.add(mesh(tube([[0, 0.25 + s * 0.04, 0], [s * 0.16, 0.25 + s * 0.04, 0], [s * 0.16, 0.45, 0]], 0.05), green));
    return held(spec, g, bob(g, 0.3));
}

export function lightning_bolt(spec, c) {
    const g = group(mesh(extrude([[0.05, 0.45], [0.2, 0.45], [0.05, 0.08], [0.18, 0.08], [-0.15, -0.45], [-0.02, -0.06], [-0.15, -0.06]], 0.06, { bevel: 0.015 }), mat("Bolt", named(c(spec.color, "#ffd23f")), { emissive: named(c(spec.color, "#ffd23f")), rough: 0.3 })));
    g.position.y = 0.3;
    return held(spec, g, (dt, t) => { g.scale.setScalar(1 + Math.max(0, Math.sin(t * 10)) * 0.06); });
}

export function sparkler(spec) {
    const sparks = group();
    for (let i = 0; i < 18; i += 1) sparks.add(at(mesh(new THREE.OctahedronGeometry(0.025), mat("Spark", "#ffe28a", { emissive: "#ffd04a" })), [0, 0, 0]));
    const g = group(at(mesh(cyl(0.008, 0.008, 0.6, 4), M("#8a8f94", { metal: 0.6 })), [0, 0.25, 0]), sparks);
    sparks.position.y = 0.55;
    return held(spec, g, (dt, t) => sparks.children.forEach((s, i) => { const a = i * 2.39 + t * 6, r = ((t * 2 + i * 0.37) % 1) * 0.3; s.position.set(Math.cos(a) * r, Math.sin(a * 1.3) * r, Math.sin(a) * r); }));
}

export function star_wand(spec, c) {
    const g = group(at(mesh(cyl(0.015, 0.015, 0.6, 6), M("silver", { metal: 0.8 })), [0, 0.2, 0]), at(mesh(extrude(starPoints(5, 0.16, 0.07), 0.04, { bevel: 0.01 }), mat("Star", named(c(spec.color, "gold")), { metal: 0.8, rough: 0.25 })), [0, 0.6, 0]));
    return held(spec, g, (dt, t) => { g.children[1].rotation.y = t * 2; });
}

export function boomerang(spec, c) {
    const g = group(mesh(taperTube([[-0.35, 0.05, 0], [0, 0.18, 0], [0.35, 0.05, 0]], 0.06, 0.04), WOOD(c(spec.color, "#b07a3e"))));
    g.children[0].scale.z = 0.35;
    g.position.y = 0.15;
    return held(spec, g, (dt, t) => { g.rotation.y = Math.sin(t * 2) * 0.4; });
}

export function boxing_glove(spec, c) {
    const g = group(at(mesh(sphere(0.2, 16, 12), M(c(spec.color, "red"), { rough: 0.35 })), [0, 0.05, 0], [0, 0, 0], [1, 1.1, 1.2]), at(mesh(cyl(0.12, 0.12, 0.12, 14), M("white")), [0, -0.14, 0]));
    return held(spec, g, (dt, t, state) => { g.position.z = state?.moving ? Math.max(0, Math.sin(t * 8)) * 0.15 : 0; });
}

export function hockey_stick(spec, c) {
    const g = group(at(mesh(rbox(0.04, 1.3, 0.03, 0.01), WOOD("#d8b07a")), [0, 0.15, 0]), at(mesh(rbox(0.32, 0.1, 0.03, 0.02), M(c(spec.tape, "ink"))), [0.14, -0.52, 0]), at(mesh(rbox(0.05, 0.12, 0.035, 0.01), M("white")), [0, 0.7, 0]));
    g.rotation.z = 0.2;
    return held(spec, g, bob(g, 0.4));
}

export function fishing_rod(spec) {
    const g = group(mesh(taperTube([[0, -0.2, 0], [0, 0.6, 0.1], [0.1, 1.3, 0.35]], 0.025, 0.006), M("#3a2a1a", { rough: 0.3 })), at(mesh(cyl(0.06, 0.06, 0.06, 12), SILVER()), [0.05, 0.0, 0.05], [0, 0, 90]));
    const line = mesh(tube([[0.1, 1.3, 0.35], [0.25, 0.7, 0.6], [0.3, 0.1, 0.65]], 0.003, { segments: 12, radial: 3 }), M("white"));
    const bobber = at(mesh(sphere(0.05, 10, 8), M("red")), [0.3, 0.1, 0.65]);
    return held(spec, group(g, line, bobber), (dt, t) => { bobber.position.y = 0.1 + Math.sin(t * 3) * 0.04; });
}

export function rubber_tire(spec) { // Akron: Rubber Capital of the World
    const g = group(at(mesh(torus(0.22, 0.09, 12, 28), M("#222327", { rough: 0.9 })), [0, 0.2, 0]), at(mesh(cyl(0.14, 0.14, 0.08, 20), SILVER()), [0, 0.2, 0], [90, 0, 0]));
    for (let i = 0; i < 16; i += 1) { const a = (i / 16) * Math.PI * 2; g.add(at(mesh(rbox(0.04, 0.03, 0.16, 0.01), M("#2a2b30")), [Math.cos(a) * 0.31, 0.2 + Math.sin(a) * 0.31, 0], [0, 0, a * 180 / Math.PI])); }
    return held(spec, g, (dt, t) => { g.children[0].rotation.z = t; });
}

export function hourglass(spec) {
    const g = group(at(mesh(lathe([[0.12, 0], [0.12, 0.02], [0.02, 0.2], [0.12, 0.38], [0.12, 0.4]], 16), mat("Glass", "#dff3ff", { rough: 0.05, opacity: 0.4 })), [0, 0, 0]), at(mesh(cyl(0.15, 0.15, 0.03, 16), WOOD()), [0, 0, 0]), at(mesh(cyl(0.15, 0.15, 0.03, 16), WOOD()), [0, 0.4, 0]), at(mesh(cone(0.08, 0.1, 12), M("#e3c06a")), [0, 0.06, 0]));
    return held(spec, g, bob(g, 0.3));
}

export function gavel(spec) {
    const g = group(at(mesh(cyl(0.025, 0.025, 0.5, 8), WOOD("darkwood")), [0, 0.1, 0]), at(mesh(cyl(0.07, 0.07, 0.26, 14), WOOD("darkwood")), [0, 0.38, 0], [0, 0, 90]));
    for (const x of [0.1, -0.1]) g.add(at(mesh(torus(0.07, 0.01, 4, 14), BRASS()), [x, 0.38, 0], [0, 90, 0]));
    return held(spec, g, (dt, t, state) => { g.rotation.z = state?.mood === "done" ? Math.max(0, Math.sin(t * 8)) * 0.8 : 0.1; });
}

export function bone(spec) {
    const m = M("cream", { rough: 0.6 });
    const g = group(at(mesh(cyl(0.04, 0.04, 0.4, 10), m), [0, 0.2, 0]));
    for (const y of [0, 0.4]) for (const x of [-0.05, 0.05]) g.add(at(mesh(sphere(0.06, 10, 8), m), [x, y, 0]));
    g.rotation.z = 1.2; g.position.set(-0.2, 0.1, 0.1);
    return held(spec, g, bob(g, 0.4));
}

export function pipe_wrench(spec) { return wrench(spec); }

void DEG; void cone;
export const PROPS = {
    trumpet, trombone, sousaphone, snare_drum, bass_drum, cymbals, mace, baton, saxophone, clarinet, guitar, banjo, fiddle, ukulele, accordion, washboard, bagpipes,
    microphone, megaphone, pom_poms, foam_finger, flag, pennant, towel, parasol, umbrella, cane, cowbell, handbell, lantern, torch, pickaxe, gold_pan, shovel, axe, saw,
    oar, paddle, anchor, spyglass, compass, scroll, quill, kite, books, wrench, hammer, lasso, horseshoe, binoculars, clipboard, whistle, basketball, camera, sword, lance,
    trident, pitchfork, shield, rapier, fruit, corn, wheat, potato, cheese, grapes, pineapple, nut, snowball, crawfish, crab, lobster, fish, shell_conch, pretzel, bbq,
    beignet, pizza, bagel, chile, coffee, bread, syrup, honey_dipper, flower, cactus, lightning_bolt, sparkler, star_wand, boomerang, boxing_glove, hockey_stick,
    fishing_rod, rubber_tire, hourglass, gavel, bone, pipe_wrench,
};
