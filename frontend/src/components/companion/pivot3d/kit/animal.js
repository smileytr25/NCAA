// Animal features, modeled per species. Everything is placed on the ball's
// surface (radius 1) so it reads correctly from any angle.
import * as THREE from "three";
import { DEG, V, at, ballPoint, capGeometry, cone, cyl, extrude, extrudeShape, group, lathe, leafShape, mat, mesh, mountAt, onBall, onBallAt, sphere, taperTube, torus, tube } from "../geo.js";
import { named } from "./colors.js";

const M = (color, opts) => mat("Part", named(color), { rough: 0.7, ...opts });
const FUR = (color) => mat("Fur", named(color), { rough: 0.95 });


// ------------------------------------------------------------------ ears
const EAR_STYLES = {
    // w, h, round, yaw, pitch, outward tilt, droop, depth
    cat: [0.42, 0.42, 0.15, 36, 50, 18, 0, 0.09],
    tiger: [0.44, 0.34, 0.55, 40, 50, 22, 0, 0.09],
    cougar: [0.36, 0.3, 0.55, 40, 50, 24, 0, 0.08],
    panther: [0.34, 0.3, 0.4, 40, 52, 20, 0, 0.08],
    lynx: [0.38, 0.46, 0.05, 35, 52, 12, 0, 0.08],
    lion: [0.36, 0.28, 0.85, 42, 50, 24, 0, 0.09],
    bear: [0.36, 0.32, 0.95, 42, 52, 24, 0, 0.11],
    round: [0.26, 0.22, 1, 46, 48, 28, 0, 0.08],
    mouse: [0.42, 0.42, 1, 42, 50, 20, 0, 0.05],
    dog_pointy: [0.4, 0.52, 0.1, 32, 52, 14, 0, 0.08],
    wolf: [0.42, 0.5, 0.2, 33, 52, 16, 0, 0.09],
    fox: [0.48, 0.6, 0.12, 34, 50, 16, 0, 0.08],
    coyote: [0.46, 0.62, 0.1, 32, 52, 12, 0, 0.08],
    bunny: [0.26, 0.9, 0.85, 18, 64, 8, 0, 0.07],
    jackrabbit: [0.32, 1.25, 0.6, 20, 62, 14, 0, 0.07],
    kangaroo: [0.3, 0.62, 0.55, 30, 56, 14, 0, 0.07],
    horse: [0.18, 0.36, 0.2, 30, 58, 10, 0, 0.07],
    bison: [0.32, 0.18, 0.7, 70, 30, 60, 0, 0.07],
    anteater: [0.24, 0.2, 1, 48, 44, 30, 0, 0.06],
    pig: [0.4, 0.42, 0.25, 40, 48, 10, 40, 0.06],
    dog_floppy: [0.34, 0.68, 0.85, 62, 34, 0, 150, 0.06],
    hound: [0.36, 0.92, 0.9, 66, 30, 0, 160, 0.05],
    bulldog: [0.3, 0.26, 0.7, 52, 48, 40, 70, 0.06],
    terrier: [0.3, 0.32, 0.25, 40, 52, 20, 80, 0.06],
    goat: [0.2, 0.36, 0.3, 60, 30, 70, 0, 0.06],
};

export function ears(spec, c) {
    const [w, h, round, yaw, pitch, tilt, droop, depth] = EAR_STYLES[spec.style] || EAR_STYLES.cat;
    const s = (spec.size || 1) * 1.15;
    const outer = M(c(spec.color, "p"), { rough: 0.8 });
    const inner = M(c(spec.inner, spec.style === "tiger" ? "pink" : "s"), { rough: 0.9 });
    const g = group("Ears");
    const sharp = 1 - round;
    for (const side of [1, -1]) {
        const ear = group();
        mountAt(ear, side * (spec.yaw ?? yaw), spec.pitch ?? pitch, 0.9, { up: 0.4, face: 0.5 });
        const tiltNode = group();
        tiltNode.rotation.set(-(droop + (spec.droop || 0)) * DEG, 0, -side * ((tilt + (spec.tilt || 0)) - 18) * DEG, "ZXY");
        const lean = spec.style === "pig" ? 0 : -side * 0.04;
        tiltNode.add(mesh(extrudeShape(leafShape(w * s, h * s, sharp, lean), depth * s, 0.035 * s), outer));
        if (spec.inner !== false && !["bison"].includes(spec.style)) {
            tiltNode.add(at(mesh(extrudeShape(leafShape(w * s * 0.58, h * s * 0.7, sharp, lean), 0.02, 0.012), inner), [lean * w * 0.2, 0.06 * s, depth * s / 2 + 0.03]));
        }
        if (spec.style === "lynx" || spec.tufts) tiltNode.add(at(mesh(taperTube([[0, 0, 0], [0.02, 0.12, 0], [0.05, 0.24, 0]], 0.035, 0.004), M(c(spec.tuft, "black"))), [0, h * s - 0.03, 0]));
        if (spec.tip) tiltNode.add(at(mesh(extrudeShape(leafShape(w * s * 0.42, h * s * 0.32, sharp), depth * s + 0.012, 0.03 * s), M(c(spec.tip))), [0, h * s * 0.69, 0]));
        if (spec.style === "tiger") tiltNode.add(at(mesh(sphere(0.075, 12, 8), M("white")), [0, h * s * 0.42, -depth * s / 2 - 0.03], [0, 0, 0], [1, 1, 0.3]));
        ear.add(tiltNode);
        g.add(ear);
    }
    return g;
}

// ------------------------------------------------------------------ horns
export function horns(spec, c) {
    const color = M(c(spec.color, "cream"), { rough: 0.45 });
    const tip = M(c(spec.tip ?? spec.color ?? "cream", "cream"), { rough: 0.4 });
    const g = group("Horns");
    const span = spec.span || 1;
    const k = spec.thick || 1;
    for (const side of [1, -1]) {
        const x = (v) => v * side;
        let path, r0, r1;
        switch (spec.style) {
            case "longhorn": path = [[x(0.6), 0.6, 0.18], [x(1.2), 0.66, 0.26], [x(1.85 * span), 0.8, 0.18], [x(2.25 * span), 1.2, 0.02]]; r0 = 0.2; r1 = 0.02; break;
            case "ram": {
                // A thick ridged spiral that sweeps back from the crown and curls forward around the ear.
                path = [];
                const turns = 1.05;
                for (let i = 0; i <= 30; i += 1) {
                    const t = i / 30, a = Math.PI * 0.6 + t * Math.PI * 2 * turns, r = 0.52 * (1 - t * 0.7);
                    path.push([x(0.9 + Math.sin(t * Math.PI) * 0.22 + t * 0.06), 0.28 + Math.sin(a) * r, 0.0 - Math.cos(a) * r]);
                }
                path.unshift([x(0.5), 0.84, 0.16]);
                r0 = 0.24; r1 = 0.07; break;
            }
            case "bison": path = [[x(0.7), 0.58, 0.08], [x(1.08), 0.6, 0.12], [x(1.24), 0.95, 0.08]]; r0 = 0.15; r1 = 0.02; break;
            case "devil": path = [[x(0.34), 0.84, 0.24], [x(0.48), 1.08, 0.26], [x(0.4), 1.34, 0.14]]; r0 = 0.13; r1 = 0.01; break;
            case "goat": path = [[x(0.3), 0.88, 0.05], [x(0.42), 1.15, -0.12], [x(0.5), 1.25, -0.4]]; r0 = 0.1; r1 = 0.02; break;
            case "antlers": break;
            default: path = [[x(0.6), 0.64, 0.16], [x(1.05), 0.76, 0.22], [x(1.26), 1.08, 0.14], [x(1.16), 1.32, 0.04]]; r0 = 0.17; r1 = 0.02;
        }
        if (spec.style === "antlers") {
            const beam = [[x(0.32), 0.9, 0.1], [x(0.55), 1.25, 0.0], [x(0.8), 1.55, -0.08], [x(0.9), 1.9, -0.06]];
            g.add(mesh(taperTube(beam, 0.08, 0.025), color));
            for (const [t, len, dz] of [[0.25, 0.36, 0.2], [0.5, 0.42, 0.18], [0.75, 0.32, 0.1]]) {
                const p = new THREE.CatmullRomCurve3(beam.map((b) => V(...b))).getPoint(t);
                g.add(mesh(taperTube([[p.x, p.y, p.z], [p.x - side * 0.06, p.y + len * 0.5, p.z + dz], [p.x - side * 0.02, p.y + len, p.z + dz * 1.5]], 0.045, 0.012), color));
            }
            continue;
        }
        g.add(mesh(taperTube(path, r0 * k, r1, { segments: spec.style === "ram" ? 72 : 40, radial: 14, ease: 0.8 }), color));
        if (spec.tip) {
            const n = path.length;
            const tipPath = path.slice(Math.min(n - 2, Math.floor(n * 0.75)));
            g.add(mesh(taperTube(tipPath, r0 * k * 0.42, r1 * 0.9, { segments: 16, radial: 12 }), tip));
        }
        if (spec.style === "ram") {
            const curve = new THREE.CatmullRomCurve3(path.map((p) => V(...p)));
            for (let i = 2; i < 24; i += 2) {
                const t = i / 26, p = curve.getPointAt(t), d = curve.getTangentAt(t);
                const ridge = mesh(torus((r0 + (r1 - r0) * Math.pow(t, 0.8)) * k * 0.98, 0.012, 6, 24), M(c(spec.ridge ?? spec.color, "cream"), { rough: 0.6 }));
                ridge.position.copy(p);
                ridge.quaternion.setFromUnitVectors(V(0, 0, 1), d);
                g.add(ridge);
            }
        }
    }
    if (spec.boss) g.add(at(mesh(sphere(0.22, 16, 12), FUR(c(spec.boss))), [0, 0.7, 0.42], [0, 0, 0], [1.7, 0.6, 0.7]));
    return g;
}

// ------------------------------------------------------------------ muzzles / noses
export function muzzle(spec, c) {
    const g = group("Muzzle");
    const fur = M(c(spec.color, "cream"), { rough: 0.9 });
    const noseM = M(c(spec.nose, "black"), { rough: 0.3 });
    const style = spec.style || "dog";
    const pad = (w, h, d, v = -0.05) => { const m = mesh(sphere(1, 28, 18), fur); placeOn(m, 0, v, 0.92); m.scale.set(w, d, h); return m; };
    const nose = (w, h, v, z = 1.12) => at(mesh(sphere(1, 20, 14), noseM), [0, v, z], [0, 0, 0], [w, h, h * 0.8]);
    switch (style) {
        case "dog": g.add(pad(0.27, 0.18, 0.2), nose(0.09, 0.065, 0.02, 1.12)); break;
        case "bulldog":
            g.add(pad(0.34, 0.2, 0.17, -0.08), nose(0.11, 0.07, 0.0, 1.1));
            for (const s of [1, -1]) {
                g.add(at(mesh(sphere(0.13, 16, 12), fur), [s * 0.17, -0.2, 0.93], [0, 0, 0], [1, 0.9, 0.7]));
                g.add(at(mesh(cone(0.032, 0.09, 8), M("white", { rough: 0.3 })), [s * 0.09, -0.27, 1.0], [0, 0, 0]));
            }
            break;
        case "bear": g.add(pad(0.3, 0.22, 0.24, -0.06), nose(0.1, 0.07, 0.03, 1.17)); break;
        case "cat":
            for (const s of [1, -1]) g.add(at(mesh(sphere(0.12, 18, 12), fur), [s * 0.1, -0.1, 0.96], [0, 0, 0], [1, 0.85, 0.7]));
            g.add(at(mesh(cone(0.07, 0.08, 3), M(c(spec.nose, "pink"), { rough: 0.4 })), [0, 0.0, 1.02], [180 + 70, 0, 0], [1, 1, 0.6]));
            break;
        case "wolf": g.add(pad(0.24, 0.17, 0.28, -0.04), nose(0.085, 0.06, 0.04, 1.22)); break;
        case "fox": g.add(pad(0.2, 0.15, 0.3, -0.04), nose(0.07, 0.055, 0.03, 1.25)); break;
        case "horse": g.add(pad(0.32, 0.22, 0.2, -0.1)); for (const s of [1, -1]) g.add(at(mesh(sphere(0.035, 10, 8), noseM), [s * 0.1, -0.06, 1.12])); break;
        case "pig": {
            const disc = mesh(new THREE.CylinderGeometry(0.17, 0.19, 0.16, 28), M(c(spec.color, "pink"), { rough: 0.6 }));
            disc.rotation.x = Math.PI / 2; disc.position.set(0, -0.05, 1.0);
            g.add(disc);
            for (const s of [1, -1]) g.add(at(mesh(sphere(0.04, 10, 8), M("ink")), [s * 0.065, -0.05, 1.075], [0, 0, 0], [1, 1.4, 0.5]));
            if (spec.tusks) for (const s of [1, -1]) g.add(mesh(taperTube([[s * 0.16, -0.16, 0.95], [s * 0.24, -0.16, 1.0], [s * 0.27, -0.04, 1.02]], 0.035, 0.005), M("cream", { rough: 0.3 })));
            break;
        }
        case "beaver":
            g.add(pad(0.26, 0.17, 0.17, -0.06), nose(0.08, 0.055, 0.03, 1.09));
            for (const s of [1, -1]) g.add(at(mesh(new THREE.BoxGeometry(0.07, 0.11, 0.03), M("#f4e7c1", { rough: 0.3 })), [s * 0.038, -0.39, 0.93], [-18, 0, 0]));
            break;
        case "kangaroo": g.add(pad(0.22, 0.17, 0.22, -0.04), nose(0.09, 0.06, 0.02, 1.15)); break;
        case "anteater": {
            const snout = taperTube([[0, -0.02, 0.9], [0, -0.04, 1.2], [0, -0.14, 1.5], [0, -0.26, 1.68]], 0.17, 0.05, { ease: 0.7 });
            g.add(mesh(snout, fur), at(mesh(sphere(0.055, 12, 8), noseM), [0, -0.27, 1.71]));
            break;
        }
        case "bison": g.add(pad(0.34, 0.24, 0.18, -0.1), nose(0.12, 0.07, 0.0, 1.1)); break;
        case "gopher":
            g.add(pad(0.22, 0.15, 0.16, -0.04), nose(0.07, 0.05, 0.02, 1.07));
            for (const s of [1, -1]) g.add(at(mesh(new THREE.BoxGeometry(0.06, 0.09, 0.03), M("#fbf2d0", { rough: 0.3 })), [s * 0.033, -0.38, 0.93], [-18, 0, 0]));
            break;
        case "badger": g.add(pad(0.24, 0.17, 0.24, -0.05), nose(0.08, 0.055, 0.02, 1.19)); break;
        case "camel": g.add(pad(0.3, 0.2, 0.18, -0.1)); for (const s of [1, -1]) g.add(at(mesh(new THREE.CapsuleGeometry(0.018, 0.06, 4, 8), noseM), [s * 0.09, -0.05, 1.1], [0, 0, s * 50])); break;
        case "frog": break;
        default: g.add(nose(0.08, 0.06, 0.0, 1.03));
    }
    if (spec.tongue) g.add(at(mesh(sphere(0.08, 14, 10), M("#e0607a", { rough: 0.5 })), [0.04, -0.36, 0.93], [20, 0, 0], [1, 1.3, 0.4]));
    return g;
}

function placeOn(object, u, v, r) { object.position.copy(onBall(u, v, r)); return object; }

export function whiskers(spec, c) {
    const g = group("Whiskers");
    const m = M(c(spec.color, "ink"), { rough: 0.4 });
    for (const s of [1, -1]) for (const [dy, a] of [[0.02, 8], [-0.03, -2], [-0.08, -12]]) {
        g.add(mesh(tube([[s * 0.16, -0.07 + dy, 1.02], [s * 0.38, -0.06 + dy + a * 0.004, 1.01], [s * 0.58, -0.06 + dy + a * 0.009, 0.92]], 0.007, { segments: 10, radial: 4 }), m));
    }
    return g;
}

// ------------------------------------------------------------------ beaks
export function beak(spec, c) {
    const g = group("Beak");
    const top = M(c(spec.color, "yellow"), { rough: 0.35 });
    const low = M(c(spec.lower ?? spec.color, "yellow"), { rough: 0.4 });
    const v = spec.v ?? -0.04;
    const base = onBall(0, v, 0.92);
    const s = (spec.size || 1) * 1.35;
    const P = (x, y, z) => [base.x + x * s, base.y + y * s, base.z + z * s];
    switch (spec.style || "hooked") {
        case "hooked": // eagles, hawks, falcons, ospreys
            g.add(mesh(taperTube([P(0, 0.06, 0), P(0, 0.07, 0.24), P(0, 0.02, 0.4), P(0, -0.12, 0.44), P(0, -0.2, 0.38)], 0.15 * s, 0.012, { ease: 0.9 }), top));
            g.add(mesh(taperTube([P(0, -0.07, 0), P(0, -0.1, 0.18), P(0, -0.12, 0.28)], 0.1 * s, 0.02), low));
            if (spec.cere) g.add(at(mesh(sphere(0.16 * s, 18, 12), M(c(spec.cere))), P(0, 0.06, 0.02), [0, 0, 0], [1, 0.6, 0.6]));
            break;
        case "cone": // cardinals, jays
            g.add(mesh(taperTube([P(0, 0.02, 0), P(0, 0.0, 0.18), P(0, -0.04, 0.32)], 0.14 * s, 0.01), top));
            g.add(mesh(taperTube([P(0, -0.06, 0), P(0, -0.08, 0.16), P(0, -0.08, 0.24)], 0.1 * s, 0.01), low));
            break;
        case "duck": {
            const bill = mesh(sphere(1, 28, 16), top);
            bill.position.set(...P(0, -0.04, 0.24));
            bill.scale.set(0.27 * s, 0.07 * s, 0.32 * s);
            bill.rotation.x = 0.12;
            g.add(bill);
            const lower = mesh(sphere(1, 24, 12), low);
            lower.position.set(...P(0, -0.1, 0.2)); lower.scale.set(0.24 * s, 0.05 * s, 0.27 * s);
            g.add(lower);
            for (const x of [-0.06, 0.06]) g.add(at(mesh(sphere(0.022, 8, 6), M("ink")), P(x, 0.02, 0.4)));
            break;
        }
        case "ibis":
            g.add(mesh(taperTube([P(0, 0, 0), P(0, -0.02, 0.32), P(0, -0.2, 0.62), P(0, -0.48, 0.78)], 0.1 * s, 0.018, { ease: 0.7 }), top));
            break;
        case "long": // roadrunners
            g.add(mesh(taperTube([P(0, 0.02, 0), P(0, 0.0, 0.32), P(0, -0.06, 0.66)], 0.11 * s, 0.012, { ease: 0.8 }), top));
            g.add(mesh(taperTube([P(0, -0.06, 0), P(0, -0.07, 0.3), P(0, -0.08, 0.5)], 0.07 * s, 0.01), low));
            break;
        case "owl":
            g.add(mesh(taperTube([P(0, 0.06, -0.02), P(0, 0.04, 0.12), P(0, -0.08, 0.16)], 0.08 * s, 0.01), top));
            break;
        case "chicken": // roosters, gamecocks, blue hens
            g.add(mesh(taperTube([P(0, 0.03, 0), P(0, 0.01, 0.16), P(0, -0.06, 0.24)], 0.12 * s, 0.01), top));
            g.add(mesh(taperTube([P(0, -0.05, 0), P(0, -0.08, 0.14)], 0.08 * s, 0.01), low));
            if (spec.wattle !== false) for (const x of [-0.05, 0.05]) g.add(at(mesh(sphere(0.08, 14, 10), M(c(spec.wattle || "red"), { rough: 0.5 })), P(x, -0.22, 0.04), [0, 0, 0], [0.8, 1.3, 0.6]));
            break;
        case "penguin":
            g.add(mesh(taperTube([P(0, 0, 0), P(0, -0.02, 0.2), P(0, -0.07, 0.34)], 0.08 * s, 0.008), top));
            break;
        case "small":
            g.add(mesh(taperTube([P(0, 0, 0), P(0, -0.03, 0.15)], 0.08 * s, 0.01), top));
            break;
        default: break;
    }
    return g;
}


/** One feather: a pointed leaf, extruded thin, optionally with a darker shaft. */
export function featherMesh(len, wid, material, { shaft = null, lean = 0 } = {}) {
    const f = group();
    f.add(mesh(extrudeShape(leafShape(wid, len, 0.75, lean), 0.035, 0.015), material));
    if (shaft) f.add(mesh(tube([[0, 0, 0.03], [lean * wid * 0.5, len * 0.5, 0.035], [lean * wid, len * 0.92, 0.03]], 0.008, { segments: 8, radial: 4 }), shaft));
    return f;
}

/** Swept crest: a fat tapered horn, flattened side to side and bent back. */
function sweptCrest(len, base, material, back = 0.5) {
    const geo = taperTube([[0, 0, 0.05], [0, len * 0.45, 0.02 - back * 0.1], [0, len * 0.8, -back * 0.32], [0, len, -back * 0.62]], base, 0.012, { segments: 24, radial: 16, ease: 0.85 });
    geo.scale(0.62, 1, 1);
    return mesh(geo, material);
}

export function crest(spec, c) {
    const g = group("Crest");
    const a = M(c(spec.color, "p"), { rough: 0.85 });
    const b = M(c(spec.color2 ?? spec.color, "p"), { rough: 0.85 });
    const s = spec.size || 1;
    const add = (o, yaw, pitch, r = 0.95, opts = { up: 0, face: 1 }) => { mountAt(o, yaw, pitch, r, opts); g.add(o); return o; };
    switch (spec.style) {
        case "cardinal": // tall pointed crest
            add(group(null, sweptCrest(0.78 * s, 0.24, a, 0.75)), 0, 58, 0.88);
            add(group(null, sweptCrest(0.55 * s, 0.2, b, 0.55)), 0, 48, 0.9);
            break;
        case "jay": // blue jay: shorter crest swept well back
            add(group(null, sweptCrest(0.6 * s, 0.24, a, 1.0)), 0, 56, 0.88);
            add(group(null, sweptCrest(0.42 * s, 0.18, b, 0.8)), 0, 44, 0.9);
            break;
        case "roadrunner": // shaggy crest of separate swept feathers
            for (let i = 0; i < 5; i += 1) add(group(null, sweptCrest((0.42 + i * 0.07) * s, 0.12, i % 2 ? b : a, 1.2 + i * 0.1)), (i - 2) * 9, 56 - Math.abs(i - 2) * 3, 0.9);
            break;
        case "comb": { // rooster comb: lobed blade running front to back
            const red = M(c(spec.color, "red"), { rough: 0.5 });
            const sh = new THREE.Shape();
            sh.moveTo(-0.34, 0);
            const lobes = 5;
            for (let i = 0; i < lobes; i += 1) {
                const x0 = -0.34 + (i / lobes) * 0.68, x1 = -0.34 + ((i + 1) / lobes) * 0.68, hgt = 0.26 + (2 - Math.abs(i - 1.5)) * 0.05;
                sh.quadraticCurveTo(x0, hgt, (x0 + x1) / 2, hgt + 0.02);
                sh.quadraticCurveTo(x1, hgt, x1, 0.14);
            }
            sh.lineTo(0.34, 0);
            sh.lineTo(-0.34, 0);
            const geo = extrudeShape(sh, 0.1, 0.035);
            geo.scale(s, s, 1);
            geo.rotateY(Math.PI / 2);
            add(group(null, mesh(geo, red)), 0, 66, 0.88);
            break;
        }
        case "eagle": case "cap": { // feathered hood whose hem ends in soft feather points
            const depth = (spec.depth ?? 0.34) * Math.PI;
            const points = spec.points ?? 22;
            const edge = (phi) => {
                const wave = Math.pow(Math.abs(Math.cos(phi * points / 2)), 3);
                const back = Math.max(0, -Math.cos(phi)); // longer feathers at the nape
                const front = Math.max(0, Math.cos(phi));
                return depth + wave * 0.12 + back * (spec.nape ?? 0.32) - front * (spec.brow ?? 0.04);
            };
            g.add(mesh(capGeometry(1.03, edge), a));
            break;
        }
        case "hawk": // swept-back crown feathers
            for (let i = 0; i < 5; i += 1) add(group(null, sweptCrest((0.4 + (2 - Math.abs(i - 2)) * 0.08) * s, 0.16, i % 2 ? b : a, 1.4)), (i - 2) * 16, 58 - Math.abs(i - 2) * 6, 0.9);
            break;
        case "owl":
            for (const sd of [1, -1]) {
                const tuft = add(group(null, sweptCrest(0.5 * s, 0.2, a, 0.1)), sd * 40, 48, 0.9, { up: 0.5, face: 0.6 });
                tuft.rotateZ(-sd * 0.35);
            }
            break;
        case "peacock": {
            for (let i = 0; i < 5; i += 1) {
                const stalk = mesh(tube([[0, 0, 0], [0, 0.32 * s, -0.04]], 0.014, { segments: 6, radial: 5 }), M("#1f4fa0"));
                const tip = at(mesh(sphere(0.06, 12, 8), M(c(spec.color, "#1fa4c9"), { rough: 0.3, metal: 0.3 })), [0, 0.34 * s, -0.04]);
                const o = add(group(null, stalk, tip), (i - 2) * 10, 70, 0.97, { up: 0.5, face: 1 });
                o.rotateZ(-(i - 2) * 0.18);
            }
            break;
        }
        case "flame": { // phoenix / Flames
            const cols = [c(spec.color, "#ff6a1a"), c(spec.color2, "#ffc93a"), "#d7261e"];
            const tongues = [];
            for (let i = 0; i < 9; i += 1) {
                const len = (0.55 + Math.sin(i * 1.7) * 0.15 + (i % 3) * 0.08) * s;
                const f = sweptCrest(len, 0.17, M(cols[i % 3], { rough: 0.5, emissive: cols[i % 3] }), 0.5 + (i % 2) * 0.3);
                add(group(null, f), (i - 4) * 15, 58 - Math.abs(i - 4) * 5, 0.9, { up: 0.4, face: 1 });
                tongues.push(f);
            }
            return { object: g, tick: (dt, t) => tongues.forEach((f, i) => { f.scale.y = 0.88 + Math.sin(t * 9 + i * 1.3) * 0.14; }) };
        }
        case "mohawk": case "ridge": // razorback bristles from brow over the crown to the back
            for (let i = 0; i < 10; i += 1) {
                const t = i / 9, yaw = t < 0.5 ? 0 : 180, pitch = t < 0.5 ? 64 + t * 52 : 90 - (t - 0.5) * 2 * 60;
                const o = group(null, at(mesh(cone(0.1 * s, (0.36 - Math.abs(t - 0.45) * 0.2) * s, 5), i % 2 ? b : a), [0, 0.14, 0], [-20, 0, 0], [0.45, 1, 1.3]));
                add(o, yaw, pitch, 0.97);
            }
            break;
        default: break;
    }
    return g;
}

export function plumage(spec, c) {
    // A shell slightly outside the ball covering the top (cap) or the face rim (mask).
    const g = group("Plumage");
    const m = M(c(spec.color, "p"), { rough: 0.9 });
    if (spec.style === "cap") g.add(mesh(capGeometry(1.012, (phi) => Math.PI * (spec.depth ?? 0.36) + Math.max(0, -Math.cos(phi)) * (spec.nape ?? 0.2) + Math.pow(Math.abs(Math.cos(phi * 8)), 4) * 0.05), m));
    if (spec.style === "hood") g.add(at(mesh(new THREE.SphereGeometry(1.012, 48, 24, Math.PI * 0.62, Math.PI * 1.76, 0, Math.PI * 0.62), m), [0, 0, 0]));
    if (spec.style === "mask") { // cardinal's black mask around the beak
        const shape = []; for (let i = 0; i <= 20; i += 1) { const a = (i / 20) * Math.PI * 2; shape.push([Math.cos(a) * 0.38, -0.02 + Math.sin(a) * 0.17 - (Math.sin(a) < 0 ? Math.sin(a) * 0.1 : 0)]); }
        g.add(decal(shape, m, 1.006));
    }
    if (spec.style === "disc") for (const s of [1, -1]) g.add(at(mesh(torus(0.2, 0.035, 8, 28), m), onBall(s * 0.3, 0.17, 0.99).toArray(), [0, s * 17, 0]));
    if (spec.style === "bib") g.add(at(mesh(new THREE.SphereGeometry(1.012, 40, 20, Math.PI * 0.28, Math.PI * 0.44, Math.PI * 0.55, Math.PI * 0.35), m), [0, 0, 0], [0, 0, 0]));
    return g;
}

/** A flat shape (face coords) wrapped onto the ball — masks, spots, paint. */
export function decal(points, material, r = 1.006) {
    const shape = new THREE.Shape(points.map(([x, y]) => new THREE.Vector2(x, y)));
    const geo = new THREE.ShapeGeometry(shape, 12);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i += 1) { const p = onBall(pos.getX(i), pos.getY(i), r); pos.setXYZ(i, p.x, p.y, p.z); }
    geo.computeVertexNormals();
    const m = mesh(geo, material);
    m.renderOrder = 1;
    return m;
}

/** Ball markings: tiger stripes, leopard rosettes, cheetah spots, giraffe? */
export function markings(spec, c) {
    const g = group("Markings");
    const m = M(c(spec.color, "ink"), { rough: 0.85 });
    const rng = mulberry(spec.seed || 7);
    if (spec.style === "stripes") {
        // Tapered strokes from the crown and the sides, avoiding the face.
        const strokes = spec.count || 13;
        for (let i = 0; i < strokes; i += 1) {
            const yaw = -150 + (300 / (strokes - 1)) * i + (rng() - 0.5) * 10;
            if (Math.abs(yaw) < 32) continue;
            const start = ballPoint(yaw, 84 - rng() * 6, 1.004), mid = ballPoint(yaw + (rng() - 0.5) * 16, 50, 1.004), end = ballPoint(yaw + (rng() - 0.5) * 22, 14 - rng() * 16, 1.004);
            const geo = taperTube([start, mid, end], 0.11 + rng() * 0.04, 0.008, { segments: 20, radial: 8 });
            geo.scale(1, 1, 1);
            g.add(mesh(geo, m));
        }
        for (const s of [1, -1]) for (const v of [0.05, -0.12]) { // cheek stripes
            g.add(mesh(taperTube([ballPoint(s * 72, v * 90, 1.006), ballPoint(s * 58, v * 90 - 4, 1.006), ballPoint(s * 48, v * 90 - 8, 1.006)], 0.05, 0.004, { segments: 10, radial: 6 }), m));
        }
    } else if (spec.style === "rosettes" || spec.style === "spots") {
        for (let i = 0; i < (spec.count || 22); i += 1) {
            const yaw = (rng() - 0.5) * 340, pitch = 10 + rng() * 70;
            if (Math.abs(yaw) < 38 && pitch < 40) continue;
            const o = group();
            onBallAt(o, yaw, pitch, 1.004);
            const r = 0.05 + rng() * 0.05;
            o.add(spec.style === "rosettes" ? at(mesh(torus(r, r * 0.35, 6, 14), m), [0, 0, 0], [90, 0, 0], [1, 1, 0.3]) : at(mesh(sphere(r, 10, 6), m), [0, 0, 0], [0, 0, 0], [1, 0.15, 1]));
            g.add(o);
        }
    } else if (spec.style === "blaze") { // white face blaze for horses / badgers
        g.add(decal([[-0.08, 1], [0.08, 1], [0.1, 0.42], [0.06, 0.05], [-0.06, 0.05], [-0.1, 0.42]], M(c(spec.color, "white"), { rough: 0.9 }), 1.004));
    } else if (spec.style === "badger") {
        g.add(decal([[-0.06, 1], [0.06, 1], [0.07, 0.35], [-0.07, 0.35]], M("white", { rough: 0.9 }), 1.005));
        for (const s of [1, -1]) g.add(decal([[s * 0.16, 0.95], [s * 0.26, 0.9], [s * 0.5, -0.05], [s * 0.42, -0.2], [s * 0.36, 0.1]], M("ink", { rough: 0.9 }), 1.005));
    } else if (spec.style === "husky") {
        const mask = []; for (let i = 0; i <= 24; i += 1) { const a = (i / 24) * Math.PI * 2; mask.push([Math.cos(a) * 0.55, -0.12 + Math.sin(a) * 0.48 + (Math.sin(a) > 0 ? -Math.abs(Math.cos(a)) * 0.2 : 0)]); }
        g.add(decal(mask, M(c(spec.color, "white"), { rough: 0.95 }), 1.003));
    } else if (spec.style === "bandit") {
        g.add(decal([[-0.52, 0.28], [-0.12, 0.3], [0, 0.22], [0.12, 0.3], [0.52, 0.28], [0.5, 0.04], [0.12, 0.06], [0, 0.12], [-0.12, 0.06], [-0.5, 0.04]], m, 1.003));
    }
    return g;
}

function mulberry(seed) { return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

// ------------------------------------------------------------------ manes
export function mane(spec, c) {
    const g = group("Mane");
    const a = M(c(spec.color, "#b4732f"), { rough: 0.95 });
    const b = M(c(spec.color2 ?? spec.color, "#8e5420"), { rough: 0.95 });
    const len = spec.length || 1;
    if (spec.style === "horse") {
        for (let i = 0; i < 9; i += 1) {
            const f = mesh(taperTube([[0, 0, 0], [0.08, 0.16 * len, -0.06], [0.2, 0.22 * len, -0.18]], 0.08, 0.01), i % 2 ? b : a);
            const o = group(null, f); mountAt(o, 0, 86 - i * 13, 0.97, { up: 0, face: 1 }); g.add(o);
        }
        return g;
    }
    // Lion: a fluffy ruff of overlapping tufts framing the face, fuller at the crown.
    const rng = (i) => (Math.sin(i * 12.9898) * 43758.5453) % 1;
    for (const [ring, reach, n, size] of [[0, 72, 20, 0.2], [1, 92, 18, 0.26], [2, 120, 14, 0.24]]) {
        for (let i = 0; i < n; i += 1) {
            const ang = (i / n) * Math.PI * 2 + ring * 0.2;
            const yaw = Math.cos(ang) * reach;
            const pitch = Math.sin(ang) * (reach * 0.82) + 8;
            if (pitch < -50) continue;
            const r = size * len * (0.85 + Math.abs(rng(i + ring * 31)) * 0.35);
            const tuft = at(mesh(sphere(r, 12, 9), (i + ring) % 2 ? b : a), [0, r * 0.4, 0], [0, 0, 0], [1, 1.25, 0.8]);
            const o = group(null, tuft);
            mountAt(o, yaw, pitch, 0.98, { up: 0, face: 1 });
            g.add(o);
        }
    }
    return g;
}


/** Bird wing silhouette with separated primary feathers on the trailing edge. */
function wingShape(len, fingers = 5) {
    const s = new THREE.Shape();
    s.moveTo(0, 0.12);
    s.bezierCurveTo(len * 0.3, 0.42, len * 0.7, 0.46, len, 0.3);
    for (let i = 0; i < fingers; i += 1) {
        const t = i / fingers, x = len * (1 - t * 0.62), y = 0.3 - t * 0.5;
        const nx = len * (1 - (t + 1 / fingers) * 0.62);
        s.quadraticCurveTo(x + 0.05, y - 0.14, x - 0.04, y - 0.12);
        s.quadraticCurveTo((x + nx) / 2, y - 0.05, nx, y - 0.08);
    }
    s.bezierCurveTo(len * 0.25, -0.3, 0.1, -0.2, 0, -0.12);
    s.lineTo(0, 0.12);
    return s;
}

export function wings(spec, c) {
    const g = group("Wings");
    const a = M(c(spec.color, "p"), { rough: 0.8, side: THREE.DoubleSide });
    const b = M(c(spec.color2 ?? spec.color, "s"), { rough: 0.8, side: THREE.DoubleSide });
    const len = 0.95 * (spec.span || 1);
    const halves = [];
    for (const side of [1, -1]) {
        const root = group();
        root.position.set(side * 0.7, 0.12, -0.62);
        let wing;
        if (spec.style === "insect") {
            const film = mat("Wing", "#e8f4ff", { rough: 0.1, metal: 0.1, opacity: 0.5, side: THREE.DoubleSide });
            const vein = M("ink");
            wing = group(null,
                at(mesh(sphere(1, 20, 12), film), [0.5, 0.26, 0], [0, 0, 28], [0.55, 0.2, 0.015]),
                at(mesh(sphere(1, 20, 12), film), [0.4, -0.02, -0.02], [0, 0, -12], [0.4, 0.14, 0.015]),
                mesh(tube([[0, 0, 0], [0.5, 0.26, 0], [0.98, 0.5, 0]], 0.01, { segments: 8, radial: 4 }), vein));
        } else if (spec.style === "bat" || spec.style === "dragon") {
            const sh = new THREE.Shape();
            sh.moveTo(0, 0.1); sh.quadraticCurveTo(0.5, 0.6, len * 1.15, 0.55);
            for (let i = 0; i < 3; i += 1) { const x = len * (1.15 - i * 0.38); sh.quadraticCurveTo(x - 0.1, 0.1 - i * 0.08, x - 0.38, 0.2 - i * 0.12); }
            sh.quadraticCurveTo(0.2, -0.25, 0, -0.1); sh.lineTo(0, 0.1);
            wing = group(null, mesh(extrudeShape(sh, 0.025, 0.008), M(c(spec.color, "p"), { rough: 0.6, side: THREE.DoubleSide })));
            wing.add(mesh(taperTube([[0, 0.1, 0], [0.5, 0.55, 0], [len * 1.15, 0.55, 0]], 0.05, 0.015), b));
        } else {
            wing = group(null, mesh(extrudeShape(wingShape(len), 0.05, 0.02), a));
            const coverts = mesh(extrudeShape(wingShape(len * 0.62, 4), 0.05, 0.02), b);
            coverts.position.set(0, 0.08, 0.035);
            wing.add(coverts);
        }
        if (side < 0) wing.scale.x = -1;
        wing.rotation.y = side * -0.55;
        root.add(wing);
        halves.push([root, side]);
        g.add(root);
    }
    const speed = spec.style === "insect" ? 34 : 9;
    return {
        object: g,
        tick: (dt, t, state) => {
            const busy = state?.moving || state?.mood === "working" || state?.mood === "done";
            const amp = spec.flap === false ? 0.06 : busy ? 0.55 : 0.1;
            for (const [root, side] of halves) root.rotation.z = side * (0.3 + Math.sin(t * (busy ? speed : 2)) * amp);
        },
    };
}

// ------------------------------------------------------------------ tails
export function tail(spec, c) {
    const g = group("Tail");
    const a = M(c(spec.color, "p"), { rough: 0.85 });
    const b = M(c(spec.color2 ?? spec.color, "s"), { rough: 0.85 });
    const holder = group();
    holder.position.set(0, -0.35, -0.92);
    g.add(holder);
    const style = spec.style || "cat";
    const L = spec.length || 1;
    switch (style) {
        case "cat": case "tiger": case "lion": {
            const pts = [[0, 0, 0], [0.12, -0.22, -0.3 * L], [0.32, -0.05, -0.62 * L], [0.38, 0.38, -0.72 * L], [0.24, 0.62, -0.62 * L]];
            holder.add(mesh(taperTube(pts, 0.1, 0.06, { segments: 40 }), a));
            if (style === "tiger") {
                const curve = new THREE.CatmullRomCurve3(pts.map((q) => V(...q)));
                for (let i = 1; i < 6; i += 1) {
                    const t = i / 6.4, ring = mesh(cyl(0.104 - t * 0.04, 0.104 - t * 0.04, 0.07, 16), b);
                    ring.position.copy(curve.getPointAt(t));
                    ring.quaternion.setFromUnitVectors(V(0, 1, 0), curve.getTangentAt(t));
                    holder.add(ring);
                }
            }
            if (style === "lion" || spec.tuft) holder.add(at(mesh(sphere(0.13, 12, 10), b), pts[4], [0, 0, 0], [1, 1.3, 1]));
            break;
        }
        case "bushy": case "fox": case "wolf": case "husky": {
            const curl = style === "husky";
            const pts = curl ? [[0, 0, 0], [0, 0.3, -0.25], [0, 0.6, -0.1], [0, 0.55, 0.1]] : [[0, 0, 0], [0.05, -0.1, -0.35 * L], [0.15, 0.1, -0.65 * L], [0.22, 0.35, -0.82 * L]];
            holder.add(mesh(taperTube(pts, 0.14, 0.1, { ease: 0.5 }), a));
            holder.add(at(mesh(sphere(0.14, 14, 10), b), pts[3], [0, 0, 0], [1, 1.4, 1]));
            break;
        }
        case "stub": holder.add(at(mesh(sphere(0.13, 14, 10), a), [0, 0.05, -0.08])); break;
        case "beaver": {
            const paddle = mesh(new THREE.SphereGeometry(1, 24, 12), M(c(spec.color, "#4a3426"), { rough: 0.7 }));
            paddle.scale.set(0.28, 0.06, 0.48); paddle.position.set(0, -0.48, -0.4); paddle.rotation.x = 0.4;
            holder.add(paddle);
            for (let i = 0; i < 4; i += 1) holder.add(at(mesh(new THREE.BoxGeometry(0.5, 0.005, 0.01), M("#3a281c")), [0, -0.47 + i * 0.02, -0.22 - i * 0.16], [23, 0, 0]));
            break;
        }
        case "curly": // pigs
            holder.add(mesh(tube(Array.from({ length: 20 }, (_, i) => { const t = i / 19, ang = t * Math.PI * 3.2; return [Math.cos(ang) * 0.08, 0.1 + Math.sin(ang) * 0.08, -0.05 - t * 0.25]; }), 0.025, { segments: 40, radial: 6 }), a));
            break;
        case "horse": case "bison": {
            const strands = style === "bison" ? 3 : 7;
            for (let i = 0; i < strands; i += 1) holder.add(mesh(taperTube([[0, 0.1, 0], [(i - 3) * 0.02, -0.1, -0.2], [(i - 3) * 0.05, -0.55, -0.32]], 0.06, 0.01), a));
            if (style === "bison") holder.add(at(mesh(sphere(0.1, 12, 8), b), [0, -0.55, -0.32]));
            break;
        }
        case "kangaroo": holder.add(mesh(taperTube([[0, 0, 0], [0, -0.35, -0.3], [0, -0.75, -0.75], [0, -0.82, -1.05]], 0.2, 0.06), a)); break;
        case "devil": case "dragon": {
            const pts = [[0, 0, 0], [0.1, -0.2, -0.3], [-0.1, -0.1, -0.6], [0.05, 0.2, -0.8]];
            holder.add(mesh(taperTube(pts, style === "dragon" ? 0.14 : 0.04, 0.02), a));
            const tip = mesh(cone(0.1, 0.22, 3), b); tip.position.set(0.05, 0.3, -0.84); tip.rotation.x = -0.4;
            holder.add(tip);
            break;
        }
        case "feathers": case "eagle": case "fan": {
            const n = style === "fan" ? 9 : 5;
            for (let i = 0; i < n; i += 1) {
                const spread = (i - (n - 1) / 2) * (style === "fan" ? 0.32 : 0.26);
                const f = group(null, featherMesh(0.62 * L, 0.24, i % 2 ? b : a));
                f.rotation.x = -2.0 + Math.abs(spread) * 0.2; // point back and slightly down
                const fan = group(null, f);
                fan.rotation.z = spread;
                holder.add(fan);
            }
            break;
        }
        case "peacock": {
            for (let i = 0; i < 13; i += 1) {
                const ang = (i - 6) * 0.2;
                const stem = mesh(tube([[0, 0, 0], [Math.sin(ang) * 0.9, 0.3 + Math.cos(ang) * 0.9, -0.3]], 0.015, { segments: 6, radial: 5 }), M("#2f7a3e"));
                const eye = group(null, at(mesh(sphere(0.14, 14, 10), M("#1aa3a0", { rough: 0.3, metal: 0.4 })), [0, 0, 0], [0, 0, 0], [1, 1.3, 0.25]), at(mesh(sphere(0.07, 10, 8), M("#1c3f9e", { rough: 0.2, metal: 0.4 })), [0, 0, 0.03], [0, 0, 0], [1, 1.3, 0.3]));
                eye.position.set(Math.sin(ang) * 0.9, 0.3 + Math.cos(ang) * 0.9, -0.3);
                holder.add(stem, eye);
            }
            break;
        }
        case "rattle": { // rattlesnake rattle
            const body = mesh(taperTube([[0, 0, 0], [0.25, -0.2, -0.3], [0.1, 0.0, -0.6], [0.2, 0.3, -0.65]], 0.09, 0.05), a);
            holder.add(body);
            for (let i = 0; i < 5; i += 1) holder.add(at(mesh(sphere(0.07 - i * 0.006, 12, 8), M(c(spec.color2, "tan"), { rough: 0.5 })), [0.2, 0.36 + i * 0.09, -0.65], [0, 0, 0], [1, 0.6, 0.9]));
            break;
        }
        case "gator":
            holder.add(mesh(taperTube([[0, 0, 0], [0.15, -0.5, -0.35], [0.0, -0.75, -0.9], [-0.25, -0.8, -1.3]], 0.22, 0.03), a));
            for (let i = 1; i < 7; i += 1) holder.add(at(mesh(cone(0.04, 0.08, 4), a), new THREE.CatmullRomCurve3([[0, 0, 0], [0.15, -0.5, -0.35], [0.0, -0.75, -0.9], [-0.25, -0.8, -1.3]].map((p) => V(...p))).getPoint(i / 7).add(V(0, 0.16 - i * 0.02, 0)).toArray()));
            break;
        case "skunk": holder.add(mesh(taperTube([[0, 0, 0], [0, 0.4, -0.3], [0, 0.85, -0.25]], 0.22, 0.16), a)); break;
        default: break;
    }
    const swing = spec.wag ?? (["cat", "tiger", "lion", "bushy", "fox", "wolf", "husky", "devil", "dragon", "kangaroo", "rattle"].includes(style) ? 1 : 0.2);
    return { object: g, tick: (dt, t, state) => { holder.rotation.y = Math.sin(t * (state?.moving ? 9 : 2.6)) * 0.35 * swing; if (style === "rattle") holder.children.slice(1).forEach((r, i) => { r.position.x = 0.2 + Math.sin(t * 50 + i) * 0.01; }); } };
}

// ------------------------------------------------------------------ odds and ends
export function antennae(spec, c) {
    const g = group("Antennae");
    const stalk = M(c(spec.color, "ink"));
    const knob = M(c(spec.tip ?? spec.color, "ink"), { rough: 0.4 });
    for (const s of [1, -1]) {
        const pts = [[s * 0.25, 0.93, 0.25], [s * 0.38, 1.3, 0.35], [s * 0.6, 1.55, 0.45]];
        g.add(mesh(tube(pts, 0.025, { segments: 16, radial: 6 }), stalk));
        g.add(at(mesh(sphere(0.07, 12, 8), knob), pts[2]));
    }
    return g;
}

export function fin(spec, c) {
    const g = group("Fin");
    const shape = [[-0.35, 0], [0.32, 0], [0.18, 0.18], [-0.05, 0.62], [-0.18, 0.42]];
    const f = mesh(extrude(shape, 0.07, { bevel: 0.03 }), M(c(spec.color, "#7c8b99"), { rough: 0.55 }));
    f.rotation.y = Math.PI / 2;
    onBallAt(g, 0, 70, 0.92);
    g.rotateX(-0.25);
    g.add(f);
    return g;
}

export function shell(spec, c) {
    // Diamondback terrapin shell on Pivot's back, with raised hexagonal scutes.
    const g = group("Shell");
    const base = M(c(spec.color, "#4c5a2f"), { rough: 0.6 });
    const scute = M(c(spec.color2, "#6f7a3a"), { rough: 0.5 });
    const dome = mesh(new THREE.SphereGeometry(1.1, 40, 24, Math.PI * 1.05, Math.PI * 0.9, Math.PI * 0.1, Math.PI * 0.62), base);
    g.add(dome);
    for (const [yaw, pitch] of [[180, 50], [180, 20], [180, -12], [148, 36], [212, 36], [146, 4], [214, 4], [125, 22], [235, 22]]) {
        const o = group(null, at(mesh(new THREE.CylinderGeometry(0.2, 0.24, 0.07, 6), scute), [0, 0.02, 0]));
        o.add(at(mesh(torus(0.13, 0.012, 6, 6), M("#3a2c18")), [0, 0.06, 0], [90, 0, 0]));
        onBallAt(o, yaw, pitch, 1.1);
        g.add(o);
    }
    return g;
}

export function stinger(spec, c) {
    const g = group("Stinger");
    g.add(at(mesh(cone(0.09, 0.4, 14), M(c(spec.color, "ink"), { rough: 0.3 })), [0, -0.75, -0.75], [-130, 0, 0]));
    return g;
}

export function frogEyes(spec, c) {
    const g = group("FrogEyes");
    for (const s of [1, -1]) g.add(at(mesh(sphere(0.24, 20, 14), M(c(spec.color, "p"))), [s * 0.36, 0.88, 0.32], [0, 0, 0], [1, 0.85, 0.9]), at(mesh(sphere(0.13, 14, 10), M("white", { rough: 0.3 })), [s * 0.38, 0.92, 0.5]), at(mesh(sphere(0.07, 10, 8), M("ink", { rough: 0.2 })), [s * 0.38, 0.93, 0.6]));
    if (spec.horns) for (let i = 0; i < 5; i += 1) g.add(at(mesh(cone(0.06, 0.22, 8), M(c(spec.horns, "tan"))), [(i - 2) * 0.18, 0.88 - Math.abs(i - 2) * 0.05, -0.35], [-40, 0, (i - 2) * -14]));
    return g;
}

export function hump(spec, c) {
    const g = group("Hump");
    g.add(at(mesh(sphere(0.6, 24, 16), FUR(c(spec.color, "#b5885a"))), [0, 0.5, -0.75], [0, 0, 0], [1, 0.9, 0.7]));
    return g;
}

export function bisonHump(spec, c) {
    const g = group("BisonHump");
    const fur = FUR(c(spec.color, "#5a3a22"));
    g.add(at(mesh(sphere(1.04, 32, 20, 0, Math.PI * 2, 0, Math.PI * 0.45), fur), [0, 0.02, -0.02]));
    for (let i = 0; i < 16; i += 1) { const o = group(null, at(mesh(sphere(0.12, 8, 6), fur), [0, 0.04, 0], [0, 0, 0], [1, 0.5, 1])); onBallAt(o, (i / 16) * 360, 48 + (i % 2) * 8, 1.03); g.add(o); }
    return g;
}

export const ANIMAL = { ears, horns, muzzle, whiskers, beak, crest, plumage, markings, mane, wings, tail, antennae, fin, shell, stinger, frogEyes, hump, bisonHump };
export { lathe, cone, torus };
