function rankValue(rank) {
    const value = Number(rank);
    return Number.isFinite(value) && value > 0 ? value : 101;
}

export function marqueeValue(game) {
    return rankValue(game.away_kenpom_rank) + rankValue(game.home_kenpom_rank);
}

function timeValue(game) {
    const value = new Date(game.espn_scheduled_at || `${String(game.date).slice(0, 10)}T23:59:59Z`).getTime();
    return Number.isFinite(value) ? value : Number.MAX_SAFE_INTEGER;
}

export function sortGames(games, mode = "time") {
    return [...games].sort((left, right) => {
        const primary = mode === "marquee"
            ? marqueeValue(left) - marqueeValue(right)
            : timeValue(left) - timeValue(right);
        if (primary) return primary;
        const byTime = timeValue(left) - timeValue(right);
        if (byTime) return byTime;
        return `${left.away_team || ""} ${left.home_team || ""}`.localeCompare(`${right.away_team || ""} ${right.home_team || ""}`);
    });
}
