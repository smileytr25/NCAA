// Hats, helmets, crowns, and wreaths. Each sits on the crown of the ball and
// hides the headset band (the ear cups and mic stay — Pivot is still on air).
import * as THREE from "three";
import { DEG, V, at, faceOutAt, brimGeometry, capGeometry, cone, cyl, extrude, extrudeShape, group, lathe, leafShape, mat, mesh, mountAt, rbox, sphere, starPoints, taperTube, torus, tube } from "../geo.js";
import { named } from "./colors.js";
import { pattern } from "./patterns.js";

const M = (color, opts) => mat("Part", named(color), { rough: 0.7, ...opts });
const FELT = (color) => mat("Felt", named(color), { rough: 0.92 });
const METAL = (color = "silver", rough = 0.3) => mat("Metal", named(color), { rough, metal: 0.85 });
const CLOTH = (color, spec) => (spec?.pattern ? mat("Cloth", "#fff", { rough: 0.9, map: pattern({ ...spec.pattern, colors: spec.pattern.colors || [color, "white"] }) }) : mat("Cloth", named(color), { rough: 0.9 }));

/** Wrap a hat: tilt it jauntily and declare that it hides the headset band. */
function hat(spec, ...children) {
    const g = group(`Hat_${spec.kind}`, ...children);
    const tilt = group(null, g);
    tilt.rotation.set((spec.pitch ?? -6) * DEG, (spec.yaw ?? 0) * DEG, (spec.tilt ?? -7) * DEG, "YXZ");
    return { object: tilt, hides: spec.keepBand ? [] : ["HeadsetBand"] };
}

/** Crown of a hat as a lathe from a [radius, height] profile, open at the bottom. */
const crown = (profile, material, seg = 40) => mesh(lathe(profile, seg), material);

/** A star/diamond/disc emblem placed on the front of a hat. */
function emblem(spec, c, size = 0.18) {
    if (!spec) return null;
    const m = M(c(spec.color, "s"), { rough: 0.4, metal: spec.metal ? 0.7 : 0 });
    let geo;
    switch (spec.shape) {
        case "star": geo = extrude(starPoints(5, size, size * 0.42), 0.03, { bevel: 0.01 }); break;
        case "diamond": geo = extrude([[0, size], [size * 0.7, 0], [0, -size], [-size * 0.7, 0]], 0.03, { bevel: 0.01 }); break;
        case "bolt": geo = extrude([[-0.02, size], [size * 0.5, size], [size * 0.1, 0.02], [size * 0.45, 0.02], [-size * 0.35, -size * 1.1], [-size * 0.02, -size * 0.1], [-size * 0.4, -size * 0.1]], 0.03, { bevel: 0.01 }); break;
        case "anchor": return group(null, mesh(tube([[0, size, 0], [0, -size, 0]], 0.02), m), mesh(torus(size * 0.6, 0.02, 6, 20, Math.PI), m).rotateZ(Math.PI).translateY(size * 0.4), at(mesh(torus(0.04, 0.015, 6, 12), m), [0, size * 1.1, 0]));
        default: geo = new THREE.CylinderGeometry(size, size, 0.03, 28).rotateX(Math.PI / 2);
    }
    return mesh(geo, m);
}

// ------------------------------------------------------------------ caps and knits
export function cap(spec, c) {
    const body = CLOTH(c(spec.color, "p"), spec);
    const brimM = M(c(spec.brim, "s"), { rough: 0.8 });
    const dome = mesh(capGeometry(1.05, () => 0.44 * Math.PI), body);
    const brim = new THREE.Shape();
    brim.absellipse(0, 0, 0.62, 0.62, Math.PI, 0, true);
    const visor = mesh(extrudeShape(brim, 0.03, 0.012), brimM);
    visor.rotation.x = -Math.PI / 2 + 0.18;
    visor.position.set(0, 0.24, 0.92);
    const parts = [dome, visor, at(mesh(sphere(0.08, 12, 8), M(c(spec.button, "s"))), [0, 1.05, 0])];
    for (let i = 0; i < 6; i += 1) parts.push(at(mesh(tube(Array.from({ length: 10 }, (_, k) => { const th = (k / 9) * 0.44 * Math.PI; return [Math.sin(th) * Math.sin(i * Math.PI / 3) * 1.055, Math.cos(th) * 1.055, Math.sin(th) * Math.cos(i * Math.PI / 3) * 1.055]; }), 0.008, { segments: 12, radial: 4 }), M(c(spec.seam ?? spec.brim, "s"))), [0, 0, 0]));
    const e = emblem(spec.emblem, c, 0.2);
    if (e) parts.push(faceOutAt(group(null, e), 0, 38, 1.07));
    const out = hat({ pitch: -4, tilt: -4, ...spec }, ...parts);
    if (spec.backwards) out.object.rotation.y += Math.PI;
    return out;
}

export function beanie(spec, c) {
    const knit = mat("Knit", "#fff", { rough: 0.95, map: pattern({ type: spec.stripes ? "hstripes" : "knit", colors: [c(spec.color, "p"), c(spec.stripe ?? spec.color, "s")], repeat: spec.stripes ? [1, 6] : [24, 8] }) });
    const cuffM = mat("Knit", "#fff", { rough: 0.95, map: pattern({ type: "knit", colors: [c(spec.cuff ?? spec.color, "s")], repeat: [30, 2] }) });
    const parts = [
        mesh(capGeometry(1.07, () => 0.43 * Math.PI), knit),
        at(mesh(cyl(0.99, 1.02, 0.24, 48, true), cuffM), [0, 0.32, 0]),
        at(mesh(torus(1.0, 0.07, 10, 48), cuffM), [0, 0.43, 0], [90, 0, 0]),
        at(mesh(torus(1.01, 0.07, 10, 48), cuffM), [0, 0.21, 0], [90, 0, 0]),
    ];
    if (spec.pom !== false) {
        const pom = group();
        for (let i = 0; i < 14; i += 1) { const a = i * 2.4; pom.add(at(mesh(sphere(0.12, 10, 8), M(c(spec.pom ?? spec.cuff, "s"), { rough: 1 })), [Math.cos(a) * 0.1, Math.sin(i) * 0.08, Math.sin(a) * 0.1])); }
        pom.position.set(0, 1.12, 0);
        parts.push(pom);
    }
    if (spec.flaps) for (const s of [1, -1]) parts.push(at(mesh(extrudeShape(leafShape(0.42, 0.5, 0.2), 0.05, 0.02), knit), [s * 1.0, 0.3, 0.02], [180, s * 90, 0]));
    return hat({ pitch: -2, tilt: -3, ...spec }, ...parts);
}

export function bucket(spec, c) {
    const m = CLOTH(c(spec.color, "p"), spec);
    return hat(spec,
        crown([[0.9, 0.42], [0.88, 0.7], [0.78, 0.98], [0.5, 1.12], [0, 1.15]], m),
        at(mesh(brimGeometry(0.9, 1.3, (phi, t) => -t * 0.22), m), [0, 0.42, 0]),
        at(mesh(cyl(0.9, 0.9, 0.08, 40, true), M(c(spec.band, "s"))), [0, 0.48, 0]));
}

export function visor(spec, c) {
    const m = M(c(spec.color, "p"));
    const band = mesh(torus(1.02, 0.05, 8, 48, Math.PI * 1.3), m);
    band.rotation.set(Math.PI / 2, 0, -Math.PI * 0.15 - Math.PI / 2 + Math.PI);
    band.position.y = 0.38;
    const shape = new THREE.Shape(); shape.absellipse(0, 0, 0.62, 0.55, Math.PI, 0, true);
    const v = mesh(extrudeShape(shape, 0.03, 0.01), M(c(spec.brim ?? spec.color, "p")));
    v.rotation.x = -Math.PI / 2 + 0.25; v.position.set(0, 0.36, 0.92);
    return hat({ keepBand: true, ...spec }, band, v);
}

export function headband(spec, c) {
    const m = mat("Knit", "#fff", { rough: 0.95, map: pattern({ type: "hstripes", colors: [c(spec.color, "p"), c(spec.stripe ?? spec.color, "s")], repeat: [1, spec.stripes ? 3 : 1] }) });
    const band = at(mesh(cyl(1.0, 1.02, 0.22, 48, true), m), [0, 0.44, 0]);
    const g = group(null, band);
    if (spec.knot) for (const s of [1, -1]) g.add(at(mesh(extrudeShape(leafShape(0.18, 0.5, 0.3), 0.03, 0.01), m), [s * 0.08, 0.4, -1.0], [160, 0, s * 140]));
    return hat({ keepBand: true, pitch: -10, tilt: -4, ...spec }, g);
}

export function bandana(spec, c) {
    const m = CLOTH(c(spec.color, "p"), spec.pattern ? spec : { pattern: { type: "dots", colors: [c(spec.color, "p"), "white"], repeat: [10, 4] } });
    const g = group(null, mesh(capGeometry(1.04, (phi) => 0.36 * Math.PI + Math.max(0, -Math.cos(phi)) * 0.2), m));
    for (const s of [1, -1]) g.add(at(mesh(extrudeShape(leafShape(0.2, 0.42, 0.4), 0.03, 0.01), m), [s * 0.12, 0.62, -0.92], [200, 0, s * 150]));
    return hat({ pitch: -8, ...spec }, g);
}

// ------------------------------------------------------------------ brimmed hats
function crownWithBrim(spec, c, { profile, r1, curl = () => 0, brimY = 0.48, bandH = 0.12, bandR = null }) {
    const felt = spec.pattern ? CLOTH(c(spec.color, "p"), spec) : FELT(c(spec.color, "p"));
    const parts = [crown(profile, felt), at(mesh(brimGeometry(profile[0][0] - 0.02, r1, curl, { thickness: 0.035 }), felt), [0, brimY, 0])];
    if (spec.band !== false) parts.push(at(mesh(cyl(bandR ?? profile[0][0] + 0.012, (bandR ?? profile[0][0]) + 0.015, bandH, 48, true), M(c(spec.band, "s"), { rough: 0.6 })), [0, brimY + bandH / 2 + 0.01, 0]));
    return parts;
}

export function cowboy(spec, c) {
    // Cattleman crown with a center crease and pinched front; brim rolled up at the sides.
    const pinch = (spec.crease ?? 1);
    const profile = [[0.86, 0.5], [0.86, 0.7], [0.82, 0.95], [0.66, 1.18], [0.4, 1.2 - 0.06 * pinch], [0.0, 1.12 - 0.08 * pinch]];
    const parts = crownWithBrim(spec, c, { profile, r1: (phi) => 1.6 + Math.cos(phi) * 0.12, curl: (phi, t) => Math.pow(Math.abs(Math.sin(phi)), 2) * t * t * (spec.roll ?? 0.5) - Math.pow(Math.max(0, Math.cos(phi)), 4) * t * 0.08 });
    parts[0].scale.set(0.98, 1, 1.12);
    if (spec.concho) parts.push(at(mesh(cyl(0.07, 0.07, 0.03, 16), METAL(c(spec.concho, "silver"))), [0.5, 0.58, 0.72], [90, 30, 0]));
    if (spec.feather) parts.push(at(mesh(extrudeShape(leafShape(0.12, 0.6, 0.6), 0.02, 0.01), M(c(spec.feather))), [0.75, 0.6, 0.35], [0, -30, -55]));
    return hat({ pitch: -10, tilt: -8, ...spec }, ...parts);
}

export function stetson(spec, c) { return cowboy({ crease: 1.4, roll: 0.25, ...spec }, c); }

export function top_hat(spec, c) {
    const h = spec.height || 1;
    const silk = M(c(spec.color, "black"), { rough: 0.35 });
    const parts = [crown([[0.74, 0.5], [0.72, 0.9], [0.72, 1.2 + 0.4 * h], [0.78, 1.5 + 0.45 * h], [0, 1.5 + 0.45 * h]], silk),
        at(mesh(brimGeometry(0.72, (phi) => 1.12 + Math.cos(phi) * 0.05, (phi, t) => Math.pow(Math.abs(Math.sin(phi)), 2) * t * t * 0.22), silk), [0, 0.5, 0]),
        at(mesh(cyl(0.735, 0.735, 0.18, 40, true), M(c(spec.band, "s"))), [0, 0.62, 0])];
    return hat({ pitch: -6, tilt: -10, ...spec }, ...parts);
}

export function boater(spec, c) {
    const straw = mat("Straw", named(c(spec.color, "straw")), { rough: 0.8, map: pattern({ type: "knit", colors: [c(spec.color, "straw")], repeat: [40, 6] }) });
    return hat({ pitch: -6, tilt: -10, ...spec }, crown([[0.82, 0.5], [0.82, 0.86], [0, 0.86]], straw), at(mesh(brimGeometry(0.8, 1.3), straw), [0, 0.5, 0]), at(mesh(cyl(0.83, 0.83, 0.16, 40, true), M(c(spec.band, "p"))), [0, 0.6, 0]));
}

export function straw(spec, c) {
    const straw = mat("Straw", named(c(spec.color, "straw")), { rough: 0.85, map: pattern({ type: "knit", colors: [c(spec.color, "straw")], repeat: [50, 10] }) });
    return hat({ pitch: -8, tilt: -8, ...spec }, crown([[0.86, 0.48], [0.84, 0.82], [0.68, 1.06], [0, 1.1]], straw), at(mesh(brimGeometry(0.84, 1.62, (phi, t) => -t * t * 0.18 + Math.sin(phi * 3) * t * 0.03), straw), [0, 0.48, 0]), at(mesh(cyl(0.86, 0.86, 0.12, 40, true), M(c(spec.band, "p"))), [0, 0.56, 0]));
}

export function fedora(spec, c) {
    const parts = crownWithBrim(spec, c, { profile: [[0.84, 0.5], [0.83, 0.82], [0.72, 1.06], [0.36, 1.1], [0, 1.02]], r1: 1.32, curl: (phi, t) => (Math.cos(phi) < 0 ? 1 : -0.4) * t * t * 0.18 });
    return hat({ pitch: -6, tilt: -10, ...spec }, ...parts);
}

export function bowler(spec, c) {
    const felt = FELT(c(spec.color, "black"));
    return hat({ pitch: -6, tilt: -8, ...spec }, crown([[0.82, 0.5], [0.86, 0.8], [0.74, 1.12], [0, 1.2]], felt), at(mesh(brimGeometry(0.82, 1.12, (phi, t) => Math.pow(Math.abs(Math.sin(phi)), 2) * t * 0.14), felt), [0, 0.5, 0]), at(mesh(cyl(0.835, 0.835, 0.1, 40, true), M(c(spec.band, "s"))), [0, 0.56, 0]));
}

export function campaign(spec, c) { // ranger "Montana peak"
    const felt = FELT(c(spec.color, "#8a6a3a"));
    const peak = crown([[0.86, 0.5], [0.8, 0.9], [0.4, 1.32], [0, 1.52]], felt, 4);
    peak.rotation.y = Math.PI / 4;
    return hat({ pitch: -6, tilt: -4, ...spec }, peak, at(mesh(brimGeometry(0.84, 1.55), felt), [0, 0.5, 0]), at(mesh(cyl(0.86, 0.86, 0.1, 40, true), M(c(spec.band, "#5a3a1c"))), [0, 0.55, 0]));
}

export function tricorne(spec, c) {
    const felt = FELT(c(spec.color, "black"));
    const trim = M(c(spec.trim, "gold"), { rough: 0.5, metal: 0.4 });
    // Brim cocked up on three sides: radius and height both peak at three corners.
    const corners = (phi) => Math.pow(Math.abs(Math.cos((phi + Math.PI) * 1.5)), 0.6);
    const r1 = (phi) => 1.2 + corners(phi) * 0.28;
    const curl = (phi, t) => Math.pow(t, 1.6) * (0.78 - corners(phi) * 0.3);
    const parts = [crown([[0.84, 0.48], [0.82, 0.8], [0.6, 1.04], [0, 1.08]], felt), at(mesh(brimGeometry(0.82, r1, curl, { seg: 96 }), felt), [0, 0.46, 0])];
    for (let i = 0; i < 96; i += 4) {
        const phi = (i / 96) * Math.PI * 2;
        if (spec.trim === false) break;
        parts.push(at(mesh(sphere(0.03, 6, 4), trim), [Math.sin(phi) * r1(phi), 0.46 + curl(phi, 1) + 0.01, Math.cos(phi) * r1(phi)]));
    }
    if (spec.cockade !== false) parts.push(at(mesh(cyl(0.14, 0.14, 0.04, 20), M(c(spec.cockade, "s"))), [0.68, 0.86, 0.5], [70, 0, -50]));
    return hat({ pitch: -4, tilt: -6, ...spec }, ...parts);
}

export function bicorne(spec, c) {
    // Napoleonic/naval: tall crescent worn side to side ("athwart") or fore and aft.
    const felt = FELT(c(spec.color, "black"));
    const sh = new THREE.Shape();
    sh.moveTo(-1.4, 0);
    sh.bezierCurveTo(-1.2, 0.5, -0.5, 0.95, 0, 0.98);
    sh.bezierCurveTo(0.5, 0.95, 1.2, 0.5, 1.4, 0);
    sh.quadraticCurveTo(0, 0.15, -1.4, 0);
    const blade = mesh(extrudeShape(sh, 0.5, 0.06), felt);
    blade.position.y = 0.48;
    if (spec.foreAft) blade.rotation.y = Math.PI / 2;
    const parts = [blade, crown([[0.82, 0.46], [0.8, 0.7], [0, 0.72]], felt)];
    const trim = M(c(spec.trim, "gold"), { metal: 0.5, rough: 0.4 });
    parts.push(at(mesh(tube(Array.from({ length: 30 }, (_, i) => { const t = i / 29, x = -1.38 + t * 2.76; return [x, 0.5 + 0.98 * Math.pow(1 - Math.abs(x / 1.4), 0.55), 0.26]; }), 0.025, { segments: 60, radial: 5 }), trim), [0, 0, 0], [0, spec.foreAft ? 90 : 0, 0]));
    const cock = at(mesh(cyl(0.16, 0.16, 0.05, 24), M(c(spec.cockade, "s"))), spec.foreAft ? [0.28, 1.05, 0.3] : [0.35, 1.0, 0.28], [90, 0, 0]);
    parts.push(cock);
    if (spec.plume) parts.push(at(mesh(taperTube([[0, 0, 0], [0.05, 0.25, -0.05], [-0.05, 0.42, -0.2]], 0.1, 0.02), M(c(spec.plume, "white"), { rough: 1 })), spec.foreAft ? [0, 1.4, 0] : [0, 1.42, 0.05]));
    return hat({ pitch: -4, tilt: -5, ...spec }, ...parts);
}

export function pirate(spec, c) {
    const out = tricorne({ cockade: false, trim: spec.trim ?? "gold", ...spec }, c);
    if (spec.feather !== false) out.object.children[0].add(at(mesh(taperTube([[0, 0, 0], [0.15, 0.35, -0.1], [0.35, 0.6, -0.35], [0.55, 0.7, -0.6]], 0.11, 0.01, { ease: 1.4 }), M(c(spec.feather, "s"), { rough: 1 })), [0.5, 0.92, 0.2]));
    if (spec.skull) out.object.children[0].add(at(group(null, mesh(sphere(0.1, 14, 10), M("white")), at(mesh(sphere(0.022, 6, 4), M("ink")), [-0.035, 0.01, 0.09]), at(mesh(sphere(0.022, 6, 4), M("ink")), [0.035, 0.01, 0.09])), [0, 1.0, 1.12]));
    return out;
}

export function sailor(spec, c) { // "dixie cup"
    const white = M(c(spec.color, "white"), { rough: 0.85 });
    return hat({ pitch: -8, tilt: -14, ...spec }, crown([[0.8, 0.52], [0.86, 0.66], [0.78, 0.98], [0, 1.0]], white), at(mesh(brimGeometry(0.86, 1.04, (phi, t) => t * 0.32), white), [0, 0.52, 0]));
}

export function officer(spec, c) { // peaked service cap: Navy, military academies
    const top = M(c(spec.color, "white"), { rough: 0.6 });
    const band = M(c(spec.band, "black"), { rough: 0.5 });
    const visorM = M("black", { rough: 0.2 });
    const shape = new THREE.Shape(); shape.absellipse(0, 0, 0.62, 0.5, Math.PI, 0, true);
    const v = mesh(extrudeShape(shape, 0.025, 0.01), visorM); v.rotation.x = -Math.PI / 2 + 0.5; v.position.set(0, 0.5, 0.88);
    const parts = [at(mesh(cyl(1.18, 0.86, 0.24, 48), top), [0, 0.92, 0]), at(mesh(cyl(0.86, 0.86, 0.26, 48, true), band), [0, 0.68, 0]), v,
        at(mesh(tube([[-0.6, 0.6, 0.66], [0, 0.56, 0.98], [0.6, 0.6, 0.66]], 0.018), METAL(c(spec.braid, "gold"))), [0, 0, 0])];
    const badge = spec.badge === "anchor" ? emblem({ shape: "anchor", color: "gold", metal: true }, c, 0.12) : emblem({ shape: spec.badge || "star", color: "gold", metal: true }, c, 0.12);
    badge.position.set(0, 0.72, 0.9);
    parts.push(badge);
    return hat({ pitch: -4, tilt: -3, ...spec }, ...parts);
}

export function shako(spec, c) { // marching band / cadet shako with plume
    const body = M(c(spec.color, "p"), { rough: 0.55 });
    const trim = METAL(c(spec.trim, "gold"), 0.35);
    const shape = new THREE.Shape(); shape.absellipse(0, 0, 0.6, 0.45, Math.PI, 0, true);
    const v = mesh(extrudeShape(shape, 0.025, 0.01), M("black", { rough: 0.15 })); v.rotation.x = -Math.PI / 2 + 0.35; v.position.set(0, 0.5, 0.82);
    const parts = [crown([[0.82, 0.48], [0.86, 1.2], [0.9, 1.6], [0, 1.6]], body), at(mesh(cyl(0.9, 0.9, 0.05, 40), M(c(spec.top ?? spec.trim, "gold"), { metal: 0.5, rough: 0.35 })), [0, 1.62, 0]), v,
        at(mesh(cyl(0.835, 0.835, 0.1, 40, true), trim), [0, 0.56, 0]),
        mesh(tube([[-0.82, 0.62, 0.1], [-0.4, 0.4, 0.82], [0.4, 0.4, 0.82], [0.82, 0.62, 0.1]], 0.02), trim)];
    const plate = emblem({ shape: spec.badge || "star", color: spec.trim ?? "gold", metal: true }, c, 0.22);
    plate.position.set(0, 1.05, 0.9); plate.rotation.x = -0.04;
    parts.push(plate);
    // Plume: a tall fluffy column, often in the school's second color.
    const plume = group();
    for (let i = 0; i < 9; i += 1) plume.add(at(mesh(sphere(0.12 - i * 0.004, 10, 8), M(c(spec.plume, "s"), { rough: 1 })), [Math.sin(i * 2.1) * 0.03, i * 0.1, Math.cos(i * 2.1) * 0.03], [0, 0, 0], [1, 1.5, 1]));
    plume.position.set(0, 1.66, 0.6);
    plume.scale.setScalar(spec.plumeSize ?? 1);
    parts.push(plume);
    const out = hat({ pitch: -3, tilt: -2, ...spec }, ...parts);
    const sway = plume;
    return { ...out, tick: (dt, t, state) => { sway.rotation.z = Math.sin(t * (state?.moving ? 9 : 2)) * 0.08; } };
}

export function busby(spec, c) { // tall bearskin-style cap (Highlanders' pipe bands, guards)
    const fur = mat("Fur", named(c(spec.color, "black")), { rough: 1 });
    const parts = [mesh(capGeometry(1.08, (phi) => (Math.cos(phi) > 0.3 ? 0.3 : 0.42) * Math.PI), fur), at(mesh(sphere(0.86, 24, 16), fur), [0, 1.42, -0.08], [0, 0, 0], [1, 1.2, 1])];
    if (spec.plume) parts.push(at(mesh(capsule(0.08, 0.5), M(c(spec.plume, "white"), { rough: 1 })), [0.8, 1.2, 0.2], [0, 0, -10]));
    return hat({ pitch: -2, tilt: -3, ...spec }, ...parts);
}

export function tam(spec, c) { // tam o'shanter with toorie, often in tartan
    const m = spec.pattern ? CLOTH(c(spec.color, "p"), spec) : mat("Knit", "#fff", { rough: 0.95, map: pattern({ type: "plaid", colors: [c(spec.color, "p"), c(spec.color2, "s"), c(spec.color3, "black")], repeat: [6, 3] }) });
    const disc = mesh(sphere(1.25, 40, 16), m);
    disc.scale.set(1, 0.32, 1);
    disc.position.set(0.1, 0.92, -0.05);
    const band = at(mesh(cyl(0.9, 0.92, 0.14, 40, true), mat("Dicing", "#fff", { rough: 0.9, map: pattern({ type: "checker", colors: [c(spec.band ?? spec.color2, "s"), "white"], repeat: [16, 1] }) })), [0, 0.62, 0]);
    const toorie = group();
    for (let i = 0; i < 10; i += 1) toorie.add(at(mesh(sphere(0.09, 8, 6), M(c(spec.toorie, "red"), { rough: 1 })), [Math.cos(i * 2.4) * 0.07, Math.sin(i) * 0.05, Math.sin(i * 2.4) * 0.07]));
    toorie.position.set(0.1, 1.33, -0.05);
    return hat({ pitch: -6, tilt: -18, ...spec }, disc, band, toorie);
}

export function beret(spec, c) {
    const m = FELT(c(spec.color, "p"));
    const d = mesh(sphere(1.12, 40, 16), m); d.scale.set(1, 0.3, 1); d.position.set(0.12, 0.92, 0);
    return hat({ pitch: -6, tilt: -18, ...spec }, d, at(mesh(cyl(0.88, 0.9, 0.1, 40, true), m), [0, 0.68, 0]), at(mesh(cyl(0.02, 0.02, 0.1, 6), m), [0.12, 1.28, 0]));
}

// ------------------------------------------------------------------ helmets
export function greek_helmet(spec, c) {
    // Corinthian-style bronze helmet, face open for Pivot, with a horsehair crest.
    const bronze = METAL(c(spec.color, "#c08a3e"), 0.35);
    const parts = [mesh(capGeometry(1.06, (phi) => {
        const front = Math.cos(phi);
        // Open at the face; cheek guards come down on either side.
        return front > 0.55 ? 0.3 * Math.PI : 0.52 * Math.PI + Math.max(0, Math.abs(Math.sin(phi)) - 0.5) * 0.25;
    }), bronze)];
    parts.push(at(mesh(torus(1.07, 0.03, 6, 64), bronze), [0, 0.6, 0], [90, 0, 0]));
    // Crest holder + crest (fore-aft for Spartan hoplites, transverse when spec.transverse).
    const crestM = M(c(spec.crest, "red"), { rough: 1 });
    const crestG = group();
    for (let i = 0; i <= 16; i += 1) {
        const t = i / 16, a = (0.2 - t * 0.95) * Math.PI;
        const tuft = mesh(taperTube([[0, 0, 0], [0, 0.32, 0], [0, 0.46, -0.1]], 0.1, 0.03, { segments: 8, radial: 8 }), crestM);
        tuft.scale.x = 0.5;
        const p = V(0, Math.cos(a) * 1.08, Math.sin(a) * 1.08);
        tuft.position.copy(p);
        tuft.quaternion.setFromUnitVectors(V(0, 1, 0), p.clone().normalize());
        if (t > 0.08) crestG.add(tuft);
    }
    crestG.rotation.x = -0.12;
    if (spec.transverse) crestG.rotation.y = Math.PI / 2;
    parts.push(crestG);
    parts.push(mesh(tube([[0, 0.9, 0.6], [0, 0.3, 1.06], [0, 0.0, 1.1]], 0.05, { segments: 12 }), bronze)); // nasal guard
    if (spec.lambda) { // Λ for Lacedaemon, on the brow
        const l = mesh(extrude([[-0.13, -0.14], [-0.05, 0.14], [0.05, 0.14], [0.13, -0.14], [0.07, -0.14], [0, 0.06], [-0.07, -0.14]], 0.02, { bevel: 0.006 }), M(c(spec.crest, "red")));
        parts.push(faceOutAt(group(null, l), 0, 40, 1.08));
    }
    return hat({ pitch: -4, tilt: -3, ...spec }, ...parts);
}

export function viking_helmet(spec, c) {
    // Historically accurate spangenhelm (no horns): segmented dome, brow band, nasal.
    const iron = METAL(c(spec.color, "steel"), 0.45);
    const bands = METAL(c(spec.trim, "brass"), 0.35);
    const parts = [mesh(capGeometry(1.06, () => 0.4 * Math.PI), iron), at(mesh(torus(1.0, 0.06, 8, 64), bands), [0, 0.3, 0], [90, 0, 0])];
    for (let i = 0; i < 4; i += 1) {
        const yaw = i * 90 + 45;
        parts.push(mesh(tube(Array.from({ length: 10 }, (_, k) => { const th = (k / 9) * 0.4 * Math.PI; return [Math.sin(th) * Math.sin(yaw * DEG) * 1.08, Math.cos(th) * 1.08, Math.sin(th) * Math.cos(yaw * DEG) * 1.08]; }), 0.045, { segments: 16, radial: 6 }), bands));
    }
    parts.push(mesh(tube([[0, 0.32, 0.95], [0, 0.12, 1.02], [0, -0.02, 1.04]], 0.06, { segments: 8 }), bands));
    if (spec.horns) for (const s of [1, -1]) parts.push(mesh(taperTube([[s * 0.7, 0.6, 0.1], [s * 1.1, 0.8, 0.1], [s * 1.25, 1.2, 0.0]], 0.12, 0.02), M("cream", { rough: 0.4 })));
    if (spec.fur) parts.push(at(mesh(torus(1.02, 0.12, 8, 48), mat("Fur", named(spec.fur), { rough: 1 })), [0, 0.22, 0], [90, 0, 0]));
    return hat({ pitch: -2, tilt: -3, ...spec }, ...parts);
}

export function knight_helmet(spec, c) {
    // Sallet with the visor raised so Pivot's face shows; optional plume.
    const steel = METAL(c(spec.color, "steel"), 0.25);
    const parts = [mesh(capGeometry(1.08, (phi) => (Math.cos(phi) > 0.5 ? 0.3 * Math.PI : 0.55 * Math.PI) + Math.max(0, -Math.cos(phi)) * 0.12), steel)];
    const visorShape = new THREE.Shape(); visorShape.absellipse(0, 0, 0.8, 0.3, 0, Math.PI, false);
    const v = mesh(extrudeShape(visorShape, 0.06, 0.02), steel);
    v.position.set(0, 0.82, 0.82); v.rotation.x = -0.75;
    parts.push(v);
    for (const x of [-0.35, 0, 0.35]) parts.push(at(mesh(rbox(0.18, 0.03, 0.04, 0.01), M("ink")), [x, 0.8, 0.98], [-40, 0, 0]));
    parts.push(at(mesh(cyl(0.12, 0.08, 0.2, 12), steel), [0, 1.12, -0.05]));
    if (spec.plume !== false) for (let i = 0; i < 5; i += 1) parts.push(at(mesh(taperTube([[0, 0, 0], [0, 0.3, -0.2], [0, 0.4, -0.6]], 0.1, 0.02), M(c(spec.plume ?? (i % 2 ? "s" : "p"), "p"), { rough: 1 })), [(i - 2) * 0.06, 1.2, -0.05], [0, (i - 2) * 12, 0]));
    if (spec.crest) parts.push(at(mesh(extrude([[-0.5, 0], [0.5, 0], [0.3, 0.3], [-0.3, 0.3]], 0.04), M(c(spec.crest, "s"))), [0, 1.0, 0], [0, 90, 0]));
    return hat({ pitch: -2, tilt: -3, ...spec }, ...parts);
}

export function hard_hat(spec, c) {
    const shell = M(c(spec.color, "yellow"), { rough: 0.35 });
    const parts = [mesh(capGeometry(1.1, () => 0.42 * Math.PI), shell), at(mesh(brimGeometry(1.0, (phi) => 1.18 + Math.max(0, Math.cos(phi)) * 0.22), shell), [0, 0.35, 0]),
        mesh(tube(Array.from({ length: 12 }, (_, k) => { const a = (-0.38 + (k / 11) * 0.76) * Math.PI; return [0, Math.cos(a) * 1.14, Math.sin(a) * 1.14]; }), 0.06, { segments: 24 }), shell)];
    if (spec.lamp) {
        parts.push(at(mesh(cyl(0.15, 0.17, 0.18, 20), METAL("brass")), [0, 0.86, 0.78], [60, 0, 0]));
        parts.push(at(mesh(cyl(0.12, 0.12, 0.02, 20), M("#fff6c8", { emissive: "#ffe9a0" })), [0, 0.94, 0.86], [60, 0, 0]));
    }
    return hat({ pitch: -6, tilt: -4, ...spec }, ...parts);
}

export function prospector(spec, c) { // slouch hat, dented crown, droopy brim
    const felt = FELT(c(spec.color, "#6b4a2b"));
    const cr = crown([[0.86, 0.5], [0.88, 0.8], [0.7, 1.08], [0.3, 1.02], [0, 1.08]], felt);
    cr.scale.set(1, 1, 1.08);
    return hat({ pitch: -8, tilt: -12, ...spec }, cr, at(mesh(brimGeometry(0.86, (phi) => 1.42 + Math.sin(phi * 2) * 0.06, (phi, t) => -t * t * (0.18 + Math.sin(phi * 3) * 0.06)), felt), [0, 0.5, 0]), at(mesh(cyl(0.875, 0.88, 0.1, 40, true), M(c(spec.band, "#3a281c"))), [0, 0.56, 0]));
}

export function engineer(spec, c) { // hickory-stripe railroad cap
    const m = mat("Cloth", "#fff", { rough: 0.9, map: pattern({ type: "stripes", colors: [c(spec.color, "#2f4a74"), "white"], repeat: [36, 1] }) });
    const shape = new THREE.Shape(); shape.absellipse(0, 0, 0.6, 0.48, Math.PI, 0, true);
    const v = mesh(extrudeShape(shape, 0.03, 0.01), m); v.rotation.x = -Math.PI / 2 + 0.25; v.position.set(0, 0.48, 0.86);
    const top = mesh(sphere(1.04, 40, 16), m); top.scale.set(1, 0.42, 1); top.position.y = 0.82;
    return hat({ pitch: -4, tilt: -6, ...spec }, at(mesh(cyl(0.9, 0.86, 0.36, 40, true), m), [0, 0.66, 0]), top, v);
}

export function coonskin(spec, c) {
    const fur = mat("Fur", named(c(spec.color, "#7a5a3a")), { rough: 1 });
    const ring = M(c(spec.ring, "#3a2818"), { rough: 1 });
    const parts = [mesh(capGeometry(1.08, () => 0.45 * Math.PI), fur)];
    const path = [[0.1, 0.5, -0.9], [0.25, 0.1, -1.05], [0.35, -0.3, -1.0], [0.4, -0.6, -0.92]];
    parts.push(mesh(taperTube(path, 0.16, 0.1), fur));
    const curve = new THREE.CatmullRomCurve3(path.map((p) => V(...p)));
    for (let i = 1; i < 6; i += 1) { const r = mesh(cyl(0.16 - i * 0.008, 0.16 - i * 0.008, 0.08, 14), ring); r.position.copy(curve.getPointAt(i / 6)); r.quaternion.setFromUnitVectors(V(0, 1, 0), curve.getTangentAt(i / 6)); parts.push(r); }
    return hat({ pitch: -2, tilt: -4, ...spec }, ...parts);
}

export function aviator(spec, c) { // leather flight cap with ear flaps and goggles on the brow
    const leather = M(c(spec.color, "leather"), { rough: 0.6 });
    const parts = [mesh(capGeometry(1.07, (phi) => 0.42 * Math.PI + Math.max(0, Math.abs(Math.sin(phi)) - 0.6) * 0.9), leather)];
    for (let k = 0; k < 6; k += 1) parts.push(mesh(tube(Array.from({ length: 10 }, (_, i) => { const th = (i / 9) * 0.4 * Math.PI; return [Math.sin(th) * Math.sin(k * 0.5 - 1.25) * 1.075, Math.cos(th) * 1.075, Math.sin(th) * Math.cos(k * 0.5 - 1.25) * 1.075]; }), 0.008, { segments: 10, radial: 4 }), M("#4a2e18")));
    if (spec.goggles !== false) {
        const gm = METAL("brass", 0.3), lens = M(c(spec.lens, "#7fc7e8"), { rough: 0.05, metal: 0.4 });
        for (const s of [1, -1]) {
            const ring = group(null, mesh(torus(0.19, 0.05, 10, 24), gm), at(mesh(sphere(0.19, 16, 10), lens), [0, 0, -0.06], [0, 0, 0], [1, 1, 0.4]));
            faceOutAt(ring, s * 22, 44, 1.06);
            parts.push(ring);
        }
        parts.push(mesh(tube([[-1.04, 0.62, 0], [-0.6, 0.8, 0.62], [0, 0.88, 0.76], [0.6, 0.8, 0.62], [1.04, 0.62, 0]], 0.03, { segments: 24 }), M("#3a2a1a")));
    }
    if (spec.scarf) parts.push(at(mesh(taperTube([[0, 0, 0], [0.4, -0.05, -0.2], [0.9, 0.1, -0.5]], 0.09, 0.05), M(c(spec.scarf, "white"), { rough: 1 })), [0.5, -0.65, -0.6]));
    return hat({ pitch: -2, tilt: -2, ...spec }, ...parts);
}

export function racing(spec, c) { // jockey skull cap with racing-silk cover
    const silk = mat("Silk", "#fff", { rough: 0.35, map: pattern({ type: spec.silks || "hstripes", colors: [c(spec.color, "p"), c(spec.color2, "s")], repeat: [4, 2] }) });
    const shape = new THREE.Shape(); shape.absellipse(0, 0, 0.5, 0.36, Math.PI, 0, true);
    const v = mesh(extrudeShape(shape, 0.025, 0.01), M(c(spec.color2, "s"))); v.rotation.x = -Math.PI / 2 + 0.3; v.position.set(0, 0.5, 0.86);
    return hat({ pitch: -4, tilt: -3, ...spec }, mesh(capGeometry(1.08, () => 0.45 * Math.PI), silk), v, at(mesh(sphere(0.13, 10, 8), M(c(spec.color2, "s"), { rough: 1 })), [0, 1.12, 0]));
}

export function mortarboard(spec, c) {
    const m = M(c(spec.color, "black"), { rough: 0.6 });
    const board = at(mesh(rbox(1.9, 0.06, 1.9, 0.02), m), [0, 1.02, 0], [0, 45, 0]);
    const tasselM = M(c(spec.tassel, "gold"), { rough: 1 });
    const tassel = group(null, at(mesh(sphere(0.07, 8, 6), tasselM), [0, 1.08, 0]), mesh(tube([[0, 1.07, 0], [0.6, 1.06, 0.4], [0.86, 1.0, 0.58]], 0.015), tasselM), at(mesh(cyl(0.04, 0.09, 0.4, 10), tasselM), [0.88, 0.8, 0.6]));
    if (spec.charm) tassel.add(at(mesh(rbox(0.12, 0.08, 0.02, 0.01), METAL("gold")), [0.88, 1.0, 0.62]));
    return hat({ pitch: -6, tilt: -6, ...spec }, mesh(capGeometry(1.05, () => 0.38 * Math.PI), m), board, tassel);
}

export function cavalier(spec, c) { // wide plumed hat, brim pinned up on one side (Cavaliers, Musketeers)
    const felt = FELT(c(spec.color, "black"));
    const parts = [crown([[0.86, 0.48], [0.86, 0.86], [0.72, 1.08], [0, 1.12]], felt),
        at(mesh(brimGeometry(0.86, 1.6, (phi, t) => (Math.sin(phi) < -0.3 ? t * t * 0.9 * -Math.sin(phi) : -t * t * 0.12)), felt), [0, 0.48, 0]),
        at(mesh(cyl(0.875, 0.88, 0.14, 40, true), M(c(spec.band, "s"))), [0, 0.56, 0])];
    const plumeM = M(c(spec.plume, "s"), { rough: 1 });
    for (let i = 0; i < 3; i += 1) parts.push(at(mesh(taperTube([[0, 0, 0], [-0.3, 0.45, -0.05], [-0.65, 0.6, -0.35], [-1.0, 0.45, -0.75]], 0.16 - i * 0.03, 0.02, { segments: 24, ease: 0.6 }), i ? M(c(i === 1 ? "white" : spec.plume, "s"), { rough: 1 }) : plumeM), [-0.55 + i * 0.05, 0.9 - i * 0.04, 0.35 - i * 0.08]));
    if (spec.brooch !== false) parts.push(at(mesh(cyl(0.1, 0.1, 0.04, 14), METAL("gold")), [-1.06, 0.92, 0.38], [0, 0, 70]));
    return hat({ pitch: -6, tilt: -10, ...spec }, ...parts);
}

// ------------------------------------------------------------------ crowns and wreaths
export function crown_royal(spec, c) {
    const gold = METAL(c(spec.color, "gold"), 0.25);
    const velvet = M(c(spec.velvet, "p"), { rough: 1 });
    const parts = [at(mesh(cyl(0.86, 0.84, 0.22, 48, true), gold), [0, 0.62, 0]), mesh(capGeometry(0.92, () => 0.36 * Math.PI), velvet)];
    parts[1].position.y = 0.32;
    for (let i = 0; i < 8; i += 1) {
        const a = (i / 8) * Math.PI * 2;
        const x = Math.sin(a) * 0.86, z = Math.cos(a) * 0.86;
        const pt = i % 2 ? mesh(extrude(starPoints(4, 0.11, 0.05, 45), 0.04), gold) : mesh(cone(0.1, 0.28, 4), gold);
        pt.position.set(x, i % 2 ? 0.86 : 0.86, z);
        pt.lookAt(0, pt.position.y, 0);
        parts.push(pt);
        parts.push(at(mesh(sphere(0.055, 10, 8), M(i % 4 === 0 ? "#c8102e" : i % 4 === 2 ? "#1f5fbf" : "#2f7a3e", { rough: 0.15, metal: 0.3 })), [Math.sin(a) * 0.88, 0.62, Math.cos(a) * 0.88]));
    }
    if (spec.arches !== false) {
        for (const r of [0, Math.PI / 2]) parts.push(at(mesh(torus(0.84, 0.035, 8, 40, Math.PI), gold), [0, 0.7, 0], [0, r * 180 / Math.PI, 0]));
        parts.push(at(mesh(sphere(0.1, 12, 10), gold), [0, 1.58, 0]));
        parts.push(at(mesh(extrude([[-0.03, 0], [0.03, 0], [0.03, 0.08], [0.1, 0.08], [0.1, 0.14], [0.03, 0.14], [0.03, 0.26], [-0.03, 0.26], [-0.03, 0.14], [-0.1, 0.14], [-0.1, 0.08], [-0.03, 0.08]], 0.03), gold), [0, 1.66, 0]));
    }
    return hat({ pitch: -4, tilt: -8, ...spec }, ...parts);
}

export function coronet(spec, c) { // ducal coronet: band of strawberry leaves
    const gold = METAL(c(spec.color, "gold"), 0.25);
    const parts = [at(mesh(cyl(0.86, 0.84, 0.18, 48, true), gold), [0, 0.64, 0])];
    if (spec.velvet) { const v = mesh(capGeometry(0.9, () => 0.36 * Math.PI), M(c(spec.velvet), { rough: 1 })); v.position.y = 0.34; parts.push(v); }
    for (let i = 0; i < 8; i += 1) {
        const a = (i / 8) * Math.PI * 2;
        const leaf = mesh(extrude([[0, 0], [0.12, 0.06], [0.14, 0.16], [0.06, 0.18], [0, 0.26], [-0.06, 0.18], [-0.14, 0.16], [-0.12, 0.06]], 0.03, { bevel: 0.008 }), gold);
        leaf.position.set(Math.sin(a) * 0.86, 0.72, Math.cos(a) * 0.86);
        leaf.rotation.y = a;
        parts.push(leaf);
        parts.push(at(mesh(sphere(0.045, 8, 6), M(i % 2 ? "#c8102e" : c(spec.gem, "s"), { rough: 0.15, metal: 0.3 })), [Math.sin(a) * 0.87, 0.64, Math.cos(a) * 0.87]));
    }
    return hat({ pitch: -4, tilt: -10, keepBand: true, ...spec }, ...parts);
}

const LEAF_SHAPES = {
    laurel: [0.12, 0.34, 0.8], oak: [0.2, 0.32, 0.3], ivy: [0.24, 0.26, 0.4], pine: [0.04, 0.3, 1], buckeye: [0.16, 0.42, 0.7], olive: [0.08, 0.3, 0.9], maple: [0.26, 0.26, 0.6], palm: [0.1, 0.5, 0.8], magnolia: [0.22, 0.4, 0.5], sycamore: [0.3, 0.3, 0.6],
};

export function wreath(spec, c) {
    const [w, h, sharp] = LEAF_SHAPES[spec.leaf || "laurel"];
    const leafM = M(c(spec.color, spec.leaf === "laurel" || spec.leaf === "olive" ? "gold" : "#3f7a35"), { rough: 0.6, metal: spec.leaf === "laurel" && !spec.color ? 0.6 : 0 });
    const parts = [];
    const n = spec.leaf === "buckeye" ? 10 : 22;
    for (let i = 0; i < n; i += 1) {
        const side = i < n / 2 ? 1 : -1, k = i % (n / 2);
        const yaw = side * (12 + k * (150 / (n / 2)));
        if (spec.leaf === "buckeye") { // palmate: five leaflets fanned
            const fan = group();
            for (let f = 0; f < 5; f += 1) fan.add(at(mesh(extrudeShape(leafShape(w, h * (1 - Math.abs(f - 2) * 0.15), sharp), 0.02, 0.008), leafM), [0, 0, 0], [0, 0, (f - 2) * 28]));
            mountAt(fan, yaw, 46, 1.02, { up: 0, face: 1 }); fan.rotateX(-1.1);
            parts.push(fan);
            continue;
        }
        const leaf = mesh(extrudeShape(leafShape(w, h, sharp), 0.02, 0.008), leafM);
        const o = group(null, leaf);
        mountAt(o, yaw, 48 + (k % 2) * 6, 1.01, { up: 0, face: 1 });
        o.rotateX(-1.25);
        o.rotateZ(side * (0.9 + (k % 2) * 0.3));
        parts.push(o);
    }
    if (spec.nuts) for (const s of [1, -1]) parts.push(at(group(null, mesh(sphere(0.12, 16, 12), M("#4a2511", { rough: 0.3 })), at(mesh(sphere(0.07, 10, 8), M("#c8a878", { rough: 0.8 })), [0, 0.04, 0.07])), [s * 0.5, 0.95, 0.5]));
    parts.push(at(mesh(torus(0.86, 0.02, 6, 48), M("#4a3a20")), [0, 0.68, 0], [90, 0, 0]));
    return hat({ pitch: -6, tilt: -6, keepBand: true, ...spec }, ...parts);
}

export function flower_crown(spec, c) { // haku lei / flower crown
    const parts = [];
    const colors = (spec.colors || ["#f7c948", "#f26b8a", "#ffffff", "#f39c32"]).map((x) => c(x));
    for (let i = 0; i < 18; i += 1) {
        const a = (i / 18) * Math.PI * 2, x = Math.sin(a) * 0.9, z = Math.cos(a) * 0.9;
        const bloom = group();
        for (let p = 0; p < 5; p += 1) bloom.add(at(mesh(sphere(0.08, 8, 6), M(colors[i % colors.length], { rough: 0.7 })), [Math.cos(p * 1.26) * 0.07, 0, Math.sin(p * 1.26) * 0.07], [0, 0, 0], [1, 0.4, 1]));
        bloom.add(at(mesh(sphere(0.035, 6, 4), M("yellow")), [0, 0.03, 0]));
        bloom.position.set(x, 0.66, z);
        bloom.lookAt(x * 2, 1.4, z * 2);
        bloom.rotateX(Math.PI / 2);
        parts.push(bloom);
        if (i % 2) parts.push(at(mesh(extrudeShape(leafShape(0.12, 0.26, 0.6), 0.015, 0.005), M("#2f7a3e")), [x * 1.04, 0.62, z * 1.04], [80, a * 180 / Math.PI, 0]));
    }
    return hat({ pitch: -6, tilt: -8, keepBand: true, ...spec }, ...parts);
}

export function propeller(spec, c) {
    const out = cap({ ...spec, kind: "propeller" }, c);
    const blades = group(null, at(mesh(cyl(0.02, 0.02, 0.2, 6), METAL()), [0, 0.1, 0]));
    for (const s of [1, -1]) blades.add(at(mesh(sphere(0.3, 16, 8), M(s > 0 ? c(spec.blade, "s") : c(spec.blade2 ?? spec.blade, "red"))), [s * 0.3, 0.2, 0], [0, 0, 0], [1, 0.08, 0.32]));
    blades.position.y = 1.08;
    out.object.children[0].add(blades);
    return { ...out, tick: (dt, t) => { blades.rotation.y = t * 14; } };
}

export function gator_hat(spec, c) { // the Gator Chomp, as a hat: open jaws with teeth
    const skin = M(c(spec.color, "#3d7a3a"), { rough: 0.55 });
    const belly = M(c(spec.belly, "#c9d48a"), { rough: 0.7 });
    const parts = [mesh(capGeometry(1.08, () => 0.42 * Math.PI), skin)];
    const upper = group();
    upper.add(at(mesh(sphere(1, 28, 16), skin), [0, 0, 0.75], [0, 0, 0], [0.62, 0.2, 1.0]));
    upper.add(at(mesh(sphere(1, 20, 12), belly), [0, -0.08, 0.8], [0, 0, 0], [0.56, 0.08, 0.92]));
    for (let i = 0; i < 8; i += 1) for (const s of [1, -1]) upper.add(at(mesh(cone(0.05, 0.14, 6), M("white", { rough: 0.3 })), [s * (0.52 - i * 0.04), -0.16, 0.12 + i * 0.2], [180, 0, 0]));
    for (const s of [1, -1]) upper.add(at(mesh(sphere(0.17, 14, 10), skin), [s * 0.3, 0.16, 0.18]), at(mesh(sphere(0.09, 10, 8), M("yellow", { rough: 0.2 })), [s * 0.32, 0.24, 0.28]), at(mesh(sphere(0.045, 8, 6), M("ink")), [s * 0.33, 0.26, 0.36]));
    for (const s of [1, -1]) upper.add(at(mesh(sphere(0.04, 8, 6), M("ink")), [s * 0.1, 0.1, 1.68]));
    upper.position.set(0, 0.96, 0.1);
    upper.rotation.x = -0.45;
    parts.push(upper);
    for (let i = 0; i < 5; i += 1) parts.push(at(mesh(cone(0.07, 0.16, 5), skin), [0, 0.95 - i * 0.12, -0.3 - i * 0.18], [-40 - i * 10, 0, 0]));
    void belly;
    return { ...hat({ pitch: -4, tilt: -4, ...spec }, ...parts), tick: (dt, t, state) => { upper.rotation.x = -0.35 - (state?.mood === "done" || state?.moving ? Math.max(0, Math.sin(t * 7)) * 0.4 : 0); } };
}

export function hog_hat(spec, c) { // Arkansas' foam Razorback hog hat
    const foam = M(c(spec.color, "p"), { rough: 0.85 });
    const parts = [mesh(capGeometry(1.06, () => 0.42 * Math.PI), foam)];
    const head = group();
    head.add(at(mesh(sphere(1, 28, 16), foam), [0, 0, 0], [0, 0, 0], [0.48, 0.38, 0.72]));
    head.add(at(mesh(cyl(0.14, 0.18, 0.18, 20), foam), [0, -0.04, 0.72], [90, 0, 0]));
    head.add(at(mesh(cyl(0.135, 0.135, 0.01, 20), M("#7a0e1e")), [0, -0.04, 0.82], [90, 0, 0]));
    for (const s of [1, -1]) {
        head.add(at(mesh(sphere(0.05, 8, 6), M("white", { rough: 0.3 })), [s * 0.17, 0.12, 0.4]));
        head.add(at(mesh(extrudeShape(leafShape(0.2, 0.26, 0.6), 0.04, 0.015), foam), [s * 0.26, 0.3, -0.05], [-20, 0, -s * 30]));
        head.add(mesh(taperTube([[s * 0.14, -0.2, 0.55], [s * 0.28, -0.16, 0.62], [s * 0.3, -0.02, 0.62]], 0.035, 0.005), M("white", { rough: 0.3 })));
    }
    for (let i = 0; i < 9; i += 1) head.add(at(mesh(cone(0.05, 0.22, 4), M("ink")), [0, 0.34 - Math.abs(i - 2) * 0.02, 0.4 - i * 0.12], [-30, 0, 0], [0.5, 1, 1]));
    head.position.set(0, 1.06, 0.02);
    parts.push(head);
    return hat({ pitch: -2, tilt: -3, ...spec }, ...parts);
}

export function cheesehead(spec, c) {
    const cheese = M(c(spec.color, "#f6b93b"), { rough: 0.55 });
    const wedge = mesh(extrude([[-1.25, 0], [1.25, 0], [0, 1.1]], 1.3, { bevel: 0.05 }), cheese);
    wedge.position.y = 0.48;
    const parts = [wedge];
    for (let i = 0; i < 8; i += 1) parts.push(at(mesh(sphere(0.1 + (i % 3) * 0.03, 10, 8), M("#c98a1c", { rough: 0.7 })), [Math.sin(i * 2.3) * 0.7, 0.62 + (i % 4) * 0.12, 0.66], [0, 0, 0], [1, 1, 0.25]));
    return hat({ pitch: -4, tilt: -6, ...spec }, ...parts);
}

export function houndstooth(spec, c) { // Bear Bryant's houndstooth fedora
    return fedora({ ...spec, pattern: { type: "houndstooth", colors: ["white", c(spec.color, "black")], repeat: [26, 8] }, band: spec.band ?? "black" }, c);
}

export function hood(spec, c) { // cloak hood (Ramblers, Paladins' surcoat hood, Explorers)
    const m = FELT(c(spec.color, "p"));
    return hat({ pitch: 0, tilt: 0, ...spec }, mesh(capGeometry(1.1, (phi) => (Math.cos(phi) > 0.4 ? 0.3 * Math.PI : 0.6 * Math.PI)), m), at(mesh(cone(0.2, 0.5, 12), m), [0, 0.6, -1.0], [-120, 0, 0]));
}

export function earmuffs(spec, c) {
    const fur = M(c(spec.color, "white"), { rough: 1 });
    return { object: group("Earmuffs", ...[1, -1].map((s) => at(mesh(sphere(0.33, 16, 12), fur), [s * 1.08, 0.08, -0.04]))), hides: ["HeadsetCup_A", "HeadsetCup_B"] };
}

export function wizard(spec, c) { // pointed hat (not used for religious figures)
    const m = FELT(c(spec.color, "p"));
    return hat({ pitch: -4, tilt: -10, ...spec }, crown([[0.86, 0.5], [0.6, 1.2], [0.2, 1.9], [0, 2.1]], m), at(mesh(brimGeometry(0.86, 1.4), m), [0, 0.5, 0]));
}

function capsule(r, len) { return new THREE.CapsuleGeometry(r, len, 6, 10); }

export const HEADWEAR = {
    cap, beanie, bucket, visor, headband, bandana, cowboy, stetson, top_hat, boater, straw, fedora, bowler, campaign,
    tricorne, bicorne, pirate, sailor, officer, shako, busby, tam, beret, greek_helmet, viking_helmet, knight_helmet,
    hard_hat, prospector, engineer, coonskin, aviator, racing, mortarboard, cavalier, crown_royal, coronet, wreath,
    flower_crown, propeller, gator_hat, hog_hat, cheesehead, houndstooth, hood, earmuffs, wizard,
};
void lathe; void cone;
