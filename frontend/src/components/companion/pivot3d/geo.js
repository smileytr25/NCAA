// Shared modeling helpers for Pivot and his wardrobe. Pure three.js, so the
// same code runs in the browser (wardrobe kit) and in Node (the .glb build).
// Units: Pivot's ball has radius 1. Y is up, Pivot faces +Z.
import * as THREE from "three";

export const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const DEG = Math.PI / 180;

const materialCache = new Map();

/** A named standard material. Names in ROLE_COLORS get recolored per school. */
export function mat(name, color, { rough = 0.6, metal = 0, emissive = null, opacity = 1, side = THREE.FrontSide, flat = false, map = null } = {}) {
    const key = [name, color, rough, metal, emissive, opacity, side, flat, map?.uuid].join("|");
    if (materialCache.has(key)) return materialCache.get(key);
    const m = new THREE.MeshStandardMaterial({ name, color: map ? "#ffffff" : color, roughness: rough, metalness: metal, side, flatShading: flat, map });
    if (emissive) { m.emissive = new THREE.Color(emissive); m.emissiveIntensity = 0.9; }
    if (opacity < 1) { m.transparent = true; m.opacity = opacity; }
    materialCache.set(key, m);
    return m;
}

export function mesh(geometry, material, name) {
    const m = new THREE.Mesh(geometry, material);
    if (name) m.name = name;
    m.castShadow = false;
    return m;
}

/** group("Name", ...children) or group(...children). */
export function group(name, ...children) {
    const g = new THREE.Group();
    if (name && name.isObject3D) children.unshift(name);
    else if (name) g.name = name;
    children.flat().filter(Boolean).forEach((child) => g.add(child));
    return g;
}

/** Position / rotate (degrees) / scale an object in place and return it. */
export function at(object, [x = 0, y = 0, z = 0] = [], [rx = 0, ry = 0, rz = 0] = [], scale = null) {
    object.position.set(x, y, z);
    object.rotation.set(rx * DEG, ry * DEG, rz * DEG);
    if (scale != null) Array.isArray(scale) ? object.scale.set(...scale) : object.scale.setScalar(scale);
    return object;
}

// ------------------------------------------------------------------ primitives
export const sphere = (r, ws = 24, hs = 16, ...partial) => new THREE.SphereGeometry(r, ws, hs, ...partial);
export const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
export const cyl = (rt, rb, h, seg = 24, open = false) => new THREE.CylinderGeometry(rt, rb, h, seg, 1, open);
export const cone = (r, h, seg = 24) => new THREE.ConeGeometry(r, h, seg);
export const torus = (r, tube, rs = 12, ts = 32, arc = Math.PI * 2) => new THREE.TorusGeometry(r, tube, rs, ts, arc);
export const capsule = (r, len, cs = 8, rs = 16) => new THREE.CapsuleGeometry(r, len, cs, rs);

/** Rounded box via a smoothed, scaled sphere-ish box (cheap and soft-looking). */
export function rbox(w, h, d, radius = 0.05, seg = 2, curveSegments = 3) {
    const shape = new THREE.Shape();
    const x = -w / 2, y = -h / 2, r = Math.min(radius, w / 2, h / 2);
    shape.moveTo(x + r, y);
    shape.lineTo(x + w - r, y); shape.quadraticCurveTo(x + w, y, x + w, y + r);
    shape.lineTo(x + w, y + h - r); shape.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    shape.lineTo(x + r, y + h); shape.quadraticCurveTo(x, y + h, x, y + h - r);
    shape.lineTo(x, y + r); shape.quadraticCurveTo(x, y, x + r, y);
    const bevel = Math.min(r, d / 2) * 0.9;
    const g = new THREE.ExtrudeGeometry(shape, { depth: Math.max(0.001, d - bevel * 2), bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel * 0.6, bevelSegments: seg, curveSegments });
    g.translate(0, 0, -(d - bevel * 2) / 2);
    g.computeVertexNormals();
    return g;
}

/** Tube through points (array of [x,y,z]). */
export function tube(points, radius = 0.03, { segments = 48, radial = 10, closed = false, tension = 0.5 } = {}) {
    const curve = new THREE.CatmullRomCurve3(points.map((p) => (p.isVector3 ? p : V(...p))), closed, "catmullrom", tension);
    return new THREE.TubeGeometry(curve, segments, radius, radial, closed);
}

/** Tube with varying radius (taper) — for horns, tails, feathers, beaks. */
export function taperTube(points, r0, r1, { segments = 32, radial = 12, ease = 1 } = {}) {
    const curve = new THREE.CatmullRomCurve3(points.map((p) => (p.isVector3 ? p : V(...p))));
    const frames = curve.computeFrenetFrames(segments, false);
    const positions = [], indices = [];
    for (let i = 0; i <= segments; i += 1) {
        const t = i / segments;
        const r = r0 + (r1 - r0) * Math.pow(t, ease);
        const c = curve.getPointAt(t);
        for (let j = 0; j <= radial; j += 1) {
            const a = (j / radial) * Math.PI * 2;
            const n = frames.normals[i].clone().multiplyScalar(Math.cos(a)).add(frames.binormals[i].clone().multiplyScalar(Math.sin(a)));
            positions.push(c.x + n.x * r, c.y + n.y * r, c.z + n.z * r);
        }
    }
    for (let i = 0; i < segments; i += 1) for (let j = 0; j < radial; j += 1) {
        const a = i * (radial + 1) + j, b = a + radial + 1;
        indices.push(a, b, a + 1, b, b + 1, a + 1);
    }
    // Cap the base.
    const base = positions.length / 3;
    const c0 = curve.getPointAt(0);
    positions.push(c0.x, c0.y, c0.z);
    for (let j = 0; j < radial; j += 1) indices.push(base, j + 1, j);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    g.setIndex(indices);
    g.computeVertexNormals();
    return g;
}

/** Lathe from a 2D profile [[r, y], ...] — bells, horns, hats, cups. */
export function lathe(profile, seg = 32) {
    return new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(Math.max(0.0001, r), y)), seg);
}

/** Flat extruded shape from 2D points [[x,y],...] with depth. */
export function extrude(points, depth = 0.04, { bevel = 0.012, curve = false } = {}) {
    const shape = new THREE.Shape();
    if (curve) {
        shape.moveTo(...points[0]);
        shape.splineThru(points.slice(1).map(([x, y]) => new THREE.Vector2(x, y)));
    } else {
        points.forEach(([x, y], i) => (i ? shape.lineTo(x, y) : shape.moveTo(x, y)));
    }
    shape.closePath();
    const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 2, curveSegments: 10 });
    g.translate(0, 0, -depth / 2);
    g.computeVertexNormals();
    return g;
}

/** A 5-point (or n-point) star outline. */
export function starPoints(n = 5, outer = 1, inner = 0.45, rot = 90) {
    const pts = [];
    for (let i = 0; i < n * 2; i += 1) {
        const a = (rot * DEG) + (i * Math.PI) / n;
        const r = i % 2 ? inner : outer;
        pts.push([Math.cos(a) * r, Math.sin(a) * r]);
    }
    return pts;
}

/**
 * Map a point given in "face" coordinates (u right, v up, both in ball radii)
 * onto the sphere surface of radius r. Used to lay seams, mouths, and face
 * paint exactly on the ball so they follow its curvature.
 */
export function onBall(u, v, r = 1.0) {
    const z = Math.sqrt(Math.max(0, 1 - u * u - v * v));
    return V(u, v, z).normalize().multiplyScalar(r);
}

/** Quadratic bezier sampled into points, then projected onto the ball. */
export function ballCurve(p0, p1, p2, r = 1.012, n = 14) {
    const out = [];
    for (let i = 0; i <= n; i += 1) {
        const t = i / n, a = (1 - t) * (1 - t), b = 2 * (1 - t) * t, c = t * t;
        out.push(onBall(a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1], r));
    }
    return out;
}

/** Circle of points: center c, normal n, radius r. */
export function ring(center, normal, radius, n = 64) {
    const nn = normal.clone().normalize();
    const a = Math.abs(nn.y) < 0.9 ? V(0, 1, 0) : V(1, 0, 0);
    const u = new THREE.Vector3().crossVectors(nn, a).normalize();
    const w = new THREE.Vector3().crossVectors(nn, u).normalize();
    const pts = [];
    for (let i = 0; i < n; i += 1) {
        const t = (i / n) * Math.PI * 2;
        pts.push(center.clone().add(u.clone().multiplyScalar(Math.cos(t) * radius)).add(w.clone().multiplyScalar(Math.sin(t) * radius)));
    }
    return pts;
}

/** Orient an object so its +Y axis points along the ball normal at (u, v). */
export function placeOnBall(object, u, v, r = 1, spin = 0) {
    const p = onBall(u, v, r);
    object.position.copy(p);
    object.quaternion.setFromUnitVectors(V(0, 1, 0), p.clone().normalize());
    if (spin) object.rotateY(spin * DEG);
    return object;
}

/** Point on the ball given yaw (around Y, 0 = front) and pitch (up) in degrees. */
export function ballPoint(yaw, pitch, r = 1) {
    const y = Math.sin(pitch * DEG), c = Math.cos(pitch * DEG);
    return V(Math.sin(yaw * DEG) * c * r, y * r, Math.cos(yaw * DEG) * c * r);
}

/** Orient object so +Y points out of the ball at yaw/pitch. */
export function onBallAt(object, yaw, pitch, r = 1, spin = 0) {
    const p = ballPoint(yaw, pitch, r);
    object.position.copy(p);
    object.quaternion.setFromUnitVectors(V(0, 1, 0), p.clone().normalize());
    if (spin) object.rotateY(spin * DEG);
    return object;
}

/** Merge every mesh in an object sharing a material — keeps draw calls low. */
export function shade(object, fn) {
    object.traverse((child) => { if (child.isMesh) fn(child); });
    return object;
}

/**
 * Mount an object on the ball at yaw/pitch (degrees) so its +Y points out of
 * the ball (blended toward world up by `up`) and its +Z faces the viewer
 * (turned with the yaw by `face`). Ears, horns, and pins read best this way.
 */
export function mountAt(object, yaw, pitch, r = 1, { up = 0.5, face = 0.4 } = {}) {
    const p = ballPoint(yaw, pitch, r);
    object.position.copy(p);
    const n = p.clone().normalize();
    const Y = n.multiplyScalar(1 - up).add(V(0, up, 0)).normalize();
    const f = V(Math.sin(yaw * face * DEG), 0, Math.cos(yaw * face * DEG));
    const X = new THREE.Vector3().crossVectors(Y, f).normalize();
    const Z = new THREE.Vector3().crossVectors(X, Y).normalize();
    object.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(X, Y, Z));
    return object;
}

/** Extrude a ready-made THREE.Shape (centered on z). */
export function extrudeShape(shape, depth = 0.04, bevel = 0.012, curveSegments = 12) {
    const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 2, curveSegments });
    g.translate(0, 0, -depth / 2);
    g.computeVertexNormals();
    return g;
}

/** Pointed-leaf / feather / ear outline: base width w, height h, tip sharpness 0..1. */
export function leafShape(w, h, sharp = 0.5, lean = 0) {
    const s = new THREE.Shape();
    const tipX = lean * w;
    s.moveTo(-w / 2, 0);
    s.bezierCurveTo(-w / 2, h * (0.55 - sharp * 0.2), tipX - w * 0.18 * (1 - sharp), h, tipX, h);
    s.bezierCurveTo(tipX + w * 0.18 * (1 - sharp), h, w / 2, h * (0.55 - sharp * 0.2), w / 2, 0);
    s.quadraticCurveTo(0, -h * 0.08, -w / 2, 0);
    return s;
}

/**
 * A cap over the top of the ball whose lower edge is shaped by edge(phi) →
 * polar angle (radians from the top). Used for feathered hoods, fur caps,
 * beanies, helmets: anything that hugs the crown with an interesting hem.
 */
export function capGeometry(r, edge, { phiSeg = 96, thetaSeg = 20 } = {}) {
    const pos = [], idx = [], uv = [];
    for (let i = 0; i <= thetaSeg; i += 1) {
        for (let j = 0; j <= phiSeg; j += 1) {
            const phi = (j / phiSeg) * Math.PI * 2;
            const theta = (i / thetaSeg) * edge(phi);
            pos.push(r * Math.sin(theta) * Math.sin(phi), r * Math.cos(theta), r * Math.sin(theta) * Math.cos(phi));
            uv.push(j / phiSeg, 1 - theta / Math.PI);
        }
    }
    for (let i = 0; i < thetaSeg; i += 1) for (let j = 0; j < phiSeg; j += 1) {
        const a = i * (phiSeg + 1) + j, b = a + phiSeg + 1;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx);
    g.computeVertexNormals();
    return g;
}

/**
 * A hat brim: a flat ring from r0 to r1 (r1 may vary with yaw) that curls up
 * by curl(phi, t) where t runs 0→1 across the brim. Front is +Z.
 */
export function brimGeometry(r0, r1, curl = () => 0, { seg = 72, rings = 8, thickness = 0.035 } = {}) {
    const pos = [], idx = [], uv = [];
    const R = typeof r1 === "function" ? r1 : () => r1;
    const rowsPerSide = rings + 1, cols = seg + 1;
    for (const side of [0, 1]) {
        for (let i = 0; i <= rings; i += 1) for (let j = 0; j <= seg; j += 1) {
            const phi = (j / seg) * Math.PI * 2, t = i / rings;
            const r = r0 + (R(phi) - r0) * t;
            const y = curl(phi, t) + (side ? -thickness : 0);
            pos.push(Math.sin(phi) * r, y, Math.cos(phi) * r);
            uv.push(j / seg, t);
        }
    }
    for (const side of [0, 1]) for (let i = 0; i < rings; i += 1) for (let j = 0; j < seg; j += 1) {
        const a = side * rowsPerSide * cols + i * cols + j, b = a + cols;
        if (side) idx.push(a, a + 1, b, b, a + 1, b + 1); else idx.push(a, b, a + 1, b, b + 1, a + 1);
    }
    // Outer rim joining top and bottom.
    for (let j = 0; j < seg; j += 1) {
        const a = rings * cols + j, b = rowsPerSide * cols + rings * cols + j;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx);
    g.computeVertexNormals();
    return g;
}

/** A band of the ball's surface between polar angles top(phi) and bottom(phi). */
export function shellGeometry(r, top, bottom, { phiSeg = 96, thetaSeg = 16 } = {}) {
    const pos = [], idx = [], uv = [];
    for (let i = 0; i <= thetaSeg; i += 1) for (let j = 0; j <= phiSeg; j += 1) {
        const phi = (j / phiSeg) * Math.PI * 2, t0 = top(phi), t1 = bottom(phi);
        const theta = t0 + (t1 - t0) * (i / thetaSeg);
        pos.push(r * Math.sin(theta) * Math.sin(phi), r * Math.cos(theta), r * Math.sin(theta) * Math.cos(phi));
        uv.push(j / phiSeg, 1 - theta / Math.PI);
    }
    for (let i = 0; i < thetaSeg; i += 1) for (let j = 0; j < phiSeg; j += 1) {
        const a = i * (phiSeg + 1) + j, b = a + phiSeg + 1;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx);
    g.computeVertexNormals();
    return g;
}

const SEGMENTS = { 0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abcdfg" };
/** Collegiate block numerals built from rounded bars (no fonts needed). */
export function numeral(text, material, { h = 0.34, w = 0.2, t = 0.06, depth = 0.03, gap = 0.06 } = {}) {
    const g = new THREE.Group();
    const bars = { a: [0, h / 2, w, t], d: [0, -h / 2, w, t], g: [0, 0, w, t], f: [-w / 2, h / 4, t, h / 2], b: [w / 2, h / 4, t, h / 2], e: [-w / 2, -h / 4, t, h / 2], c: [w / 2, -h / 4, t, h / 2] };
    const chars = String(text).split("");
    chars.forEach((ch, i) => {
        const x = (i - (chars.length - 1) / 2) * (w + gap + t);
        for (const seg of SEGMENTS[ch] || "") {
            const [bx, by, bw, bh] = bars[seg];
            const m = new THREE.Mesh(rbox(bw + t * 0.5, bh + t * 0.5, depth, t * 0.3), material);
            m.position.set(x + bx, by, 0);
            g.add(m);
        }
    });
    return g;
}

/** Mount a flat object on the ball so its +Z faces outward and +Y stays as upright as possible. */
export function faceOutAt(object, yaw, pitch, r = 1) {
    const p = ballPoint(yaw, pitch, r);
    object.position.copy(p);
    const Z = p.clone().normalize();
    const up = V(0, 1, 0);
    const X = new THREE.Vector3().crossVectors(up, Z).normalize();
    const Y = new THREE.Vector3().crossVectors(Z, X).normalize();
    object.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(X, Y, Z));
    return object;
}
