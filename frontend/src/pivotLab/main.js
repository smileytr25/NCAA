// Dev-only gallery for Pivot's 3D wardrobe: http://localhost:5173/pivot-lab.html
//   ?ids=103,108   only these schools      ?mood=done      mood for stills
//   ?live=1        animate (few schools)   ?moving=1      locomotion clips
//   ?facing=1|-1|0 turn                    ?cell=300      thumbnail size
import { PivotView, snapshot } from "../components/companion/pivot3d/stage.js";
import { outfitForId, LOOK_IDS } from "../components/companion/pivot3d/looks/index.js";

const params = new URLSearchParams(location.search);
const root = document.getElementById("root");
const cell = Number(params.get("cell") || 230);
document.documentElement.style.setProperty("--cell", `${cell}px`);
const ids = params.get("ids") ? params.get("ids").split(",") : ["none", ...LOOK_IDS];
const mood = params.get("mood") || "idle";
const facing = Number(params.get("facing") ?? -1);
document.documentElement.style.setProperty("--per", params.get("yaws") ? params.get("yaws").split(",").length : 1);
const yaws = params.get("yaws") ? params.get("yaws").split(",").map(Number) : [undefined];

for (const id of ids) {
    const outfit = id === "none" ? null : outfitForId(id);
    const figure = document.createElement("figure");
    figure.innerHTML = `<figcaption><b>${outfit ? `${outfit.team} ${outfit.nickname}` : "Classic Pivot"}</b>${outfit ? ` · ${id}` : ""}</figcaption>`;
    root.append(figure);
    if (params.get("live")) {
        const canvas = document.createElement("canvas");
        figure.prepend(canvas);
        new PivotView(canvas, { size: cell, mood, outfit, facing, moving: !!params.get("moving") });
    } else {
        for (const yaw of yaws.slice().reverse()) {
            const img = document.createElement("img");
            figure.prepend(img);
            img.src = await snapshot(outfit, { size: cell, mood, facing, yaw });
        }
    }
}
document.body.dataset.ready = "1";
