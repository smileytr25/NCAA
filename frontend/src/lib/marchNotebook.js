export function readNotebook(key) {
    try {
        const value = JSON.parse(localStorage.getItem(key) || "{}");
        return value && typeof value === "object" && !Array.isArray(value)
            ? Object.fromEntries(Object.entries(value).filter(([, item]) => item && ["team", "game"].includes(item.kind) && typeof item.title === "string")) : {};
    } catch { return {}; }
}
export function teamEntry(team) {
    return { id: `team:${team.team}`, kind: "team", title: team.team, team: team.team,
        conference: team.conference, question: team.brief?.observations?.[0]?.text || team.brief?.summary || team.question, notes: "", confidence: "Investigating", watched: false };
}
export function gameId(game) {
    return `game:${game.date}:${[game.away_team, game.home_team].sort().join("|")}`;
}
export function gameEntry(game) {
    return { ...game, id: gameId(game), kind: "game",
        title: `${game.away_team} vs ${game.home_team}`, date: game.date, gameid: game.gameid,
        box_score_available: game.box_score_available, replay_search_url: game.replay_search_url,
        watch: game.watch, espn_scheduled_at: game.espn_scheduled_at,
        question: game.brief?.summary || game.prompts?.[0], team_notes: Object.fromEntries(gameTeams(game).map((team) => [team, ""])), notes: "", confidence: "Investigating", watched: false };
}

// Canonical box scores may arrive after a game was first saved from ESPN.
// Refresh the full film context while retaining the observer's own work.
export function refreshNotebook(entries, games, broadcasts = []) {
    const listings = new Map(broadcasts.map((game) => [gameEntry(game).id, game]));
    const current = new Map(games.map((game) => { const item = gameEntry(game); return [item.id, item]; }));
    return Object.fromEntries(Object.entries(entries).map(([id, entry]) => {
        const latest = current.get(id);
        const listing = listings.get(id) || latest;
        const refreshed = latest ? { ...entry, ...latest, notes: entry.notes, confidence: entry.confidence,
            watched: entry.watched, team_notes: entry.team_notes || latest.team_notes, study_prompts: entry.study_prompts,
            ai_assessment: entry.ai_assessment } : entry;
        return [id, listing?.watch ? { ...refreshed, watch: listing.watch, espn_scheduled_at: listing.espn_scheduled_at } : refreshed];
    }));
}


export function readDiscardedFilms(key, kind = "game") {
    try {
        const value = JSON.parse(localStorage.getItem(key) || "[]");
        return Array.isArray(value) ? [...new Set(value.filter((id) => typeof id === "string" && id.startsWith(`${kind}:`)))] : [];
    } catch { return []; }
}

// Filter before applying the visible limit so saved or discarded games reveal the next find.
export function availableFilm(games, entries, discardedIds = [], { curated = true } = {}) {
    const discarded = new Set(discardedIds);
    return games.filter((game) => {
        if (curated && ![game.away_kenpom_rank, game.home_kenpom_rank].every((rank) => rank != null && Number(rank) >= 1 && Number(rank) <= 150)) return false;
        const id = gameId(game);
        return !entries[id] && !discarded.has(id);
    });
}


export function gameTeams(game) {
    const legacy = (game.title || "").split(" vs ");
    return [...new Set([game.away_team || legacy[0], game.home_team || legacy[1]].filter(Boolean))];
}

export function activeNotebook(entries) {
    return Object.fromEntries(Object.entries(entries).filter(([, entry]) => entry.kind !== "game" || !entry.watched));
}

// Games marked watched, newest first. They leave Saved games and are listed here instead.
export function watchedGames(entries) {
    return Object.values(entries).filter((entry) => entry.kind === "game" && entry.watched)
        .sort((a, b) => (b.watched_at || b.date || "").localeCompare(a.watched_at || a.date || "") || a.id.localeCompare(b.id));
}

export function updateNotebookEntry(entries, id, changes) {
    if (!entries[id]) return entries;
    return { ...entries, [id]: { ...entries[id], ...changes,
        ...(changes.team_notes ? { team_notes: { ...entries[id].team_notes, ...changes.team_notes } } : {}) } };
}

export const NOTEBOOK_CHANGED = "march-notebook-changed";

export function notebookKey(season) {
    return `courtside-march-notebook:${season}`;
}

// Snapshot of a completed backend job, kept separate from the user's notes.
export function assessmentRecord(job, addedAt = new Date().toISOString()) {
    const a = job.assessment;
    const noteStatements = (a.scout_notes?.game || []).flatMap((section) => section.paragraphs)
        .concat((a.scout_notes?.teams || []).flatMap((team) => (team.sections || []).flatMap((section) => section.paragraphs)));
    const cited = new Set([a.summary, a.pregame_vs_result, ...(a.team_assessments || []).flatMap((team) => team.observations),
        ...(a.story || []).flatMap((section) => section.paragraphs), ...noteStatements]
        .flatMap((item) => item?.evidence_ids || []));
    return { job_id: job.job_id, model: a.model, generated_at: job.completed_at, added_at: addedAt,
        provenance: job.provenance, headline: a.headline, summary: a.summary, pregame_vs_result: a.pregame_vs_result,
        team_assessments: a.team_assessments, story: a.story || null, scout_notes: a.scout_notes || null, film_questions: a.film_questions, limitations: a.limitations,
        evidence: (job.evidence || []).filter((item) => cited.has(item.id))
            .map((item) => Object.fromEntries(Object.entries(item).filter(([key]) => key !== "data"))), edited: false,
        ai_generated: a.ai_generated !== false, generator: a.generator || "model", engine_version: a.engine_version,
        mode: job.mode || a.mode || "standard" };
}

// Adds or replaces only `ai_assessment`; notes, confidence, watched status and
// team notes are never modified. Missing games get a minimal entry.
export function attachAssessment(entries, game, record) {
    const id = gameId(game);
    const existing = entries[id];
    const entry = existing ? { ...existing, ai_assessment: record } : { ...gameEntry(game), ai_assessment: record };
    return { ...entries, [id]: entry };
}

export function saveAssessmentToNotebook(season, game, record, storage = globalThis.localStorage) {
    const key = notebookKey(season);
    try {
        const next = attachAssessment(readNotebookFrom(storage, key), game, record);
        storage.setItem(key, JSON.stringify(next));
        globalThis.dispatchEvent?.(new CustomEvent(NOTEBOOK_CHANGED, { detail: { key } }));
        return { ok: true, id: gameId(game) };
    } catch {
        return { ok: false, error: "This browser could not save to your notebook. Copy the assessment before leaving." };
    }
}

export function notebookAssessment(season, game, storage = globalThis.localStorage) {
    try { return readNotebookFrom(storage, notebookKey(season))[gameId(game)]?.ai_assessment || null; }
    catch { return null; }
}

// Raw read: throws on unreadable/corrupt storage so a save never replaces a
// notebook it could not parse, and keeps every existing entry untouched.
function readNotebookFrom(storage, key) {
    const raw = storage.getItem(key);
    if (raw == null) return {};
    const value = JSON.parse(raw);
    if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Unreadable notebook");
    return value;
}

// Notebook search: case-, accent- and punctuation-insensitive, so "st johns" finds "St. John's (NY)".
export function normalizeSearch(value) {
    return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/['\u2019]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
}

export function matchesNotebookSearch(query, ...values) {
    const words = normalizeSearch(query).split(" ").filter(Boolean);
    if (!words.length) return true;
    const haystack = normalizeSearch(values.flat().filter(Boolean).join(" "));
    return words.every((word) => haystack.includes(word));
}

export function notebookEntryMatches(entry, query) {
    return matchesNotebookSearch(query, entry.team, entry.title, entry.conference, entry.kind === "game" ? gameTeams(entry) : []);
}

/** The seasons with a March Lab notebook in this browser (lib/notebookSync.js sends them to the server). */
export function storedSeasons(storage = globalThis.localStorage) {
    const seasons = [];
    for (let i = 0; i < (storage?.length || 0); i++) {
        const key = storage.key(i);
        if (key?.startsWith("courtside-march-notebook:")) seasons.push(key.slice("courtside-march-notebook:".length));
    }
    return seasons.filter((season) => /^\d{4}-\d{2}$/.test(season)).sort();
}

/**
 * The TV's choices (from Courtside's server inbox, lib/notebookSync.js) applied to this browser's notebook and
 * discards: a save adds the game unless it's already here (never replacing your notes), a discard adds its ID once,
 * and watched moves a saved game to Watched or back, as the Watched and "Back to saved" buttons do here.
 */
export function applyTvChoices(entries, discarded, actions) {
    const nextEntries = { ...entries };
    const nextDiscarded = [...discarded];
    for (const action of actions) {
        if (action.action === "save" && action.entry?.id && !nextEntries[action.entry.id]) nextEntries[action.entry.id] = action.entry;
        if (action.action === "discard" && action.id && !nextDiscarded.includes(action.id)) nextDiscarded.push(action.id);
        if (action.action === "watched" && nextEntries[action.id]) {
            const entry = { ...nextEntries[action.id] };
            delete entry.watched_at;
            nextEntries[action.id] = action.watched ? { ...entry, watched: true, watched_at: action.at } : { ...entry, watched: false };
        }
    }
    return { entries: nextEntries, discarded: nextDiscarded };
}
