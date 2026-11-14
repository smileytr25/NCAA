// Pivot's 3D wardrobe kit. A school's look is a list of parts, each built
// here from three.js geometry in Pivot's own space (ball radius 1, centered
// at the origin of Socket_Body; +Y up, +Z toward the viewer). Hand props are
// authored at the grip, upright, facing +Z; rides are authored on the ground.
import * as THREE from "three";
import { ANIMAL } from "./animal.js";
import { HEADWEAR } from "./headwear.js";
import { FACEWEAR } from "./face.js";
import { BODYWEAR } from "./body.js";
import { PROPS } from "./props.js";
import { RIDES } from "./rides.js";
import { PINS } from "./pins.js";
import { BALL_Y } from "../pivotModel.js";
import { NAMED } from "./colors.js";

export const KIT = { ...ANIMAL, ...HEADWEAR, ...FACEWEAR, ...BODYWEAR, ...PROPS, ...RIDES, ...PINS };


/** Resolve a color: palette role (p, s, t), a named color, or a hex string. */
export function paint(palette) {
    return (value, fallback = "p") => {
        const key = value ?? fallback;
        if (palette && key in palette) return palette[key];
        if (key in NAMED) return NAMED[key];
        return key;
    };
}

/** Build one part. Returns { object, socket, hides, tick, saddle } or null. */
export function buildPart(spec, palette) {
    const make = KIT[spec.kind];
    if (!make) { console.warn(`Pivot wardrobe: unknown part "${spec.kind}"`); return null; }
    const out = make(spec, paint(palette), palette);
    if (!out) return null;
    const result = out.isObject3D ? { object: out } : out;
    result.socket ||= result.object.userData.socket || "Socket_Body";
    result.object.name ||= `Part_${spec.kind}`;
    if (spec.at || spec.rot || spec.scale != null) {
        const o = result.object;
        if (spec.at) o.position.add(new THREE.Vector3(...spec.at));
        if (spec.rot) o.rotation.set(o.rotation.x + spec.rot[0] * Math.PI / 180, o.rotation.y + spec.rot[1] * Math.PI / 180, o.rotation.z + (spec.rot[2] || 0) * Math.PI / 180);
        if (spec.scale != null) o.scale.multiplyScalar(spec.scale);
    }
    return result;
}

function recolor(pivot, name, color) {
    pivot.traverse((node) => { if (node.isMesh && node.material.name === name) node.material.color.set(color); });
}

/**
 * Dress a cloned Pivot. Returns { root, bounds, ride, tick } where root is
 * what goes in the scene (Pivot alone, or Pivot seated on a ride).
 */
export function dressPivot(pivot, outfit) {
    const ticks = [];
    let root = pivot;
    let ride = null;
    if (outfit?.parts?.length) {
        const palette = outfit.palette;
        recolor(pivot, "SneakerStripe", palette.p);
        recolor(pivot, "HeadsetAccent", palette.s);
        for (const spec of outfit.parts) {
            const part = buildPart(spec, palette);
            if (!part) continue;
            if (part.ride) {
                ride = part;
                continue;
            }
            const socket = pivot.getObjectByName(part.socket) || pivot.getObjectByName("Socket_Body");
            socket.add(part.object);
            for (const [hand, object] of Object.entries(part.extraHands || {})) pivot.getObjectByName(`Socket_Hand_${hand}`)?.add(object);
            const raise = spec.raise ?? part.raise;
            if (raise) {
                // Lift the arm holding this prop (applied after the animation each frame).
                const side = part.socket === "Socket_Hand_B" ? "B" : "A";
                const shoulder = pivot.getObjectByName(`Shoulder_${side}`);
                const sign = side === "A" ? 1 : -1;
                ticks.push(() => { if (shoulder) shoulder.rotation.z += sign * raise * Math.PI / 180; });
            }
            for (const [name, color] of Object.entries(part.recolor || {})) recolor(pivot, name, color);
            for (const name of part.hides || []) { const hidden = pivot.getObjectByName(name); if (hidden) hidden.visible = false; }
            if (part.tick) ticks.push(part.tick);
        }
        if (ride) {
            // Rides are shown in profile, travelling toward +X; Pivot turns
            // in the saddle to look at the viewer.
            root = new THREE.Group();
            const turn = new THREE.Group();
            turn.name = "RideTurn";
            turn.rotation.y = Math.PI / 2;
            turn.add(ride.object);
            root.add(turn);
            const saddle = ride.object.getObjectByName("Saddle");
            saddle.add(pivot);
            pivot.scale.setScalar(ride.riderScale || 1);
            pivot.rotation.y = -Math.PI / 2 + (ride.standing ? 0.15 : 0.45);
            if (ride.tick) ticks.push(ride.tick);
            // Center the whole ride on x = 0 so mirroring it keeps it in frame.
            root.updateMatrixWorld(true);
            const box = new THREE.Box3();
            root.traverse((node) => { if (node.isMesh && !node.userData.noBounds) box.expandByObject(node); });
            if (!box.isEmpty()) turn.position.x -= (box.min.x + box.max.x) / 2;
        }
    }
    root.updateMatrixWorld(true);
    const bounds = new THREE.Box3();
    root.traverse((node) => { if (node.isMesh && node.visible && !node.userData.noBounds) bounds.expandByObject(node); });
    if (bounds.isEmpty()) bounds.set(new THREE.Vector3(-1.3, 0, -1), new THREE.Vector3(1.3, BALL_Y + 1.1, 1));
    return {
        root, bounds, ride,
        tick: ticks.length ? (dt, t, state) => ticks.forEach((fn) => fn(dt, t, state)) : null,
    };
}
