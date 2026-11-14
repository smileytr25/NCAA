// Clothing for a ball-shaped body: everything below the mouth is "torso".
// Garments are shells of the ball's surface with shaped necklines and
// armholes, so they wrap him rather than float in front.
import * as THREE from "three";
import { DEG, V, at, ballPoint, faceOutAt, cone, cyl, extrude, extrudeShape, group, leafShape, mat, mesh, mountAt, numeral, rbox, shellGeometry, sphere, starPoints, taperTube, torus, tube } from "../geo.js";
import { named } from "./colors.js";
import { pattern } from "./patterns.js";

const M = (color, opts) => mat("Part", named(color), { rough: 0.75, ...opts });
const METAL = (color = "gold", rough = 0.3) => mat("Metal", named(color), { rough, metal: 0.85 });
const CLOTH = (spec, color, fallbackPattern) => {
    const p = spec.pattern || fallbackPattern;
    return p ? mat("Cloth", "#fff", { rough: 0.85, map: pattern({ ...p, colors: p.colors || [color, "white"] }) }) : mat("Cloth", named(color), { rough: 0.85 });
};
const T = (deg) => deg * DEG;

// Neckline sits below the mouth, scooped at the front; armholes clear the shoulders.
const neckline = (scoop = 10, arm = 26) => (phi) => {
    const front = Math.max(0, Math.cos(phi)) ** 2;
    const side = Math.max(0, Math.abs(Math.sin(phi)) - 0.92) * 12;
    return T(102 + front * scoop + side * arm);
};

function torsoShell(r, top, material, bottom = () => T(158)) { return mesh(shellGeometry(r, top, bottom), material); }

/** A pressed-on emblem/number on the chest, bent to the ball. */
function chestPiece(object, yaw = 0, pitch = -36, r = 1.03) {
    const holder = group(null, object);
    faceOutAt(holder, yaw, pitch, r);
    return holder;
}

// ------------------------------------------------------------------ shirts and knits
export function jersey(spec, c) {
    const g = group("Jersey");
    const body = CLOTH(spec, c(spec.color, "p"));
    const trim = M(c(spec.trim, "s"), { rough: 0.7 });
    g.add(torsoShell(1.03, neckline(14), body));
    g.add(mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(Array.from({ length: 48 }, (_, i) => { const phi = (i / 48) * Math.PI * 2, th = neckline(14)(phi); return V(Math.sin(th) * Math.sin(phi) * 1.035, Math.cos(th) * 1.035, Math.sin(th) * Math.cos(phi) * 1.035); }), true), 96, 0.03, 6, true), trim));
    if (spec.number != null) {
        const num = numeral(spec.number, M(c(spec.numberColor ?? spec.trim, "s"), { rough: 0.5 }), { h: 0.26, w: 0.13, t: 0.05 });
        g.add(chestPiece(num, 0, -40, 1.035));
    }
    if (spec.stripes) for (const th of [146, 150]) g.add(mesh(shellGeometry(1.034, () => T(th), () => T(th + 2)), trim));
    return g;
}

export function sweater(spec, c) { // letterman knit with chest stripes / block star
    const g = group("Sweater");
    const knit = mat("Knit", "#fff", { rough: 0.95, map: pattern({ type: "knit", colors: [c(spec.color, "p")], repeat: [40, 10] }) });
    const trim = M(c(spec.trim, "s"), { rough: 0.9 });
    g.add(torsoShell(1.04, neckline(6), knit));
    g.add(mesh(shellGeometry(1.05, neckline(6), (phi) => neckline(6)(phi) + T(5)), trim));
    if (spec.chevron) for (let i = 0; i < 3; i += 1) g.add(mesh(shellGeometry(1.045, () => T(132 + i * 6), () => T(134 + i * 6)), trim));
    if (spec.emblem) g.add(chestPiece(mesh(extrude(starPoints(5, 0.16, 0.07), 0.03), trim), 26, -32, 1.045));
    return g;
}

export function flannel(spec, c) {
    const g = group("Flannel");
    const plaid = CLOTH(spec, null, { type: "plaid", colors: [c(spec.color, "p"), c(spec.color2, "black"), c(spec.color3, "s")], repeat: [10, 4] });
    g.add(torsoShell(1.035, neckline(22), plaid));
    for (let i = 0; i < 3; i += 1) g.add(at(mesh(sphere(0.03, 8, 6), M("cream")), ballPoint(0, -36 - i * 12, 1.045).toArray()));
    for (const s of [1, -1]) g.add(chestPiece(mesh(extrudeShape(leafShape(0.26, 0.22, 0.9), 0.02, 0.01), plaid), s * 14, -20, 1.05));
    return g;
}

export function overalls(spec, c) {
    const g = group("Overalls");
    const denim = mat("Denim", "#fff", { rough: 0.95, map: pattern({ type: "knit", colors: [c(spec.color, "denim")], repeat: [30, 8] }) });
    g.add(mesh(shellGeometry(1.04, () => T(124), () => T(160)), denim));
    g.add(chestPiece(mesh(rbox(0.5, 0.36, 0.03, 0.04), denim), 0, -34, 1.045));
    const strapM = M(c(spec.color, "denim"));
    for (const s of [1, -1]) {
        g.add(mesh(tube([ballPoint(s * 14, -24, 1.05), ballPoint(s * 22, 10, 1.05), ballPoint(s * 40, 70, 1.05), ballPoint(s * 160, 40, 1.05), ballPoint(s * 165, -40, 1.04)], 0.035, { segments: 40 }), strapM));
        g.add(at(mesh(cyl(0.045, 0.045, 0.03, 12), METAL("brass")), ballPoint(s * 14, -26, 1.065).toArray(), [80, 0, 0]));
    }
    if (spec.patch) g.add(chestPiece(mesh(rbox(0.16, 0.16, 0.02, 0.02), M(c(spec.patch, "s"))), 0, -36, 1.06));
    return g;
}

export function vest(spec, c) {
    const g = group("Vest");
    const m = CLOTH(spec, c(spec.color, "p"));
    g.add(mesh(shellGeometry(1.04, (phi) => neckline(30, 30)(phi) + (Math.abs(Math.sin(phi)) < 0.22 ? T(22) * (1 - Math.abs(Math.sin(phi)) / 0.22) : 0), () => T(150)), m));
    for (let i = 0; i < 3; i += 1) g.add(at(mesh(sphere(0.035, 8, 6), METAL(c(spec.buttons, "gold"))), ballPoint(8, -48 - i * 10, 1.05).toArray()));
    if (spec.star) g.add(chestPiece(mesh(extrude(starPoints(5, 0.12, 0.05), 0.02), METAL("silver")), 30, -26, 1.05));
    return g;
}

export function coat(spec, c) { // military / cadet coatee or band jacket with brass buttons
    const g = group("Coat");
    const wool = M(c(spec.color, "p"), { rough: 0.85 });
    const trim = M(c(spec.trim, "black"), { rough: 0.7 });
    const brass = METAL(c(spec.buttons, "brass"));
    g.add(torsoShell(1.035, (phi) => T(104 + Math.max(0, Math.cos(phi)) ** 4 * 8), wool, () => T(162)));
    g.add(mesh(shellGeometry(1.045, (phi) => T(100 + Math.max(0, Math.cos(phi)) ** 4 * 8), (phi) => T(106 + Math.max(0, Math.cos(phi)) ** 4 * 8)), trim)); // standing collar
    const rows = spec.rows ?? 1;
    for (let r = 0; r < rows; r += 1) for (let i = 0; i < 5; i += 1) {
        const yaw = rows === 1 ? 0 : (r - (rows - 1) / 2) * 16;
        g.add(at(mesh(sphere(0.036, 10, 8), brass), ballPoint(yaw * (1 - i * 0.12), -32 - i * 10, 1.05).toArray()));
    }
    if (spec.crossbelts) for (const s of [1, -1]) g.add(mesh(tube([ballPoint(s * 60, -2, 1.05), ballPoint(s * 20, -30, 1.05), ballPoint(-s * 30, -60, 1.05)], 0.04, { segments: 20 }), M(c(spec.crossbelts, "white"), { rough: 0.6 })));
    if (spec.braid) for (let i = 0; i < 4; i += 1) g.add(mesh(tube([ballPoint(-24, -30 - i * 9, 1.05), ballPoint(0, -33 - i * 9, 1.055), ballPoint(24, -30 - i * 9, 1.05)], 0.016, { segments: 14 }), METAL(c(spec.braid, "gold"))));
    if (spec.epaulettes) for (const s of [1, -1]) {
        const ep = group(null, at(mesh(cyl(0.2, 0.22, 0.05, 20), METAL(c(spec.epaulettes, "gold"))), [0, 0, 0]));
        for (let i = 0; i < 10; i += 1) ep.add(at(mesh(cyl(0.012, 0.012, 0.14, 4), METAL(c(spec.epaulettes, "gold"))), [Math.cos(i * 0.63) * 0.2, -0.08, Math.sin(i * 0.63) * 0.2]));
        mountAt(ep, s * 72, 4, 1.0, { up: 0.3, face: 1 });
        g.add(ep);
    }
    if (spec.sash) g.add(mesh(tube([ballPoint(55, 5, 1.06), ballPoint(10, -30, 1.07), ballPoint(-45, -62, 1.06)], 0.07, { segments: 24, radial: 4 }), M(c(spec.sash, "s"))));
    return g;
}

export function cuirass(spec, c) { // Greek/Roman muscle cuirass + pteruges skirt
    const g = group("Cuirass");
    const bronze = METAL(c(spec.color, "#c08a3e"), 0.35);
    g.add(torsoShell(1.05, neckline(4, 20), bronze, () => T(150)));
    for (const s of [1, -1]) g.add(at(mesh(sphere(0.3, 16, 12), bronze), ballPoint(s * 22, -32, 0.86).toArray(), [0, 0, 0], [1, 0.6, 0.6]));
    const strip = M(c(spec.skirt, "p"), { rough: 0.8 });
    for (let i = 0; i < 18; i += 1) { const o = group(null, at(mesh(rbox(0.16, 0.28, 0.04, 0.02), strip), [0, -0.14, 0])); mountAt(o, i * 20, -64, 1.04, { up: 0, face: 0 }); o.rotateX(-Math.PI / 2 - 0.3); g.add(o); }
    return g;
}

export function chainmail(spec, c) {
    const g = group("Chainmail");
    g.add(torsoShell(1.035, neckline(8), mat("Mail", "#fff", { rough: 0.45, metal: 0.7, map: pattern({ type: "knit", colors: [c(spec.color, "silver")], repeat: [60, 18] }) })));
    if (spec.tabard) {
        const tab = M(c(spec.tabard, "p"), { rough: 0.85 });
        g.add(mesh(shellGeometry(1.045, (phi) => (Math.abs(Math.sin(phi)) < 0.5 ? T(118) : T(179)), () => T(156)), tab));
        if (spec.charge) g.add(chestPiece(mesh(extrude(spec.charge === "star" ? starPoints(5, 0.16, 0.07) : [[0, 0.18], [0.14, 0.04], [0.14, -0.14], [0, -0.2], [-0.14, -0.14], [-0.14, 0.04]], 0.02), M(c(spec.chargeColor, "s"))), 0, -40, 1.05));
    }
    return g;
}

export function apron(spec, c) { // leather work apron (boilermakers, smiths, brewers)
    const g = group("Apron");
    const leather = M(c(spec.color, "leather"), { rough: 0.7 });
    g.add(mesh(shellGeometry(1.045, (phi) => (Math.abs(Math.sin(phi)) < 0.55 ? T(116) : T(179)), () => T(162)), leather));
    g.add(mesh(tube([ballPoint(-50, -8, 1.05), ballPoint(-60, 70, 1.06), ballPoint(60, 70, 1.06), ballPoint(50, -8, 1.05)], 0.025, { segments: 30 }), leather));
    g.add(chestPiece(mesh(rbox(0.26, 0.16, 0.02, 0.02), M(c(spec.pocket ?? spec.color, "#5a3a1c"))), 0, -50, 1.055));
    return g;
}

// ------------------------------------------------------------------ neckwear
function neckRing(r, y, tubeR, material) { return at(mesh(torus(r, tubeR, 12, 64), material), [0, y, 0], [90, 0, 0]); }

export function scarf(spec, c) {
    const g = group("Scarf");
    const type = spec.style || "stripes";
    const cloth = mat("Knit", "#fff", { rough: 0.95, map: pattern({ type: type === "checker" ? "checker" : type === "plaid" ? "plaid" : "hstripes", colors: [c(spec.color, "p"), c(spec.color2, "s"), c(spec.color3, "white")], repeat: type === "checker" ? [24, 2] : [1, 8] }) });
    g.add(at(neckRing(0.9, 0, 0.14, cloth), [0, -0.46, 0.02]));
    const tail = (s) => {
        const t = mesh(rbox(0.24, 0.72, 0.06, 0.03), cloth);
        t.position.set(s * 0.32, -0.82, 0.86); t.rotation.set(-0.35, 0, s * 0.12);
        return t;
    };
    g.add(tail(1));
    if (spec.twoTails !== false) g.add(tail(-0.6));
    for (let i = 0; i < 6; i += 1) g.add(at(mesh(cyl(0.008, 0.008, 0.1, 4), M(c(spec.color2, "s"))), [0.24 + i * 0.033, -1.2, 0.98], [-20, 0, 0]));
    return g;
}

export function bandana_neck(spec, c) { // triangle neckerchief (BC's red bandana; cowboys)
    const g = group("Bandana");
    const cloth = CLOTH(spec, c(spec.color, "red"), spec.paisley !== false ? { type: "dots", colors: [c(spec.color, "red"), "white"], repeat: [12, 4] } : null);
    g.add(at(neckRing(0.88, 0, 0.07, cloth), [0, -0.46, 0.02]));
    const tri = mesh(extrude([[-0.42, 0.12], [0.42, 0.12], [0, -0.4]], 0.03, { bevel: 0.015 }), cloth);
    g.add(chestPiece(tri, 0, -34, 1.05));
    g.add(at(mesh(sphere(0.07, 10, 8), cloth), ballPoint(0, -26, 1.08).toArray()));
    return g;
}

export function bow_tie(spec, c) {
    const g = group("BowTie");
    const m = CLOTH(spec, c(spec.color, "p"));
    const bow = group(null, at(mesh(sphere(0.06, 10, 8), m), [0, 0, 0.02]));
    for (const s of [1, -1]) bow.add(at(mesh(cone(0.13, 0.22, 4), m), [s * 0.12, 0, 0], [0, 0, s * 90], [1, 1, 0.4]));
    bow.position.copy(ballPoint(0, -30, 1.04));
    g.add(bow);
    if (spec.collar) g.add(at(neckRing(0.9, 0, 0.05, M("white")), [0, -0.46, 0.02]));
    return g;
}

export function necktie(spec, c) {
    const g = group("Necktie");
    const m = CLOTH(spec, c(spec.color, "p"), spec.stripes ? { type: "stripes", colors: [c(spec.color, "p"), c(spec.color2, "s")], repeat: [3, 3] } : null);
    g.add(at(mesh(sphere(0.06, 10, 8), m), ballPoint(0, -28, 1.04).toArray(), [0, 0, 0], [1, 0.8, 0.6]));
    g.add(mesh(taperTube([ballPoint(0, -30, 1.04), ballPoint(0, -48, 1.04), ballPoint(0, -66, 1.03)], 0.06, 0.09, { segments: 12, radial: 4 }), m));
    return g;
}

export function bolo_tie(spec, c) {
    const g = group("Bolo");
    const cord = M("ink", { rough: 0.5 });
    for (const s of [1, -1]) g.add(mesh(tube([ballPoint(s * 60, -18, 1.03), ballPoint(s * 6, -34, 1.05), ballPoint(s * 4, -60, 1.04)], 0.012, { segments: 16 }), cord));
    g.add(at(mesh(cyl(0.09, 0.09, 0.03, 16), METAL(c(spec.color, "silver"))), ballPoint(0, -34, 1.07).toArray(), [70, 0, 0]));
    g.add(at(mesh(sphere(0.045, 10, 8), M(c(spec.stone, "#2bb3a8"), { rough: 0.2 })), ballPoint(0, -34, 1.09).toArray()));
    return g;
}

export function lei(spec, c) {
    const g = group("Lei");
    const colors = (spec.colors || [spec.color ?? "p", "white", spec.color2 ?? "s"]).map((x) => c(x));
    for (let i = 0; i < 30; i += 1) {
        const a = (i / 30) * Math.PI * 2, droop = Math.max(0, Math.cos(a)) * 0.28;
        const bloom = at(mesh(sphere(0.1, 8, 6), M(colors[i % colors.length], { rough: 0.8 })), [Math.sin(a) * 0.95, -0.46 - droop, Math.cos(a) * 0.95 + 0.04], [0, 0, 0], [1, 0.7, 1]);
        g.add(bloom);
    }
    return g;
}

export function medal(spec, c) {
    const g = group("Medal");
    const ribbon = M(c(spec.ribbon, "p"));
    for (const s of [1, -1]) g.add(mesh(tube([ballPoint(s * 40, -12, 1.03), ballPoint(s * 8, -40, 1.05), ballPoint(0, -48, 1.05)], 0.035, { segments: 12, radial: 4 }), ribbon));
    const disc = group(null, at(mesh(cyl(0.14, 0.14, 0.04, 24), METAL(c(spec.color, "gold"))), [0, 0, 0], [90, 0, 0]), at(mesh(extrude(starPoints(5, 0.08, 0.035), 0.02), METAL(c(spec.color, "gold"), 0.5)), [0, 0, 0.03]));
    disc.position.copy(ballPoint(0, -58, 1.08));
    g.add(disc);
    return g;
}

export function sash(spec, c) {
    const g = group("Sash");
    const m = CLOTH(spec, c(spec.color, "p"));
    g.add(mesh(tube([ballPoint(70, 30, 1.03), ballPoint(30, -10, 1.04), ballPoint(-10, -40, 1.04), ballPoint(-60, -60, 1.03), ballPoint(-120, -30, 1.02)], 0.1, { segments: 40, radial: 4 }), m));
    if (spec.medal) g.add(at(mesh(extrude(starPoints(8, 0.12, 0.07), 0.03), METAL("gold")), ballPoint(-14, -42, 1.12).toArray()));
    return g;
}

export function cape(spec, c) {
    const g = group("Cape");
    const outer = M(c(spec.color, "p"), { rough: 0.7, side: THREE.DoubleSide });
    const lining = M(c(spec.lining, "s"), { rough: 0.6, side: THREE.DoubleSide });
    // A cylinder-ish drape behind Pivot from the shoulders to the ground.
    const geo = new THREE.CylinderGeometry(1.06, 1.36, 1.5, 32, 6, true, Math.PI * 0.6, Math.PI * 0.8);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i += 1) { const y = pos.getY(i); pos.setZ(i, pos.getZ(i) - 0.15 * (0.75 - y)); }
    geo.computeVertexNormals();
    const cl = mesh(geo, outer); cl.position.y = -0.55;
    const lin = mesh(geo, lining); lin.position.y = -0.55; lin.scale.setScalar(0.985);
    g.add(cl, lin);
    g.add(at(neckRing(0.94, 0, 0.06, outer), [0, 0.1, -0.1]));
    if (spec.collar) for (const s of [1, -1]) g.add(at(mesh(extrudeShape(leafShape(0.4, 0.5, 0.4), 0.03, 0.01), lining), [s * 0.62, 0.25, -0.62], [0, s * 40, s * -20]));
    if (spec.clasp !== false) g.add(at(mesh(cyl(0.07, 0.07, 0.03, 16), METAL("gold")), ballPoint(54, 6, 1.03).toArray(), [90, 0, 0]));
    return { object: g, tick: (dt, t, state) => { const k = state?.moving ? 0.12 : 0.03; cl.rotation.x = lin.rotation.x = -k - Math.sin(t * 5) * k * 0.4; } };
}

export function life_ring(spec, c) {
    const g = group("LifeRing");
    const ring = mat("Ring", "#fff", { rough: 0.6, map: pattern({ type: "stripes", colors: [c(spec.color, "white"), c(spec.color2, "red")], repeat: [4, 1] }) });
    g.add(at(mesh(torus(1.12, 0.2, 14, 48), ring), [0, -0.5, 0], [90, 0, 0]));
    return g;
}

export function kilt(spec, c) {
    const g = group("Kilt");
    const tartan = mat("Tartan", "#fff", { rough: 0.9, map: pattern({ type: "plaid", colors: [c(spec.color, "p"), c(spec.color2, "s"), c(spec.color3, "black")], repeat: [10, 3] }) });
    const geo = new THREE.CylinderGeometry(0.9, 1.08, 0.34, 48, 1, true);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i += 1) { const a = Math.atan2(pos.getX(i), pos.getZ(i)); const k = 1 + Math.sin(a * 24) * 0.03; pos.setX(i, pos.getX(i) * k); pos.setZ(i, pos.getZ(i) * k); }
    geo.computeVertexNormals();
    g.add(at(mesh(geo, tartan), [0, -0.68, 0]));
    const spor = group(null, at(mesh(sphere(0.13, 12, 10), M("#e8e0cc", { rough: 1 })), [0, 0, 0], [1, 1.2, 0.6]), at(mesh(sphere(0.05, 8, 6), METAL("silver")), [0, 0.1, 0.06]));
    spor.position.copy(ballPoint(0, -48, 1.08));
    g.add(spor);
    return g;
}

export function collar(spec, c) { // dog collar with tag
    const g = group("Collar");
    g.add(at(neckRing(0.9, 0, 0.06, M(c(spec.color, "p"), { rough: 0.5 })), [0, -0.46, 0.02]));
    if (spec.spikes) for (let i = 0; i < 12; i += 1) { const a = (i / 12) * Math.PI * 2; g.add(at(mesh(cone(0.04, 0.1, 8), METAL("silver")), [Math.sin(a) * 0.97, -0.46, Math.cos(a) * 0.97 + 0.02], [90, a * 180 / Math.PI, 0])); }
    g.add(at(mesh(cyl(0.09, 0.09, 0.02, 20), METAL(c(spec.tag, "gold"))), ballPoint(0, -35, 1.04).toArray(), [80, 0, 0]));
    return g;
}

export function belt(spec, c) { // big rodeo buckle
    const g = group("Belt");
    g.add(at(mesh(cyl(1.0, 1.0, 0.12, 48, true), M(c(spec.color, "leather"))), [0, -0.62, 0]));
    g.add(at(mesh(rbox(0.32, 0.22, 0.05, 0.05), METAL(c(spec.buckle, "silver"), 0.25)), ballPoint(0, -38, 1.0).toArray(), [0, 0, 0]));
    if (spec.star) g.add(at(mesh(extrude(starPoints(5, 0.07, 0.03), 0.02), METAL("gold")), ballPoint(0, -38, 1.05).toArray()));
    return g;
}

export function fur_mantle(spec, c) { // pelt over the shoulders (Vandals, Norse, frontiersmen)
    const g = group("FurMantle");
    const fur = mat("Fur", named(c(spec.color, "#6b4a2b")), { rough: 1 });
    for (let i = 0; i < 22; i += 1) { const yaw = (i / 22) * 360; if (Math.abs(((yaw + 180) % 360) - 180) < 30) continue; g.add(at(mesh(sphere(0.2, 10, 8), fur), ballPoint(yaw, -14 + (i % 2) * 6, 1.02).toArray(), [0, 0, 0], [1, 0.8, 1])); }
    return g;
}

export function sneakers(spec, c) { // recolor Pivot's own shoes
    return { object: group("Sneakers"), recolor: { Sneaker: c(spec.color, "white"), SneakerStripe: c(spec.stripe, "p"), Sole: c(spec.sole, "#3a3d44") } };
}

export function suspenders(spec, c) {
    const g = group("Suspenders");
    const m = M(c(spec.color, "p"));
    for (const s of [1, -1]) g.add(mesh(tube([ballPoint(s * 20, -60, 1.03), ballPoint(s * 24, 0, 1.04), ballPoint(s * 40, 70, 1.04), ballPoint(s * 160, 50, 1.04), ballPoint(s * 160, -60, 1.03)], 0.03, { segments: 40, radial: 4 }), m));
    return g;
}

void V; void taperTube;
export const BODYWEAR = { jersey, sweater, flannel, overalls, vest, coat, cuirass, chainmail, apron, scarf, bandana_neck, bow_tie, necktie, bolo_tie, lei, medal, sash, cape, life_ring, kilt, collar, belt, fur_mantle, sneakers, suspenders };
