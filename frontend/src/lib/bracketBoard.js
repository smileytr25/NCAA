export const FINAL_FOUR = "Final Four";

// Regions by side of the bracket: each Final Four semifinal pairs one side's two regions.
export function bracketSides(data) {
    const names = data.region_names ?? data.regions ?? [];
    const regionOf = new Map((data.field ?? []).map((team) => [team.team, team.region]));
    const semis = data.games.filter((game) => game.round === 5).sort((a, b) => a.slot - b.slot);
    const sides = semis.map((game) => game.teams.map((team) => team.region ?? regionOf.get(team.team))
        .filter((name) => names.includes(name)).sort((a, b) => names.indexOf(a) - names.indexOf(b)));
    const valid = sides.length === 2 && sides.every((side) => side.length === 2) && new Set(sides.flat()).size === 4;
    return valid ? sides : [names.slice(0, 2), names.slice(2, 4)];
}

// Some historical simulations serialize missing odds as bare NaN. Leave quoted
// text (including escaped quotes), zeroes and all finite probabilities intact.
export async function readBracket(response) {
    const raw = await response.text();
    if (!raw.includes("NaN")) return JSON.parse(raw);
    return JSON.parse(raw.replace(/"(?:[^"\\]|\\.)*"|\bNaN\b/g, token => token === "NaN" ? "null" : token));
}

// Whole-number chances that add up to 100: the favorite's is rounded and the underdog gets the rest
// (50.5% and 49.5% would otherwise both round up and show 51% and 50%).
export function chances(teams) {
    const p = teams.map((team) => team.win_prob);
    if (p.length !== 2 || p.some((value) => value == null)) return p.map((value) => (value == null ? null : Math.round(value * 100)));
    const favorite = p[0] >= p[1] ? 0 : 1;
    const shown = [0, 0];
    shown[favorite] = Math.round(p[favorite] * 100);
    shown[1 - favorite] = 100 - shown[favorite];
    return shown;
}
