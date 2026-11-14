// Things worn on Pivot's face: eyewear, paint, masks, mustaches, beards.
import * as THREE from "three";
import { DEG, V, at, ballCurve, ballPoint, extrudeShape, group, leafShape, mat, mesh, mountAt, onBall, sphere, taperTube, torus, tube } from "../geo.js";
import { named } from "./colors.js";
import { decal } from "./animal.js";

const M = (color, opts) => mat("Part", named(color), { rough: 0.6, ...opts });
const EYES = [0.3, -0.3];

export function sunglasses(spec, c) {
    const g = group("Sunglasses");
    const frame = M(c(spec.frame, "black"), { rough: 0.3, metal: spec.style === "aviator" ? 0.8 : 0.1 });
    const lens = M(c(spec.lens, "#1d2530"), { rough: 0.05, metal: 0.6 });
    const style = spec.style || "wayfarer";
    for (const u of EYES) {
        const p = onBall(u, 0.17, 1.12);
        const shape = new THREE.Shape();
        if (style === "aviator") { shape.moveTo(-0.16, 0.1); shape.quadraticCurveTo(0, 0.14, 0.16, 0.1); shape.quadraticCurveTo(0.2, -0.16, 0, -0.16); shape.quadraticCurveTo(-0.18, -0.16, -0.16, 0.1); }
        else if (style === "round") shape.absarc(0, 0, 0.15, 0, Math.PI * 2);
        else if (style === "star") { for (let i = 0; i < 10; i += 1) { const a = Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 0.09 : 0.2; i ? shape.lineTo(Math.cos(a) * r, Math.sin(a) * r) : shape.moveTo(Math.cos(a) * r, Math.sin(a) * r); } }
        else { shape.moveTo(-0.18, 0.12); shape.lineTo(0.18, 0.12); shape.lineTo(0.15, -0.1); shape.quadraticCurveTo(0, -0.14, -0.15, -0.1); }
        const l = mesh(extrudeShape(shape, 0.03, 0.02), style === "star" ? M(c(spec.lens, "s"), { rough: 0.2, metal: 0.3 }) : lens);
        l.position.copy(p);
        l.lookAt(p.clone().multiplyScalar(2));
        g.add(l);
        const rim = mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(shape.getPoints(24).map((q) => V(q.x, q.y, 0)), true), 48, 0.018, 6, true), frame);
        rim.position.copy(p); rim.lookAt(p.clone().multiplyScalar(2));
        g.add(rim);
    }
    g.add(mesh(tube([onBall(0.14, 0.24, 1.12), onBall(0, 0.27, 1.13), onBall(-0.14, 0.24, 1.12)], 0.02, { segments: 10 }), frame));
    for (const s of [1, -1]) g.add(mesh(tube([onBall(s * 0.48, 0.24, 1.08), ballPoint(s * 62, 14, 1.06), ballPoint(s * 82, 12, 1.04)], 0.018, { segments: 12 }), frame));
    if (spec.up) { g.position.y = 0.32; g.position.z = -0.12; g.rotation.x = -0.42; }
    return g;
}

export function goggles(spec, c) {
    const g = group("Goggles");
    const strap = M(c(spec.strap, "p"), { rough: 0.8 });
    const lens = M(c(spec.lens, "#f2a33a"), { rough: 0.05, metal: 0.5 });
    const shell = M(c(spec.frame, "white"), { rough: 0.4 });
    const p = onBall(0, 0.17, 1.02);
    const front = group(null, at(mesh(sphere(1, 24, 12), shell), [0, 0, 0], [0, 0, 0], [0.62, 0.22, 0.12]), at(mesh(sphere(1, 24, 12), lens), [0, 0, 0.04], [0, 0, 0], [0.56, 0.18, 0.1]));
    front.position.copy(p);
    g.add(front);
    g.add(mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(Array.from({ length: 24 }, (_, i) => { const a = (i / 24) * Math.PI * 2; return V(Math.sin(a) * 1.02, 0.2, Math.cos(a) * 1.02); }), true), 64, 0.07, 6, true), strap));
    if (spec.up) { g.position.y = 0.38; g.rotation.x = -0.4; }
    return { object: g, hides: [] };
}

export function glasses(spec, c) { // round wire spectacles (Ben Franklin)
    const g = group("Glasses");
    const wire = M(c(spec.color, "gold"), { rough: 0.3, metal: 0.9 });
    const glass = mat("Glass", "#dff3ff", { rough: 0.05, opacity: 0.3 });
    for (const u of EYES) {
        const p = onBall(u, 0.17, 1.08);
        const ring = mesh(torus(0.16, 0.014, 6, 32), wire);
        ring.position.copy(p); ring.lookAt(p.clone().multiplyScalar(2));
        const disc = mesh(new THREE.CircleGeometry(0.16, 24), glass);
        disc.position.copy(p); disc.lookAt(p.clone().multiplyScalar(2));
        g.add(ring, disc);
    }
    g.add(mesh(tube([onBall(0.14, 0.2, 1.08), onBall(0, 0.24, 1.1), onBall(-0.14, 0.2, 1.08)], 0.012), wire));
    for (const s of [1, -1]) g.add(mesh(tube([onBall(s * 0.46, 0.2, 1.06), ballPoint(s * 70, 12, 1.04), ballPoint(s * 86, 10, 1.03)], 0.012), wire));
    return g;
}

export function monocle() {
    const g = group("Monocle");
    const p = onBall(0.3, 0.17, 1.07);
    const ring = mesh(torus(0.17, 0.02, 6, 32), M("gold", { metal: 0.9, rough: 0.25 }));
    ring.position.copy(p); ring.lookAt(p.clone().multiplyScalar(2));
    g.add(ring, mesh(tube([p.clone().add(V(0.12, -0.12, 0)), V(0.6, -0.5, 0.8), V(0.7, -0.75, 0.55)], 0.008), M("gold", { metal: 0.9 })));
    return g;
}

export function eye_black(spec, c) {
    const g = group("EyeBlack");
    const m = M(c(spec.color, "ink"), { rough: 0.9 });
    for (const u of EYES) g.add(decal([[u - 0.12, 0.02], [u + 0.12, 0.02], [u + 0.1, -0.05], [u - 0.1, -0.05]], m, 1.004));
    return g;
}

export function face_paint(spec, c) {
    const g = group("FacePaint");
    const a = M(c(spec.color, "p"), { rough: 0.9 }), b = M(c(spec.color2, "s"), { rough: 0.9 });
    if (spec.style === "half") { // split face down the middle
        g.add(decal([[0, 0.55], [0.75, 0.4], [0.82, -0.3], [0, -0.6]], a, 1.003), decal([[0, 0.55], [-0.75, 0.4], [-0.82, -0.3], [0, -0.6]], b, 1.003));
    } else if (spec.style === "stripes") {
        for (const s of [1, -1]) for (let i = 0; i < 2; i += 1) g.add(decal([[s * 0.42, -0.02 - i * 0.1], [s * 0.66, 0.0 - i * 0.1], [s * 0.66, -0.05 - i * 0.1], [s * 0.42, -0.07 - i * 0.1]], i ? b : a, 1.004));
    } else { // cheek paw/star/stripe blocks
        for (const s of [1, -1]) {
            const cx = s * 0.52, cy = -0.12;
            const pts = []; for (let i = 0; i < 10; i += 1) { const ang = Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 0.045 : 0.1; pts.push([cx + Math.cos(ang) * r, cy + Math.sin(ang) * r]); }
            g.add(decal(spec.style === "stars" ? pts : [[cx - 0.08, cy + 0.06], [cx + 0.08, cy + 0.06], [cx + 0.08, cy - 0.06], [cx - 0.08, cy - 0.06]], s > 0 ? a : b, 1.004));
        }
    }
    return g;
}

export function mask(spec, c) { // domino mask: the Masked Rider, Zorro-style heroes
    const g = group("Mask");
    const m = M(c(spec.color, "black"), { rough: 0.7 });
    g.add(decal([[-0.6, 0.3], [-0.15, 0.36], [0, 0.28], [0.15, 0.36], [0.6, 0.3], [0.58, 0.04], [0.15, 0.04], [0, 0.12], [-0.15, 0.04], [-0.58, 0.04]], m, 1.004));
    for (const s of [1, -1]) g.add(mesh(taperTube([ballPoint(s * 40, 10, 1.01), ballPoint(s * 160, 12, 1.0), ballPoint(s * 172, -10, 1.0)], 0.04, 0.01), m));
    return g;
}

export function eyepatch(spec, c) {
    const g = group("Eyepatch");
    const m = M(c(spec.color, "black"), { rough: 0.5 });
    const p = onBall(-0.3, 0.18, 1.03);
    const patch = mesh(extrudeShape(leafShape(0.3, 0.28, 0.1), 0.03, 0.02), m);
    patch.position.copy(p).add(V(0, -0.12, 0)); patch.lookAt(p.clone().multiplyScalar(2).add(V(0, -0.12, 0)));
    g.add(patch, mesh(tube([ballPoint(-80, 40, 1.01), onBall(-0.3, 0.3, 1.03), ballPoint(20, -8, 1.01), ballPoint(80, -12, 1.0)], 0.018, { segments: 20 }), m));
    return { object: g, hides: ["Eye_B"] };
}

export function mustache(spec, c) {
    const g = group("Mustache");
    const m = M(c(spec.color, "#3a2416"), { rough: 0.9 });
    const style = spec.style || "handlebar";
    for (const s of [1, -1]) {
        const pts = style === "handlebar" ? [[0, -0.12], [s * 0.14, -0.15], [s * 0.3, -0.12], [s * 0.36, -0.02]]
            : style === "walrus" ? [[0, -0.12], [s * 0.14, -0.16], [s * 0.24, -0.24], [s * 0.26, -0.3]]
                : [[0, -0.12], [s * 0.14, -0.15], [s * 0.22, -0.19]];
        g.add(mesh(taperTube(pts.map(([u, v]) => onBall(u, v, 1.03)), style === "walrus" ? 0.09 : 0.075, style === "handlebar" ? 0.015 : 0.04, { segments: 16 }), m));
    }
    return g;
}

export function beard(spec, c) {
    const g = group("Beard");
    const m = mat("Fur", named(c(spec.color, "#5a3a22")), { rough: 1 });
    const style = spec.style || "full";
    if (style === "goatee") { g.add(at(mesh(sphere(0.14, 12, 10), m), onBall(0, -0.45, 0.98).toArray(), [0, 0, 0], [1, 1.3, 0.6])); return g; }
    // Full beard: tufts along the jaw from ear to ear, below the mouth.
    for (let i = 0; i < 17; i += 1) {
        const t = i / 16, yaw = -78 + t * 156, pitch = -22 - Math.sin(t * Math.PI) * 26;
        const o = group(null, at(mesh(sphere(0.17, 10, 8), m), [0, 0, 0], [0, 0, 0], [1, 1.3, 0.8]));
        o.position.copy(ballPoint(yaw, pitch, 1.0));
        g.add(o);
    }
    if (style === "braids") for (const s of [1, -1]) {
        const top = ballPoint(s * 12, -52, 1.02);
        g.add(mesh(taperTube([top, top.clone().add(V(0, -0.25, 0.05)), top.clone().add(V(0, -0.45, 0.02))], 0.07, 0.03), m));
        g.add(at(mesh(torus(0.06, 0.02, 6, 12), M("brass", { metal: 0.8 })), top.clone().add(V(0, -0.33, 0.04)).toArray(), [90, 0, 0]));
    }
    return g;
}

export function blush(spec, c) {
    const g = group("Blush");
    const m = mat("Blush", named(c(spec.color, "#f26b6b")), { rough: 1, opacity: 0.55 });
    for (const s of [1, -1]) { const d = mesh(new THREE.CircleGeometry(0.1, 20), m); const p = onBall(s * 0.48, -0.08, 1.006); d.position.copy(p); d.lookAt(p.clone().multiplyScalar(2)); g.add(d); }
    return g;
}

void DEG; void ballCurve; void mountAt;
export const FACEWEAR = { sunglasses, goggles, glasses, monocle, eye_black, face_paint, mask, eyepatch, mustache, beard, blush };
