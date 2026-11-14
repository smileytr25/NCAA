// Procedural fabric patterns as small textures: checkerboard, stripes,
// plaid/tartan, houndstooth, polka dots, and knit ribbing. Built once per
// color combination and cached.
import * as THREE from "three";
import { named } from "./colors.js";

const cache = new Map();
const rgb = (hex) => { const n = parseInt(named(hex).replace("#", ""), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };

function texture(key, size, paint, repeat = [1, 1]) {
    const id = `${key}|${repeat}`;
    if (cache.has(id)) return cache.get(id);
    const data = new Uint8Array(size * size * 4);
    for (let y = 0; y < size; y += 1) for (let x = 0; x < size; x += 1) {
        const [r, g, b] = paint(x, y);
        data.set([r, g, b, 255], (y * size + x) * 4);
    }
    const tex = new THREE.DataTexture(data, size, size);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.magFilter = THREE.NearestFilter;
    tex.repeat.set(...repeat);
    tex.needsUpdate = true;
    cache.set(id, tex);
    return tex;
}

export function pattern(spec) {
    const [a, b, c = b] = (spec.colors || ["white", "black"]).map(rgb);
    const repeat = spec.repeat || [6, 3];
    switch (spec.type) {
        case "checker": return texture(`checker${spec.colors}`, 16, (x, y) => ((x >> 3) + (y >> 3)) % 2 ? b : a, repeat);
        case "stripes": return texture(`stripes${spec.colors}`, 16, (x) => (x >> 3) % 2 ? b : a, repeat);
        case "hstripes": return texture(`hstripes${spec.colors}`, 16, (x, y) => (y >> 3) % 2 ? b : a, repeat);
        case "plaid": return texture(`plaid${spec.colors}`, 32, (x, y) => {
            const vx = x % 16 < 5, vy = y % 16 < 5, tx = x % 16 === 10, ty = y % 16 === 10;
            if (tx || ty) return c;
            if (vx && vy) return b.map((v) => v * 0.7);
            if (vx || vy) return b;
            return a;
        }, repeat);
        case "houndstooth": {
            // Classic 8×8 houndstooth tile.
            const tile = ["11110000", "11100001", "11000011", "10000111", "11110000", "01110000", "00110000", "00010000"].map((row) => row.split("").map(Number));
            const T = ["00001111", "10001110", "11001100", "11101000", "00001111", "00001110", "00001100", "00001000"].map((row) => row.split("").map(Number));
            void tile;
            return texture(`hound${spec.colors}`, 16, (x, y) => (T[(y >> 1) % 8][(x >> 1) % 8] ? b : a), repeat);
        }
        case "dots": return texture(`dots${spec.colors}`, 16, (x, y) => (Math.hypot((x % 8) - 3.5, (y % 8) - 3.5) < 2.2 ? b : a), repeat);
        case "knit": return texture(`knit${spec.colors}`, 16, (x, y) => ((x % 4 === 0) ? a.map((v) => v * 0.82) : (y % 4 === 0 ? a.map((v) => v * 0.92) : a)), repeat);
        case "diamonds": return texture(`diamonds${spec.colors}`, 32, (x, y) => (Math.abs((x % 16) - 8) + Math.abs((y % 16) - 8) < 6 ? b : a), repeat);
        default: return null;
    }
}
