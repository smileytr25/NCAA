import catalog from "../data/teamThemes.json";

export const TEAM_THEMES = catalog.teams;
export const THEME_STORAGE_KEY = "courtside-favorite-team-v1";

function rgb(hex) {
    return hex.replace("#", "").match(/.{2}/g).map((part) => parseInt(part, 16));
}

export function mix(base, tint, amount) {
    const a = rgb(base), b = rgb(tint);
    return "#" + a.map((value, i) => Math.round(value * (1 - amount) + b[i] * amount).toString(16).padStart(2, "0")).join("");
}

function luminance(hex) {
    return rgb(hex).map((value) => {
        const channel = value / 255;
        return channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4;
    }).reduce((sum, value, i) => sum + value * [.2126, .7152, .0722][i], 0);
}

export function contrast(a, b) {
    const first = luminance(a), second = luminance(b);
    return (Math.max(first, second) + .05) / (Math.min(first, second) + .05);
}

function readable(color, surface) {
    for (let amount = 0; amount <= 1; amount += .025) {
        const adjusted = mix(color, "#ffffff", amount);
        if (contrast(adjusted, surface) >= 4.5) return adjusted;
    }
    return "#ffffff";
}

export function paletteForTeam(team) {
    if (!team) return null;
    const primary = team.primary, secondary = team.secondary;
    const canvas = mix("#0b0b0d", primary, .03);
    const surface = mix("#151517", primary, .045);
    const accent = readable(primary, surface);
    const chart2 = readable(secondary, surface);
    return {
        canvas, surface, raised: mix("#1d1d20", primary, .06), hover: mix("#262629", primary, .075),
        accent, "accent-hover": mix(accent, "#ffffff", .15),
        "on-accent": contrast(accent, "#080b12") >= contrast(accent, "#ffffff") ? "#080b12" : "#ffffff",
        "chart-1": accent, "chart-2": chart2,
        "chart-3": readable(mix(primary, "#b5c7f5", .65), surface),
        "text-100": mix("#f5f5f7", primary, .02), "text-200": mix("#e3e3e8", primary, .03),
        "text-300": mix("#c4c4ca", primary, .04), "text-400": readable(mix("#a7a7ae", secondary, .08), surface),
        "text-500": readable(mix("#95959c", secondary, .1), surface),
        "text-600": readable(mix("#86868d", primary, .06), surface),
    };
}

export function readFavoriteTeam() {
    try {
        const id = localStorage.getItem(THEME_STORAGE_KEY);
        return TEAM_THEMES.find((team) => team.id === id) || null;
    } catch { return null; }
}

function cursorUrl(svg, x, y, fallback) {
    return `url("data:image/svg+xml,${encodeURIComponent(svg)}") ${x} ${y}, ${fallback}`;
}

export function cursorsForTeam(team) {
    if (!team) return null;
    const fill = team.primary;
    const edge = contrast(team.secondary, fill) >= 1.5 ? team.secondary : (luminance(fill) > .3 ? "#000000" : "#ffffff");
    const arrow = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32"><path d="M5 3 L5 25 L10.5 20 L14.5 28.5 L18.5 26.7 L14.6 18.4 L22 18 Z" fill="${fill}" stroke="${edge}" stroke-width="2" stroke-linejoin="round"/></svg>`;
    // Over something clickable: the same arrow with its colors swapped (no extra dot).
    const pointer = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32"><path d="M5 3 L5 25 L10.5 20 L14.5 28.5 L18.5 26.7 L14.6 18.4 L22 18 Z" fill="${edge}" stroke="${fill}" stroke-width="2" stroke-linejoin="round"/></svg>`;
    return { cursor: cursorUrl(arrow, 5, 3, "default"), "cursor-pointer": cursorUrl(pointer, 5, 3, "pointer") };
}

export function applyTeamTheme(team) {
    const style = document.documentElement.style;
    const palette = paletteForTeam(team);
    // Reset only properties owned by this feature.
    for (const property of Array.from(style)) if (property.startsWith("--team-")) style.removeProperty(property);
    for (const [key, value] of Object.entries({ ...(palette || {}), ...(cursorsForTeam(team) || {}) })) style.setProperty(`--team-${key}`, value);
    document.documentElement.dataset.favoriteTeam = team?.id || "default";
    let meta = document.querySelector('meta[name="theme-color"]');
    if (!meta) { meta = document.createElement("meta"); meta.name = "theme-color"; document.head.append(meta); }
    meta.content = palette?.canvas || "#0b0b0d";
}
