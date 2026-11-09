// An empty search preserves the curated order; searching opens the full season.
export function searchLabTeams(data, query) {
    const normalize = (text) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    const term = normalize(query);
    if (!term) return data.radar;
    return (data.teams || data.radar).filter((team) => normalize(`${team.team} ${team.conference}`).includes(term));
}
