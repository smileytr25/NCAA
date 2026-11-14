// Every school's hand-built look, keyed by team id. See looks/*.js.
import teamThemes from "../../../../data/teamThemes.json";

import ab from "./a-b.js";
import cf from "./c-f.js";
import gl from "./g-l.js";
import mn from "./m-n.js";
import os from "./o-s.js";
import tz from "./t-z.js";

export const LOOKS = { ...ab, ...cf, ...gl, ...mn, ...os, ...tz };
export const LOOK_IDS = Object.keys(LOOKS);

function mix(a, b, t) {
    const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
    const c = [16, 8, 0].map((s) => Math.round(((pa >> s) & 255) * (1 - t) + ((pb >> s) & 255) * t));
    return `#${c.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}

export function outfitForId(id) {
    const look = LOOKS[id];
    const team = teamThemes.teams.find((item) => item.id === id);
    if (!look || !team) return null;
    const colors = { p: team.primary, s: team.secondary, ...look.colors };
    colors.t ||= mix(colors.p, "#ffffff", 0.55);
    return { id, team: team.name, nickname: team.nickname, ...look, palette: colors };
}
