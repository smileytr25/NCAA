// Things Pivot rides. Each ride is built on the ground facing +Z with a
// "Saddle" node where Pivot sits, and animates its own gait (legs, wheels,
// paddlewheels, propellers, flames) so the whole thing moves as one.
import * as THREE from "three";
import { DEG, V, at, capsule, cone, cyl, extrude, extrudeShape, group, lathe, leafShape, mat, mesh, rbox, sphere, starPoints, taperTube, torus, tube } from "../geo.js";
import { named } from "./colors.js";
import { pattern } from "./patterns.js";

const M = (color, opts) => mat("Part", named(color), { rough: 0.6, ...opts });
const COAT = (color) => mat("Coat", named(color), { rough: 0.7 });
const METAL = (color = "silver", rough = 0.3) => mat("Metal", named(color), { rough, metal: 0.85 });

function ride(name, object, saddle, tick, extra = {}) {
    object.name = `Ride_${name}`;
    saddle.name = "Saddle";
    return { object, ride: true, riderScale: extra.riderScale ?? 0.62, tick, ...extra };
}
const busy = (state) => state?.moving || state?.mood === "working" || state?.mood === "done";

// ------------------------------------------------------------------ horses and friends
function leg(coat, hoofM, sockM, { upper = 0.55, lower = 0.62, r = 0.11, sock = false } = {}) {
    const hip = group();
    hip.add(mesh(taperTube([[0, 0, 0], [0, -upper * 0.5, 0.02], [0, -upper, 0]], r * 1.6, r, { segments: 10, radial: 10 }), coat));
    const knee = group();
    knee.position.y = -upper;
    knee.add(at(mesh(cyl(r * 0.75, r * 0.65, lower, 10), sock ? sockM : coat), [0, -lower / 2, 0]));
    knee.add(at(mesh(cyl(r * 0.85, r * 1.0, 0.12, 12), hoofM), [0, -lower - 0.04, 0.02]));
    hip.add(knee);
    hip.userData.knee = knee;
    return hip;
}

/**
 * A horse (or pony). Options: coat, mane, socks [fl, fr, bl, br], blaze,
 * tack: "western" | "english" | "racing" | "parade" | "none", blanket colors,
 * gait: "gallop" | "buck" | "trot" | "prance", size.
 */
export function horse(spec, c) {
    const size = spec.size ?? (spec.pony ? 0.78 : 1);
    const coat = COAT(c(spec.coat, "#7a4a26"));
    const maneM = mat("Mane", named(c(spec.mane, "#2a1a10")), { rough: 0.95 });
    const hoofM = M("#2a2420", { rough: 0.5 });
    const sockM = COAT(c(spec.sockColor, "white"));
    const root = group();
    const bodyG = group();
    bodyG.position.y = 1.55;
    root.add(bodyG);
    // Barrel, chest and haunch.
    bodyG.add(at(mesh(capsule(0.48, 1.2, 10, 20), coat), [0, 0, 0], [90, 0, 0]));
    bodyG.add(at(mesh(sphere(0.56, 24, 16), coat), [0, 0.06, 0.62]));
    bodyG.add(at(mesh(sphere(0.58, 24, 16), coat), [0, 0.08, -0.66]));
    // Neck and head.
    const neck = group();
    neck.position.set(0, 0.25, 0.85);
    neck.add(mesh(taperTube([[0, 0, 0], [0, 0.42, 0.28], [0, 0.82, 0.42]], 0.36, 0.22, { segments: 16, radial: 16 }), coat));
    const head = group();
    head.position.set(0, 0.86, 0.46);
    head.add(at(mesh(capsule(0.2, 0.42, 8, 14), coat), [0, -0.08, 0.26], [70, 0, 0]));
    head.add(at(mesh(sphere(0.2, 16, 12), coat), [0, -0.22, 0.58], [0, 0, 0], [0.95, 0.85, 1]));
    for (const s of [1, -1]) {
        head.add(at(mesh(sphere(0.055, 10, 8), M("ink", { rough: 0.2 })), [s * 0.17, 0.0, 0.28]));
        head.add(at(mesh(cone(0.07, 0.22, 8), coat), [s * 0.1, 0.22, 0.02], [-15, 0, s * -15]));
        head.add(at(mesh(sphere(0.03, 6, 4), M("ink")), [s * 0.07, -0.24, 0.76]));
    }
    if (spec.blaze !== false && (spec.blaze || spec.socks)) head.add(at(mesh(capsule(0.06, 0.38, 4, 8), sockM), [0, -0.04, 0.38], [70, 0, 0], [1, 1, 0.5]));
    neck.add(head);
    // Mane and forelock.
    for (let i = 0; i < 10; i += 1) {
        const t = i / 9;
        const tuft = mesh(taperTube([[0, 0, 0], [0.06, -0.08, -0.1], [0.1, -0.24, -0.14]], 0.09, 0.015), maneM);
        tuft.position.set(0, 0.3 + t * 0.62, -0.05 + t * 0.42);
        tuft.rotation.y = i % 2 ? 0.4 : -0.4;
        neck.add(tuft);
    }
    head.add(at(mesh(taperTube([[0, 0, 0], [0, -0.06, 0.12], [0, -0.16, 0.16]], 0.07, 0.01), maneM), [0, 0.2, 0.08]));
    if (spec.pony) for (let i = 0; i < 6; i += 1) neck.add(at(mesh(sphere(0.12, 8, 6), maneM), [Math.sin(i) * 0.06, 0.35 + i * 0.1, i * 0.07 - 0.04]));
    bodyG.add(neck);
    // Tail.
    const tail = group();
    tail.position.set(0, 0.25, -1.18);
    for (let i = 0; i < 7; i += 1) tail.add(mesh(taperTube([[0, 0, 0], [(i - 3) * 0.02, -0.15, -0.25], [(i - 3) * 0.05, -0.75, -0.35]], 0.06, 0.015), maneM));
    bodyG.add(tail);
    // Legs at shoulder and hip, with optional white socks.
    const socks = spec.socks || [];
    const legs = [[0.26, 0.62, 0], [-0.26, 0.62, 1], [0.26, -0.7, 2], [-0.26, -0.7, 3]].map(([x, z, i]) => {
        const l = leg(coat, hoofM, sockM, { sock: !!socks[i] });
        l.position.set(x, -0.25, z);
        bodyG.add(l);
        return l;
    });
    // Tack.
    const tack = spec.tack ?? "western";
    const saddle = group();
    saddle.position.set(0, 0.5, -0.05);
    if (tack !== "none") {
        const blanket = mat("Blanket", "#fff", { rough: 0.85, map: pattern({ type: spec.blanketPattern || "hstripes", colors: [c(spec.blanket, "p"), c(spec.blanket2, "s")], repeat: [1, 3] }) });
        bodyG.add(at(mesh(rbox(1.18, 0.05, 0.9, 0.04), blanket), [0, 0.47, -0.05], [0, 0, 0]));
        for (const s of [1, -1]) bodyG.add(at(mesh(rbox(0.05, 0.5, 0.88, 0.02), blanket), [s * 0.56, 0.24, -0.05], [0, 0, s * -8]));
        const leather = M(c(spec.saddle, "leather"), { rough: 0.55 });
        bodyG.add(at(mesh(rbox(0.7, 0.12, 0.7, 0.06), leather), [0, 0.53, -0.05]));
        if (tack === "western") bodyG.add(at(mesh(cyl(0.05, 0.04, 0.2, 10), leather), [0, 0.66, 0.26]), at(mesh(cyl(0.08, 0.08, 0.04, 12), leather), [0, 0.77, 0.26]));
        for (const s of [1, -1]) bodyG.add(mesh(tube([[s * 0.36, 0.5, -0.05], [s * 0.46, 0.0, -0.05], [s * 0.44, -0.3, -0.05]], 0.02), leather), at(mesh(torus(0.07, 0.02, 6, 12), METAL()), [s * 0.44, -0.36, -0.05], [0, 90, 0]));
        // Bridle and reins.
        head.add(mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([V(0.2, -0.2, 0.5), V(0, -0.12, 0.62), V(-0.2, -0.2, 0.5), V(-0.18, 0.1, 0.1), V(0, 0.18, 0.05), V(0.18, 0.1, 0.1)], true), 30, 0.018, 5, true), leather));
        if (tack === "parade" || spec.plume) head.add(at(mesh(taperTube([[0, 0, 0], [0, 0.3, -0.05], [0, 0.45, -0.2]], 0.08, 0.02), M(c(spec.plume, "s"), { rough: 1 })), [0, 0.3, 0.05]));
        if (tack === "racing") bodyG.add(at(mesh(rbox(0.3, 0.06, 0.5, 0.03), M(c(spec.saddle, "white"))), [0, 0.52, 0.05]));
    }
    if (spec.caparison) { // knight's draped cloth (Rutgers' Scarlet Knight, Army)
        const cloth = mat("Caparison", named(c(spec.caparison, "p")), { rough: 0.85, side: THREE.DoubleSide });
        const drape = mesh(new THREE.CylinderGeometry(0.62, 0.72, 0.62, 28, 1, true), cloth);
        drape.scale.set(1, 1, 2.0); drape.position.set(0, -0.05, -0.05);
        bodyG.add(drape);
    }
    bodyG.add(saddle);
    root.scale.setScalar(size);
    const gait = spec.gait ?? "gallop";
    return ride("horse", root, saddle, (dt, t, state) => {
        const go = busy(state);
        const speed = gait === "trot" ? 7 : gait === "prance" ? 5 : 9;
        const ph = t * (go ? speed : 2.2);
        const amp = go ? 1 : 0.12;
        if (gait === "buck" && go) {
            const k = Math.sin(ph * 0.5);
            bodyG.rotation.x = k * 0.32;
            bodyG.position.y = 1.55 + Math.abs(k) * 0.35;
            legs.forEach((l, i) => { l.rotation.x = (i < 2 ? -1 : 1) * Math.max(0, i < 2 ? -k : k) * 0.7; });
        } else {
            bodyG.rotation.x = Math.sin(ph) * 0.06 * amp;
            bodyG.position.y = 1.55 + Math.abs(Math.sin(ph)) * 0.16 * amp;
            const offsets = gait === "trot" ? [0, Math.PI, Math.PI, 0] : [0, 0.5, Math.PI, Math.PI + 0.5];
            legs.forEach((l, i) => {
                const s = Math.sin(ph + offsets[i]);
                l.rotation.x = s * 0.55 * amp * (gait === "prance" && i < 2 ? 1.4 : 1);
                l.userData.knee.rotation.x = Math.max(0, -Math.cos(ph + offsets[i])) * (i < 2 ? 0.9 : -0.7) * amp;
            });
        }
        neck.rotation.x = Math.sin(ph + 1) * 0.08 * amp;
        tail.rotation.x = 0.3 + Math.sin(ph * 0.5) * 0.15;
        tail.rotation.y = Math.sin(t * 1.7) * 0.2;
    }, { riderScale: spec.pony ? 0.7 : 0.62 });
}

export function camel(spec, c) { // dromedary, with a fringed blanket
    const coat = COAT(c(spec.coat, "#c8975a"));
    const out = horse({ ...spec, coat: spec.coat ?? "#c8975a", mane: "#a8743e", tack: "none", gait: "trot" }, c);
    const bodyG = out.object.children[0];
    bodyG.add(at(mesh(sphere(0.48, 20, 14), coat), [0, 0.52, -0.05], [0, 0, 0], [0.9, 0.85, 1.1]));
    const blanket = mat("Blanket", "#fff", { rough: 0.85, map: pattern({ type: "diamonds", colors: [c(spec.blanket, "p"), c(spec.blanket2, "s")], repeat: [3, 3] }) });
    bodyG.add(at(mesh(rbox(1.0, 0.05, 0.62, 0.03), blanket), [0, 0.42, -0.62]));
    const saddle = bodyG.getObjectByName("Saddle");
    saddle.position.set(0, 0.48, -0.62);
    // Longer legs, lower-slung neck.
    bodyG.children.forEach((child) => { if (child.userData.knee) { child.scale.y = 1.25; } });
    bodyG.position.y = 1.9;
    const tick = out.tick;
    return { ...out, tick: (dt, t, state) => { tick(dt, t, state); bodyG.position.y += 0.35; } };
}

// ------------------------------------------------------------------ wheels & rails
function wheel(r, spokes, rim, hub, width = 0.08) {
    const w = group(at(mesh(torus(r, width * 0.5, 8, 32), rim), [0, 0, 0], [0, 90, 0]), at(mesh(cyl(r * 0.18, r * 0.18, width * 1.4, 12), hub), [0, 0, 0], [0, 0, 90]));
    for (let i = 0; i < spokes; i += 1) w.add(at(mesh(cyl(0.02, 0.02, r * 2, 6), rim), [0, 0, 0], [(i / spokes) * 180, 0, 0]));
    return w;
}

export function wagon(spec, c) { // Conestoga "prairie schooner" with a pony team
    const root = group();
    const wood = M(c(spec.wood, "#9a6a3a"), { rough: 0.8 });
    const canvas = mat("Canvas", named(c(spec.canvas, "white")), { rough: 0.95, side: THREE.DoubleSide });
    const bed = group();
    bed.position.y = 0.95;
    bed.add(at(mesh(rbox(1.3, 0.5, 2.4, 0.05), wood), [0, 0, 0]));
    const bonnet = mesh(new THREE.CylinderGeometry(0.85, 0.85, 2.2, 24, 1, true, -Math.PI / 2, Math.PI), canvas);
    bonnet.rotation.x = Math.PI / 2; bonnet.rotation.y = Math.PI / 2; bonnet.position.set(0, 0.35, -0.15);
    bed.add(bonnet);
    for (const z of [-1.1, -0.4, 0.3]) bed.add(at(mesh(torus(0.86, 0.025, 6, 24, Math.PI), wood), [0, 0.35, z], [0, 0, 0]));
    if (spec.flag !== false) bed.add(at(mesh(cyl(0.02, 0.02, 1.2, 6), wood), [0.5, 1.3, -1.0]), at(mesh(new THREE.PlaneGeometry(0.6, 0.38).translate(0.3, 0, 0), M(c(spec.flagColor, "p"), { side: THREE.DoubleSide })), [0.52, 1.7, -1.0]));
    const seat = group(); seat.position.set(0, 0.32, 0.95); bed.add(seat);
    root.add(bed);
    const wheels = [[0.75, 0.55, 0.85], [-0.75, 0.55, 0.85], [0.75, 0.7, -0.95], [-0.75, 0.7, -0.95]].map(([x, r, z]) => { const w = wheel(r, 12, wood, M("ink")); w.position.set(x, r, z); root.add(w); return w; });
    // Two ponies in harness.
    const ponies = [0.5, -0.5].map((x) => { const p = horse({ pony: true, coat: spec.ponyCoat ?? "white", mane: spec.ponyMane ?? "#e8e0d0", tack: "none", gait: "gallop" }, c); p.object.position.set(x, 0, 3.0); p.object.scale.setScalar(0.62); root.add(p.object); return p; });
    root.add(mesh(tube([[0, 0.9, 1.2], [0, 0.9, 2.4]], 0.04), wood));
    ponies.forEach((p) => { const s = p.object.getObjectByName("Saddle"); if (s) s.name = "PonySaddle"; });
    return ride("wagon", root, seat, (dt, t, state) => { const k = busy(state) ? 4 : 0.4; wheels.forEach((w) => { w.rotation.x = t * k; }); ponies.forEach((p, i) => p.tick(dt, t + i * 0.3, state)); bed.rotation.z = Math.sin(t * k) * 0.015; }, { riderScale: 0.42 });
}

export function locomotive(spec, c) { // 4-4-0 American-type steam engine (Purdue's Boilermaker Special)
    const root = group();
    const black = M(c(spec.color, "#1d1d21"), { rough: 0.35, metal: 0.4 });
    const trim = METAL(c(spec.trim, "gold"), 0.25);
    const red = M(c(spec.accent, "#a32136"), { rough: 0.5 });
    root.add(at(mesh(cyl(0.5, 0.5, 2.2, 28), black), [0, 1.3, 0.4], [90, 0, 0]));
    for (const z of [-0.4, 0.4, 1.2]) root.add(at(mesh(torus(0.51, 0.03, 6, 28), trim), [0, 1.3, z]));
    root.add(at(mesh(lathe([[0.12, 0], [0.14, 0.4], [0.32, 0.7], [0.34, 0.78], [0.001, 0.78]], 20), black), [0, 1.7, 1.25]));
    root.add(at(mesh(lathe([[0.18, 0], [0.18, 0.12], [0.12, 0.3], [0.001, 0.34]], 20), trim), [0, 1.75, 0.45]));
    root.add(at(mesh(sphere(0.14, 12, 10), trim), [0, 1.36, 1.55]), at(mesh(cyl(0.12, 0.12, 0.05, 16), M("#fff6c8", { emissive: "#ffe9a0" })), [0, 1.36, 1.62], [90, 0, 0]));
    root.add(at(mesh(rbox(1.3, 0.45, 0.95, 0.05), red), [0, 1.32, -1.05]), at(mesh(rbox(1.5, 0.08, 1.15, 0.03), black), [0, 2.34, -1.05]), at(mesh(rbox(1.3, 1.2, 0.08, 0.03), red), [0, 1.7, -1.5]));
    for (const [x, z] of [[0.6, -0.6], [-0.6, -0.6], [0.6, -1.48], [-0.6, -1.48]]) root.add(at(mesh(cyl(0.04, 0.04, 0.9, 8), red), [x, 1.9, z]));
    root.add(at(mesh(rbox(1.2, 0.18, 3.1, 0.04), black), [0, 0.68, 0]));
    root.add(mesh(extrude([[-0.55, 0], [0.55, 0], [0, 0.55]], 0.3), red).translateZ(1.8).translateY(0.35).rotateX(-0.6));
    const wheels = [];
    for (const [z, r] of [[-0.7, 0.55], [0.2, 0.55], [1.15, 0.3], [1.6, 0.3]]) for (const x of [0.55, -0.55]) { const w = wheel(r, 10, red, trim, 0.1); w.position.set(x, r, z); root.add(w); wheels.push(w); }
    const rods = [0.62, -0.62].map((x) => { const rod = at(mesh(rbox(0.04, 0.06, 0.95, 0.02), METAL()), [x, 0.55, -0.25]); root.add(rod); return rod; });
    const seat = group(); seat.position.set(0, 1.5, -1.05); root.add(seat);
    if (spec.bell !== false) root.add(at(mesh(lathe([[0.001, 0.18], [0.08, 0.17], [0.12, 0.02], [0.13, 0]], 16), trim), [0, 1.8, -0.1]));
    const puffs = [];
    for (let i = 0; i < 5; i += 1) { const p = mesh(sphere(0.2, 12, 8), mat("Steam", "#f0f0f0", { rough: 1, opacity: 0.75 })); root.add(p); puffs.push(p); }
    return ride("locomotive", root, seat, (dt, t, state) => {
        const k = busy(state) ? 5 : 0.6;
        wheels.forEach((w) => { w.rotation.x = t * k; });
        rods.forEach((rod, i) => { rod.position.y = 0.55 + Math.sin(t * k + i) * 0.18; rod.position.z = -0.25 + Math.cos(t * k + i) * 0.18; });
        puffs.forEach((p, i) => { const u = (t * 0.8 + i / 5) % 1; p.position.set(Math.sin(i) * 0.1, 2.5 + u * 1.2, 1.25 - u * 1.4); p.scale.setScalar(0.6 + u * 1.4); p.material.opacity = 0.75 * (1 - u); });
    }, { riderScale: 0.5 });
}

export function steamboat(spec, c) { // Mississippi sternwheeler
    const root = group();
    const white = M(c(spec.color, "white"), { rough: 0.6 });
    const trim = M(c(spec.trim, "p"), { rough: 0.6 });
    root.add(at(mesh(rbox(1.7, 0.4, 3.4, 0.15), white), [0, 0.3, 0]), at(mesh(rbox(1.72, 0.08, 3.42, 0.04), trim), [0, 0.5, 0]));
    root.add(at(mesh(rbox(1.4, 0.6, 2.4, 0.05), white), [0, 0.85, -0.1]), at(mesh(rbox(1.5, 0.06, 2.6, 0.03), trim), [0, 1.18, -0.1]));
    root.add(at(mesh(rbox(0.8, 0.45, 0.8, 0.04), white), [0, 1.42, 0.3]));
    for (const x of [0.35, -0.35]) root.add(at(mesh(cyl(0.12, 0.12, 1.6, 14), M("ink")), [x, 2.0, 0.9]), at(mesh(cyl(0.2, 0.12, 0.2, 14), METAL("gold")), [x, 2.9, 0.9]));
    const wheelG = wheel(0.7, 10, M(c(spec.wheel, "s")), M("ink"), 1.2);
    wheelG.position.set(0, 0.7, -2.0);
    root.add(wheelG);
    const seat = group(); seat.position.set(0, 1.65, 0.3); root.add(seat);
    const water = at(mesh(new THREE.CircleGeometry(2.6, 32), mat("Water", "#3f7fbf", { rough: 0.2, metal: 0.1, opacity: 0.7 })), [0, 0.1, 0], [-90, 0, 0]);
    water.userData.noBounds = true;
    root.add(water);
    return ride("steamboat", root, seat, (dt, t, state) => { wheelG.rotation.x = t * (busy(state) ? 3 : 0.8); root.rotation.z = Math.sin(t * 1.2) * 0.02; }, { riderScale: 0.42 });
}

export function boat(spec, c) { // sailboat / rowboat / longship / pirate sloop
    const style = spec.style || "sail";
    const root = group();
    const hullM = M(c(spec.hull, style === "longship" ? "#7a4a26" : "p"), { rough: 0.6 });
    const hull = mesh(lathe([[0.001, 0], [0.5, 0.05], [0.75, 0.3], [0.8, 0.55], [0.82, 0.6]], 24), hullM);
    hull.scale.set(1, 1, 2.4); hull.position.y = 0.05;
    root.add(hull);
    root.add(at(mesh(cyl(0.78, 0.78, 0.04, 24), M(c(spec.deck, "#c8a06a"))), [0, 0.55, 0], [0, 0, 0], [1, 1, 2.35]));
    const seat = group(); seat.position.set(0, 0.6, -0.3); root.add(seat);
    let sail = null;
    if (style === "sail" || style === "pirate" || style === "longship") {
        root.add(at(mesh(cyl(0.04, 0.05, 2.6, 8), M("#8a5a2b")), [0, 1.85, 0.5]));
        const sailM = mat("Sail", "#fff", { rough: 0.9, side: THREE.DoubleSide, map: pattern({ type: style === "longship" ? "stripes" : "hstripes", colors: [c(spec.sail, style === "pirate" ? "black" : "white"), c(spec.sail2, style === "longship" ? "red" : spec.sail ?? "white")], repeat: [3, 1] }) });
        sail = mesh(new THREE.PlaneGeometry(style === "longship" ? 1.8 : 1.3, 1.6, 10, 6), sailM);
        sail.position.set(0, 2.0, 0.55);
        if (style !== "longship") { sail.rotation.y = Math.PI / 2; sail.position.set(0, 2.0, 0.0); }
        root.add(sail);
    }
    if (style === "longship") { // dragon prow and round shields along the rail
        root.add(mesh(taperTube([[0, 0.5, 1.8], [0, 1.2, 2.1], [0, 1.65, 1.9], [0, 1.6, 2.2]], 0.16, 0.06), hullM));
        root.add(at(mesh(cone(0.12, 0.3, 8), hullM), [0, 1.62, 2.3], [90, 0, 0]));
        for (let i = 0; i < 5; i += 1) for (const s of [1, -1]) root.add(at(mesh(cyl(0.22, 0.22, 0.04, 16), M(i % 2 ? c(spec.shield, "s") : c(spec.shield2, "p"))), [s * 0.82, 0.6, -1.2 + i * 0.6], [0, 0, 90]));
    }
    if (style === "row") for (const s of [1, -1]) root.add(at(mesh(cyl(0.025, 0.025, 1.6, 6), M("#c8a06a")), [s * 0.9, 0.55, 0], [0, 0, s * 70]));
    const water = at(mesh(new THREE.CircleGeometry(2.4, 32), mat("Water", "#3f7fbf", { rough: 0.2, metal: 0.1, opacity: 0.7 })), [0, 0.12, 0], [-90, 0, 0]);
    water.userData.noBounds = true;
    root.add(water);
    return ride("boat", root, seat, (dt, t, state) => {
        const k = busy(state) ? 2.4 : 1;
        root.rotation.z = Math.sin(t * k) * 0.05; root.rotation.x = Math.sin(t * k * 0.7) * 0.03;
        if (sail) { const pos = sail.geometry.attributes.position; for (let i = 0; i < pos.count; i += 1) { const x = pos.getX(i), y = pos.getY(i); pos.setZ(i, (1 - x * x) * 0.12 * (1 + Math.sin(t * 2 + y) * 0.2)); } pos.needsUpdate = true; }
    }, { riderScale: 0.6 });
}

export function surfboard(spec, c) {
    const root = group();
    const s = new THREE.Shape(); s.moveTo(0, -1.3); s.quadraticCurveTo(0.42, -0.9, 0.38, 0); s.quadraticCurveTo(0.34, 1.0, 0, 1.45); s.quadraticCurveTo(-0.34, 1.0, -0.38, 0); s.quadraticCurveTo(-0.42, -0.9, 0, -1.3);
    const board = mesh(extrudeShape(s, 0.08, 0.04), M(c(spec.color, "p"), { rough: 0.25 }));
    board.rotation.x = -Math.PI / 2;
    const stripe = mesh(rbox(0.08, 0.01, 2.6, 0.005), M(c(spec.stripe, "s")));
    stripe.position.y = 0.07;
    const deck = group(board, stripe);
    deck.position.y = 0.35;
    root.add(deck);
    const wave = mesh(new THREE.TorusGeometry(1.4, 0.45, 12, 32, Math.PI * 0.8), mat("Water", "#2f8fd0", { rough: 0.15, opacity: 0.8 }));
    wave.rotation.set(0, Math.PI / 2, -0.3); wave.position.set(0, 0.1, -0.2); wave.scale.set(1, 0.5, 1);
    wave.userData.noBounds = true;
    root.add(wave);
    const seat = group(); seat.position.set(0, 0.42, 0); deck.add(seat);
    return ride("surfboard", root, seat, (dt, t, state) => { const k = busy(state) ? 2.2 : 1; deck.rotation.z = Math.sin(t * k) * 0.12; deck.rotation.x = Math.sin(t * k * 0.7) * 0.06; deck.position.y = 0.35 + Math.sin(t * k) * 0.08; }, { riderScale: 0.82, standing: true });
}

export function skateboard(spec, c) {
    const root = group();
    const deck = mesh(rbox(0.6, 0.06, 1.7, 0.1), M(c(spec.color, "p"), { rough: 0.5 }));
    deck.position.y = 0.28;
    root.add(deck);
    const wheels = [];
    for (const z of [0.6, -0.6]) for (const x of [0.22, -0.22]) { const w = at(mesh(cyl(0.09, 0.09, 0.07, 14), M(c(spec.wheels, "s"))), [x, 0.1, z], [0, 0, 90]); root.add(w); wheels.push(w); }
    const seat = group(); seat.position.y = 0.33; root.add(seat);
    return ride("skateboard", root, seat, (dt, t, state) => { wheels.forEach((w) => { w.rotation.x = t * (busy(state) ? 12 : 1); }); }, { riderScale: 0.85, standing: true });
}

export function rocket(spec, c) {
    const root = group();
    const body = M(c(spec.color, "white"), { rough: 0.35, metal: 0.2 });
    const accent = M(c(spec.accent, "p"), { rough: 0.4 });
    const ship = group();
    ship.add(mesh(lathe([[0.001, 0], [0.42, 0.05], [0.5, 0.5], [0.5, 1.6], [0.36, 2.3], [0.12, 2.65], [0.001, 2.72]], 32), body));
    ship.add(at(mesh(cyl(0.505, 0.505, 0.22, 32, true), accent), [0, 1.2, 0]));
    for (let i = 0; i < 3; i += 1) { const fin = mesh(extrude([[0, 0], [0.55, -0.15], [0.5, 0.25], [0, 0.75]], 0.06), accent); fin.position.set(0, 0.1, 0); fin.rotation.y = (i / 3) * Math.PI * 2; fin.translateX(0.42); ship.add(fin); }
    ship.add(at(mesh(cyl(0.18, 0.18, 0.05, 20), mat("Glass", "#9ad1f5", { rough: 0.05, metal: 0.4 })), [0, 1.85, 0.42], [80, 0, 0]));
    const flame = group();
    for (let i = 0; i < 3; i += 1) flame.add(at(mesh(cone(0.3 - i * 0.08, 0.9 - i * 0.2, 16), mat("Flame", ["#ff7a1a", "#ffc93a", "#fff2b0"][i], { emissive: ["#ff7a1a", "#ffc93a", "#fff2b0"][i] })), [0, -0.4 + i * 0.08, 0], [180, 0, 0]));
    ship.add(flame);
    ship.rotation.x = Math.PI / 2 - 0.15;
    ship.position.set(0, 1.0, 1.2);
    root.add(ship);
    const seat = group(); seat.position.set(0, 0.42, 0.3); ship.add(seat);
    seat.rotation.x = -Math.PI / 2 + 0.15;
    return ride("rocket", root, seat, (dt, t, state) => { const k = busy(state) ? 1 : 0.5; flame.scale.set(1, k * (0.9 + Math.sin(t * 20) * 0.15), 1); root.position.y = 0.3 + Math.sin(t * 2) * 0.12; }, { riderScale: 0.48 });
}

export function biplane(spec, c) { // the 1903 Wright Flyer: canard biplane, pusher propellers
    const root = group();
    const cloth = M(c(spec.cloth, "cream"), { rough: 0.9, side: THREE.DoubleSide });
    const spruce = M("#b98b55", { rough: 0.7 });
    const plane = group();
    for (const y of [0, 0.8]) plane.add(at(mesh(rbox(4.2, 0.03, 0.75, 0.01), cloth), [0, y, 0]));
    for (let i = 0; i < 8; i += 1) plane.add(at(mesh(cyl(0.015, 0.015, 0.8, 5), spruce), [-1.95 + i * 0.56, 0.4, 0.3]), at(mesh(cyl(0.015, 0.015, 0.8, 5), spruce), [-1.95 + i * 0.56, 0.4, -0.3]));
    for (const y of [0.15, 0.45]) plane.add(at(mesh(rbox(0.9, 0.025, 0.28, 0.01), cloth), [0, y, 1.5]));
    plane.add(mesh(tube([[0.15, 0.0, 0.2], [0.15, 0.15, 1.5]], 0.012), spruce), mesh(tube([[-0.15, 0.0, 0.2], [-0.15, 0.15, 1.5]], 0.012), spruce));
    for (const x of [0.12, -0.12]) plane.add(at(mesh(rbox(0.02, 0.6, 0.25, 0.01), cloth), [x, 0.4, -1.4]));
    const props = [0.8, -0.8].map((x) => { const p = group(at(mesh(rbox(0.9, 0.05, 0.08, 0.02), spruce), [0, 0, 0])); p.position.set(x, 0.4, -0.5); plane.add(p); return p; });
    plane.position.y = 1.3;
    root.add(plane);
    const seat = group(); seat.position.set(-0.45, 0.04, 0.0); plane.add(seat);
    return ride("biplane", root, seat, (dt, t, state) => { props.forEach((p, i) => { p.rotation.z = t * (busy(state) ? 30 : 12) * (i ? -1 : 1); }); plane.rotation.z = Math.sin(t * 1.2) * 0.06; plane.position.y = 1.3 + Math.sin(t * 1.5) * 0.1; }, { riderScale: 0.62 });
}

export function blimp(spec, c) { // Akron's airship
    const root = group();
    const envelope = mesh(sphere(1, 32, 20), mat("Envelope", "#fff", { rough: 0.45, map: pattern({ type: "hstripes", colors: [c(spec.color, "#b9c0c8"), c(spec.color, "#b9c0c8")], repeat: [1, 1] }) }));
    envelope.scale.set(0.9, 0.9, 2.2);
    envelope.position.y = 3.3;
    root.add(envelope);
    root.add(at(mesh(cyl(0.905, 0.905, 0.3, 32, true), M(c(spec.band, "p"))), [0, 3.3, 0.3], [90, 0, 0], [1, 1, 1]));
    for (let i = 0; i < 4; i += 1) { const f = mesh(extrude([[0, 0], [0.7, 0], [0.5, 0.55], [0, 0.4]], 0.05), M(c(spec.fins, "s"))); f.position.set(0, 3.3, -1.6); f.rotation.set(0, Math.PI / 2, (i / 4) * Math.PI * 2); root.add(f); }
    const gondola = group(at(mesh(rbox(0.7, 0.32, 1.1, 0.1), M(c(spec.gondola, "white"))), [0, -0.06, 0]));
    gondola.position.set(0, 1.55, 0.3);
    for (const z of [0.6, 0.0]) root.add(mesh(tube([[0, 1.8, z], [0, 2.45, z * 1.4]], 0.015), M("ink")));
    root.add(gondola);
    const seat = group(); seat.position.set(0, 0.05, 0.0); gondola.add(seat);
    root.scale.setScalar(0.72);
    return ride("blimp", root, seat, (dt, t) => { root.position.y = Math.sin(t * 1.1) * 0.12; }, { riderScale: 0.6 });
}

export function balloon(spec, c) { // hot-air balloon (Albuquerque International Balloon Fiesta)
    const root = group();
    const env = mesh(lathe(Array.from({ length: 16 }, (_, i) => { const t = i / 15, a = t * Math.PI; return [Math.max(0.25, Math.sin(a * 0.95) * 1.2 * (t < 0.2 ? 0.6 + t * 2 : 1)), t * 2.6]; }), 32), mat("Envelope", "#fff", { rough: 0.6, map: pattern({ type: "stripes", colors: [c(spec.color, "p"), c(spec.color2, "s")], repeat: [8, 1] }) }));
    env.position.y = 1.9;
    root.add(env);
    const basket = group(at(mesh(cyl(0.5, 0.42, 0.55, 16), mat("Wicker", "#fff", { rough: 0.95, map: pattern({ type: "knit", colors: ["#9a6a3a"], repeat: [16, 4] }) })), [0, 0, 0]), at(mesh(torus(0.5, 0.05, 6, 16), M("#7a4a26")), [0, 0.27, 0], [90, 0, 0]));
    basket.position.y = 1.1;
    for (let i = 0; i < 4; i += 1) { const a = i * Math.PI / 2 + 0.78; root.add(mesh(tube([[Math.cos(a) * 0.4, 1.35, Math.sin(a) * 0.4], [Math.cos(a) * 0.3, 1.95, Math.sin(a) * 0.3]], 0.01), M("#5a3a1c"))); }
    const burner = at(mesh(cone(0.1, 0.3, 10), mat("Flame", "#ffb43a", { emissive: "#ff8a1a" })), [0, 1.65, 0]);
    root.add(basket, burner);
    const seat = group(); seat.position.set(0, 0.05, 0); basket.add(seat);
    return ride("balloon", root, seat, (dt, t) => { root.position.y = 0.2 + Math.sin(t * 0.9) * 0.15; burner.scale.y = 0.7 + Math.max(0, Math.sin(t * 3)) * 0.6; }, { riderScale: 0.42 });
}

export function cloud(spec, c) { // storm cloud with lightning (Thundering Herd, Red Storm, Golden Hurricane)
    const root = group();
    const cm = M(c(spec.color, "#d8dde5"), { rough: 1 });
    const puffs = group();
    for (let i = 0; i < 9; i += 1) puffs.add(at(mesh(sphere(0.45 + (i % 3) * 0.1, 16, 12), cm), [Math.cos(i * 0.7) * 0.9, (i % 3) * 0.12, Math.sin(i * 1.3) * 0.5]));
    puffs.position.y = 0.6;
    root.add(puffs);
    const bolt = mesh(extrude([[0.05, 0.45], [0.2, 0.45], [0.05, 0.08], [0.18, 0.08], [-0.15, -0.45], [-0.02, -0.06], [-0.15, -0.06]], 0.06), mat("Bolt", named(c(spec.bolt, "#ffd23f")), { emissive: named(c(spec.bolt, "#ffd23f")) }));
    bolt.position.set(0.5, -0.05, 0.3);
    if (spec.bolt !== false) root.add(bolt);
    const rain = [];
    if (spec.rain) for (let i = 0; i < 12; i += 1) { const d = at(mesh(capsule(0.012, 0.1), mat("Rain", "#9ad1f5", { opacity: 0.8 })), [Math.cos(i) * 0.8, 0, Math.sin(i * 1.9) * 0.4]); root.add(d); rain.push(d); }
    const seat = group(); seat.position.set(0, 1.1, 0); root.add(seat);
    return ride("cloud", root, seat, (dt, t, state) => { root.position.y = 0.6 + Math.sin(t * 1.4) * 0.12; bolt.visible = spec.bolt !== false && (busy(state) ? Math.sin(t * 9) > 0 : Math.sin(t * 2) > 0.85); rain.forEach((d, i) => { d.position.y = 0.3 - ((t * 2 + i * 0.17) % 1) * 0.9; }); }, { riderScale: 0.62 });
}

export function tornado(spec, c) { // Iowa State Cyclones
    const root = group();
    const funnel = group();
    for (let i = 0; i < 9; i += 1) funnel.add(at(mesh(torus(0.15 + i * 0.12, 0.08 + i * 0.012, 8, 24), M(c(spec.color, "#9aa3ad"), { rough: 1, opacity: 0.88 })), [Math.sin(i) * 0.08, 0.15 + i * 0.2, 0], [90, 0, 0]));
    root.add(funnel);
    const debris = [];
    for (let i = 0; i < 6; i += 1) { const d = mesh(rbox(0.1, 0.06, 0.04, 0.01), M(i % 2 ? c(spec.debris, "p") : c(spec.debris2, "s"))); root.add(d); debris.push(d); }
    const seat = group(); seat.position.set(0, 1.95, 0); root.add(seat);
    return ride("tornado", root, seat, (dt, t, state) => { const k = busy(state) ? 6 : 3; funnel.rotation.y = t * k; funnel.children.forEach((r, i) => { r.position.x = Math.sin(t * 2 + i * 0.7) * 0.1; }); debris.forEach((d, i) => { const a = t * k + i; d.position.set(Math.cos(a) * (0.6 + i * 0.1), 0.4 + i * 0.25, Math.sin(a) * (0.6 + i * 0.1)); d.rotation.set(t * 4, t * 3, 0); }); }, { riderScale: 0.55 });
}

export function race_car(spec, c) { // open-wheel Indianapolis racer
    const root = group();
    const paint = M(c(spec.color, "p"), { rough: 0.25, metal: 0.4 });
    const tire = M("#1d1d21", { rough: 0.9 });
    const body = mesh(lathe([[0.001, 0], [0.24, 0.1], [0.34, 0.9], [0.32, 1.9], [0.14, 2.6], [0.001, 2.7]], 20), paint);
    body.rotation.x = Math.PI / 2; body.position.set(0, 0.42, -1.2); body.scale.set(1.3, 1, 0.6);
    root.add(body);
    root.add(at(mesh(rbox(1.4, 0.04, 0.32, 0.02), M(c(spec.wing, "s"))), [0, 0.3, 1.45]), at(mesh(rbox(1.2, 0.05, 0.4, 0.02), M(c(spec.wing, "s"))), [0, 0.95, -1.45]));
    for (const x of [0.4, -0.4]) root.add(at(mesh(rbox(0.04, 0.5, 0.3, 0.02), paint), [x, 0.7, -1.45]));
    const wheels = [];
    for (const [x, z, r] of [[0.68, 1.0, 0.3], [-0.68, 1.0, 0.3], [0.72, -0.95, 0.38], [-0.72, -0.95, 0.38]]) { const w = at(mesh(cyl(r, r, 0.34, 20), tire), [x, r, z], [0, 0, 90]); root.add(w); wheels.push(w); }
    root.add(at(mesh(numeralDisc(c(spec.number, "white")), M(c(spec.number, "white"))), [0.36, 0.5, 0.2], [0, 90, 0]));
    const seat = group(); seat.position.set(0, 0.45, -0.25); root.add(seat);
    return ride("race_car", root, seat, (dt, t, state) => { wheels.forEach((w) => { w.rotation.x = t * (busy(state) ? 20 : 1); }); root.position.y = busy(state) ? Math.sin(t * 30) * 0.01 : 0; }, { riderScale: 0.42 });
}
function numeralDisc() { return new THREE.CircleGeometry(0.16, 20); }

export function motorcycle(spec, c) { // Milwaukee-built cruiser
    const root = group();
    const paint = M(c(spec.color, "p"), { rough: 0.2, metal: 0.5 });
    const chrome = METAL("silver", 0.15);
    const wheels = [1.0, -0.95].map((z) => { const w = group(at(mesh(torus(0.4, 0.11, 10, 28), M("#1d1d21", { rough: 0.9 })), [0, 0, 0], [0, 90, 0]), at(mesh(cyl(0.3, 0.3, 0.05, 20), chrome), [0, 0, 0], [0, 0, 90])); w.position.set(0, 0.5, z); root.add(w); return w; });
    root.add(at(mesh(sphere(0.35, 20, 12), paint), [0, 1.05, 0.35], [0, 0, 0], [0.8, 0.6, 1.4]));
    root.add(at(mesh(rbox(0.5, 0.45, 0.55, 0.1), chrome), [0, 0.65, 0.0]));
    root.add(mesh(tube([[0, 0.6, 1.0], [0, 1.2, 0.85], [0, 1.45, 0.75]], 0.05), chrome), at(mesh(cyl(0.025, 0.025, 1.1, 8), chrome), [0, 1.48, 0.75], [0, 0, 90]));
    root.add(at(mesh(rbox(0.5, 0.12, 0.8, 0.06), M("ink", { rough: 0.6 })), [0, 1.0, -0.45]), at(mesh(cyl(0.08, 0.1, 1.0, 12), chrome), [0.32, 0.5, -0.6], [90, 0, 0]));
    root.add(at(mesh(sphere(0.14, 14, 10), M("#fff6c8", { emissive: "#ffe9a0" })), [0, 1.25, 1.0]));
    const seat = group(); seat.position.set(0, 1.08, -0.4); root.add(seat);
    return ride("motorcycle", root, seat, (dt, t, state) => { wheels.forEach((w) => { w.rotation.x = t * (busy(state) ? 14 : 0.8); }); }, { riderScale: 0.48 });
}

export function tractor(spec, c) {
    const root = group();
    const paint = M(c(spec.color, "p"), { rough: 0.4, metal: 0.2 });
    const tire = M("#1d1d21", { rough: 0.95 });
    root.add(at(mesh(rbox(0.8, 0.7, 1.7, 0.1), paint), [0, 1.0, 0.4]), at(mesh(rbox(1.0, 0.1, 1.0, 0.05), paint), [0, 1.5, -0.5]));
    root.add(at(mesh(cyl(0.06, 0.06, 0.8, 10), M("ink")), [0.25, 1.75, 0.9]));
    const wheels = [];
    for (const [x, z, r] of [[0.75, -0.6, 0.75], [-0.75, -0.6, 0.75], [0.5, 1.0, 0.38], [-0.5, 1.0, 0.38]]) {
        const w = group(at(mesh(cyl(r, r, 0.4, 24), tire), [0, 0, 0], [0, 0, 90]), at(mesh(cyl(r * 0.6, r * 0.6, 0.42, 20), M(c(spec.rims, "s"))), [0, 0, 0], [0, 0, 90]));
        for (let i = 0; i < 12; i += 1) w.add(at(mesh(rbox(0.42, 0.08, 0.14, 0.02), tire), [0, Math.cos(i * 0.52) * r, Math.sin(i * 0.52) * r], [i * 30, 0, 0]));
        w.position.set(x, r, z); root.add(w); wheels.push(w);
    }
    const seat = group(); seat.position.set(0, 1.25, -0.5); root.add(seat);
    return ride("tractor", root, seat, (dt, t, state) => { wheels.forEach((w) => { w.rotation.x = t * (busy(state) ? 3 : 0.3); }); root.position.y = busy(state) ? Math.abs(Math.sin(t * 6)) * 0.03 : 0; }, { riderScale: 0.48 });
}

export function dog_sled(spec, c) { // sled with a husky pair
    const root = group();
    const wood = M("#b98b55", { rough: 0.7 });
    for (const x of [0.4, -0.4]) root.add(mesh(tube([[x, 0.05, -1.0], [x, 0.05, 0.8], [x, 0.3, 1.1]], 0.03), wood));
    root.add(at(mesh(rbox(0.9, 0.06, 1.5, 0.02), wood), [0, 0.32, -0.1]));
    root.add(at(mesh(rbox(0.9, 0.5, 0.04, 0.02), wood), [0, 0.6, -0.85]));
    const dogs = [0.38, -0.38].map((x) => {
        const d = group();
        const fur = COAT(c(spec.dog, "#7d8791"));
        d.add(at(mesh(capsule(0.17, 0.5, 6, 12), fur), [0, 0.42, 0], [90, 0, 0]), at(mesh(sphere(0.17, 14, 10), fur), [0, 0.6, 0.4]), at(mesh(sphere(0.1, 10, 8), COAT("white")), [0, 0.55, 0.55]));
        for (const s of [1, -1]) d.add(at(mesh(cone(0.06, 0.16, 6), fur), [s * 0.08, 0.78, 0.38]));
        const dl = [[0.08, 0.2], [-0.08, 0.2], [0.08, -0.2], [-0.08, -0.2]].map(([lx, lz]) => { const l = at(mesh(cyl(0.035, 0.035, 0.3, 6), fur), [lx, 0.17, lz]); d.add(l); return l; });
        d.add(mesh(tube([[0, 0.5, -0.3], [0, 0.75, -0.45], [0, 0.65, -0.2]], 0.05), fur));
        d.position.set(x, 0, 1.9);
        d.userData.legs = dl;
        root.add(d);
        return d;
    });
    root.add(mesh(tube([[0, 0.3, 1.1], [0, 0.4, 1.7]], 0.01), M("red")));
    const seat = group(); seat.position.set(0, 0.36, -0.2); root.add(seat);
    return ride("dog_sled", root, seat, (dt, t, state) => { const k = busy(state) ? 12 : 2; dogs.forEach((d, j) => { d.position.y = Math.abs(Math.sin(t * k + j)) * 0.06; d.userData.legs.forEach((l, i) => { l.rotation.x = Math.sin(t * k + i * Math.PI / 2 + j) * 0.5; }); }); }, { riderScale: 0.48 });
}

export function unicycle(spec, c) {
    const root = group();
    const w = wheel(0.4, 8, M(c(spec.color, "p")), METAL());
    w.position.y = 0.4;
    root.add(w, at(mesh(cyl(0.03, 0.03, 0.7, 8), METAL()), [0, 0.95, 0]), at(mesh(rbox(0.3, 0.06, 0.45, 0.04), M("ink")), [0, 1.32, 0]));
    const seat = group(); seat.position.y = 1.36; root.add(seat);
    return ride("unicycle", root, seat, (dt, t, state) => { w.rotation.x = t * (busy(state) ? 6 : 0.5); root.rotation.z = Math.sin(t * 2) * 0.05; }, { riderScale: 0.7 });
}

export function streetcar(spec, c) { // New Orleans' St. Charles line
    const root = group();
    const green = M(c(spec.color, "#2f5a3a"), { rough: 0.5 });
    const red = M(c(spec.trim, "#a32136"), { rough: 0.5 });
    root.add(at(mesh(rbox(1.5, 1.4, 3.6, 0.12), green), [0, 1.25, 0]), at(mesh(rbox(1.6, 0.12, 3.8, 0.06), red), [0, 2.0, 0]), at(mesh(rbox(1.52, 0.3, 3.62, 0.08), red), [0, 0.65, 0]));
    for (let i = 0; i < 6; i += 1) for (const s of [1, -1]) root.add(at(mesh(rbox(0.02, 0.5, 0.4, 0.02), mat("Glass", "#cfe6f2", { rough: 0.1 })), [s * 0.76, 1.45, -1.4 + i * 0.56]));
    root.add(mesh(tube([[0, 2.05, -0.6], [0, 2.9, -1.4]], 0.02), M("ink")));
    const wheels = [];
    for (const z of [1.2, -1.2]) for (const x of [0.5, -0.5]) { const wh = at(mesh(cyl(0.28, 0.28, 0.12, 16), M("ink")), [x, 0.28, z], [0, 0, 90]); root.add(wh); wheels.push(wh); }
    root.add(at(mesh(rbox(1.3, 0.1, 0.7, 0.03), red), [0, 0.8, 2.05]));
    const seat = group(); seat.position.set(0, 0.86, 2.05); root.add(seat);
    return ride("streetcar", root, seat, (dt, t, state) => { wheels.forEach((wh) => { wh.rotation.x = t * (busy(state) ? 5 : 0.4); }); }, { riderScale: 0.45 });
}

void DEG; void leafShape; void starPoints;
export const RIDES = { horse, camel, wagon, locomotive, steamboat, boat, surfboard, skateboard, rocket, biplane, blimp, balloon, cloud, tornado, race_car, motorcycle, tractor, dog_sled, unicycle, streetcar };
