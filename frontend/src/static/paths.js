/**
 * Where each API answer lives in the published site (utility/static_site.py writes them). ``slug`` must match the
 * Python ``slug`` exactly.
 */

export const slug = (text) => String(text).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

const segment = (value) => {
    try { return decodeURIComponent(value); } catch { return value; }
};

/** The data file for an API ``path`` and ``params``, relative to the site's ``data/``; null when none is published. */
export function staticFile(path, params = {}) {
    const fixed = { "/timeline": "timeline.json", "/overview": "overview.json", "/teams": "teams.json", "/team-colors": "team-colors.json", "/bracket/tournament": "bracket.json" };
    if (fixed[path]) return fixed[path];
    if (path === "/rankings") return `rankings/${["ap", "net", "kenpom"].includes(params.source) ? params.source : "net"}.json`;
    if (path === "/games/day") return /^\d{4}-\d{2}-\d{2}$/.test(params.date || "") ? `days/${params.date}.json` : null;
    let match = /^\/teams\/([^/]+)$/.exec(path);
    if (match) return `teams/${slug(segment(match[1]))}.json`;
    match = /^\/games\/([^/]+)$/.exec(path);
    if (match) return `games/${slug(segment(match[1]))}.json`;
    match = /^\/games\/([^/]+)\/prediction$/.exec(path);
    if (match) return `predictions/${slug(segment(match[1]))}.json`;
    return null;
}

/** The game ID in a ``/games/:id/...`` path, decoded; null otherwise. */
export function gameIdOf(path) {
    const match = /^\/games\/([^/]+)(?:\/[a-z-]+)?$/.exec(path);
    return match && match[1] !== "day" && match[1] !== "calendar" ? segment(match[1]) : null;
}
