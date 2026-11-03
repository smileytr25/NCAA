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
    const canvas = mix("#080b12", primary, .16);
    const surface = mix("#111723", primary, .23);
    const accent = readable(primary, surface);
    const chart2 = readable(secondary, surface);
    return {
        canvas, surface, raised: mix("#192334", primary, .3), hover: mix("#202d40", primary, .35),
        accent, "accent-hover": mix(accent, "#ffffff", .15),
        "on-accent": contrast(accent, "#080b12") >= contrast(accent, "#ffffff") ? "#080b12" : "#ffffff",
        "chart-1": accent, "chart-2": chart2,
        "chart-3": readable(mix(primary, "#b5c7f5", .65), surface),
        "text-100": mix("#f1f5f9", primary, .03), "text-200": mix("#e2e8f0", primary, .04),
        "text-300": mix("#cbd5e1", primary, .05), "text-400": readable(mix("#94a3b8", secondary, .12), surface),
        "text-500": readable(mix("#94a3b8", secondary, .15), surface),
        "text-600": readable(mix("#8190a6", primary, .08), surface),
    };
}

export function readFavoriteTeam() {
    try {
        const id = localStorage.getItem(THEME_STORAGE_KEY);
        return TEAM_THEMES.find((team) => team.id === id) || null;
    } catch { return null; }
}

export function applyTeamTheme(team) {
    const style = document.documentElement.style;
    const palette = paletteForTeam(team);
    // Reset only properties owned by this feature.
    for (const property of Array.from(style)) if (property.startsWith("--team-")) style.removeProperty(property);
    for (const [key, value] of Object.entries(palette || {})) style.setProperty(`--team-${key}`, value);
    document.documentElement.dataset.favoriteTeam = team?.id || "default";
    let meta = document.querySelector('meta[name="theme-color"]');
    if (!meta) { meta = document.createElement("meta"); meta.name = "theme-color"; document.head.append(meta); }
    meta.content = palette?.canvas || "#0c111b";
}
