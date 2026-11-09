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
            watched: entry.watched, team_notes: entry.team_notes || latest.team_notes, study_prompts: entry.study_prompts } : entry;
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
export function availableFilm(games, entries, discardedIds = []) {
    const discarded = new Set(discardedIds);
    return games.filter((game) => {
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

// Completed games remain one durable record, viewed under each participating team.
export function aggregateTeamNotes(entries) {
    const teams = new Map();
    for (const entry of Object.values(entries)) {
        if (entry.kind !== "game" || !entry.watched) continue;
        const names = gameTeams(entry);
        for (const team of names) {
            if (!teams.has(team)) teams.set(team, []);
            teams.get(team).push({ id: entry.id, title: entry.title, date: entry.date,
                opponent: names.filter((name) => name !== team).join(" / "),
                notes: entry.team_notes?.[team] || "", sharedNotes: entry.notes || "", confidence: entry.confidence });
        }
    }
    return [...teams].sort(([a], [b]) => a.localeCompare(b)).map(([team, games]) => ({ team,
        games: games.sort((a, b) => (b.date || "").localeCompare(a.date || "") || a.id.localeCompare(b.id)) }));
}

export function updateNotebookEntry(entries, id, changes) {
    if (!entries[id]) return entries;
    return { ...entries, [id]: { ...entries[id], ...changes,
        ...(changes.team_notes ? { team_notes: { ...entries[id].team_notes, ...changes.team_notes } } : {}) } };
}
