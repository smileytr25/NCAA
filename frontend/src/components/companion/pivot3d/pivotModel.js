// Pivot, modeled in 3D. This module builds the character (a basketball scout
// in a broadcast headset, with gloved arms and sneakers) and his animation
// clips. scripts/build-pivot-model.mjs exports it to pivot.glb (glTF 2.0
// binary), which the app loads at runtime. Edit here, then rebuild the .glb.
//
// Node map (names are stable; the wardrobe attaches to the Socket_* nodes):
// Pivot ─ Mover ─┬ Squash ─ Ball ─┬ BallMesh, Seams, Eyes, Mouths, Brows, Headset
//                │                 ├ Shoulder_A ─ Arm_A ─ Hand_A ─ Socket_Hand_A   (+X, viewer's right)
//                │                 ├ Shoulder_B ─ Arm_B ─ Hand_B ─ Socket_Hand_B   (−X)
//                │                 └ Socket_Head, Socket_Face, Socket_Body, Socket_Back
//                └ Foot_A, Foot_B
//        └ Socket_Ride (ground; rides attach here)
import * as THREE from "three";
import { DEG, V, at, ballCurve, capsule, group, mat, mesh, onBallAt, ring, rbox, sphere, torus, tube } from "./geo.js";

export const BALL_Y = 1.18;        // Ball center height above the ground.
export const SHOULDER = [0.9, -0.22, 0.2];
export const ARM_REST_Z = 28;      // Degrees the arms hang out from the body.

export const COLORS = {
    ball: "#d9772f", seam: "#4a2109", headset: "#2b2f36", eye: "#1b1206",
    glove: "#f7f3ea", sneaker: "#f4f4f2", stripe: "#e0662a", sole: "#3a3d44", foam: "#3d424b",
};

function buildBall() {
    const ball = group("Ball");
    ball.position.set(0, BALL_Y, 0);
    ball.add(mesh(sphere(1, 56, 40), mat("Ball", COLORS.ball, { rough: 0.82 }), "BallMesh"));

    // Seams: equator, the vertical meridian through the face, and the two
    // curved side seams of a real ball (small circles around the X axis).
    const seamMat = mat("Seam", COLORS.seam, { rough: 0.9 });
    const seams = group("Seams");
    const r = 1.004;
    seams.add(mesh(tube(ring(V(0, 0, 0), V(0, 1, 0), r, 96), 0.022, { closed: true, segments: 96, radial: 5 }), seamMat));
    seams.add(mesh(tube(ring(V(0, 0, 0), V(1, 0, 0), r, 96), 0.022, { closed: true, segments: 96, radial: 5 }), seamMat));
    const side = 0.64, sr = Math.sqrt(r * r - side * side);
    seams.add(mesh(tube(ring(V(side, 0, 0), V(1, 0, 0), sr, 64), 0.02, { closed: true, segments: 72, radial: 5 }), seamMat));
    seams.add(mesh(tube(ring(V(-side, 0, 0), V(1, 0, 0), sr, 64), 0.02, { closed: true, segments: 72, radial: 5 }), seamMat));
    ball.add(seams);
    return ball;
}

function buildFace(ball) {
    const eyeMat = mat("Eye", COLORS.eye, { rough: 0.25 });
    const shine = mat("EyeShine", "#ffffff", { rough: 0.2, emissive: "#ffffff" });
    for (const [side, u] of [["A", 0.3], ["B", -0.3]]) {
        const eye = group(`Eye_${side}`);
        onBallAt(eye, Math.asin(u) / DEG, 12, 0.965);
        const lens = mesh(sphere(0.115, 24, 16), eyeMat, `EyeLens_${side}`);
        lens.scale.set(1, 1.5, 0.55);
        const glint = at(mesh(sphere(0.03, 12, 8), shine), [-0.035, 0.07, 0.06]);
        lens.position.y = 0.0;
        // Eye group: +Y is the surface normal; rotate so the lens' tall axis runs up the face.
        const inner = group(`EyeInner_${side}`, lens, glint);
        inner.rotation.x = -Math.PI / 2;
        inner.position.y = 0.03;
        eye.add(inner);
        ball.add(eye);

        // "Done" eyes: happy upturned arcs.
        const happy = mesh(tube(ballCurve([u - 0.1, 0.17], [u, 0.27], [u + 0.1, 0.17], 1.012), 0.028, { segments: 20 }), eyeMat, `EyeHappy_${side}`);
        happy.visible = false;
        ball.add(happy);

        // Brows, shown when concerned (tilted up toward the middle).
        const inward = u > 0 ? -1 : 1;
        const brow = mesh(tube(ballCurve([u + inward * 0.09, 0.44], [u, 0.43], [u - inward * 0.11, 0.38], 1.012), 0.022, { segments: 16 }), eyeMat, `Brow_${side}`);
        brow.visible = false;
        ball.add(brow);
    }
    const mouths = {
        idle: [[-0.2, -0.22], [0, -0.34], [0.2, -0.22]],
        working: [[-0.13, -0.26], [0, -0.31], [0.13, -0.26]],
        done: [[-0.24, -0.18], [0, -0.42], [0.24, -0.18]],
        concerned: [[-0.17, -0.32], [0, -0.22], [0.17, -0.32]],
    };
    for (const [mood, [a, b, c]] of Object.entries(mouths)) {
        const m = mesh(tube(ballCurve(a, b, c, 1.012), 0.028, { segments: 24 }), eyeMat, `Mouth_${mood}`);
        m.visible = mood === "idle";
        ball.add(m);
    }
    // Open grin interior for "done".
    const grin = new THREE.Shape();
    const pts = [];
    for (let i = 0; i <= 12; i += 1) { const t = i / 12; pts.push([-0.22 + 0.44 * t, -0.19 - Math.sin(t * Math.PI) * 0.2]); }
    grin.moveTo(-0.22, -0.19); pts.forEach(([x, y]) => grin.lineTo(x, y)); grin.lineTo(-0.22, -0.19);
    const grinGeo = new THREE.ShapeGeometry(grin, 8);
    const pos = grinGeo.attributes.position;
    for (let i = 0; i < pos.count; i += 1) { const p = V(pos.getX(i), pos.getY(i), 0); const s = V(p.x, p.y, Math.sqrt(Math.max(0, 1 - p.x * p.x - p.y * p.y))).normalize().multiplyScalar(1.006); pos.setXYZ(i, s.x, s.y, s.z); }
    grinGeo.computeVertexNormals();
    const grinMesh = mesh(grinGeo, mat("MouthInside", "#5b1d12", { rough: 0.6 }), "Mouth_done_fill");
    grinMesh.visible = false;
    ball.add(grinMesh);
}

function buildHeadset(ball) {
    const hs = mat("Headset", COLORS.headset, { rough: 0.45, metal: 0.2 });
    const foam = mat("HeadsetFoam", COLORS.foam, { rough: 0.95 });
    const accent = mat("HeadsetAccent", "#8a919c", { rough: 0.35, metal: 0.6 });
    const headset = group("Headset");
    // Band over the crown, slightly behind center so hats can cover it.
    const band = [];
    for (let i = 0; i <= 24; i += 1) { const a = (8 + (164 * i) / 24) * DEG; band.push(V(Math.cos(a) * 1.1, Math.sin(a) * 1.1, -0.04)); }
    headset.add(mesh(tube(band, 0.055, { segments: 64, radial: 10 }), hs, "HeadsetBand"));
    for (const [side, x] of [["A", 1], ["B", -1]]) {
        const cup = group(`HeadsetCup_${side}`);
        cup.position.set(x * 1.03, 0.08, -0.04);
        cup.rotation.z = Math.PI / 2;
        cup.add(mesh(new THREE.CylinderGeometry(0.25, 0.27, 0.18, 32), hs));
        cup.add(at(mesh(torus(0.22, 0.06, 10, 32), foam), [0, -0.09 * x, 0], [90, 0, 0]));
        cup.add(at(mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.02, 24), accent), [0, 0.1 * x, 0]));
        headset.add(cup);
    }
    // Boom mic from the left cup around the cheek to just off the mouth.
    headset.add(mesh(tube([[-1.08, -0.02, 0.06], [-1.02, -0.3, 0.42], [-0.72, -0.48, 0.82], [-0.38, -0.47, 0.98]], 0.028, { segments: 40 }), hs, "HeadsetBoom"));
    headset.add(at(mesh(sphere(0.085, 16, 12), foam, "HeadsetMic"), [-0.35, -0.47, 1.0]));
    ball.add(headset);
}

function buildArm(ball, side) {
    const sx = side === "A" ? 1 : -1;
    const glove = mat("Glove", COLORS.glove, { rough: 0.7 });
    const limb = mat("Limb", COLORS.seam, { rough: 0.7 });
    const shoulder = group(`Shoulder_${side}`);
    shoulder.position.set(SHOULDER[0] * sx, SHOULDER[1], SHOULDER[2]);
    shoulder.rotation.z = ARM_REST_Z * DEG * sx;
    const arm = group(`Arm_${side}`);
    arm.add(at(mesh(capsule(0.06, 0.3, 6, 12), limb), [0, -0.18, 0]));
    const hand = group(`Hand_${side}`);
    hand.position.set(0, -0.44, 0);
    hand.add(at(mesh(sphere(0.15, 24, 16), glove), [0, 0, 0], [0, 0, 0], [1, 0.92, 0.82]));
    hand.add(at(mesh(sphere(0.065, 12, 10), glove), [-0.1 * sx, 0.06, 0.08]));     // thumb
    hand.add(at(mesh(torus(0.085, 0.03, 8, 20), glove), [0, 0.12, 0], [90, 0, 0])); // cuff
    // The socket cancels the rest pose so props are authored upright in ball space.
    const socket = group(`Socket_Hand_${side}`);
    socket.rotation.z = -ARM_REST_Z * DEG * sx;
    hand.add(socket);
    arm.add(hand);
    shoulder.add(arm);
    ball.add(shoulder);
}

function buildFoot(mover, side) {
    const sx = side === "A" ? 1 : -1;
    const foot = group(`Foot_${side}`);
    foot.position.set(0.34 * sx, 0.11, 0.06);
    foot.rotation.y = 12 * DEG * sx;
    const shoe = group(`Shoe_${side}`);
    shoe.add(at(mesh(rbox(0.34, 0.2, 0.52, 0.09), mat("Sneaker", COLORS.sneaker, { rough: 0.65 })), [0, 0.02, 0.06]));
    shoe.add(at(mesh(rbox(0.36, 0.06, 0.56, 0.03), mat("Sole", COLORS.sole, { rough: 0.9 })), [0, -0.09, 0.06]));
    shoe.add(at(mesh(rbox(0.02, 0.07, 0.3, 0.01), mat("SneakerStripe", COLORS.stripe, { rough: 0.5 })), [0.172 * sx, 0.03, 0.04]));
    shoe.add(at(mesh(rbox(0.02, 0.07, 0.3, 0.01), mat("SneakerStripe", COLORS.stripe, { rough: 0.5 })), [-0.172 * sx, 0.03, 0.04]));
    foot.add(shoe);
    mover.add(foot);
}

export function buildPivotScene() {
    const root = group("Pivot");
    const mover = group("Mover");
    const squash = group("Squash");
    const ball = buildBall();
    buildFace(ball);
    buildHeadset(ball);
    buildArm(ball, "A");
    buildArm(ball, "B");
    for (const [name, p] of [["Socket_Head", [0, 0.9, 0]], ["Socket_Face", [0, 0, 0]], ["Socket_Body", [0, 0, 0]], ["Socket_Back", [0, 0, 0]]]) {
        ball.add(at(group(name), p));
    }
    squash.add(ball);
    mover.add(squash);
    buildFoot(mover, "A");
    buildFoot(mover, "B");
    root.add(mover);
    root.add(group("Socket_Ride"));
    return root;
}

// ------------------------------------------------------------------ animation
const q = (x, y, z) => new THREE.Quaternion().setFromEuler(new THREE.Euler(x * DEG, y * DEG, z * DEG)).toArray();
const flat = (rows) => rows.flat();

function rot(node, times, eulers) { return new THREE.QuaternionKeyframeTrack(`${node}.quaternion`, times, flat(eulers.map((e) => q(...e)))); }
function pos(node, times, values) { return new THREE.VectorKeyframeTrack(`${node}.position`, times, flat(values)); }
function scl(node, times, values) { return new THREE.VectorKeyframeTrack(`${node}.scale`, times, flat(values.map((v) => (Array.isArray(v) ? v : [v, v, v])))); }

const ARM = (side, z = 0, x = 0, y = 0) => [x, y, (ARM_REST_Z + z) * (side === "A" ? 1 : -1)];
const FOOT = (side, [x, y, z] = [0, 0, 0]) => [0.34 * (side === "A" ? 1 : -1) + x, 0.11 + y, 0.06 + z];

/** A hop-family clip: arc height h, squash amount, beat seconds, extra tracks. */
function hopClip(name, beat, height, { squash = 0.14, lean = 0, armLift = 40, extra = [] } = {}) {
    const t = [0, beat * 0.12, beat * 0.5, beat * 0.88, beat];
    const s = squash;
    return new THREE.AnimationClip(name, beat, [
        pos("Mover", t, [[0, 0, 0], [0, height * 0.25, 0], [0, height, 0], [0, height * 0.25, 0], [0, 0, 0]]),
        scl("Squash", t, [[1 + s, 1 - s, 1 + s], [1 - s * 0.5, 1 + s * 0.6, 1 - s * 0.5], [1, 1, 1], [1 - s * 0.4, 1 + s * 0.5, 1 - s * 0.4], [1 + s, 1 - s, 1 + s]]),
        rot("Mover", t, [[lean, 0, 0], [lean, 0, 0], [lean - 4, 0, 0], [lean, 0, 0], [lean, 0, 0]]),
        rot("Shoulder_A", t, [ARM("A", -6), ARM("A", armLift * 0.6), ARM("A", armLift), ARM("A", armLift * 0.4), ARM("A", -6)]),
        rot("Shoulder_B", t, [ARM("B", -6), ARM("B", armLift * 0.6), ARM("B", armLift), ARM("B", armLift * 0.4), ARM("B", -6)]),
        pos("Foot_A", t, [FOOT("A"), FOOT("A", [0, 0.02, 0]), FOOT("A", [0.02, 0.1, -0.02]), FOOT("A", [0, 0.02, 0]), FOOT("A")]),
        pos("Foot_B", t, [FOOT("B"), FOOT("B", [0, 0.02, 0]), FOOT("B", [-0.02, 0.1, -0.02]), FOOT("B", [0, 0.02, 0]), FOOT("B")]),
        ...extra,
    ]);
}

export function buildPivotClips() {
    const clips = [];

    // Idle: breathing, a slow look around, arms relaxed.
    {
        const t = [0, 0.8, 1.6, 2.4, 3.2];
        clips.push(new THREE.AnimationClip("Idle", 3.2, [
            scl("Squash", t, [[1, 1, 1], [1.015, 0.985, 1.015], [1, 1.02, 1], [1.015, 0.985, 1.015], [1, 1, 1]]),
            rot("Ball", t, [[0, 0, 0], [2, 6, 1.5], [0, 0, 0], [2, -6, -1.5], [0, 0, 0]]),
            rot("Shoulder_A", t, [ARM("A"), ARM("A", 4, -6), ARM("A"), ARM("A", 2, 4), ARM("A")]),
            rot("Shoulder_B", t, [ARM("B"), ARM("B", 2, 4), ARM("B"), ARM("B", 4, -6), ARM("B")]),
            pos("Mover", [0, 3.2], [[0, 0, 0], [0, 0, 0]]),
            rot("Mover", [0, 3.2], [[0, 0, 0], [0, 0, 0]]),
            pos("Foot_A", [0, 3.2], [FOOT("A"), FOOT("A")]),
            pos("Foot_B", [0, 3.2], [FOOT("B"), FOOT("B")]),
        ]));
    }

    clips.push(hopClip("Hop", 0.82, 0.62));
    clips.push(hopClip("Hop_Working", 0.48, 0.34, { squash: 0.1, lean: 8, armLift: 20 }));
    clips.push(hopClip("BounceTall", 0.95, 1.05, { squash: 0.18, armLift: 70 }));
    clips.push(hopClip("Flap", 0.62, 0.78, {
        armLift: 0, extra: [
            rot("Shoulder_A", [0, 0.155, 0.31, 0.465, 0.62], [ARM("A", 20), ARM("A", 85), ARM("A", 20), ARM("A", 85), ARM("A", 20)]),
            rot("Shoulder_B", [0, 0.155, 0.31, 0.465, 0.62], [ARM("B", 20), ARM("B", 85), ARM("B", 20), ARM("B", 85), ARM("B", 20)]),
        ],
    }).clone());
    // hopClip adds its own shoulder tracks first; drop them for Flap so the flap wins.
    {
        const flap = clips[clips.length - 1];
        const seen = new Set();
        flap.tracks = flap.tracks.slice().reverse().filter((track) => (seen.has(track.name) ? false : seen.add(track.name))).reverse();
    }

    // Waddle: side-to-side rocking steps (ducks, penguins).
    {
        const b = 0.56, t = [0, b * 0.25, b * 0.5, b * 0.75, b];
        clips.push(new THREE.AnimationClip("Waddle", b, [
            rot("Mover", t, [[0, 0, -10], [0, 0, 0], [0, 0, 10], [0, 0, 0], [0, 0, -10]]),
            pos("Mover", t, [[0, 0, 0], [0, 0.12, 0], [0, 0, 0], [0, 0.12, 0], [0, 0, 0]]),
            scl("Squash", t, [[1.04, 0.96, 1.04], [1, 1.02, 1], [1.04, 0.96, 1.04], [1, 1.02, 1], [1.04, 0.96, 1.04]]),
            pos("Foot_A", t, [FOOT("A", [0, 0.12, 0.05]), FOOT("A"), FOOT("A"), FOOT("A"), FOOT("A", [0, 0.12, 0.05])]),
            pos("Foot_B", t, [FOOT("B"), FOOT("B"), FOOT("B", [0, 0.12, 0.05]), FOOT("B"), FOOT("B")]),
            rot("Shoulder_A", t, [ARM("A", 30), ARM("A", 20), ARM("A", 40), ARM("A", 20), ARM("A", 30)]),
            rot("Shoulder_B", t, [ARM("B", 40), ARM("B", 20), ARM("B", 30), ARM("B", 20), ARM("B", 40)]),
        ]));
    }

    // March: crisp alternating knee-high steps with arm swing (bands, cadets, Minutemen).
    {
        const b = 0.6, t = [0, b * 0.25, b * 0.5, b * 0.75, b];
        clips.push(new THREE.AnimationClip("March", b, [
            pos("Mover", t, [[0, 0.02, 0], [0, 0.14, 0], [0, 0.02, 0], [0, 0.14, 0], [0, 0.02, 0]]),
            rot("Mover", t, [[0, 0, 0], [0, 0, 2], [0, 0, 0], [0, 0, -2], [0, 0, 0]]),
            scl("Squash", t, [[1, 1, 1], [0.98, 1.03, 0.98], [1, 1, 1], [0.98, 1.03, 0.98], [1, 1, 1]]),
            pos("Foot_A", t, [FOOT("A"), FOOT("A", [0, 0.3, 0.12]), FOOT("A"), FOOT("A"), FOOT("A")]),
            pos("Foot_B", t, [FOOT("B"), FOOT("B"), FOOT("B"), FOOT("B", [0, 0.3, 0.12]), FOOT("B")]),
            rot("Shoulder_A", t, [ARM("A", 0), ARM("A", 0, -35), ARM("A", 0), ARM("A", 0, 35), ARM("A", 0)]),
            rot("Shoulder_B", t, [ARM("B", 0), ARM("B", 0, 35), ARM("B", 0), ARM("B", 0, -35), ARM("B", 0)]),
        ]));
    }

    // Strut: a cocky, leaning bounce (roosters, gamecocks, cowboys).
    clips.push(hopClip("Strut", 0.7, 0.4, {
        lean: -6, squash: 0.08, armLift: 10, extra: [
            rot("Ball", [0, 0.35, 0.7], [[0, 0, 4], [-6, 0, -4], [0, 0, 4]]),
        ],
    }));

    // Hover: floats with dangling feet (rockets, clouds, flyers).
    {
        const b = 1.8, t = [0, b * 0.5, b];
        clips.push(new THREE.AnimationClip("Hover", b, [
            pos("Mover", t, [[0, 0.35, 0], [0, 0.55, 0], [0, 0.35, 0]]),
            rot("Mover", t, [[4, 0, -3], [-2, 0, 3], [4, 0, -3]]),
            scl("Squash", t, [[1, 1, 1], [1, 1, 1], [1, 1, 1]]),
            pos("Foot_A", t, [FOOT("A", [0, 0.06, -0.04]), FOOT("A", [0, 0.02, 0.02]), FOOT("A", [0, 0.06, -0.04])]),
            pos("Foot_B", t, [FOOT("B", [0, 0.02, 0.02]), FOOT("B", [0, 0.06, -0.04]), FOOT("B", [0, 0.02, 0.02])]),
            rot("Shoulder_A", t, [ARM("A", 35), ARM("A", 45), ARM("A", 35)]),
            rot("Shoulder_B", t, [ARM("B", 45), ARM("B", 35), ARM("B", 45)]),
        ]));
    }

    // Ride: seated with feet out, bobbing in rhythm with the mount.
    {
        const b = 0.44, t = [0, b * 0.5, b];
        clips.push(new THREE.AnimationClip("Ride", b, [
            pos("Mover", t, [[0, 0, 0], [0, 0.07, 0], [0, 0, 0]]),
            rot("Mover", t, [[-4, 0, 0], [3, 0, 0], [-4, 0, 0]]),
            scl("Squash", t, [[1.04, 0.96, 1.04], [0.99, 1.02, 0.99], [1.04, 0.96, 1.04]]),
            pos("Foot_A", t, [[0.62, 0.32, 0.22], [0.62, 0.3, 0.22], [0.62, 0.32, 0.22]]),
            pos("Foot_B", t, [[-0.62, 0.32, 0.22], [-0.62, 0.3, 0.22], [-0.62, 0.32, 0.22]]),
            rot("Shoulder_A", t, [ARM("A", 10, -40), ARM("A", 14, -44), ARM("A", 10, -40)]),
            rot("Shoulder_B", t, [ARM("B", 10, -40), ARM("B", 14, -44), ARM("B", 10, -40)]),
        ]));
    }

    // Working: hand on the headset cup, quick nods, glancing around.
    {
        const b = 1.4, t = [0, 0.35, 0.7, 1.05, 1.4];
        clips.push(new THREE.AnimationClip("Working", b, [
            rot("Shoulder_B", t, [[0, 0, -150], [0, 0, -148], [0, 0, -150], [0, 0, -148], [0, 0, -150]]),
            rot("Shoulder_A", t, [ARM("A", 6), ARM("A", 14, -10), ARM("A", 6), ARM("A", 14, -10), ARM("A", 6)]),
            rot("Ball", t, [[0, 0, 0], [-5, 10, 0], [0, 0, 0], [-5, -10, 0], [0, 0, 0]]),
            pos("Mover", t, [[0, 0, 0], [0, 0.05, 0], [0, 0, 0], [0, 0.05, 0], [0, 0, 0]]),
            rot("Mover", [0, b], [[0, 0, 0], [0, 0, 0]]),
            scl("Squash", t, [[1, 1, 1], [0.99, 1.02, 0.99], [1, 1, 1], [0.99, 1.02, 0.99], [1, 1, 1]]),
            pos("Foot_A", [0, b], [FOOT("A"), FOOT("A")]),
            pos("Foot_B", [0, b], [FOOT("B"), FOOT("B")]),
        ]));
    }

    // Done: crouch, leap, a full spin with both arms up, and a squashy landing.
    {
        const b = 1.7, t = [0, 0.18, 0.36, 0.7, 1.04, 1.22, 1.4, 1.7];
        clips.push(new THREE.AnimationClip("Done", b, [
            pos("Mover", t, [[0, 0, 0], [0, -0.05, 0], [0, 0.6, 0], [0, 1.2, 0], [0, 0.6, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]]),
            rot("Mover", t, [[0, 0, 0], [0, 0, 0], [0, 90, 0], [0, 180, 0], [0, 300, 0], [0, 360, 0], [0, 360, 0], [0, 360, 0]]),
            scl("Squash", t, [[1, 1, 1], [1.2, 0.8, 1.2], [0.9, 1.12, 0.9], [1, 1, 1], [0.95, 1.06, 0.95], [1.18, 0.82, 1.18], [1, 1, 1], [1, 1, 1]]),
            rot("Shoulder_A", t, [ARM("A"), ARM("A", -10), ARM("A", 120), ARM("A", 130), ARM("A", 120), ARM("A", 40), ARM("A"), ARM("A")]),
            rot("Shoulder_B", t, [ARM("B"), ARM("B", -10), ARM("B", 120), ARM("B", 130), ARM("B", 120), ARM("B", 40), ARM("B"), ARM("B")]),
            pos("Foot_A", t, [FOOT("A"), FOOT("A"), FOOT("A", [0, 0.1, 0]), FOOT("A", [0.05, 0.15, 0]), FOOT("A", [0, 0.1, 0]), FOOT("A"), FOOT("A"), FOOT("A")]),
            pos("Foot_B", t, [FOOT("B"), FOOT("B"), FOOT("B", [0, 0.1, 0]), FOOT("B", [-0.05, 0.15, 0]), FOOT("B", [0, 0.1, 0]), FOOT("B"), FOOT("B"), FOOT("B")]),
        ]));
    }

    // Concerned: leans and scratches the top of the head.
    {
        const b = 2.4, t = [0, 0.3, 0.6, 0.9, 1.2, 1.8, 2.4];
        clips.push(new THREE.AnimationClip("Concerned", b, [
            rot("Shoulder_A", t, [[0, 0, 150], [8, 0, 155], [0, 0, 148], [8, 0, 155], [0, 0, 150], [0, 0, 150], [0, 0, 150]]),
            rot("Shoulder_B", [0, b], [ARM("B", -4), ARM("B", -4)]),
            rot("Ball", t, [[0, 0, -8], [0, 0, -9], [0, 0, -8], [0, 0, -9], [0, 0, -8], [4, 0, -6], [0, 0, -8]]),
            rot("Mover", [0, b], [[0, 0, 0], [0, 0, 0]]),
            pos("Mover", [0, b], [[0, 0, 0], [0, 0, 0]]),
            scl("Squash", t, [[1, 1, 1], [1, 1, 1], [1, 1, 1], [1, 1, 1], [1, 1, 1], [1.02, 0.98, 1.02], [1, 1, 1]]),
            pos("Foot_A", [0, b], [FOOT("A"), FOOT("A")]),
            pos("Foot_B", [0, b], [FOOT("B"), FOOT("B")]),
        ]));
    }

    // Wave: friendly greeting (wardrobe preview).
    {
        const b = 1.2, t = [0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2];
        clips.push(new THREE.AnimationClip("Wave", b, [
            rot("Shoulder_B", t, [ARM("B"), [0, 0, -140], [0, 0, -120], [0, 0, -145], [0, 0, -120], [0, 0, -140], ARM("B")]),
            rot("Shoulder_A", [0, b], [ARM("A"), ARM("A")]),
            rot("Ball", t, [[0, 0, 0], [0, 0, 4], [0, 0, 4], [0, 0, 4], [0, 0, 4], [0, 0, 4], [0, 0, 0]]),
        ]));
    }

    // Blink runs on its own layer alongside every other clip.
    {
        const b = 5.5, t = [0, 5.25, 5.33, 5.41, 5.5];
        clips.push(new THREE.AnimationClip("Blink", b, ["A", "B"].map((side) => scl(`EyeInner_${side}`, t, [[1, 1, 1], [1, 1, 1], [1, 1, 0.12], [1, 1, 1], [1, 1, 1]]))));
    }
    return clips;
}

/** Clip used for each locomotion style (the wardrobe's `motion`). */
export const LOCOMOTION = {
    hop: "Hop", bounce_tall: "BounceTall", flap: "Flap", waddle: "Waddle", march: "March",
    strut: "Strut", hover: "Hover", ride: "Ride",
};
