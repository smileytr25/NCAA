/**
 * March Lab's notebook (saved games) and discarded film live in this browser's storage; the TV app runs in another
 * browser. So the Mac app keeps Courtside's server in step, both ways:
 *
 * - It sends each season's notebook and discards (``PUT /api/march/notebook``) when March Lab changes them, when the
 *   Pivot companion attaches an assessment, and at start-up (so games saved before this existed come across too).
 * - It takes the TV's choices (saves and discards from the TV's Film room) from the server's inbox at start-up, every
 *   15 seconds, and when its window comes forward; applies them here; tells the server it has them; and sends its
 *   copy back.
 *
 * Only on the Mac: never from the TV, the phone, or the static site.
 */
import { apiLink, sendData } from "../services/apiClient";
import { NOTEBOOK_CHANGED, applyTvChoices, readDiscardedFilms, readNotebook, storedSeasons } from "./marchNotebook";

const PREFIX = "courtside-march-notebook:";
const DISCARDS = "courtside-march-discarded:";
const PULL_MS = 15000;
const pending = new Map();

/** Send ``season``'s notebook and discards to the server, a moment after the last change (rapid edits send once). */
export function pushNotebook(season, entries) {
    clearTimeout(pending.get(season));
    pending.set(season, setTimeout(() => {
        pending.delete(season);
        const body = { season, entries: entries ?? readNotebook(`${PREFIX}${season}`), discarded: readDiscardedFilms(`${DISCARDS}${season}`) };
        sendData("/march/notebook", { method: "PUT", body }).catch(() => {});
    }, 800));
}

/** Take the TV's choices into this browser's storage; returns the seasons that changed. */
export async function pullTvChoices() {
    let actions;
    try {
        ({ actions } = await fetch(apiLink("/march/notebook/inbox"), { cache: "no-store" }).then((response) => response.json()));
    } catch { return []; }
    if (!actions?.length) return [];
    const seasons = [...new Set(actions.map((action) => action.season).filter((season) => /^\d{4}-\d{2}$/.test(season)))];
    for (const season of seasons) {
        const mine = actions.filter((action) => action.season === season);
        const { entries, discarded } = applyTvChoices(readNotebook(`${PREFIX}${season}`), readDiscardedFilms(`${DISCARDS}${season}`), mine);
        try {
            localStorage.setItem(`${PREFIX}${season}`, JSON.stringify(entries));
            localStorage.setItem(`${DISCARDS}${season}`, JSON.stringify(discarded));
        } catch { return []; }  // Couldn't keep them here: leave them in the inbox for next time.
        window.dispatchEvent(new CustomEvent(NOTEBOOK_CHANGED, { detail: { key: `${PREFIX}${season}`, discards: true } }));
    }
    await sendData("/march/notebook/inbox", { method: "DELETE", body: { keys: actions.map((action) => action.key) } }).catch(() => {});
    return seasons;
}

/** On the Mac app: send what's saved now, take the TV's choices, and keep both in step from then on. */
export function installNotebookSync() {
    const pull = () => pullTvChoices().then((seasons) => seasons.forEach((season) => pushNotebook(season)));
    for (const season of storedSeasons()) pushNotebook(season);
    pull();
    setInterval(pull, PULL_MS);
    window.addEventListener("focus", pull);
    window.addEventListener(NOTEBOOK_CHANGED, (event) => {
        const key = event.detail?.key || "";
        if (key.startsWith(PREFIX)) pushNotebook(key.slice(PREFIX.length));
    });
}
