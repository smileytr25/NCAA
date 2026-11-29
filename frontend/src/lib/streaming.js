import { useCallback, useEffect, useState } from "react";

// Streaming services Courtside can hand a game to. `networks` are ESPN listing names (game.watch.broadcasts[].name)
// that the service carries nationally; regional sports networks are left out because carriage depends on the zip code.
// Nothing here signs in: the link opens in the browser, where the person is already signed in to the service.
export const STREAMING_SERVICES = [
    {
        id: "youtube_tv", name: "YouTube TV",
        networks: ["ESPN", "ESPN2", "ESPNU", "ESPNEWS", "ABC", "CBS", "CBSSN", "Fox", "FS1", "FS2", "NBC", "USA Net",
            "BTN", "ACC Network", "SEC Network", "TNT", "TBS", "truTV", "CW"],
        keepsDays: 270, // DVR recordings expire after nine months.
        // tv.youtube.com itself rewrites /search?q=… to this path form.
        search: (query) => `https://tv.youtube.com/search/${encodeURIComponent(query)}`,
    },
    {
        id: "espn", name: "ESPN",
        networks: ["ESPN+", "ESPN Unlmtd", "ACCNX", "SECN+", "ESPN", "ESPN2", "ESPNU", "ESPNEWS", "ACC Network", "SEC Network"],
        search: (query) => `https://www.espn.com/search/_/q/${encodeURIComponent(query)}/o/watch`,
    },
    {
        id: "fubo", name: "Fubo",
        networks: ["ESPN", "ESPN2", "ESPNU", "ESPNEWS", "ABC", "CBS", "CBSSN", "Fox", "FS1", "FS2", "NBC", "USA Net",
            "BTN", "ACC Network", "SEC Network", "CW"],
        search: (query) => `https://www.fubo.tv/search?q=${encodeURIComponent(query)}`,
    },
    {
        id: "peacock", name: "Peacock", networks: ["Peacock", "NBC"],
        search: (query) => `https://www.peacocktv.com/watch/search?q=${encodeURIComponent(query)}`,
    },
    {
        id: "hbo_max", name: "HBO Max", networks: ["HBO Max", "TNT", "TBS", "truTV"],
        search: (query) => `https://play.hbomax.com/search?q=${encodeURIComponent(query)}`,
    },
    {
        id: "paramount_plus", name: "Paramount+", networks: ["Paramount+", "CBS"],
        search: (query) => `https://www.paramountplus.com/search/?q=${encodeURIComponent(query)}`,
    },
];

const STORAGE_KEY = "courtside-streaming:v1";
const CHANGE_EVENT = "courtside-streaming";

export function readStreamingServices(storage = globalThis.localStorage) {
    try {
        const value = JSON.parse(storage?.getItem(STORAGE_KEY) || "[]");
        return Array.isArray(value) ? value.filter((id) => STREAMING_SERVICES.some((service) => service.id === id)) : [];
    } catch { return []; }
}

/** What to type into the service's search box: both teams, which the recording or live airing is titled with. */
export function gameSearchQuery(game) {
    return [game?.away_team, game?.home_team].filter(Boolean).join(" vs ");
}

function ageInDays(game, now) {
    const played = Date.parse(String(game?.espn_scheduled_at || game?.date || "").slice(0, 10));
    return Number.isNaN(played) ? 0 : (now - played) / 86400000;
}

/** The person's services that carry one of this game's listed networks, in catalog order, each with its search link.
 *  A service that deletes recordings drops out once the game is older than it keeps them. */
export function streamingLinks(game, selected, now = Date.now()) {
    const listed = new Set((game?.watch?.broadcasts || []).map((item) => item.name));
    const query = gameSearchQuery(game);
    if (!listed.size || !query) return [];
    const age = ageInDays(game, now);
    return STREAMING_SERVICES
        .filter((service) => selected.includes(service.id) && service.networks.some((network) => listed.has(network)))
        .filter((service) => !service.keepsDays || age <= service.keepsDays)
        .map((service) => ({ id: service.id, name: service.name, url: service.search(query) }));
}

/** The selected service ids, saved in this browser and shared live between every component using the hook. */
export function useStreamingServices() {
    const [selected, setSelected] = useState(() => readStreamingServices());
    useEffect(() => {
        const sync = () => setSelected(readStreamingServices());
        window.addEventListener(CHANGE_EVENT, sync);
        window.addEventListener("storage", sync);
        return () => { window.removeEventListener(CHANGE_EVENT, sync); window.removeEventListener("storage", sync); };
    }, []);
    const toggle = useCallback((id) => {
        const next = readStreamingServices();
        const updated = next.includes(id) ? next.filter((value) => value !== id) : [...next, id];
        try { localStorage.setItem(STORAGE_KEY, JSON.stringify(updated)); } catch { /* Applies for this visit only. */ }
        setSelected(updated);
        window.dispatchEvent(new Event(CHANGE_EVENT));
    }, []);
    return { selected, toggle };
}

const TV_KEY = "courtside-tv:v1";
const TV_EVENT = "courtside-tv";

function readTv() {
    try {
        const value = JSON.parse(localStorage.getItem(TV_KEY) || "null");
        return value?.host && ["google", "roku"].includes(value.kind)
            ? { kind: value.kind, host: String(value.host), name: String(value.name || "TV") } : null;
    } catch { return null; }
}

/** The TV chosen in Settings ({ kind: "google" | "roku", host, name } or null), shared live like the service list. */
export function useTv() {
    const [tv, setTvState] = useState(() => readTv());
    useEffect(() => {
        const sync = () => setTvState(readTv());
        window.addEventListener(TV_EVENT, sync);
        window.addEventListener("storage", sync);
        return () => { window.removeEventListener(TV_EVENT, sync); window.removeEventListener("storage", sync); };
    }, []);
    const setTv = useCallback((value) => {
        const next = value ? { kind: value.kind, host: value.host, name: value.name } : null;
        try {
            if (next) localStorage.setItem(TV_KEY, JSON.stringify(next));
            else localStorage.removeItem(TV_KEY);
        } catch { /* Applies for this visit only. */ }
        setTvState(next);
        window.dispatchEvent(new Event(TV_EVENT));
    }, []);
    return { tv, setTv };
}
