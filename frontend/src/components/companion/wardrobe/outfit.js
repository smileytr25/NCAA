import { useContext, useEffect, useState } from "react";
import { ThemeContext } from "../../../context/theme";

export const OUTFIT_STORAGE_KEY = "courtside-pivot-outfit-v1";
export const OUTFIT_CHANGED = "pivot-outfit-changed";
let catalog = null;
let loading = null;

// The 361 hand-built school looks load on demand, outside the main bundle.
export function loadWardrobe() {
    if (catalog) return Promise.resolve(catalog);
    loading ||= import("../pivot3d/looks/index.js").then((module) => (catalog = module));
    return loading;
}

export function readOutfitChoice() {
    try { return localStorage.getItem(OUTFIT_STORAGE_KEY) || "auto"; } catch { return "auto"; }
}

export function writeOutfitChoice(value) {
    try { localStorage.setItem(OUTFIT_STORAGE_KEY, value); } catch { /* Still applies for this visit. */ }
    window.dispatchEvent(new CustomEvent(OUTFIT_CHANGED, { detail: value }));
}

const outfits = new Map();
/** A school's look with its palette; memoized so Pivot isn't rebuilt every render. */
export function outfitFor(teamId, data) {
    if (!teamId || !data) return null;
    if (!outfits.has(teamId)) outfits.set(teamId, data.outfitForId(teamId));
    return outfits.get(teamId);
}

/** Pivot's outfit: your favorite team's by default, a chosen school's, or none. */
export function usePivotOutfit() {
    const { favoriteTeam } = useContext(ThemeContext);
    const [choice, setChoice] = useState(readOutfitChoice);
    const [data, setData] = useState(catalog);
    useEffect(() => {
        const changed = (event) => setChoice(event.detail || readOutfitChoice());
        const storage = (event) => { if (event.key === OUTFIT_STORAGE_KEY) setChoice(readOutfitChoice()); };
        window.addEventListener(OUTFIT_CHANGED, changed);
        window.addEventListener("storage", storage);
        return () => { window.removeEventListener(OUTFIT_CHANGED, changed); window.removeEventListener("storage", storage); };
    }, []);
    const teamId = choice === "none" ? null : choice === "auto" ? favoriteTeam?.id : choice;
    useEffect(() => { if (teamId && !data) loadWardrobe().then(setData).catch(() => {}); }, [teamId, data]);
    return { outfit: outfitFor(teamId, data), choice, setChoice: writeOutfitChoice };
}
