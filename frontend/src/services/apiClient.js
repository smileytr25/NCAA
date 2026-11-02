const base = (import.meta.env?.VITE_API_BASE_URL || "/api").replace(/\/$/, "");

// Bump when response semantics change; this invalidates stale ranking payloads
// cached before AP polls became date-aware.
const CACHE_PREFIX = "courtside-api-cache:v29:";
const memoryCache = new Map();
const inFlight = new Map();

function cacheTtl(path) {
    if (path === "/games/day" || path === "/overview") return 2 * 60 * 1000;
    if (path.endsWith("/prediction")) return 2 * 60 * 1000;
    if (path === "/games/calendar") return 10 * 60 * 1000;
    if (path === "/matchup/predict") return 5 * 60 * 1000;
    if (path === "/teams" || path === "/players") return 30 * 60 * 1000;
    if (path.startsWith("/teams/") || path.startsWith("/players/") || path.startsWith("/games/")) return 10 * 60 * 1000;
    return 10 * 60 * 1000;
}

function buildUrl(path, params = {}) {
    const url = new URL(`${base}${path}`, window.location.origin);
    Object.entries(params).sort(([a], [b]) => a.localeCompare(b)).forEach(([key, value]) => {
        // Day badges depend on the lock; individual game detail stays fixed.
        if (key === "as_of" && ((path.startsWith("/games/") && path !== "/games/day") || path === "/timepoints")) return;
        if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, value);
    });
    return url;
}

function readCache(key) {
    const memory = memoryCache.get(key);
    if (memory) return memory;
    try {
        const stored = JSON.parse(sessionStorage.getItem(`${CACHE_PREFIX}${key}`));
        if (stored) {
            memoryCache.set(key, stored);
            return stored;
        }
    } catch {
        // Storage can be unavailable or contain an entry from an older build.
    }
    return null;
}

function writeCache(key, data, ttl) {
    const entry = { data, storedAt: Date.now(), ttl };
    memoryCache.set(key, entry);
    try {
        sessionStorage.setItem(`${CACHE_PREFIX}${key}`, JSON.stringify(entry));
    } catch {
        // The in-memory cache still avoids duplicate requests if storage is full.
    }
}

export function getCachedData(path, params = {}) {
    if (path.startsWith("/watchlists")) return { hit: false, data: null };
    const key = buildUrl(path, params).toString();
    const entry = readCache(key);
    if (!entry || Date.now() - entry.storedAt >= entry.ttl) return { hit: false, data: null };
    return { hit: true, data: entry.data };
}

export async function getData(path, params = {}) {
    const url = buildUrl(path, params);
    const key = url.toString();
    const cached = getCachedData(path, params);
    if (cached.hit) return cached.data;
    if (inFlight.has(key)) return inFlight.get(key);

    // Keep a shared request alive if one component unmounts while another is
    // waiting for the same data. The hook ignores the result after unmount.
    const request = fetch(url).then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
        writeCache(key, data, cacheTtl(path));
        return data;
    }).finally(() => inFlight.delete(key));
    inFlight.set(key, request);
    return request;
}

export async function sendData(path, options = {}) {
    const url = buildUrl(path, options.params || {});
    const response = await fetch(url, {
        method: options.method || "POST",
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    memoryCache.clear();
    if (path.startsWith("/watchlists")) window.dispatchEvent(new Event("watchlists-changed"));
    return data;
}
