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
