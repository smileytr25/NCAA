// Enamel lapel pins worn on the headset band or the chest: small, raised 3D
// badges of a state symbol, landmark, or tradition.
import * as THREE from "three";
import { at, capsule, cone, cyl, extrude, extrudeShape, faceOutAt, group, leafShape, mat, mesh, rbox, sphere, starPoints, torus, tube } from "../geo.js";
import { named } from "./colors.js";

const M = (color, opts) => mat("Pin", named(color), { rough: 0.3, metal: 0.15, ...opts });
const GOLD = () => mat("PinGold", named("gold"), { rough: 0.25, metal: 0.9 });

/** Simple silhouettes (unit ~0.5 tall) for pin faces. */
const ICONS = {
    star: () => [extrude(starPoints(5, 0.24, 0.1), 0.04), null],
    lone_star: () => [extrude(starPoints(5, 0.26, 0.11), 0.04), null],
    snowflake: () => { return [null, (m) => group(...[0, 60, 120].map((r) => at(mesh(rbox(0.46, 0.05, 0.04, 0.01), m), [0, 0, 0], [0, 0, r])))]; },
    mountain: () => [extrude([[-0.28, -0.18], [-0.08, 0.16], [0.0, 0.06], [0.1, 0.22], [0.28, -0.18]], 0.04), null],
    pine: () => [extrude([[0, 0.26], [0.12, 0.08], [0.06, 0.08], [0.16, -0.1], [0.04, -0.1], [0.04, -0.22], [-0.04, -0.22], [-0.04, -0.1], [-0.16, -0.1], [-0.06, 0.08], [-0.12, 0.08]], 0.04), null],
    palm: () => [null, (m) => group(at(mesh(cyl(0.025, 0.035, 0.36, 6), m), [0, -0.08, 0], [0, 0, -8]), ...[0, 1, 2, 3, 4].map((i) => at(mesh(extrudeShape(leafShape(0.07, 0.22, 0.7), 0.02, 0.005), m), [0, 0.1, 0], [0, 0, -100 + i * 50])))],
    cactus: () => [extrude([[-0.04, -0.24], [0.04, -0.24], [0.04, 0.0], [0.12, 0.0], [0.12, 0.12], [0.16, 0.12], [0.16, -0.04], [0.04, -0.04], [0.04, 0.22], [-0.04, 0.22], [-0.04, 0.06], [-0.16, 0.06], [-0.16, 0.18], [-0.12, 0.18], [-0.12, 0.1], [-0.04, 0.1]], 0.04), null],
    sun: () => [null, (m) => group(mesh(cyl(0.12, 0.12, 0.04, 20).rotateX(Math.PI / 2), m), ...Array.from({ length: 8 }, (_, i) => at(mesh(cone(0.04, 0.1, 4).rotateX(0), m), [Math.cos(i * 0.785) * 0.19, Math.sin(i * 0.785) * 0.19, 0], [0, 0, i * 45 - 90])))],
    wave: () => [extrude([[-0.26, -0.15], [0.26, -0.15], [0.26, 0.0], [0.12, 0.2], [0.0, 0.12], [0.08, 0.04], [-0.06, -0.02], [-0.26, 0.04]], 0.04), null],
    lighthouse: () => [extrude([[-0.1, -0.24], [0.1, -0.24], [0.06, 0.12], [0.08, 0.12], [0.08, 0.16], [0.04, 0.16], [0.0, 0.24], [-0.04, 0.16], [-0.08, 0.16], [-0.08, 0.12], [-0.06, 0.12]], 0.04), null],
    anchor: () => [null, (m) => group(at(mesh(rbox(0.04, 0.4, 0.04, 0.01), m), [0, 0, 0]), at(mesh(rbox(0.22, 0.04, 0.04, 0.01), m), [0, 0.12, 0]), at(mesh(torus(0.16, 0.025, 6, 16, Math.PI), m), [0, -0.06, 0], [0, 0, 180]), at(mesh(torus(0.04, 0.015, 6, 10), m), [0, 0.23, 0]))],
    leaf: () => [extrudeShape(leafShape(0.26, 0.44, 0.6), 0.04, 0.01).translate(0, -0.22, 0), null],
    maple: () => [extrude([[0, 0.26], [0.05, 0.12], [0.18, 0.18], [0.12, 0.04], [0.24, 0.0], [0.1, -0.06], [0.12, -0.16], [0.02, -0.1], [0.02, -0.26], [-0.02, -0.26], [-0.02, -0.1], [-0.12, -0.16], [-0.1, -0.06], [-0.24, 0.0], [-0.12, 0.04], [-0.18, 0.18], [-0.05, 0.12]], 0.04), null],
    clover: () => [null, (m) => group(...[90, 210, 330].map((a) => at(mesh(sphere(0.1, 10, 8), m), [Math.cos(a * Math.PI / 180) * 0.1, Math.sin(a * Math.PI / 180) * 0.1 + 0.04, 0], [0, 0, 0], [1, 1, 0.4])), at(mesh(rbox(0.03, 0.2, 0.03, 0.01), m), [0.03, -0.14, 0], [0, 0, 15]))],
    horseshoe: () => [null, (m) => at(mesh(torus(0.16, 0.045, 8, 20, Math.PI * 1.4), m), [0, 0.02, 0], [0, 0, 180 + 18 + 54 - 90 - 54])],
    music: () => [null, (m) => group(at(mesh(sphere(0.08, 10, 8), m), [-0.06, -0.14, 0], [0, 0, 0], [1.2, 0.85, 0.5]), at(mesh(rbox(0.035, 0.38, 0.035, 0.01), m), [0.03, 0.04, 0]), at(mesh(rbox(0.14, 0.06, 0.035, 0.01), m), [0.09, 0.2, 0], [0, 0, -20]))],
    bell: () => [null, (m) => at(mesh(new THREE.LatheGeometry([[0.001, 0.2], [0.08, 0.18], [0.12, 0.0], [0.17, -0.12], [0.16, -0.14]].map(([x, y]) => new THREE.Vector2(x, y)), 20), m), [0, 0, 0], [0, 0, 0], [1, 1, 0.4])],
    capitol: () => [null, (m) => group(at(mesh(new THREE.SphereGeometry(0.14, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2), m), [0, 0.04, 0], [0, 0, 0], [1, 1, 0.4]), at(mesh(rbox(0.4, 0.14, 0.04, 0.01), m), [0, -0.06, 0]), at(mesh(rbox(0.5, 0.05, 0.04, 0.01), m), [0, -0.16, 0]), at(mesh(cyl(0.012, 0.012, 0.1, 6), m), [0, 0.22, 0]))],
    dome: () => ICONS.capitol(),
    bridge: () => [null, (m) => group(at(mesh(rbox(0.5, 0.04, 0.04, 0.01), m), [0, -0.08, 0]), ...[-0.14, 0.14].map((x) => at(mesh(rbox(0.04, 0.4, 0.04, 0.01), m), [x, 0.04, 0])), at(mesh(torus(0.2, 0.012, 4, 20, Math.PI), m), [0, -0.08, 0]))],
    corn: () => [null, (m) => group(at(mesh(capsule(0.07, 0.24), m), [0, 0.02, 0], [0, 0, 0], [1, 1, 0.5]), at(mesh(extrudeShape(leafShape(0.1, 0.3, 0.7), 0.02, 0.005), M("#3f8a35")), [0.06, -0.18, 0.01], [0, 0, 30]))],
    wheat: () => [null, (m) => group(at(mesh(rbox(0.02, 0.4, 0.02, 0.005), m), [0, -0.05, 0]), ...Array.from({ length: 6 }, (_, i) => at(mesh(sphere(0.035, 6, 4), m), [(i % 2 ? 0.03 : -0.03), 0.04 + i * 0.035, 0], [0, 0, 0], [0.8, 1.4, 0.5])))],
    peach: () => [null, () => group(at(mesh(sphere(0.17, 14, 10), M("#f5a35c")), [0, -0.02, 0], [0, 0, 0], [1, 1, 0.45]), at(mesh(extrudeShape(leafShape(0.08, 0.16, 0.6), 0.02, 0.005), M("#3f8a35")), [0.04, 0.14, 0.02], [0, 0, -40]))],
    apple: () => [null, () => group(at(mesh(sphere(0.17, 14, 10), M("#c8102e")), [0, -0.02, 0], [0, 0, 0], [1, 1, 0.45]), at(mesh(extrudeShape(leafShape(0.08, 0.16, 0.6), 0.02, 0.005), M("#3f8a35")), [0.04, 0.14, 0.02], [0, 0, -40]))],
    orange: () => [null, () => group(at(mesh(sphere(0.17, 14, 10), M("#f28c1e")), [0, -0.02, 0], [0, 0, 0], [1, 1, 0.45]), at(mesh(extrudeShape(leafShape(0.08, 0.16, 0.6), 0.02, 0.005), M("#3f8a35")), [0.04, 0.14, 0.02], [0, 0, -40]))],
    potato: () => [null, () => at(mesh(sphere(0.16, 12, 8), M("#b88a52", { rough: 0.9 })), [0, 0, 0], [0, 0, 20], [1.4, 0.9, 0.45])],
    cheese: () => [extrude([[-0.2, -0.14], [0.22, -0.14], [-0.2, 0.16]], 0.05), null],
    lobster: () => [null, () => group(at(mesh(capsule(0.06, 0.24), M("#c8281e")), [0, 0, 0], [0, 0, 0], [1, 1, 0.5]), ...[1, -1].map((s) => at(mesh(sphere(0.07, 8, 6), M("#c8281e")), [s * 0.12, 0.22, 0], [0, 0, 0], [0.7, 1.2, 0.5])))],
    crab: () => [null, () => group(at(mesh(sphere(0.14, 14, 10), M("#3f6fa8")), [0, 0, 0], [0, 0, 0], [1.5, 0.9, 0.4]), ...[1, -1].map((s) => at(mesh(sphere(0.06, 8, 6), M("#e85a2a")), [s * 0.2, 0.12, 0], [0, 0, 0], [0.8, 1.2, 0.5])))],
    oil: () => [extrude([[-0.18, -0.24], [-0.06, 0.24], [0.06, 0.24], [0.18, -0.24], [0.1, -0.24], [0.0, 0.08], [-0.1, -0.24]], 0.04), null],
    rose: () => [null, () => group(...Array.from({ length: 6 }, (_, i) => at(mesh(new THREE.SphereGeometry(0.06 + i * 0.012, 10, 6, 0, Math.PI), M("#c8102e", { side: THREE.DoubleSide })), [0, 0, 0], [0, i * 60, 0], [1, 1, 0.5])))],
    magnolia: () => [null, () => group(...Array.from({ length: 6 }, (_, i) => at(mesh(extrudeShape(leafShape(0.1, 0.18, 0.3), 0.02, 0.005), M("white")), [0, 0, 0], [0, 0, i * 60])), at(mesh(sphere(0.04, 8, 6), M("#e3c06a")), [0, 0, 0.02]))],
    cotton: () => [null, () => group(...Array.from({ length: 4 }, (_, i) => at(mesh(sphere(0.08, 8, 6), M("white", { rough: 1 })), [Math.cos(i * 1.57) * 0.07, Math.sin(i * 1.57) * 0.07, 0], [0, 0, 0], [1, 1, 0.6])))],
    grapes: () => [null, () => group(...Array.from({ length: 9 }, (_, i) => { const row = Math.floor(Math.sqrt(i * 2)); return at(mesh(sphere(0.045, 8, 6), M("#5b2a86")), [((i % (row + 1)) - row / 2) * 0.08, 0.12 - row * 0.07, 0], [0, 0, 0], [1, 1, 0.6]); }))],
    geyser: () => [extrude([[-0.2, -0.2], [0.2, -0.2], [0.06, -0.1], [0.1, 0.24], [0.0, 0.12], [-0.1, 0.24], [-0.06, -0.1]], 0.04), null],
    city: () => [null, (m) => group(...[[-0.15, 0.2], [-0.05, 0.36], [0.05, 0.26], [0.15, 0.16]].map(([x, h]) => at(mesh(rbox(0.09, h, 0.04, 0.005), m), [x, -0.2 + h / 2, 0])))],
    arch: () => [null, (m) => at(mesh(torus(0.18, 0.035, 6, 20, Math.PI), m), [0, -0.1, 0])],
    football: () => [null, (m) => at(mesh(sphere(0.1, 12, 8), m), [0, 0, 0], [0, 0, 30], [2, 1.2, 0.5])],
    paw: () => [null, (m) => group(at(mesh(sphere(0.1, 10, 8), m), [0, -0.06, 0], [0, 0, 0], [1.2, 1, 0.4]), ...[-0.12, -0.04, 0.04, 0.12].map((x, i) => at(mesh(sphere(0.045, 8, 6), m), [x, 0.08 + (i === 1 || i === 2 ? 0.04 : 0), 0], [0, 0, 0], [1, 1.2, 0.4])))],
    heart: () => [null, (m) => group(...[-0.07, 0.07].map((x) => at(mesh(sphere(0.09, 10, 8), m), [x, 0.04, 0], [0, 0, 0], [1, 1, 0.4])), at(mesh(cone(0.15, 0.2, 4), m), [0, -0.1, 0], [0, 45, 180], [1, 1, 0.3]))],
    ship: () => [extrude([[-0.24, -0.06], [0.24, -0.06], [0.16, -0.18], [-0.16, -0.18]], 0.04), (m) => group(at(mesh(rbox(0.02, 0.36, 0.02, 0.005), m), [0, 0.1, 0]), at(mesh(extrude([[0, 0.26], [0.16, -0.02], [0, -0.02]], 0.02), m), [0.02, 0.0, 0]))],
    key: () => [null, (m) => group(at(mesh(torus(0.08, 0.025, 6, 14), m), [0, 0.14, 0]), at(mesh(rbox(0.04, 0.3, 0.03, 0.01), m), [0, -0.06, 0]), at(mesh(rbox(0.08, 0.04, 0.03, 0.01), m), [0.04, -0.16, 0]))],
    bolt: () => [extrude([[0.03, 0.26], [0.13, 0.26], [0.03, 0.04], [0.12, 0.04], [-0.1, -0.26], [-0.02, -0.04], [-0.1, -0.04]], 0.04), null],
    river: () => [null, (m) => at(mesh(tube([[-0.24, 0.16, 0], [-0.06, 0.06, 0], [0.04, -0.04, 0], [0.24, -0.16, 0]], 0.045, { segments: 20 }), m), [0, 0, 0])],
    tower: () => [extrude([[-0.08, -0.26], [0.08, -0.26], [0.06, 0.14], [0.08, 0.14], [0.0, 0.28], [-0.08, 0.14], [-0.06, 0.14]], 0.04), null],
};

export function pin(spec, c) {
    const face = M(c(spec.color, "p"));
    const icon = M(c(spec.iconColor, "s"));
    const g = group("Pin");
    const shape = spec.shape || "round";
    if (shape === "shield") g.add(mesh(extrude([[-0.3, 0.3], [0.3, 0.3], [0.3, 0.0], [0, -0.34], [-0.3, 0.0]], 0.05, { bevel: 0.015 }), face));
    else if (shape === "diamond") g.add(mesh(extrude([[0, 0.34], [0.3, 0], [0, -0.34], [-0.3, 0]], 0.05, { bevel: 0.015 }), face));
    else g.add(at(mesh(cyl(0.32, 0.32, 0.05, 32), face), [0, 0, 0], [90, 0, 0]));
    g.add(at(mesh(torus(shape === "round" ? 0.32 : 0.33, 0.02, 6, 32), GOLD()), [0, 0, 0.0]));
    const [geo, build] = (ICONS[spec.icon] || ICONS.star)();
    if (geo) g.add(at(mesh(geo, icon), [0, 0, 0.04]));
    if (build) { const b = build(icon); b.position.z = 0.04; g.add(b); }
    g.scale.setScalar(spec.size ?? 0.55);
    // Default spot: left chest; `on: "band"` clips it to the headset cup.
    const holder = group(null, g);
    if (spec.on === "band") { holder.position.set(-1.12, 0.08, 0.06); holder.rotation.y = -Math.PI / 2; }
    else faceOutAt(holder, spec.yaw ?? -34, spec.pitch ?? -22, 1.06);
    return holder;
}

export const PINS = { pin };
