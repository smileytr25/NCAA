const base = (import.meta.env?.VITE_API_BASE_URL || "/api").replace(/\/$/, "");
// The static site (GitHub Pages, no server): requests are answered from published files and ESPN (src/static).
const STATIC_SITE = import.meta.env?.VITE_STATIC === "1";
const staticApi = () => import("../static/staticApi");

// Bump when response semantics change; discard cached games with missing logos.
const CACHE_PREFIX = "courtside-api-cache:v42:";
const memoryCache = new Map();
const inFlight = new Map();
let watchlistMutation = 0;
let scoreRevision = null;

export const getScoreRevision = () => scoreRevision;

export function publishScoreRevision(revision) {
    if (!revision || revision === scoreRevision) return;
    scoreRevision = revision;
    invalidateLiveData();
    window.dispatchEvent(new CustomEvent("espn-scores-updated", { detail: revision }));
}

export function isLiveDataPath(path) {
    return Boolean(path && (
        path.startsWith("/games/") || path.startsWith("/watchlists") ||
        /^\/teams\/[^/]+$/.test(path) || /^\/conferences\/[^/]+\/standings$/.test(path) ||
        ["/overview", "/march-lab", "/model/evaluation", "/rankings"].includes(path)
    ));
}

export function invalidateLiveData() {
    const basePath = new URL(base, window.location.origin).pathname.replace(/\/$/, "");
    const matches = (key) => isLiveDataPath(new URL(key).pathname.slice(basePath.length));
    for (const key of memoryCache.keys()) if (matches(key)) memoryCache.delete(key);
    try {
        for (let i = sessionStorage.length - 1; i >= 0; i--) {
            const key = sessionStorage.key(i);
            if (key?.startsWith(CACHE_PREFIX) && matches(key.slice(CACHE_PREFIX.length))) sessionStorage.removeItem(key);
        }
    } catch { /* The in-memory cache is still refreshed when storage is unavailable. */ }
}

function cacheTtl(path) {
    if (path === "/espn/status" || path.startsWith("/assessments") || path.startsWith("/app/")) return 0;
    if (path.startsWith("/booklet/export")) return 0;  // Export progress is always live.
    if (path.startsWith("/booklet")) return 60 * 1000;  // Pages arrive while a backfill runs.
    if (path === "/model/evaluation") return 2 * 60 * 1000;
    // Read the same scoreboard snapshot on every navigation or scheduled revalidation.
    if (path !== "/games/calendar" && /^\/games\/[^/]+(?:\/(live|win-probability))?$/.test(path)) return 0;
    if (path === "/overview" || path === "/march-lab") return 2 * 60 * 1000;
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
    if (!ttl) return;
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

export async function getData(path, params = {}, readResponse) {
    const url = buildUrl(path, params);
    const key = url.toString();
    const cached = getCachedData(path, params);
    if (cached.hit) return cached.data;
    if (inFlight.has(key)) return inFlight.get(key);

    // Keep a shared request alive if one component unmounts while another is
    // waiting for the same data. The hook ignores the result after unmount.
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timeoutMs = path === "/espn/status" ? 8000 : 20000;
    const timeout = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
    const answer = STATIC_SITE
        ? staticApi().then(({ staticGet }) => staticGet(path, params))
        : fetch(url, controller ? { signal: controller.signal } : undefined).then(async (response) => {
            if (!response.ok) {
                const failure = await response.json().catch(() => null);
                throw new Error(failure?.error || `Data service returned HTTP ${response.status}.`);
            }
            const data = readResponse ? await readResponse(response) : await response.json();
            return data;
        });
    const request = answer.then((data) => {
        writeCache(key, data, cacheTtl(path));
        return data;
    }).catch((error) => {
        if (error?.name === "AbortError") {
            throw new Error(`The data service did not respond within ${Math.round(timeoutMs / 1000)} seconds.`);
        }
        throw error;
    }).finally(() => {
        if (timeout) clearTimeout(timeout);
        inFlight.delete(key);
    });
    inFlight.set(key, request);
    return request;
}

export async function sendData(path, options = {}) {
    if (STATIC_SITE) throw new Error("That needs Courtside on your Mac");
    const url = buildUrl(path, options.params || {});
    const response = await fetch(url, {
        method: options.method || "POST",
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    memoryCache.clear();
    if (path.startsWith("/watchlists")) window.dispatchEvent(new CustomEvent("watchlists-changed", { detail: ++watchlistMutation }));
    return data;
}

/** A plain link to an API resource (for downloads the browser should handle itself). */
export function apiLink(path, params = {}) {
    return buildUrl(path, params).toString();
}
