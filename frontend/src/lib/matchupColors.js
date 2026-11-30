/**
 * Team colors for a matchup: each team's own color, adjusted to read on the dark screen and on the white printed
 * booklet, and swapped for a secondary color when the two teams' colors are too alike to tell apart.
 *
 * Rules (from the dataviz method: categorical colors are checked, never eyeballed):
 * - A team's candidates are its primary, then its secondary. Grays, blacks and whites carry no identity once
 *   adjusted, so they're skipped.
 * - Each candidate is lightened or darkened (hue kept) until its contrast is at least 3:1 against both the dark
 *   surface and white paper.
 * - A pair must differ by OKLab ΔE ≥ 15 for normal vision and ≥ 8 under protanopia and deuteranopia. Pairs are
 *   tried in order: both primaries, then one secondary, then both secondaries, then the default slot colors.
 * - Colors follow the team, not the side: the same two teams get the same two colors whichever is listed first.
 */

export const DEFAULTS = { away: "#3987e5", home: "#d95926" }; // The validated slot colors the app used before.
const DARK = "#151517", PAPER = "#ffffff";
const MIN_CONTRAST = 3, MIN_NORMAL = 15, MIN_CVD = 8, MIN_CHROMA = 0.045;

function rgb(hex) {
    const clean = String(hex || "").replace("#", "").trim();
    if (!/^[0-9a-f]{6}$/i.test(clean)) return null;
    return clean.match(/.{2}/g).map((part) => parseInt(part, 16) / 255);
}

const toHex = (channels) => "#" + channels.map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, "0")).join("");
const linear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

function luminance(hex) {
    const [r, g, b] = rgb(hex).map(linear);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a, b) {
    const x = luminance(a), y = luminance(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

function oklab([r, g, b]) {
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
}

// Machado et al. (2009), full severity, applied in linear RGB.
const CVD = {
    protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
    deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
};

function simulate(channels, matrix) {
    return matrix.map((row) => Math.min(1, Math.max(0, row[0] * channels[0] + row[1] * channels[1] + row[2] * channels[2])));
}

/** OKLab ΔE × 100 between two colors, for normal vision or a simulated deficiency. */
export function deltaE(a, b, kind = null) {
    let x = rgb(a).map(linear), y = rgb(b).map(linear);
    if (kind) { x = simulate(x, CVD[kind]); y = simulate(y, CVD[kind]); }
    const p = oklab(x), q = oklab(y);
    return 100 * Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
}

function chroma(hex) {
    const [, a, b] = oklab(rgb(hex).map(linear));
    return Math.hypot(a, b);
}

function fromOklab([L, a, b]) {
    const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
    const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
    const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
    return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
}

const gamma = (v) => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055);
const inGamut = (channels) => channels.every((v) => v >= -0.0005 && v <= 1.0005);

/** The color at OKLCH lightness ``L`` with the same hue, keeping as much chroma as sRGB allows. */
function withLightness(hex, L) {
    const [, a, b] = oklab(rgb(hex).map(linear));
    const c = Math.hypot(a, b), h = Math.atan2(b, a);
    for (let k = 1; k >= 0; k -= 0.02) {
        const channels = fromOklab([L, c * k * Math.cos(h), c * k * Math.sin(h)]);
        if (inGamut(channels)) return toHex(channels.map((v) => gamma(Math.min(1, Math.max(0, v)))));
    }
    return toHex(fromOklab([L, 0, 0]).map((v) => gamma(Math.min(1, Math.max(0, v)))));
}

/**
 * The color, made lighter or darker as little as possible (hue and saturation kept), so it reads at 3:1 on both
 * the dark screen and white paper.
 */
export function fitColor(hex) {
    if (!rgb(hex)) return null;
    const ok = (c) => contrast(c, DARK) >= MIN_CONTRAST && contrast(c, PAPER) >= MIN_CONTRAST;
    if (ok(hex)) return hex.toLowerCase();
    const start = oklab(rgb(hex).map(linear))[0];
    const step = contrast(hex, DARK) < MIN_CONTRAST ? 0.005 : -0.005;
    for (let L = start + step; L > 0 && L < 1; L += step) {
        const adjusted = withLightness(hex, L);
        if (ok(adjusted)) return adjusted;
    }
    return null;
}

/** A team's usable colors in preference order: primary, then secondary, each fitted; grays dropped. */
export function candidates(team) {
    const out = [];
    for (const raw of [team?.primary, team?.secondary]) {
        const fitted = raw && fitColor(raw.startsWith("#") ? raw : `#${raw}`);
        if (fitted && chroma(fitted) >= MIN_CHROMA && !out.includes(fitted)) out.push(fitted);
    }
    return out;
}

export function distinct(a, b) {
    return deltaE(a, b) >= MIN_NORMAL && deltaE(a, b, "protan") >= MIN_CVD && deltaE(a, b, "deutan") >= MIN_CVD;
}

/** Lighter and darker shades of a fitted color (same hue) that still read at 3:1 on both surfaces, nearest first. */
function shades(hex) {
    const ok = (c) => contrast(c, DARK) >= MIN_CONTRAST && contrast(c, PAPER) >= MIN_CONTRAST;
    const start = oklab(rgb(hex).map(linear))[0];
    const out = [];
    for (let d = 0.02; d <= 0.3; d += 0.02) {
        for (const L of [start + d, start - d]) {
            const shade = L > 0 && L < 1 ? withLightness(hex, L) : null;
            if (shade && ok(shade) && chroma(shade) >= MIN_CHROMA && !out.includes(shade)) out.push(shade);
        }
    }
    return out;
}

function choose(first, second, defaults) {
    const a = candidates(first), b = candidates(second);
    const pairs = [];
    if (a[0] && b[0]) pairs.push([a[0], b[0]]);
    if (a[0] && b[1]) pairs.push([a[0], b[1]]);
    if (a[1] && b[0]) pairs.push([a[1], b[0]]);
    if (a[1] && b[1]) pairs.push([a[1], b[1]]);
    // Before giving a team a color that isn't its own, try a lighter or darker shade of one team's color.
    if (a[0] && b[0]) {
        const lighterB = shades(b[0]), lighterA = shades(a[0]);
        for (let i = 0; i < Math.max(lighterA.length, lighterB.length); i += 1) {
            if (lighterB[i]) pairs.push([a[0], lighterB[i]]);
            if (lighterA[i]) pairs.push([lighterA[i], b[0]]);
        }
    }
    // A default steps in for one team; either slot color will do, whichever doesn't clash.
    for (const x of a) pairs.push([x, defaults[1]], [x, defaults[0]]);
    for (const y of b) pairs.push([defaults[0], y], [defaults[1], y]);
    pairs.push([defaults[0], defaults[1]]);
    return pairs.find(([x, y]) => distinct(x, y)) || [defaults[0], defaults[1]];
}

/**
 * ``{ [nameA]: color, [nameB]: color }`` for two teams. ``themes`` maps team name -> {primary, secondary};
 * ``fallback`` maps a name to an extra theme (ESPN's game colors) for teams the catalog lacks.
 */
export function matchupColors(nameA, nameB, themes = {}, fallback = {}) {
    // Order-independent: sort the names so each team keeps its color in every panel of the same game.
    const [first, second] = [nameA || "", nameB || ""].sort((x, y) => x.localeCompare(y));
    const theme = (name) => themes?.[name] || fallback?.[name] || null;
    const swapped = first !== (nameA || "");
    const defaults = swapped ? [DEFAULTS.home, DEFAULTS.away] : [DEFAULTS.away, DEFAULTS.home];
    const [x, y] = choose(theme(first), theme(second), defaults);
    return { [first]: x, [second]: y };
}

/** CSS variables for a container: ``--viz-away`` is ``slotA``'s team, ``--viz-home`` is ``slotB``'s. */
export function vizVars(slotA, slotB, themes, fallback) {
    if (!slotA || !slotB) return {};
    const colors = matchupColors(slotA, slotB, themes, fallback);
    return { "--viz-away": colors[slotA], "--viz-home": colors[slotB] };
}
