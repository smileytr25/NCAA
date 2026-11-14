// Build every school's look in Node (no WebGL) to catch errors fast.
//   node scripts/pivot-check.mjs
import { readdir } from "node:fs/promises";
import { buildPart, KIT } from "../src/components/companion/pivot3d/kit/index.js";
const dir = new URL("../src/components/companion/pivot3d/looks/", import.meta.url);
const palette = { p: "#336699", s: "#ffcc00", t: "#99bbdd" };
let parts = 0, problems = 0;
const warn = console.warn; console.warn = (...a) => { problems += 1; warn(...a); };
for (const file of (await readdir(dir)).filter((f) => /^[a-z].*\.js$/.test(f) && f !== "index.js")) {
    const looks = (await import(new URL(file, dir))).default;
    for (const [id, look] of Object.entries(looks)) for (const spec of look.parts || []) {
        try { if (!KIT[spec.kind]) throw new Error("unknown part"); buildPart(spec, { ...palette, ...look.colors }); parts += 1; }
        catch (e) { problems += 1; console.log(`${file} ${id} ${spec.kind}: ${e.message}`); }
    }
}
console.log(`${parts} parts built, ${problems} problems`);
process.exit(problems ? 1 : 0);
