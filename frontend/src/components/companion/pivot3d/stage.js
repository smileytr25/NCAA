// Runtime for 3D Pivot. One shared WebGL renderer draws every Pivot on the
// page (the roamer, the panel header, the wardrobe preview) into its own 2D
// canvas, so the page never holds more than one WebGL context.
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import pivotUrl from "./pivot.glb?url";
import { LOCOMOTION } from "./pivotModel.js";
import { dressPivot } from "./kit/index.js";

let gltfPromise = null;
export function loadPivot() {
    gltfPromise ||= new GLTFLoader().loadAsync(pivotUrl);
    return gltfPromise;
}

export function webglAvailable() {
    try {
        const canvas = document.createElement("canvas");
        return !!(window.WebGLRenderingContext && (canvas.getContext("webgl2") || canvas.getContext("webgl")));
    } catch { return false; }
}

// ------------------------------------------------------------------ shared renderer
let renderer = null;
const views = new Set();
let frame = 0;
let last = 0;

function ensureRenderer() {
    if (renderer) return renderer;
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: "low-power" });
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.setPixelRatio(1);
    renderer.setSize(512, 512, false);
    return renderer;
}

function loop(time) {
    frame = views.size ? requestAnimationFrame(loop) : 0;
    const dt = last ? Math.min(0.05, (time - last) / 1000) : 0;
    last = time;
    if (document.hidden) return;
    for (const view of views) view.draw(dt, time / 1000);
}

function start() { if (!frame) { last = 0; frame = requestAnimationFrame(loop); } }

function lights(scene) {
    scene.add(new THREE.HemisphereLight(0xfff4e6, 0x3a3f4a, 1.15));
    const key = new THREE.DirectionalLight(0xffffff, 2.1);
    key.position.set(2.5, 4, 5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xbcd4ff, 1.3);
    rim.position.set(-4, 2.5, -3);
    scene.add(rim);
    const fill = new THREE.DirectionalLight(0xffe2c4, 0.5);
    fill.position.set(-3, 0.5, 4);
    scene.add(fill);
}

function shadowBlob() {
    const size = 64;
    const data = new Uint8Array(size * size * 4);
    for (let y = 0; y < size; y += 1) for (let x = 0; x < size; x += 1) {
        const d = Math.hypot(x - size / 2 + 0.5, y - size / 2 + 0.5) / (size / 2);
        const a = Math.max(0, 1 - d) ** 1.6;
        data.set([0, 0, 0, Math.round(a * 140)], (y * size + x) * 4);
    }
    const tex = new THREE.DataTexture(data, size, size);
    tex.needsUpdate = true;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 2.4), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }));
    m.rotation.x = -Math.PI / 2;
    m.position.y = 0.005;
    m.name = "Shadow";
    return m;
}

const MOOD_FACE = {
    idle: { mouth: "idle", happy: false, brows: false },
    working: { mouth: "working", happy: false, brows: false },
    done: { mouth: "done", happy: true, brows: false },
    concerned: { mouth: "concerned", happy: false, brows: true },
};

/**
 * One Pivot on screen. Options: { canvas, size (CSS px), mood, outfit,
 * moving, facing (-1 | 1), still, pose }.
 */
export class PivotView {
    constructor(canvas, options = {}) {
        this.canvas = canvas;
        this.ctx = canvas.getContext("2d");
        this.options = { size: 64, mood: "idle", outfit: null, moving: false, facing: 0, still: false, ...options };
        this.scene = new THREE.Scene();
        lights(this.scene);
        this.camera = new THREE.PerspectiveCamera(26, 1, 0.1, 100);
        this.shadow = shadowBlob();
        this.scene.add(this.shadow);
        this.yaw = 0;
        this.ready = false;
        this.disposed = false;
        this.resize();
        loadPivot().then((gltf) => { if (!this.disposed) this.mount(gltf); }).catch(() => this.options.onError?.());
    }

    mount(gltf) {
        this.gltf = gltf;
        this.rebuild();
        this.ready = true;
        views.add(this);
        start();
        this.draw(0, performance.now() / 1000);
    }

    rebuild() {
        if (this.root) this.scene.remove(this.root);
        this.root = new THREE.Group();
        const pivot = this.gltf.scene.clone(true);
        // Materials are shared across clones: give each view its own copies to recolor.
        pivot.traverse((node) => { if (node.isMesh) node.material = node.material.clone(); });
        this.pivot = pivot;
        const dressed = dressPivot(pivot, this.options.outfit);
        this.dressed = dressed;
        this.root.add(dressed.root);
        this.scene.add(this.root);
        this.mixer = new THREE.AnimationMixer(pivot);
        this.actions = Object.fromEntries(this.gltf.animations.map((clip) => [clip.name, this.mixer.clipAction(clip)]));
        this.actions.Blink?.play();
        this.current = null;
        this.frameCamera();
        this.applyMood(true);
    }

    frameCamera() {
        // Frame Pivot plus anything he is riding; leave headroom for hops.
        const b = this.dressed.bounds;
        const size = this.options.size;
        const riding = !!this.dressed.ride;
        const cx = riding ? (b.min.x + b.max.x) / 2 : 0;
        const cy = (b.min.y + b.max.y) / 2 + (riding ? 0.1 : 0.25);
        const span = Math.max(b.max.y - b.min.y + (riding ? 0.4 : 1.1), (b.max.x - b.min.x) * 1.08, (b.max.z - b.min.z) * 0.8, 3.4);
        const dist = span / 2 / Math.tan((this.camera.fov / 2) * Math.PI / 180) * 1.05;
        const elev = (riding ? 12 : 9) * Math.PI / 180;
        this.camera.position.set(cx, cy + Math.sin(elev) * dist, Math.cos(elev) * dist);
        this.camera.lookAt(cx, cy, 0);
        this.camera.aspect = 1;
        this.camera.updateProjectionMatrix();
        this.shadow.scale.setScalar(this.dressed.ride ? 1.8 : 1);
        void size;
    }

    resize() {
        const dpr = Math.min(2, window.devicePixelRatio || 1);
        const px = Math.round(this.options.size * dpr);
        this.canvas.width = px;
        this.canvas.height = px;
        this.canvas.style.width = `${this.options.size}px`;
        this.canvas.style.height = `${this.options.size}px`;
        this.px = px;
    }

    update(next) {
        const prev = this.options;
        this.options = { ...prev, ...next };
        if (next.size && next.size !== prev.size) this.resize();
        if (!this.ready) return;
        if ("outfit" in next && next.outfit !== prev.outfit) this.rebuild();
        else this.applyMood(false);
        if (this.options.still) this.draw(0, performance.now() / 1000);
    }

    clipFor() {
        const { mood, moving, outfit } = this.options;
        if (this.dressed.ride && !this.dressed.ride.standing) return "Ride";
        if (this.dressed.ride?.standing) {
            if (mood === "done") return "Done";
            if (mood === "concerned") return "Concerned";
            return mood === "working" ? "Working" : "Idle";
        }
        if (mood === "done") return "Done";
        if (mood === "concerned") return "Concerned";
        if (mood === "working") return moving ? "Hop_Working" : "Working";
        if (!moving) return this.options.pose === "wave" ? "Wave" : "Idle";
        return LOCOMOTION[outfit?.motion] || "Hop";
    }

    applyMood(immediate) {
        const face = MOOD_FACE[this.options.mood] || MOOD_FACE.idle;
        const p = this.pivot;
        for (const mood of Object.keys(MOOD_FACE)) { const m = p.getObjectByName(`Mouth_${mood}`); if (m) m.visible = mood === face.mouth; }
        const fill = p.getObjectByName("Mouth_done_fill"); if (fill) fill.visible = face.mouth === "done";
        for (const side of ["A", "B"]) {
            const eye = p.getObjectByName(`Eye_${side}`); if (eye) eye.visible = !face.happy;
            const happy = p.getObjectByName(`EyeHappy_${side}`); if (happy) happy.visible = face.happy;
            const brow = p.getObjectByName(`Brow_${side}`); if (brow) brow.visible = face.brows;
        }
        const name = this.clipFor();
        if (name === this.current) return;
        const next = this.actions[name];
        if (!next) return;
        const prev = this.current && this.actions[this.current];
        next.reset().play();
        if (prev && !immediate) prev.crossFadeTo(next, 0.22, false);
        else if (prev) prev.stop();
        this.current = name;
    }

    draw(dt, t) {
        if (!this.ready || this.disposed) return;
        const still = this.options.still;
        const step = still ? 0 : dt;
        this.mixer.update(step);
        // Turn to face the direction of travel; three-quarter view at rest.
        const facing = this.options.facing || 0;
        if (this.dressed.ride) {
            // Rides stay in profile and mirror to face the direction of travel.
            const dir = facing < 0 ? -1 : 1;
            this.flip = this.flip ?? dir;
            this.flip += (dir - this.flip) * Math.min(1, step * 10 || (still ? 1 : 0));
            this.root.scale.x = Math.abs(this.flip) < 0.05 ? 0.05 * Math.sign(this.flip || 1) : this.flip;
            this.root.rotation.y = (this.options.yaw ?? -14) * Math.PI / 180;
        } else {
            const target = this.options.yaw ?? (this.options.moving ? facing * 52 : facing * 18);
            this.yaw += (target - this.yaw) * Math.min(1, step * 8 || (still ? 1 : 0));
            this.root.rotation.y = this.yaw * Math.PI / 180;
        }
        this.dressed.tick?.(step, still ? 0 : t, this.options);
        // Shadow shrinks as Pivot leaves the ground.
        const mover = this.pivot.getObjectByName("Mover");
        if (mover && !this.dressed.ride) {
            const h = Math.max(0, mover.position.y);
            this.shadow.scale.setScalar(Math.max(0.45, 1 - h * 0.45));
            this.shadow.material.opacity = Math.max(0.35, 1 - h * 0.5);
        }
        const r = ensureRenderer();
        const px = this.px;
        if (r.domElement.width < px || r.domElement.height < px) r.setSize(Math.max(px, r.domElement.width), Math.max(px, r.domElement.height), false);
        const h = r.domElement.height;
        r.setViewport(0, 0, px, px);
        r.setScissor(0, 0, px, px);
        r.setScissorTest(true);
        r.clear();
        r.render(this.scene, this.camera);
        this.ctx.clearRect(0, 0, px, px);
        this.ctx.drawImage(r.domElement, 0, h - px, px, px, 0, 0, px, px);
    }

    dispose() {
        this.disposed = true;
        views.delete(this);
        this.mixer?.stopAllAction();
    }
}

/** Render one still frame of an outfit to a data URL (gallery thumbnails). */
export async function snapshot(outfit, { size = 256, mood = "idle", facing = 1, yaw } = {}) {
    const canvas = document.createElement("canvas");
    const view = new PivotView(canvas, { size, mood, outfit, facing, yaw, still: true });
    await loadPivot();
    await new Promise((resolve) => setTimeout(resolve, 0));
    view.mixer?.update(0.4);
    view.draw(0, 0);
    const url = canvas.toDataURL("image/png");
    view.dispose();
    return url;
}
