// Export Pivot (model + animation clips) to a glTF 2.0 binary.
//   npm run pivot:model   →   src/components/companion/pivot3d/pivot.glb
import { writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { buildPivotClips, buildPivotScene } from "../src/components/companion/pivot3d/pivotModel.js";

// GLTFExporter reads Blobs with FileReader, which Node lacks.
globalThis.FileReader ??= class {
    readAsArrayBuffer(blob) { blob.arrayBuffer().then((buffer) => { this.result = buffer; this.onloadend?.(); }); }
    readAsDataURL(blob) { blob.arrayBuffer().then((buffer) => { this.result = `data:${blob.type || "application/octet-stream"};base64,${Buffer.from(buffer).toString("base64")}`; this.onloadend?.(); }); }
};

const scene = buildPivotScene();
const animations = buildPivotClips();
// Pivot is untextured: drop UVs and weld duplicate vertices to keep the file small.
scene.traverse((node) => {
    if (!node.isMesh) return;
    node.geometry.deleteAttribute("uv");
    node.geometry = mergeVertices(node.geometry, 1e-5);
});
const glb = await new GLTFExporter().parseAsync(scene, { binary: true, animations, onlyVisible: false });
const out = fileURLToPath(new URL("../src/components/companion/pivot3d/pivot.glb", import.meta.url));
await writeFile(out, Buffer.from(glb));
console.log(`pivot.glb: ${(glb.byteLength / 1024).toFixed(1)} KB, ${animations.length} clips (${animations.map((c) => c.name).join(", ")})`);
